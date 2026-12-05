from pathlib import Path
import subprocess as sp,json,re
p=Path.cwd()
source=(p/'inputs/yuv420p.yuv').read_bytes(); step=1280*720*3//2
assert len(source)==step*12
d=p/'inputs/jpeg';d.mkdir(exist_ok=True)
for i in range(12):(d/f'{i:02}.yuv').write_bytes(source[i*step:(i+1)*step])
exec(Path('encode.py').read_text().split('cases=[]')[0])
for name,args in [('jpeg-fd-i420',['--encode-fd','-f','1']),('jpeg-fd-nv12',['--encode-fd','-f','2']),('jpeg-buffer',['--encode-buffer'])]:
    out=results/name;out.mkdir(exist_ok=True)
    before=int(Path('/sys/bus/platform/devices/15380000.nvjpg/power/runtime_active_time').read_text())
    cursor=sp.check_output(['journalctl','-k','-b','-n1','--show-cursor','--no-pager'],text=True).split('-- cursor: ')[-1].strip()
    script='set -e; for f in /in/jpeg/*.yuv; do n=${f##*/}; /tools/jpeg_encode "$f" 1280 720 "/out/${n%.yuv}.jpg" -quality 90 '+ ' '.join(args)+'; done'
    with (out/'encode.log').open('wb') as l:
        rc=sp.run(base+['-v',str(out)+':/out','--entrypoint','timeout',os.environ['TEST_IMAGE'],'-k','2','30','/bin/sh','-ec',script],stdout=l,stderr=sp.STDOUT,timeout=40).returncode
    j=sp.check_output(['journalctl','-k','-b','--after-cursor='+cursor,'--no-pager'],text=True)
    (out/'kernel.log').write_text(j)
    pics=sorted(out.glob('*.jpg'));(out/'clip.mjpg').write_bytes(b''.join(x.read_bytes() for x in pics))
    rec=dict(name=name,api='sdk-jpeg',codec='MJPEG',input='yuv420p',options=args,output='clip.mjpg',bytes=(out/'clip.mjpg').stat().st_size,rc=rc,files=len(pics),nvjpg_active_ms=int(Path('/sys/bus/platform/devices/15380000.nvjpg/power/runtime_active_time').read_text())-before,kernel_fault=bool(re.search('Unhandled context fault|VPR violation|cdma_timeout_handler|EMEM address decode error',j,re.I)))
    print(rec,flush=True);(out/'result.json').write_text(json.dumps(rec))
    if rec['kernel_fault'] or rc in (124,137):break
