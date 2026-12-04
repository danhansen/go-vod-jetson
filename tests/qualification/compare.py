from pathlib import Path
import numpy as np,json
root=Path.cwd(); rows=[]
for r in json.loads((root/'manifest.json').read_text()):
    name=r['name'];p=root/'results'/name
    if not (p/'result.json').exists():continue
    run=json.loads((p/'result.json').read_text())
    out=r['reference_format'];factor=4 if out.endswith('10le') else 1;dtype='<u2' if factor==4 else 'u1'
    width,height=r['width'],r['height'];l=width*height
    a=np.fromfile(p/'frames.yuv',dtype=dtype) if (p/'frames.yuv').exists() else np.array([])
    b=np.fromfile(root/'refs'/(name+'.yuv'),dtype=dtype).reshape(12,-1)
    rec={'name':name,'pixels':r['pix_fmt'],'format':out,'frames':a.size/(l*1.5),'status':run['status'],'fault':run['kernel_fault']}
    if run['status'] or a.size!=b.size:rec['quality']='failed or incomplete'
    else:
        a=a.reshape(b.shape)
        x=a[:,:l].reshape(12,height,width)[:,::8,::8].astype(np.int32)
        y=b[:,:l].reshape(12,height,width)[:,::8,::8].astype(np.int32)
        best=[int(np.abs(y-v).mean(axis=(1,2)).argmin()) for v in x]
        rec['order']=best
        peaks=[];means=[];maxima=[]
        for sl in (slice(0,l),slice(l,l+l//4),slice(l+l//4,None)):
            d=np.abs(a[:,sl].astype(np.int32)-b[:,sl])
            means.append(round(float(d.mean())/factor,4))
            peaks.append(round(float(d.mean(axis=1).max())/factor,4))
            maxima.append(round(float(d.max())/factor,4))
        rec.update(mean=means,worst_frame_mean=peaks,maxima=maxima)
        rec['quality']= 'exact' if maxima==[0,0,0] else ('within tolerance' if peaks[0]<=1 and max(peaks[1:])<=2 else 'pixel mismatch')
        if best!=list(range(12)):rec['quality']='order mismatch'
    rows.append(rec)
(root/'measurements.json').write_text(json.dumps(rows,indent=2)+'\n')
for row in rows:print(row['name'],row['quality'],row['frames'],row.get('mean',''))
