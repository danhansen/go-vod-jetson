import os, json, re, struct, subprocess as sp,sys,time
from pathlib import Path
root=Path.cwd(); inputs=root/'inputs'; results=root/'results'
base=['podman','run','--rm','--network','none','--group-add','keep-groups','--security-opt','label=disable','--cap-drop','ALL']
for dev in '/dev/dri/renderD128 /dev/nvmap /dev/host1x-fence /dev/nvsciipc /dev/nvgpu/igpu0/ctrl /dev/nvgpu/igpu0/power /dev/null:/dev/v4l2-nvenc'.split():base+=['--device',dev]
lib=Path(os.environ['NVMPI_LIB_DIR']).resolve()
base+=['-v',str(lib)+':/patched:ro','-e','LD_LIBRARY_PATH=/patched:/opt/jetson/lib','-v',str(inputs)+':/in:ro','-v',str(root/'tools')+':/tools:ro']
cases=[]
def sdk(name,codec,pix,*opts): cases.append((name,'sdk',codec,pix,list(opts)))
def cli(name,codec,pix,*opts): cases.append((name,'ffmpeg',codec,pix,list(opts)))
for p in ['baseline','main','high']: cli('ff-avc-'+p,'H264','yuv420p','-profile:v',p)
cli('ff-avc-high-nv12','H264','nv12','-profile:v','high')
cli('ff-hevc-main','H265','yuv420p')
cli('ff-hevc-main-nv12','H265','nv12')
cli('ff-hevc-main10','H265','p010le','-pix_fmt','+p010le')
for p in ['baseline','constrained-baseline','main','high','constrained-high']:sdk('sdk-avc-'+p,'H264','yuv420p','-p',p)
sdk('sdk-hevc-main','H265','yuv420p','-p','main')
sdk('sdk-hevc-main10','H265','p010le','-p','main10')
sdk('sdk-vp9','VP9','yuv420p')
sdk('sdk-avc-444-lossless','H264','nv24','--sp','-p','high444','--elossless')
sdk('sdk-hevc-444-8','H265','nv24','--sp','-p','main','-cf','3','-bd','8')
sdk('sdk-hevc-444-10','H265','p410le','--sp','-p','main','-cf','3','-bd','10')
for name,api,codec,pix,opts in cases:
    if sys.argv[1:] and name not in sys.argv[1:]:continue
    d=results/name;d.mkdir(parents=True,exist_ok=True)
    if (d/'result.json').exists():continue
    out={'H264':'clip.h264','H265':'clip.hevc','VP9':'clip.vp9'}[codec]
    args=(['/tools/video_encode_observed','/in/'+pix+'.yuv','1280','720',codec,'/out/'+out,'-br','4000000','-fps','24','1']+opts if api=='sdk' else
          ['/usr/bin/jetson-ffmpeg','-y','-nostdin','-v','info','-f','rawvideo','-pixel_format',pix,'-video_size','1280x720','-framerate','24','-i','/in/'+pix+'.yuv','-an','-c:v',{'H264':'h264_nvmpi','H265':'hevc_nvmpi'}[codec],'-b:v','4000000',*opts,'-f',{'H264':'h264','H265':'hevc'}[codec],'/out/'+out])
    c=sp.check_output(['journalctl','-k','-b','-n1','--show-cursor','--no-pager'],text=True).split('-- cursor: ')[-1].strip()
    start=time.monotonic()
    with (d/'encode.log').open('wb') as log:
        rc=sp.run(base+['-v',str(d)+':/out','--entrypoint','timeout',os.environ['TEST_IMAGE'],'-k','2','20',*args],stdout=log,stderr=sp.STDOUT,timeout=32).returncode
    seconds=time.monotonic()-start
    journal=sp.check_output(['journalctl','-k','-b','--after-cursor='+c,'-o','short-iso-precise','--no-pager'],text=True)
    fault=bool(re.search('Unhandled context fault|VPR violation|cdma_timeout_handler|EMEM address decode error',journal,re.I))
    (d/'kernel.log').write_text(journal);f=d/out
    if codec=='VP9' and rc==0 and f.exists() and f.stat().st_size:
        data=f.read_bytes(); sizes=list(map(int,re.findall(rb'capture_bytes=(\d+)',(d/'encode.log').read_bytes())))
        assert sum(sizes)==len(data)
        ivf=d/'clip.ivf'
        if data[:4]==b'DKIF':ivf.write_bytes(data)
        else:
            with ivf.open('wb') as fp:
                fp.write(struct.pack('<4sHH4sHHIIII',b'DKIF',0,32,b'VP90',1280,720,24,1,len(sizes),0))
                pos=0
                for i,size in enumerate(sizes):
                    fp.write(struct.pack('<IQ',size,i));fp.write(data[pos:pos+size]);pos+=size
        out=ivf.name
    rec=dict(name=name,api=api,codec=codec,input=pix,options=opts,output=out,bytes=f.stat().st_size if f.exists() else 0,rc=rc,seconds=round(seconds,3),kernel_fault=fault)
    (d/'result.json').write_text(json.dumps(rec)+'\n');print(name,rc,rec['bytes'],fault,flush=True)
    if fault or rc in (124,137):break
