from pathlib import Path
import json,subprocess as sp,hashlib
src='inputs/mv-hevc.hevc'; out='stereo/container-tests/mv-hevc-valid.mp4'
def probe(mode,fields): return json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_'+mode,'-show_entries',fields,'-of','json',src]))[mode]
pos_display={int(f['pkt_pos']): i for i,f in enumerate(probe('frames','frame=pkt_pos'))}
display=[pos_display[int(p['pos'])] for p in probe('packets','packet=pos')]
assert sorted(display)==list(range(12))
pts=str(display[-1])
for i in range(len(display)-2,-1,-1):pts=f'if(eq(N,{i}),{display[i]},{pts})'
# Demux elementary stream gives packet positions but no timestamps; preserve its
# presentation order instead of claiming all reordered HEVC frames have PTS=DTS.
delay=max(i-v for i,v in enumerate(display))
tb=1200000//24
bsf=f"setts=pts='({pts})*{tb}':dts='(N-{delay})*{tb}':duration={tb}:time_base=1/1200000"
sp.run(['ffmpeg','-nostdin','-y','-v','error','-i',src,'-map','0:v:0','-c','copy','-bsf:v',bsf,'-tag:v','hev1','-video_track_timescale','1200000',out],check=True)
for i,expected in enumerate(['left','right']):
 raw=sp.check_output(['ffmpeg','-nostdin','-v','error','-i',out,'-map',f'0:v:0:vidx:{i}','-fps_mode','passthrough','-pix_fmt','yuv420p','-f','rawvideo','pipe:1'])
 ref=Path('refs/mv-hevc-'+expected+'.yuv').read_bytes()
 print(display,delay,i,len(raw),hashlib.sha256(raw).hexdigest(),flush=True)
 assert raw==ref
