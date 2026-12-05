"""Verify a two-epoch HEVC/P012 range transition and a fresh seek in MP4 and MKV."""
from pathlib import Path
import re
import subprocess
import sys

image, fixtures = sys.argv[1:]
fixtures = Path(fixtures).resolve()
def ranges(name, decoder, seek):
    cli = ["podman","run","--rm","--network","none","--cap-drop","ALL",
           "--group-add","keep-groups","--security-opt","label=disable",
           "-v",f"{fixtures}:/fixtures:ro"]
    for node in ("/dev/dri/renderD128","/dev/host1x-fence","/dev/nvmap","/dev/nvsciipc",
                 "/dev/nvgpu/igpu0/ctrl","/dev/nvgpu/igpu0/power","/dev/null:/dev/v4l2-nvdec"):
        cli += ["--device",node]
    cli += ["--entrypoint","timeout",image,"-k","2","20","/usr/bin/jetson-ffmpeg",
            "-nostdin","-hide_banner","-v","info","-max_error_rate","0"]
    if seek:
        cli.extend(["-ss","0.5"])
    cli += ["-c:v",decoder]
    if decoder == "hevc_nvmpi":
        cli.extend(["-output_format","p012le"])
    cli += ["-i",f"/fixtures/{name}","-an","-vf","showinfo","-fps_mode","passthrough","-f","null","-"]
    log = fixtures/f"{name}-{decoder}-seek{seek}.log"
    with log.open("wb") as f:
        subprocess.run(cli, check=True, stdout=f, stderr=subprocess.STDOUT, timeout=25)
    return re.findall(r"color_range:(\S+)",log.read_text())
for name in ("transition.mp4","transition.mkv"):
    for seek in (False,True):
        expected = ["pc"]*12 if seek else ["tv"]*12+["pc"]*12
        software = ranges(name,"hevc",seek)
        hardware = ranges(name,"hevc_nvmpi",seek)
        assert software == hardware == expected,(name,seek,software,hardware)
        print(name,"seek" if seek else "full",len(hardware),"correctly tagged frames",flush=True)
