"""Compare a native P012LE dump with the source clip decoded in software."""
import subprocess
import sys
from pathlib import Path
import numpy as np

width, height = 1280, 720
pixels = width * height
source, dump = sys.argv[1:]
reference = subprocess.check_output([
    'ffmpeg','-nostdin','-v','error','-i',source,'-pix_fmt','yuv420p12le',
    '-fps_mode','passthrough','-f','rawvideo','-'])
ref = np.frombuffer(reference, '<u2').reshape(12, pixels*3//2)
out = np.fromfile(Path(dump), '<u2').reshape(ref.shape)
assert not (out & 15).any(), 'unexpected nonzero padding in P012LE'
planar = np.concatenate((out[:,:pixels],out[:,pixels::2],out[:,pixels+1::2]),axis=1) >> 4
mismatches = np.count_nonzero(planar != ref, axis=0).sum()
print(f'{len(ref)} frames, {ref.size:,} samples, {mismatches:,} mismatches')
if mismatches:
    sys.exit(1)
