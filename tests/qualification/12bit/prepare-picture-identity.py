"""Prepare timestamped HEVC access units using an independent decoder's order."""
import argparse
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("input", type=Path, help="valid single-layer Annex B HEVC")
parser.add_argument("output", type=Path, help="disk-backed output directory")
args = parser.parse_args()

source = args.input.read_bytes()
entries = json.loads(subprocess.check_output([
    "ffprobe", "-v", "error", "-show_packets", "-show_frames",
    "-show_entries", "packet=pos,size:frame=pkt_pos,pict_type",
    "-of", "json", "-f", "hevc", str(args.input),
]))["packets_and_frames"]
packets = [entry for entry in entries if entry["type"] == "packet"]
frames = [entry for entry in entries if entry["type"] == "frame"]
display_order = {int(frame["pkt_pos"]): i for i, frame in enumerate(frames)}
assert len(packets) == len(frames) == len(display_order) == 12
assert any(frame["pict_type"] == "B" for frame in frames)

args.output.mkdir(parents=True, exist_ok=True)
(args.output / "software-order.json").write_text(json.dumps(entries, indent=2) + "\n")
for mode in ("serial", "display"):
    folder = args.output / mode
    folder.mkdir(exist_ok=True)
    for i, packet in enumerate(packets):
        pos, size = int(packet["pos"]), int(packet["size"])
        index = i if mode == "serial" else display_order[pos]
        tag = 1000 + index * 33333
        (folder / f"{i:02d}-{tag}.au").write_bytes(source[pos:pos + size])
