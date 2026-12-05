"""Validate input and decoded color tags, and compare native samples."""
from pathlib import Path
import json
import re
import subprocess as sp
import sys

image = sys.argv[1]
root = Path.cwd()
lib = (root/'lib').resolve()
cmd = ['podman','run','--rm','--network','none','--security-opt','label=disable',
       '--group-add','keep-groups','--cap-drop','ALL']
for dev in ('/dev/dri/renderD128','/dev/nvmap','/dev/host1x-fence','/dev/nvsciipc',
            '/dev/nvgpu/igpu0/ctrl','/dev/nvgpu/igpu0/power','/dev/null:/dev/v4l2-nvdec'):
    cmd += ['--device',dev]
cmd += ['-v',f'{root}:/out']
if lib.is_dir():
    cmd += ['-v',f'{lib}:/patched:ro','-e','LD_LIBRARY_PATH=/patched:/opt/jetson/lib']
expected = {'bt709-tv':('tv','bt709','bt709'),'bt709-pc':('pc','bt709','bt709'),
            'bt2020-tv':('tv','bt2020nc','smpte2084'),'bt2020-pc':('pc','bt2020nc','smpte2084')}
for name, tags in expected.items():
    input_path = f'/out/{name}.hevc'
    info = json.loads(sp.check_output(cmd+['--entrypoint','/usr/bin/jetson-ffprobe',
           image,'-v','error','-show_streams','-of','json',input_path],timeout=20))['streams'][0]
    assert tuple(info[k] for k in ('color_range','color_space','color_transfer')) == tags, info
    with (root/f'{name}.candidate.log').open('wb') as log:
        run = sp.run(cmd+['--entrypoint','timeout',image,'-k','2','15','/usr/bin/jetson-ffmpeg',
           '-nostdin','-y','-hide_banner','-v','info','-max_error_rate','0','-c:v','hevc_nvmpi',
           '-output_format','p012le','-i',input_path,'-an','-vf','showinfo','-fps_mode',
           'passthrough','-c:v','rawvideo','-pix_fmt','p012le','-abort_on','empty_output',
           '-f','image2pipe',f'/out/{name}.candidate.raw'],stdout=log,stderr=sp.STDOUT,timeout=22)
    assert run.returncode==0,(name,run.returncode)
    candidate = root/f'{name}.candidate.raw'
    assert candidate.read_bytes() == (root/f'{name}.gst.raw').read_bytes()
    sightings = re.findall(r'color_range:(\S+) color_space:(\S+) color_primaries:\S+ color_trc:(\S+)',
                           (root/f'{name}.candidate.log').read_text())
    print(name,len(sightings),'frames with tags',set(sightings),flush=True)
    assert len(sightings)==12 and set(sightings)=={tags}, (name,sightings,tags)
