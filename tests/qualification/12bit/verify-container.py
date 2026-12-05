"""Verify a two-epoch HEVC/P012 range transition and a fresh seek in MP4 and MKV."""
import argparse
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("image")
parser.add_argument("fixtures", type=Path)
parser.add_argument("--compare-legacy-mkv-seek", metavar="OLD_IMAGE")
args = parser.parse_args()
fixtures = args.fixtures.resolve()

def ranges(image, name, decoder, seek, label="candidate"):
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
    log = fixtures/f"{name}-{decoder}-seek{seek}-{label}.log"
    with log.open("wb") as f:
        subprocess.run(cli, check=True, stdout=f, stderr=subprocess.STDOUT, timeout=25)
    text = log.read_text()
    return re.findall(r"color_range:(\S+)", text), re.findall(r"checksum:([0-9A-F]+)", text)
for name in ("transition.mp4","transition.mkv"):
    full_checksums = None
    for seek in (False,True):
        expected = ["pc"]*12 if seek else ["tv"]*12+["pc"]*12
        software, _ = ranges(args.image,name,"hevc",seek)
        hardware, checksums = ranges(args.image,name,"hevc_nvmpi",seek)
        assert software == expected, (name,seek,software)
        if name.endswith(".mkv") and seek and args.compare_legacy_mkv_seek:
            previous, prior_checksums = ranges(args.compare_legacy_mkv_seek, name,"hevc_nvmpi",seek,"legacy")
            assert previous and checksums == prior_checksums, (checksums,prior_checksums)
            assert hardware == ["pc"] * len(previous), hardware
            print(name,"seek",len(hardware),"correctly tagged, same pictures as legacy (software has 12)",flush=True)
        else:
            assert hardware == expected,(name,seek,hardware)
            if seek:
                assert checksums == full_checksums[-12:], (name, checksums, full_checksums)
            else:
                full_checksums = checksums
            print(name,"seek" if seek else "full",len(hardware),"correctly tagged frames",flush=True)
