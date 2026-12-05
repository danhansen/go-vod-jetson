from pathlib import Path
import subprocess as sp
root=Path('fixtures')
gen=Path.home()/'Projects/build-scratch/nx-codec-qualification/tools/usr/bin/cjpeg'
w,h=1280,720
rgb=bytearray()
for y in range(h):
 for x in range(w):rgb.extend((35+(x//8+y//13)%170,42+(x//15+y//9)%162,53+(x//10+y//12)%142))
ppm=Path('input.ppm');ppm.write_bytes(f'P6\n{w} {h}\n255\n'.encode()+rgb)
Path('scans').write_text('0;\n1;\n2;\n')
def segments(data):
 assert data[:2]==b'\xff\xd8'
 i=2
 while data[i]==255:
  t=data[i+1];n=int.from_bytes(data[i+2:i+4],'big')
  if t==0xda:return
  yield t,data[i:i+2+n]
  i+=2+n
def strip(data,kinds):
 ss=list(segments(data));i=2+sum(len(s) for k,s in ss)
 return b'\xff\xd8'+b''.join(s for k,s in ss if k not in kinds)+data[i:]
for name,smp,q,flags in [('v1','1x2,1x1,1x1',91,['-optimize']),('h1','2x1,1x1,1x1',91,['-optimize']),('v2','1x2,1x1,1x1',61,['-optimize']),('h2','2x1,1x1,1x1',61,['-optimize']),('hm','2x1,1x1,1x1',91,['-scans','scans'])]:
 jpg=root/(name+'.jpg')
 sp.run([str(gen),'-quality',str(q),'-sample',smp,*flags,'-outfile',str(jpg),str(ppm)],check=True)
 d=jpg.read_bytes()
 for suff,k in [('noht',[196]),('noqt',[219]),('none',[196,219])]:
  (root/(name+'-'+suff+'.jpg')).write_bytes(strip(d,k))
