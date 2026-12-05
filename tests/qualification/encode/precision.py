"""A 10-bit luma plate with every limited-range code from 64 to 940."""
from array import array
from pathlib import Path
import sys

w,h=1280,720
def level(x,y):
    return 64+((x//32+(y//16)*40)%877)

if sys.argv[1]=='generate':
    y=array('H',(level(x,y)<<6 for y in range(h) for x in range(w)))
    uv=array('H',[512<<6])*(w*h//2)
    with Path(sys.argv[2]).open('wb') as f:
        for i in range(12):
            y.tofile(f)
            uv.tofile(f)
else:
    pixels=array('H')
    pixels.fromfile(sys.stdin.buffer,w*h)
    errors=[abs(pixels[y*w+x]-level(x,y)) for y in range(8,h,16) for x in range(16,w,32)]
    exact=sum(e==0 for e in errors)
    distinct=len({pixels[y*w+x] for y in range(8,h,16) for x in range(16,w,32)})
    print(f'{distinct} distinct luma values; {exact}/{len(errors)} exact tile centers; max error {max(errors)}')
    assert distinct>800 and exact>0.95*len(errors)
