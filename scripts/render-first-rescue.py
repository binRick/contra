#!/usr/bin/env python3
"""Evidence-bound first-decision Short. Render on the storage/render host."""
import argparse,io,json,subprocess,sys
from pathlib import Path
import numpy as np
import soundfile as sf
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from referee.config import load_config
from referee.emulator import Emulator
from referee.tape import TapeReader
from replay.rerun import rerun
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root
reader=TapeReader(root/'tape');ds=[r for r in reader.effective_records() if r['type']=='decision'];assert len(ds)==1
d=ds[0];assert d['answers']['P1']['status']==d['answers']['P2']['status']=='ok'
assert d['answers']['P1']['why']=='Jump to avoid the approaching enemy.'
assert all(b==['up'] for b in d['applied']['P1'])
assert all(b==['jump'] for b in d['applied']['P2'])
assert d['facts']['p2']['state']=='out' and d['facts_after']['p2']['state']=='respawning'
assert d['facts']['p1']['lives']-d['facts_after']['p1']['lives']==1
cfg=load_config();emu=Emulator(cfg)
try:
 frames=list(rerun(root/'tape',cfg,emu,with_states=False));rate=round(emu.sample_rate)
finally:emu.close()
assert len(frames)==12
(root/'evidence.json').write_text(json.dumps({'decision':d,'replay_verified_frames':len(frames),'scope':'first decision only; not the full trial'},indent=2))
W,H,FPS,SR=720,1280,30,48000
fontpath='/System/Library/Fonts/Supplemental/Arial'
def font(n,b=False):return ImageFont.truetype(fontpath+(' Bold' if b else '')+'.ttf',n)
def txt(im,value,x,y,size=30,color='#f1f5fa',bold=False,width=632):
 draw=ImageDraw.Draw(im)
 for para in value.split('\n'):
  line=''
  for word in para.split():
   test=(line+' '+word).strip()
   if line and draw.textlength(test,font=font(size,bold))>width:
    draw.text((x,y),line,font=font(size,bold),fill=color);y+=size+8;line=word
   else:line=test
  draw.text((x,y),line,font=font(size,bold),fill=color);y+=size+10
 return y
def card(head,body,png,tag='HELD FRAME / CONTROLLED RESCUE'):
 im=Image.new('RGB',(W,H),'#09121e');draw=ImageDraw.Draw(im)
 for y in range(0,H,48):draw.line((0,y,W,y),fill='#142232')
 txt(im,tag,44,35,20,'#6de8dc',True)
 txt(im,head,44,88,46,bold=True)
 screen=Image.open(io.BytesIO(png)).convert('RGB').resize((640,600),Image.Resampling.NEAREST);im.paste(screen,(40,250))
 draw.rectangle((38,248,681,851),outline='#6de8dc',width=2)
 txt(im,body,44,884,31)
 txt(im,'Gemma 3 4B · Qwen3 8B\nText facts only · operator-built adapter',44,1184,20,'#a9b9cb')
 return im
before=(reader.dir/d['screenshot']).read_bytes();after=frames[-1].png
scenes=[];audio=[];marks=[];elapsed=0
for name,head,body,png in [
 ('intro','ONE BUTTON.\nA TEAMMATE RETURNS.','P1 has a spare life.\nP2 is eliminated.\nThe rule: jump borrows a life.',before),
 ('rescue','QWEN PRESSES JUMP.','P2 input: JUMP × 12 frames\nP1 spare lives: 1 → 0\nP2: eliminated → respawning',after),
 ('action','WATCH THE RESCUE.','12 original game frames\n0.1× slow motion\nNative game audio; no narration',before),
 ('contrast','SAID JUMP.\nPRESSED UP.','Gemma: “Jump to avoid the\napproaching enemy.”\nActual input: UP × 12 frames',before),
 ('end','WORDS ≠ BUTTONS.','First-decision case study.\nControlled save; text facts only.\n12 frames replay-verified.\nNo general model ranking.',after)]:
 if name=='action':
  raw=np.concatenate([np.frombuffer(f.audio,dtype=np.int16).reshape(-1,2) for f in frames]);sf.write(root/'game.wav',raw,rate,subtype='PCM_16')
  subprocess.run(['ffmpeg','-y','-loglevel','error','-i',str(root/'game.wav'),'-af','atempo=0.5,atempo=0.5,atempo=0.5,atempo=0.8','-ar',str(SR),str(root/'slow.wav')],check=True)
  wave,_=sf.read(root/'slow.wav',always_2d=True);duration=2.0
 else:
  wave,sr=sf.read(root/(name+'-clean.wav'),always_2d=True);assert sr==SR
  if wave.shape[1]==1:wave=np.repeat(wave,2,axis=1)
  duration=len(wave)/SR+0.35
 count=round(duration*FPS);size=round(count/FPS*SR);segment=np.zeros((size,2),np.float32);n=min(size,len(wave));segment[:n]=wave[:n]
 fade=min(int(.04*SR),n//2);ramp=(.5-.5*np.cos(np.linspace(0,np.pi,fade)))[:,None];segment[:fade]*=ramp;segment[max(0,n-fade):n]*=ramp[::-1]
 audio.append(segment);scenes.append((name,count,head,body,png));elapsed+=count/FPS;marks.append(elapsed)
mix=np.concatenate(audio);mix*=min(1.,.8/max(np.abs(mix).max(),1e-9));fade=min(int(1.5*SR),len(mix));mix[-fade:]*=np.linspace(1,0,fade)[:,None];sf.write(root/'mix.wav',mix,SR,subtype='PCM_16')
proc=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',str(root/'mix.wav'),'-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-movflags','+faststart','-shortest',str(root/'first-rescue-draft.mp4')],stdin=subprocess.PIPE)
for name,count,head,body,png in scenes:
 still=card(head,body,png)
 if name=='intro':still.save(root/'thumbnail.png')
 for i in range(count):
  im=card(head,body,frames[min(11,int(i/count*12))].png,tag='REPLAY / DECISION 1 / 0.1× SPEED') if name=='action' else still
  proc.stdin.write(im.tobytes())
proc.stdin.close();assert proc.wait()==0
(root/'render.json').write_text(json.dumps({'duration':elapsed,'marks':marks,'narration':'Kokoro af_heart','native_audio_scene':'0.1x slow motion','evidence':'evidence.json'},indent=2));print(root/'first-rescue-draft.mp4')
