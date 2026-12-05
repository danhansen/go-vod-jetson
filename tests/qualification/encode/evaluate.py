from pathlib import Path
import json,subprocess as sp,numpy as np,math,re
w,h=1280,720; n=w*h
root=Path.cwd();rows=[]
for meta in sorted((root/'enc-results').glob('*/result.json')):
    r=json.loads(meta.read_text());d=meta.parent; f=d/r['output']
    if r['rc'] or not f.exists() or f.stat().st_size==0:
        rows.append(r);continue
    try:
        info=json.loads(sp.check_output(['ffprobe','-v','error','-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,profile,level,width,height,pix_fmt,color_range,avg_frame_rate,nb_read_frames','-of','json',str(f)],stderr=sp.PIPE))['streams'][0]
        assert (info['width'],info['height'])==(w,h),info
        deep='10' in info['pix_fmt']; c444='444' in info['pix_fmt']
        fmt=('yuv444p' if c444 else 'yuv420p')+('10le' if deep else '')
        frame=n*3 if c444 else n*3//2
        dtype='<u2' if deep else 'u1'
        def read(args):
            raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-xerror',*args,'-an','-vf','scale=out_range=limited,format='+fmt,'-fps_mode','passthrough','-f','rawvideo','pipe:1'],stderr=sp.PIPE)
            return np.frombuffer(raw,dtype=dtype).reshape(-1,frame)
        out=read(['-i',str(f)])
        ref=read(['-f','rawvideo','-pixel_format',r['input'],'-video_size',f'{w}x{h}','-framerate','24','-i',str(root/'encode-inputs'/(r['input']+'.yuv'))])
        l=ref[:,:n].reshape(-1,h,w)[:,::8,::8].astype('i4')
        order=[int(np.abs(l-x).mean(axis=(1,2)).argmin()) for x in out[:,:n].reshape(-1,h,w)[:,::8,::8].astype('i4')]
        cnt=min(len(out),len(ref)); diff=out[:cnt].astype('f8')-ref[:cnt]
        psnr=[]
        for sl in [slice(0,n),slice(n,n+(frame-n)//2),slice(n+(frame-n)//2,None)]:
            mse=np.square(diff[:,sl]).mean();psnr.append(round(float(10*np.log10((1023 if deep else 255)**2/mse)),2) if mse else 'exact')
        r.update(stream=info,decoded=len(out),order=order,psnr=psnr,exact=bool(len(out)==len(ref) and not diff.any()),comparison_format=fmt)
        if info['codec_name']=='h264':
            trace=sp.run(['ffmpeg','-v','info','-i',str(f),'-map','0:v:0','-frames:v','1','-c:v','copy','-bsf:v','trace_headers','-f','null','-'],stdout=sp.DEVNULL,stderr=sp.PIPE,text=True).stderr
            r['sps']={k:int(v) for k,v in re.findall(r'\b(profile_idc|constraint_set[0-5]_flag|qpprime_y_zero_transform_bypass_flag)\s+\S+\s+=\s+(\d+)',trace)}
    except Exception as e:
        r['reference_error']=str(e)
        if isinstance(e,sp.CalledProcessError):r['stderr']=str(e.stderr)[-650:]
    rows.append(r)
(root/'encode-measurements.json').write_text(json.dumps(rows,indent=2)+'\n')
for r in rows:print(r['name'],r['rc'],r.get('stream',{}).get('profile','-'),r.get('stream',{}).get('pix_fmt','-'),r.get('decoded','-'),r.get('order',[])==list(range(12)),r.get('psnr','-'),r.get('reference_error',''))
