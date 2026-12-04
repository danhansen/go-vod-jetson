"""Select traced dlopen roots and recursively resolve their vendor ELF dependencies."""
from collections import deque
from pathlib import Path
import re
import shutil
import subprocess
import sys

def collect(root, dest, manifest):
    arch = root / 'usr/lib/aarch64-linux-gnu'
    by_name = {}
    # Match the original search order (top-level SONAMEs, then NVIDIA's private directory).
    for directory in (arch / 'nvidia', arch):
        by_name.update({p.name: p for p in directory.glob('*.so*') if p.is_file()})
    pending = deque(manifest.read_text().splitlines())
    visited = set()
    distro = set()
    while pending:
        name = pending.popleft()
        if name in visited:
            continue
        src = by_name[name].resolve(strict=True)
        src.relative_to(root.resolve())
        target = dest / 'opt/jetson/lib' / src.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            shutil.copy2(src, target)
        alias = target.with_name(name)
        if alias != target and not alias.exists():
            alias.symlink_to(target.name)
        visited.add(name)
        for needed in re.findall(r'\(NEEDED\).*?\[(.*?)\]', subprocess.check_output(['readelf','-d',src], text=True)):
            if needed in by_name:
                pending.append(needed)
            else:
                distro.add(needed)
    # The V4L2 loader discovers this plugin via its conventional directory.
    plugins = dest / 'usr/lib/aarch64-linux-gnu/libv4l/plugins/nv'
    plugins.mkdir(parents=True, exist_ok=True)
    plugin = 'libv4l2_nvvideocodec.so'
    (plugins / plugin).symlink_to('/opt/jetson/lib/' + plugin)
    shutil.copytree(root / 'usr/share/doc', dest / 'usr/share/doc/jetson-payloads', symlinks=True)
    print('Vendor library names:', len(visited), 'Ubuntu dependencies:', ', '.join(sorted(distro)))

if __name__ == '__main__':
    collect(*(Path(s) for s in sys.argv[1:]))
