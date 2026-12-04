from pathlib import Path
import json,os,re,subprocess as sp,sys,time
root=Path.cwd()
lib=Path(os.environ['NVMPI_LIB_DIR']).resolve()
image=os.environ['TEST_IMAGE']
cmd=['podman','run','--rm','--network','none','--security-opt','label=disable','--group-add','keep-groups','--cap-drop','ALL']
for node in ['/dev/dri/renderD128','/dev/nvmap','/dev/host1x-fence','/dev/nvsciipc','/dev/nvgpu/igpu0/ctrl','/dev/nvgpu/igpu0/power','/dev/null:/dev/v4l2-nvdec']:
    cmd+=['--device',node]
cmd+=['-v',str(root/'inputs')+':/inputs:ro','-v',str(root/'results')+':/results','-v',str(Path(os.environ['TEST_FFMPEG']).resolve())+':/ffmpeg:ro','-v',str(lib)+':/patched:ro','-e','LD_LIBRARY_PATH=/patched:/opt/jetson/lib','--entrypoint','timeout',image,'-k','2','16','/ffmpeg']
rows=json.loads((root/'manifest.json').read_text())
for r in rows:
    name=r['name']
    if sys.argv[1:] and name not in sys.argv[1:]: continue
    result=root/'results'/name;result.mkdir(exist_ok=True)
    if (result/'result.json').exists(): continue
    hw=r['decoder']
    if not hw: continue
    args=['-nostdin','-y','-loglevel','info','-max_error_rate','0','-c:v',hw]
    if r['reference_format']=='yuv420p10le':args+=['-output_format','p010le']
    if r['path'].endswith('.jpg'):args+=['-f','image2','-framerate','24','-start_number','1']
    args+=['-i','/'+r['path'],'-an','-vf','scale=out_range=limited,format='+r['reference_format'],'-fps_mode','passthrough','-abort_on','empty_output','-c:v','rawvideo','-f','rawvideo','/results/'+name+'/frames.yuv']
    journal=sp.check_output(['journalctl','-k','-b','-n1','--show-cursor','--no-pager'],text=True)
    cursor=journal.split('-- cursor: ')[-1].strip()
    with (result/'decode.log').open('wb') as log:
        proc=sp.run(cmd+args,stdout=log,stderr=sp.STDOUT,timeout=30)
    time.sleep(0.4)
    logs=sp.check_output(['journalctl','-k','-b','--after-cursor='+cursor,'--no-pager','-o','short-iso-precise'],text=True)
    (result/'kernel.log').write_text(logs)
    faults=bool(re.search('Unhandled context fault|VPR violation|cdma_timeout_handler|EMEM address decode error',logs,re.I))
    o=result/'frames.yuv';n=o.stat().st_size if o.exists() else 0
    rec=dict(name=name,status=proc.returncode,bytes=n,kernel_fault=faults,decoder=hw)
    (result/'result.json').write_text(json.dumps(rec)+'\n'); print(rec,flush=True)
    if faults or proc.returncode in (124,137): print('Stopped on device fault/timeout',flush=True); sys.exit(2)
