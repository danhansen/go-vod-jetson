from pathlib import Path
import numpy as np
import subprocess as sp
n=1280*720;fs=n*3//2
def read(p):return np.fromfile(p,'u1').reshape(-1,fs)
def error(a,b):
    d=np.abs(a.astype(np.int16)-b)
    return [round(float(d[:,sl].mean()),4) for sl in [slice(0,n),slice(n,n+n//4),slice(n+n//4,None)]]
for name in ['jpeg-420','jpeg-444','jpeg-gray','mpeg1','vp9-10']:
    sub='-extra' if name!='mpeg1' else '-mpeg2compat'
    if name=='vp9-10':
        sp.run(['ffmpeg','-v','error','-y','-i','inputs/vp9-10.mkv','-vf','scale=out_range=limited,format=yuv420p','-fps_mode','passthrough','-f','rawvideo','refs/vp9-10-preview.yuv'],check=True)
    a=read('results/'+name+sub+'/frames.yuv');b=read('refs/'+name+('-preview' if name=='vp9-10' else '')+'.yuv');print(name,len(a),'MAE',error(a,b))
for name in ['mvc','mv-hevc']:
    refs=[read(p) for p in (['stereo/decoded-mvc_ViewId0000.yuv','stereo/decoded-mvc_ViewId0001.yuv'] if name=='mvc' else ['refs/mv-hevc-left.yuv','refs/mv-hevc-right.yuv'])]
    r=np.concatenate(refs)[:,:n].reshape(24,720,1280)[:,::12,::12].astype(np.int16)
    for v in range(2):
        a=read('results/'+name+'-valid-view'+str(v)+'/frames.yuv')
        best=[int(np.abs(r-frame).mean(axis=(1,2)).argmin()) for frame in a[:,:n].reshape(-1,720,1280)[:,::12,::12].astype(np.int16)]
        print(name,v,'frames',len(a),'per-view order',[i%12 for i in best if i<12],[i%12 for i in best if i>=12],'view sequence',''.join(str(i//12) for i in best),'MAE',error(a,np.stack([refs[i//12][i%12] for i in best])))
