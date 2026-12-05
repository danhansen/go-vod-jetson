"""Check a packaged Jetson image on Xavier NX.

Usage: python3 verify_image.py IMAGE INPUTS OUTPUT COMPILED_SMOKE_TEST
Requires Python 3.11 and the same-source 1280x720 qualification fixtures.
"""
from array import array
import hashlib
import json
from pathlib import Path
import shlex
import subprocess as sp
import sys

image, inputs_arg, output_arg, harness_arg = sys.argv[1:]
inputs = Path(inputs_arg).resolve()
out = Path(output_arg).resolve()
out.mkdir(exist_ok=True, parents=True)
harness = Path(harness_arg).resolve()
cmd = ['podman','run','--rm','--network','none','--cap-drop','ALL',
       '--group-add','keep-groups','--security-opt','label=disable']
for dev in ('/dev/dri/renderD128','/dev/nvmap','/dev/host1x-fence','/dev/nvsciipc',
            '/dev/nvgpu/igpu0/ctrl','/dev/nvgpu/igpu0/power',
            '/dev/null:/dev/v4l2-nvdec','/dev/null:/dev/v4l2-nvenc'):
    cmd += ['--device',dev]
if not harness.is_file():
    raise SystemExit(f"expected compiled recipe/smoke_test.go at {harness}")
cmd += ['-v', f'{inputs}:/in:ro', '-v', f'{out}:/out', '-v', f'{harness}:/image-smoke:ro']

golden = {
    'hevc12':'0aa2b5565a8026489a79de4ad51922d8cfde18c6ce40da739fcddf6b7d9ff2cc',
    'vp912':'dbbb317e02fa0c4bde8ac85bfbc23c120f2d54ffe0b75e184d88a6ab35b6c439',
    'jpeg-horizontal':'1a7bdb4c15f121a7323d9df2b3f7705495a9a7f11afa3b3338758b42c5adda83',
    'jpeg-vertical':'b40be997c618392ce9da5d98923358150e7e9aca65e1ecfa0726a720e8b31a8c',
    'mvc-base':'e639c612ec8fe08d86a64f5907cb92c313c861b39054b47d256a80926a1f62ff',
    'mvhevc-right':'fef3bd29adb5dc12acb3ad34cca0bd90f673949aabace1a260cba59654c7a089',
}

golden['mvhevc-hw-base'] = 'e3d42da20f7497b180768f05d6b0eff1cdc788ccf4c8142eb0872e9698293bb5'
golden['mvhevc-sw-base'] = golden['mvhevc-hw-base']
golden['mvhevc-mp4-right'] = golden['mvhevc-right']

def hardware(case, decoder, source, pix, args=(), expect=True):
    path=out/(case+'.raw')
    with (out/(case+'.log')).open('wb') as log:
        run=sp.run(cmd+['--entrypoint','timeout',image,'-k','2','25','/usr/bin/jetson-ffmpeg',
                '-nostdin','-y','-v','warning','-max_error_rate','0','-c:v',decoder,
                *(['-output_format','p012le'] if pix=='p012le' else []),
                '-i','/in/'+source,*args,*(['-vf','scale=out_range=limited,format=yuv420p'] if case.startswith('jpeg-') else []),'-an','-fps_mode','passthrough','-pix_fmt',pix,
                '-abort_on','empty_output','-c:v','rawvideo','-f','image2pipe','/out/'+path.name],
                stdout=log,stderr=sp.STDOUT,timeout=35)
    size = path.stat().st_size if path.exists() else 0
    if expect:
        assert run.returncode==0 and size == 12 * 1280 * 720 * (6 if pix == 'p012le' else 3) // 2, (case,run.returncode,size)
    else:
        reason = {'mvc-right': "decoder 'h264_nvmpi' does not support it",
                  'mvhevc-hw-right': "decoder 'hevc_nvmpi' does not support it",
                  'hevc444-reject': 'decoder capture failed: configure capture plane'}[case]
        assert run.returncode not in (0,124,125,126,127,137) and size == 0,(case,run.returncode)
        assert reason in (out/(case+'.log')).read_text(), (case,reason)
    digest = None
    if path.exists():
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if expect:
        assert digest==golden[case],(case,digest,golden[case])
    print(case,run.returncode,digest,flush=True)
    return digest

hardware('hevc12','hevc_nvmpi','hevc-420-12.mkv','p012le')
hardware('vp912','vp9_nvmpi','vp9-12.mkv','p012le')
horizontal=hardware('jpeg-horizontal','mjpeg_nvmpi','mjpeg-422h.mkv','yuv420p')
vertical=hardware('jpeg-vertical','mjpeg_nvmpi','mjpeg-422v.mkv','yuv420p')
assert horizontal!=vertical
hardware('mvc-base','h264_nvmpi','mvc.h264','yuv420p')
hardware('mvc-right','h264_nvmpi','mvc.h264','yuv420p',('-map','0:v:0:vidx:1'),False)
hardware('mvhevc-right','hevc','mv-hevc.hevc','yuv420p',('-map','0:v:0:vidx:1'))
hardware('mvhevc-hw-base','hevc_nvmpi','mv-hevc-valid.mp4','yuv420p')
hardware('mvhevc-sw-base','hevc','mv-hevc-valid.mp4','yuv420p',('-map','0:v:0:vidx:0'))
hardware('mvhevc-hw-right','hevc_nvmpi','mv-hevc-valid.mp4','yuv420p',('-map','0:v:0:vidx:1'),False)
hardware('mvhevc-mp4-right','hevc','mv-hevc-valid.mp4','yuv420p',('-map','0:v:0:vidx:1'))
hardware('hevc444-reject','hevc_nvmpi','hevc-444-12.mkv','p012le',expect=False)

def software_probe(path):
    metadata = sp.check_output(cmd+['--entrypoint','/usr/bin/jetson-ffprobe',image,'-v','error',
                '-count_frames','-select_streams','v:0','-show_entries','stream=codec_name,profile,pix_fmt,nb_read_frames,width,height',
                '-of','json',path],timeout=30)
    return json.loads(metadata)['streams'][0]

# Generate a small precision plate in the same persistent output directory.
sp.run([sys.executable,str(Path(__file__).resolve().parent / 'encode' / 'precision.py'),'generate',out/'plate.p010'],check=True)
ffmpeg=cmd+['--entrypoint','timeout',image,'-k','2','35','/usr/bin/jetson-ffmpeg','-nostdin','-y','-v','error']
sp.run(ffmpeg+['-f','rawvideo','-pixel_format','p010le','-video_size','1280x720','-framerate','24','-i','/out/plate.p010',
               '-c:v','hevc_nvmpi','-pix_fmt','+p010le','-profile:v','main10','-b:v','30000000','/out/main10.mp4'],check=True,timeout=45)
info=software_probe('/out/main10.mp4')
assert (info['profile'], info['pix_fmt'], info['nb_read_frames'])==('Main 10','yuv420p10le','12'),info
sp.run(ffmpeg+['-c:v','hevc','-i','/out/main10.mp4','-frames:v','1','-c:v','rawvideo','-pix_fmt','p010le','-f','image2pipe','/out/plate-decoded.p010'],check=True,timeout=45)
with (out/'plate-decoded.p010').open('rb') as src:
    y_plane=array('H')
    y_plane.fromfile(src,1280*720)
centers=[(y_plane[y*1280+x]>>6, 64+(x//32+(y//16)*40)%877) for y in range(8,720,16) for x in range(16,1280,32)]
assert all(actual==expected for actual,expected in centers) and len(set(centers))==877
print('Main10: 12 software-decoded frames; 1,800 exact tile centers; 877 luma levels',flush=True)

for name,software in [('hevc-420-12',False),('vp9-12',False),('hevc-444-12',True)]:
    folder=out/name
    folder.mkdir(exist_ok=True)
    tmp=folder/'tmp'
    tmp.mkdir(exist_ok=True)
    with (folder/'client.log').open('wb') as log:
        sp.run(cmd+['-e',f'TMPDIR=/out/{name}/tmp','-e',f'VOD_TEST_MODE={"sw" if software else "hw"}/hw','-e',f'VOD_TEST_CLIP=/in/{name}.mkv',
                    '-e',f'VOD_TEST_MP4=/out/{name}/480p.mp4','--entrypoint','timeout',image,'-k','2','45','/image-smoke','-test.run','^TestJetsonHLS$','-test.v'],
               stdout=log,stderr=sp.STDOUT,check=True,timeout=52)
    route='software decode='+str(software).lower()+' encode=false'
    client_log = (folder/'client.log').read_text()
    assert 'MP4 HTTP 200' in client_log,name
    serving = [shlex.split(line) for line in client_log.splitlines() if 'MP4 serving command' in line]
    assert len(serving)==1,(name,serving)
    argv=serving[0]
    sep=argv.index('-i')
    before,after=argv[:sep],argv[sep+2:]
    assert after[after.index('-c:v')+1]=='h264_nvmpi',(name,after)
    if software:
        assert '-output_format' not in before and '-c:v' not in before,(name,before)
    else:
        expected_decoder='vp9_nvmpi' if name.startswith('vp9') else 'hevc_nvmpi'
        assert before[before.index('-c:v')+1]==expected_decoder,(name,before)
        assert before[before.index('-output_format')+1]=='p012le',(name,before)
    assert (folder/'480p.mp4').stat().st_size>0,name
    media=software_probe('/out/'+name+'/480p.mp4')
    assert (media['codec_name'],media['width'],media['height'],media['nb_read_frames'])==('h264',854,480,'12'),media
    print(name,'HTTP 200',route,media,flush=True)
