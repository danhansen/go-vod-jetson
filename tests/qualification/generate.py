from pathlib import Path
import subprocess as sp, json, os, shutil
root=Path.cwd(); inputs=root/'inputs';refs=root/'refs';src=root/'src'/'source.mp4'
for folder in (inputs, refs, src.parent): folder.mkdir(parents=True,exist_ok=True)
cjpeg=os.getenv('CJPEG') or shutil.which('cjpeg') or str(root/'tools/usr/bin/cjpeg')
def ff(*args):
    sp.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-y',*map(str,args)],check=True)
cases=[]
def encode(name,codec,pix,options,hw,ext='mkv'):
    dst=inputs/(name+'.'+ext)
    ff('-i',src,'-map','0:v:0','-frames:v','12','-an','-c:v',codec,'-pix_fmt',pix,'-threads','3',*options,dst)
    cases.append((name,dst,hw))
for prof in ['baseline','main','high']:
    encode('avc-'+prof,'libx264','yuv420p',['-profile:v',prof,'-crf','18','-preset','medium'],'h264_nvmpi')
for depth in [8,10,12]:
    for chroma in ['420','444']:
        prof=('main' if chroma=='420' else 'main444')+('' if depth==8 else ('-' if chroma=='444' else '')+str(depth))
        if chroma=='444': prof='main444-'+str(depth)
        pix='yuv'+chroma+'p'+('' if depth==8 else str(depth)+'le')
        encode('hevc-'+chroma+'-'+str(depth),'libx265',pix,['-profile:v',prof,'-crf','18','-preset','fast','-x265-params','pools=2:frame-threads=2:log-level=error'],'hevc_nvmpi')
encode('vp8','libvpx','yuv420p',['-b:v','3M','-deadline','good','-cpu-used','4'],'vp8_nvmpi')
for depth in [8,10,12]:
    pix='yuv420p'+('' if depth==8 else str(depth)+'le')
    encode('vp9-'+str(depth),'libvpx-vp9',pix,['-profile:v','0' if depth==8 else '2','-b:v','0','-crf','20','-row-mt','1','-deadline','good','-cpu-used','5'],'vp9_nvmpi')
for name,codec,hw in [('mpeg1','mpeg1video',''),('mpeg2','mpeg2video','mpeg2_nvmpi'),('mpeg4-simple','mpeg4','mpeg4_nvmpi'),('mpeg4-asp','mpeg4','mpeg4_nvmpi')]:
    opts=['-q:v','3']
    if name=='mpeg4-asp':opts+=['-bf','2','-profile:v','15']
    encode(name,codec,'yuv420p',opts,hw)
ff('-i',src,'-frames:v','12','-an','-pix_fmt','rgb24',root/'src'/'%02d.ppm')
for name,sample in [('420','2x2,1x1,1x1'),('422h','2x1,1x1,1x1'),('422v','1x2,1x1,1x1'),('444','1x1,1x1,1x1'),('gray',None)]:
    folder=inputs/('jpeg-'+name);folder.mkdir(exist_ok=True)
    for ppm in sorted((root/'src').glob('*.ppm')):
        opt=['-sample',sample] if sample else ['-grayscale']
        sp.run([cjpeg,'-quality','90',*opt,'-outfile',str(folder/(ppm.stem+'.jpg')),str(ppm)],check=True)
    dst=inputs/('mjpeg-'+name+'.mkv')
    ff('-framerate','24','-start_number','1','-i',folder/'%02d.jpg','-c','copy',dst)
    cases.extend([('jpeg-'+name,folder/'%02d.jpg','mjpeg_nvmpi'),('mjpeg-'+name,dst,'mjpeg_nvmpi')])
rows=[]
for name,dst,hw in cases:
    image=dst.suffix=='.jpg'
    pre=['-f','image2','-framerate','24','-start_number','1'] if image else []
    info=json.loads(sp.check_output(['ffprobe','-v','error',*pre,'-select_streams','v:0','-count_frames','-show_entries','stream=codec_name,codec_tag_string,profile,width,height,pix_fmt,nb_read_frames,color_range,avg_frame_rate','-of','json',str(dst)]))['streams'][0]
    assert int(info['nb_read_frames'])==12,info
    ref=refs/(name+'.yuv')
    out='yuv420p10le' if ('10le' in info['pix_fmt'] or '12le' in info['pix_fmt']) else 'yuv420p'
    # Keep the full-depth software reference separately when the current API caps output at ten bits.
    ff(*pre,'-i',dst,'-map','0:v:0','-an','-vf','scale=out_range=limited','-pix_fmt',out,'-fps_mode','passthrough','-f','rawvideo',ref)
    if '12le' in info['pix_fmt']:
        ff(*pre,'-i',dst,'-an','-pix_fmt',info['pix_fmt'],'-f','rawvideo',refs/(name+'.native12'))
    rows.append(dict(name=name,path=str(dst.relative_to(root)),decoder=hw,reference_format=out,**info))
(root/'manifest.json').write_text(json.dumps(rows,indent=2)+'\n')
print(len(rows),'verified 12-frame inputs',flush=True)
