from pathlib import Path
import math,subprocess,os
from shutil import which
def cmd(args,**kwargs):subprocess.run(args,check=True,**kwargs)
root=Path('fixtures');root.mkdir(exist_ok=True)
cjpeg=Path.home()/'Projects/build-scratch/nx-codec-qualification/tools/usr/bin/cjpeg'
for name,w,h,sampling,seed in [
    ('a',1280,720,'1x2,1x1,1x1',0),('b',1280,720,'2x1,1x1,1x1',1),
    ('c',1280,720,'1x1,1x1,1x1',2),('d',1024,576,'2x2,1x1,1x1',3),
    ('e',1024,576,'1x2,1x1,1x1',4),('f',1280,720,'2x1,1x1,1x1',5)]:
    pixels=bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend(round(v) for v in (119+87*math.sin(x/17+y/37+seed), 129+82*math.sin(x/31-y/18+2*seed), 124+97*math.cos(x/16-y/27+seed)))
    ppm=root/(name+'.ppm');jpg=root/(name+'.jpg');ppm.write_bytes(('P6\n%d %d\n255\n'%(w,h)).encode()+pixels)
    cmd([str(cjpeg),'-quality','92','-sample',sampling,'-outfile',str(jpg),str(ppm)])
    cmd(['ffmpeg','-v','error','-y','-i',str(jpg),'-vf','scale=in_range=full:out_range=full','-pix_fmt','yuvj420p','-frames:v','1','-f','rawvideo',str(root/(name+'.ref'))])
    ppm.unlink()
