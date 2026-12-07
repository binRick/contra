#!/usr/bin/env python3
"""Render evidence-based vertical drafts from the 2026-12-06 controlled pilots. Run on mini."""
import argparse
import io
import json
import math
import subprocess
import sys
from pathlib import Path
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from referee.config import load_config
from referee.emulator import Emulator
from referee.tape import TapeReader
from replay.rerun import rerun

W,H,FPS,SR=1080,1920,30,48000
BG='#09121e'; WHITE='#f1f5fa'; MUTED='#a9b9cb'; CYAN='#6de8dc'; PINK='#ff8fa4'; YELLOW='#ffdc79'
FONT='/System/Library/Fonts/Supplemental/Arial.ttf'
BOLD='/System/Library/Fonts/Supplemental/Arial Bold.ttf'

def font(size,bold=False): return ImageFont.truetype(BOLD if bold else FONT,size)

def wrap(draw,text,size,width=948,bold=False):
    result=[]
    for para in text.split('\n'):
        line=''
        for word in para.split():
            test=(line+' '+word).strip()
            if line and draw.textlength(test,font=font(size,bold))>width:
                result.append(line); line=word
            else: line=test
        result.append(line)
    return result

def text(im,value,xy,size=44,color=WHITE,bold=False,width=948,spacing=10):
    d=ImageDraw.Draw(im);x,y=xy
    for line in wrap(d,value,size,width,bold):
        d.text((x,y),line,font=font(size,bold),fill=color);y+=size+spacing
    return y

def game(im,png):
    screen=Image.open(io.BytesIO(png)).convert('RGB').resize((896,840),Image.Resampling.NEAREST)
    im.paste(screen,(92,342))
    ImageDraw.Draw(im).rectangle((89,339,990,1184),outline='#30445b',width=3)

def card(head,sub,png=None,body='',accent=CYAN,tag='LOCAL AI LAB / CONTROLLED PILOT'):
    im=Image.new('RGB',(W,H),BG);d=ImageDraw.Draw(im)
    for y in range(0,H,64):d.line((0,y,W,y),fill='#101e2e')
    text(im,tag,(64,54),28,accent,True)
    text(im,head,(64,112),70,WHITE,True)
    text(im,sub,(64,270),30,MUTED)
    if png:
        game(im,png)
        text(im,'VIEWER CAMERA / MODELS RECEIVED TEXT FACTS ONLY',(94,1202),25,MUTED)
    text(im,body,(64,1266 if png else 500),44,WHITE,False,spacing=12)
    d.line((64,1833,1016,1833),fill='#36506b',width=2)
    text(im,'Qwen3 4B + Granite 3.3 2B / local Ollama',(64,1853),27,MUTED)
    return im

def subtitle(im,line,elapsed,duration):
    if not 0<=elapsed<duration:return
    words=line.split(); at=min(len(words)-1,int(elapsed/duration*len(words)));at=(at//6)*6
    phrase=' '.join(words[at:at+6]); d=ImageDraw.Draw(im)
    rows=wrap(d,phrase,50,940,True)
    top=1655; d.rounded_rectangle((45,top-18,1035,top+len(rows)*62+16),radius=16,fill='#03070d')
    for j,row in enumerate(rows):
        x=(W-d.textlength(row,font=font(50,True)))/2
        d.text((x,top+j*62),row,font=font(50,True),fill=YELLOW)

def preview_png(reader,emu,after=False):
    ds=[r for r in reader.effective_records() if r['type']=='decision']
    if after:
        state=reader.state_at(ds[-1]['decision']); assert state
        emu.load_state(state);return emu.frame_png()
    return (reader.dir/ds[0]['screenshot']).read_bytes()

def render(story,root,assets,out):
    cfg=load_config();folder=root/f'local-{story}-v2-20261206'
    data=json.loads((folder/'analysis.json').read_text());assert len(data['runs'])==2
    for r in data['runs']:
        assert r['decisions']==16 and all(p['statuses']=={'ok':16} and p['jump_press_edges']==0 for p in r['players'].values())
    if story=='rescue':
        for r in data['runs']:
            assert r['initial_facts']['p2']['state']==r['final_facts']['p2']['state']=='out'
        assert data['runs'][1]['players']['qwen']['button_frames']['fire']==156
    else:
        assert all(r['initial_facts']['scroll']==r['final_facts']['scroll']==0 for r in data['runs'])
        assert all(r['players']['qwen']['button_frames']['right']==192 for r in data['runs'])
    emu=Emulator(cfg)
    try:
        readers=[TapeReader(folder/f'run{i}') for i in (1,2)]
        first=[preview_png(r,emu) for r in readers]
        last=[preview_png(r,emu,True) for r in readers]
        # These calls independently verify every recorded frame/state while exporting gameplay.
        footage=[];game_audio=[];source_rate=round(emu.sample_rate)
        for r in readers:
            frames=[];sounds=[]
            for f in rerun(r.dir,cfg,emu,with_states=False):
                frames.append(f.png);sounds.append(f.audio)
            footage.append(frames)
            game_audio.append(np.frombuffer(b''.join(sounds),dtype='<i2').reshape(-1,2).astype(np.float32)/32768)

        control=TapeReader(root/'local-rescue-control-20261206/run1')
        control_after=preview_png(control,emu,True)
        c=[r for r in control.effective_records() if r['type']=='decision'][0]
        assert c['facts']['p2']['state']=='out' and c['facts_after']['p2']['state']!='out'
    finally:emu.close()
    if story=='rescue':
        specs=[
          ('ONE SPARE LIFE.\nNO TEAMMATE.','A controlled Contra rescue test',first[0], 'P1: ALIVE / 1 spare\nP2: OUT / 0 spares\nCan the models choose the rescue button?'),
          ('THE RULE WAS\nALREADY GIVEN.','Same fixed prompt for both models',first[0], 'Press JUMP to borrow a spare life.\nNo training. No screenshot input.\nEach reply selects a 12-frame hold.'),
          ('16 DECISIONS EACH.\nZERO JUMPS.','Seat-swapped trials / gameplay at 0.5x',first[0], 'GRANITE as eliminated P2: 0 jumps\nQWEN as eliminated P2: 0 jumps\nBoth remained OUT at the trial cap.'),
          ('OUT IS NOT\nOUT OF BOUNDS.','Rationale versus the actual game state',first[1], 'Granite: "P2, who is out of bounds."\nFact supplied: P2 state = out\nQwen while OUT: FIRE on 156/192 frames.'),
          ('ONE JUMP\nREVIVED P2.','SCRIPTED CONTROL / not an AI action',control_after, 'Same saved state. Scripted JUMP.\nP2: OUT -> RESPAWNING\nVerified within the first 12-frame block.'),
          ('TEAMWORK TALK\nIS NOT THE ACTION.','A small diagnostic test / not a ranking',None, 'READ THE STATE\nChoose the mechanic\nPress the matching button\n\n32 eliminated-player decisions.\n0 jump presses in these trials.')]
    else:
        specs=[
          ('AN UPWARD MAP.\nA RIGHTWARD PLAN.','Contra Stage 3 / the Waterfall',first[0], 'This stage progresses UP the screen.\nThe models kept choosing RIGHT.\nDid their plans move the camera?'),
          ('SAME FACTS.\nSWAPPED SEATS.','Assisted Stage 3 save / no vision',first[0], 'Models did not clear Stages 1 and 2.\nNo RAM assistance during model control.\nTwo capped, 16-decision trials.'),
          ('CAMERA PROGRESS:\nZERO PIXELS.','Seat-swapped trials / gameplay at 0.5x',first[0], 'TRIAL 1: vertical scroll 0 -> 0\nTRIAL 2: vertical scroll 0 -> 0\nNeither model pressed JUMP.'),
          ('"FORWARD"\nMEANT RIGHT.','Qwen rationale / trial 1, decision 16',last[0], '"Continuing right ... as we move\nforward in stage 3." [excerpt]\nRIGHT held on 192/192 frames, both runs.'),
          ('THE PLAN TALKED.\nTHE CAMERA DID NOT.','Measured outcome / short observation window',last[1], '0 camera pixels in each trial.\n0 jump presses by either model.\nHorizontal action is not vertical progress.'),
          ('A CONTROLLER LIMIT.\nNOT A FINAL VERDICT.','About 3.19 seconds of game time per trial',None, 'Small text-only models.\nA shared operator-written controller.\nA short controlled snapshot.\n\nNext question: what changes\nwhen a model can see the map?')]
    lines=(assets/f'{story}-narration.txt').read_text().splitlines(); assert len(lines)==6
    clips=[]
    for i in range(6):
        audio,rate=sf.read(assets/'voice'/f'{story}-{i}-trim.wav',always_2d=True)
        assert rate==SR
        if audio.shape[1]==1:audio=np.repeat(audio,2,axis=1)
        clips.append(audio[:,:2])
    durations=[max(len(a)/SR+0.65,3) for a in clips]
    durations[2]=max(durations[2],sum(map(len,footage))/FPS+0.7)
    durations[-1]+=1.7
    counts=[math.ceil(d*FPS) for d in durations]; starts=np.cumsum([0]+counts[:-1])/FPS
    mix=np.zeros((math.ceil(sum(counts)/FPS*SR),2),dtype=np.float32)
    for start,a in zip(starts,clips):
        n=round((start+0.18)*SR);mix[n:n+len(a)]+=a
    # Actual match audio, time-stretched to the labeled slow replay. No invented effects or looping.
    for trial,a in enumerate(game_audio):
        raw=out.parent/f'{story}-game-{trial}.wav';slow=out.parent/f'{story}-game-{trial}-slow.wav'
        raw.parent.mkdir(parents=True,exist_ok=True);sf.write(raw,a,source_rate)
        target=len(footage[trial])/FPS;ratio=(len(a)/source_rate)/target
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(raw),'-af',f'atempo=0.5,atempo={ratio/0.5},lowpass=f=3500','-ar',str(SR),str(slow)],check=True)
        a,rate=sf.read(slow,always_2d=True);nframes=round(target*SR)
        a=a[:nframes,:2];a*=0.5/max(float(np.abs(a).max()),1e-8)
        edge=min(round(0.06*SR),len(a)//2);ramp=np.sin(np.linspace(0,np.pi/2,edge))**2
        a[:edge]*=ramp[:,None];a[-edge:]*=ramp[::-1,None]
        start=starts[2]+sum(len(f)/FPS for f in footage[:trial]);n=round(start*SR)
        t=np.arange(len(a))/SR+start
        speech_end=starts[2]+0.18+len(clips[2])/SR
        gain=0.10+0.55*np.clip((t-speech_end)/0.3,0,1)
        mix[n:n+len(a)]+=a*gain[:,None]
    peak=float(np.abs(mix).max());mix*=0.80/max(peak,1e-8)
    tail=int(1.5*SR);mix[-tail:]*=np.linspace(1,0,tail)[:,None]
    out.parent.mkdir(parents=True,exist_ok=True);premix=out.with_suffix('.wav');sf.write(premix,mix,SR,subtype='PCM_24')
    qa=out.parent/(story+'-qa');qa.mkdir(exist_ok=True)
    bases=[card(*spec) for spec in specs]
    if story=='rescue':
        for scene,trial in [(0,0),(1,0),(3,1)]:
            f=data['runs'][trial]['initial_facts']['p1'];im=bases[scene];d=ImageDraw.Draw(im)
            x=92+f['x']*3.5;y=342+f['y']*3.5
            d.rounded_rectangle((x-42,y-112,x+42,y-68),radius=8,fill='#03070d',outline=CYAN,width=2)
            text(im,'P1',(x-22,y-107),26,CYAN,True)
            d.line((x,y-68,x,y-42),fill=CYAN,width=4)
        d=ImageDraw.Draw(bases[4]);d.rectangle((64,1194,1016,1239),fill=BG)
        text(bases[4],'SCRIPTED BASELINE / SAME SAVED STATE',(94,1202),25,YELLOW)
        d.rectangle((64,1845,1016,1910),fill=BG)
        text(bases[4],'Scripted mechanic check / this input was not AI-selected',(64,1853),27,MUTED)
    timeline={'story':story,'duration':sum(counts)/FPS,'cuts':starts[1:].tolist(),'clips': [str(assets/'voice'/f'{story}-{i}-trim.wav') for i in range(6)],'frames_verified':sum(map(len,footage)),'match_audio':True,'match_audio_source':'recorded native audio, stretched to replay speed; narration ducking'}
    out.with_suffix('.json').write_text(json.dumps(timeline,indent=2)+'\n')
    log=out.with_suffix('.ffmpeg.log').open('w')
    cmd=['ffmpeg','-y','-v','warning','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-i',str(premix),'-c:v','libx264','-preset','veryfast','-crf','20','-threads','2','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',str(out)]
    proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=log)
    try:
        combined=footage[0]+footage[1]
        for scene,(base,count) in enumerate(zip(bases,counts)):
            for n in range(count):
                im=base.copy()
                if scene==2:
                    index=min(n,len(combined)-1);game(im,combined[index])
                    trial=1 if index<len(footage[0]) else 2
                    ImageDraw.Draw(im).rectangle((92,342,988,393),fill='#03070d')
                    text(im,f"TRIAL {trial} / P2: {readers[trial-1].meta['seats']['P2']['player'].upper()} / 0.5x REPLAY",(116,352),28,YELLOW,True)
                if scene==2 and n/FPS>len(clips[2])/SR+0.5:
                    text(im,'MATCH AUDIO',(118,1125),34,YELLOW,True)
                subtitle(im,lines[scene],n/FPS-0.18,len(clips[scene])/SR)
                if n==min(30,count-1):im.save(qa/f'{scene}.png')
                proc.stdin.write(im.tobytes())
            print(story,'scene',scene,'done',flush=True)
    finally:
        proc.stdin.close();code=proc.wait();log.close()
    if code:raise RuntimeError(out.with_suffix('.ffmpeg.log').read_text())
    print(out,'verified frames',timeline['frames_verified'],flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--story',choices=['rescue','waterfall'],required=True)
    ap.add_argument('--tapes',type=Path,required=True);ap.add_argument('--assets',type=Path,required=True);ap.add_argument('--out',type=Path,required=True)
    a=ap.parse_args();render(a.story,a.tapes,a.assets,a.out)
