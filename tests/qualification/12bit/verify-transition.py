"""Compare HEVC frame color metadata across an in-band SPS change.

Run with the two eight-frame Annex B fixtures and a disk-backed work path.
Use --expect-stale only to reproduce the currently documented adapter bug.
"""
import argparse
from pathlib import Path
import re
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("image")
parser.add_argument("limited", type=Path)
parser.add_argument("full", type=Path)
parser.add_argument("work", type=Path)
parser.add_argument("--expect-stale", action="store_true")
args = parser.parse_args()

work = args.work.resolve()
work.mkdir(parents=True, exist_ok=True)
(work / "transition.hevc").write_bytes(args.limited.read_bytes() + args.full.read_bytes())
command = ["podman", "run", "--rm", "--network", "none", "--cap-drop", "ALL",
           "--group-add", "keep-groups", "--security-opt", "label=disable",
           "-v", f"{work}:/work"]
for device in ("/dev/dri/renderD128", "/dev/host1x-fence", "/dev/nvmap", "/dev/nvsciipc",
               "/dev/nvgpu/igpu0/ctrl", "/dev/nvgpu/igpu0/power", "/dev/null:/dev/v4l2-nvdec"):
    command += ["--device", device]

def decode_ranges(decoder):
    options = ["-output_format", "p012le"] if decoder == "hevc_nvmpi" else []
    log = work / f"{decoder}.log"
    with log.open("wb") as stream:
        subprocess.run(command + ["--entrypoint", "timeout", args.image, "-k", "2", "20",
                       "/usr/bin/jetson-ffmpeg", "-nostdin", "-hide_banner", "-v", "info",
                       "-max_error_rate", "0", "-c:v", decoder, *options,
                       "-i", "/work/transition.hevc", "-an", "-vf", "showinfo",
                       "-fps_mode", "passthrough", "-abort_on", "empty_output", "-f", "null", "-"],
                       stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=26)
    return re.findall(r"color_range:(\S+)", log.read_text())

expected = ["tv"] * 8 + ["pc"] * 8
software = decode_ranges("hevc")
assert software == expected, software
hardware = decode_ranges("hevc_nvmpi")
assert hardware == (["tv"] * 16 if args.expect_stale else expected), hardware
print("Software range by frame:", " ".join(software))
print("Hardware range by frame:", " ".join(hardware))
