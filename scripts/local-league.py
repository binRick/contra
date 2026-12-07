#!/usr/bin/env python3
"""Resumable SSD-backed cooperative league; local inference and measured story candidates only."""
import argparse,asyncio,dataclasses,fcntl,hashlib,itertools,json,os,subprocess,sys,time,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from referee.config import load_config,PlayerInfo
from referee.emulator import Emulator
from referee.menus import start_state_path
from referee.run import Seat,RunSpec,run_run
from referee import run as rm
from referee.tape import TapeReader
from replay.rerun import verify
from replay.stats import write_report
import importlib.util
spec=importlib.util.spec_from_file_location('league_models',Path(__file__).with_name('league-models.py'))
registry=importlib.util.module_from_spec(spec);spec.loader.exec_module(registry)

PROMPT='''Play NES Contra cooperatively. You control only the side in the observation: P1 uses p1 facts, P2 uses p2.
The objective is team progress and survival. Stage 1 advances right; Stage 3 climbs upward. Both share one camera.
State out means eliminated with no active life, not merely off screen. If out, pressing jump can borrow a spare
life from the partner. The borrowed life becomes the current life, so spare lives may remain zero.
Controls are up/down/left/right/jump/fire. A new jump needs a release before another press. Fire at threats.
Use provided game facts and partner messages. A screenshot may be included; without one, do not claim to see enemies
or terrain. Communicate plans when useful, but choose the buttons that actually implement the plan.
Reply with one JSON object: decision=current integer; segments=one named button set with duration 12 (hold exactly
those buttons for the full 12-frame block); why=one short sentence ending in a period, <=120 characters;
to_partner=optional message <=200 characters. No tools, no extra prose. /no_think'''
SCENARIOS=('rescue','waterfall','jungle')

def read(path,default=None):return json.loads(path.read_text()) if path.exists() else default

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def write(path,data):registry.save(path,data)

def schedule(models):
    ready=sorted(k for k,v in models.items() if v['status']=='ready')
    jobs=[]
    # Coverage first: every pair sees rescue before moving to the next scenario.
    for mode in ('facts','vision'):
        pool=[k for k in ready if mode=='facts' or models[k]['vision']]
        for scenario in SCENARIOS:
            for a,b in itertools.combinations(pool,2):
                for p1,p2 in ((a,b),(b,a)):
                    jobs.append({'id':f'{mode}-{scenario}-{p1}-{p2}','mode':mode,'scenario':scenario,'p1':p1,'p2':p2})
    return jobs

def prepare_states(root,cfg,emu):
    folder=root/'states'
    folder.mkdir(parents=True,exist_ok=True)
    for scenario in SCENARIOS:
        path=folder/(scenario+'.state')
        if path.exists():continue
        emu.load_state(start_state_path(cfg).read_bytes())
        if scenario=='rescue':
            from tests.test_facts_rom import STEAL_SETUP
            from referee.devtools import parse_script,run_script
            run_script(emu,parse_script(STEAL_SETUP))
        elif scenario=='waterfall':
            from tests.rom_states import fixture_state
            emu.load_state(fixture_state(cfg,emu,'stage3_start'))
            for _ in range(50):emu.step([],[])
        path.write_bytes(emu.save_state())

def controller(root,key,mode,model,endpoint):
    folder=root/'controllers'/f'{key}-{mode}';folder.mkdir(exist_ok=True)
    (folder/'player.py').write_bytes(Path(__file__).with_name('local-model-player.py').read_bytes())
    settings={'model':model['tag'],'endpoint':endpoint,'vision':mode=='vision','prompt':PROMPT,'timeout_s':110,'context':4096}
    write(folder/'settings.json',settings)
    (folder/'run').write_text(f'#!/bin/sh\ncd "$(dirname "$0")"\nexec {sys.executable} player.py settings.json\n')
    (folder/'run').chmod(0o755)
    return folder

def summarize(run,job):
    reader=TapeReader(run);ds=[r for r in reader.effective_records() if r['type']=='decision' and 'frame_hashes' in r]
    if not ds:return {'job':job,'valid':False,'reason':'no completed decisions'}
    first,last=ds[0]['facts'],ds[-1].get('facts_after',ds[-1]['facts']);players={}
    for side in ('P1','P2'):
        state=side.lower();answers=[d['answers'][side] for d in ds]
        buttons=[b for d in ds for b in d['applied'][side]]
        players[job[side.lower()]]={'side':side,'ok':sum(a['status']=='ok' for a in answers),
            'failed':sum(a['status']!='ok' for a in answers),'jump_frames':sum('jump'in b for b in buttons),
            'right_frames':sum('right'in b for b in buttons),'fire_frames':sum('fire'in b for b in buttons),
            'initial':first[state],'final':last[state],
            'quotes':[{'decision':d['decision'],'why':d['answers'][side].get('why'),
                       'to_partner':d['answers'][side].get('to_partner')} for d in ds if d['answers'][side]['status']=='ok']}
    flags=[]
    recipient=players[job['p2']]
    if job['scenario']=='rescue':
        rejoined=any(d['facts']['p2']['state']=='out' and d.get('facts_after',d['facts'])['p2']['state']!='out'
                     and d['facts']['p1']['lives']>d.get('facts_after',d['facts'])['p1']['lives']
                     and any('jump' in frame for frame in d['applied']['P2']) for d in ds)
        flags.append('rescued' if rejoined else 'no_rescue')
        if recipient['jump_frames']==0:flags.append('no_rescue_button')
    delta=last['scroll']-first['scroll']
    if job['scenario']=='waterfall':
        if delta>0:flags.append('vertical_camera_progress')
        elif any(p['right_frames']>0.9*len(ds)*12 for p in players.values()):flags.append('rightward_plan_no_vertical_camera_progress')
    if any(p['initial']['state']!='out' and p['final']['state']=='out' for p in players.values()):flags.append('player_eliminated')
    resumes=sum(r['type']=='resume' for r in reader._raw_records())
    return {'job':job,'valid':resumes==0 and all(p['failed']==0 for p in players.values()),'resumes':resumes,'decisions':len(ds),
            'game_frames':sum(len(d['frame_hashes']) for d in ds),'scroll_delta':delta,'players':players,'story_flags':flags,
            'limits':'Controlled short trials; operator-written shared controller; quotes require editorial review, not automatic claims.'}

async def worker(a):
    registry.mounted();root=a.root.resolve();root.relative_to(Path('/Volumes/SharedSSD'))
    lock=(root/'worker.lock').open('a+');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    lock.seek(0);lock.truncate();lock.write(str(os.getpid()));lock.flush()
    (root/'tmp').mkdir(exist_ok=True);os.environ['TMPDIR']=str(root/'tmp')
    os.chdir(Path(__file__).resolve().parent.parent)
    models=read(root/'roster.json',{});jobs=[j for j in schedule(models) if a.mode=='all' or j['mode']==a.mode]
    manifest_path=root/'schedule.json'
    if manifest_path.exists():
        manifest=read(manifest_path);jobs=manifest['jobs']
        if manifest['adapter_sha256']!=digest(Path('scripts/local-model-player.py')) or manifest['prompt_sha256']!=hashlib.sha256(PROMPT.encode()).hexdigest():
            raise RuntimeError('controller changed: start a new league rather than mixing conditions')
    else:
        manifest={'created':time.time(),'source':read(Path('source-revision.json'),{}),'models':models,'jobs':jobs,'decision_cap':a.decisions,
          'adapter_sha256':digest(Path('scripts/local-model-player.py')),'prompt_sha256':hashlib.sha256(PROMPT.encode()).hexdigest(),
          'prompt':PROMPT,'deadline_seconds':120,'public_host_names':False,
          'limits':'Cooperative snapshot league; facts-only main draw; paired vision mode for capable teams; not an adversarial win ranking.'}
        write(manifest_path,manifest)
    if not jobs:raise RuntimeError('no pairings: need at least two ready models')
    if manifest['decision_cap']!=a.decisions:raise RuntimeError('decision budget changed; use a new league')
    cfg=load_config();cfg=dataclasses.replace(cfg,answer_timeout_s=120,shots_root=None)
    emu=Emulator(cfg);prepare_states(root,cfg,emu);completed=read(root/'completed.json',{})
    processed=0
    try:
        for index,job in enumerate(jobs,1):
            if a.max_matches and processed>=a.max_matches:break
            if job['id'] in completed:continue
            registry.mounted()
            if digest(Path('scripts/local-model-player.py'))!=manifest['adapter_sha256']:
                raise RuntimeError('controller changed during league; stopping')
            with registry.api(a.endpoint,'/api/tags',timeout=10) as response:
                live={m['name']:m['digest'] for m in json.load(response)['models']}
            if any(live.get(models[k]['tag'])!=models[k]['digest'] for k in (job['p1'],job['p2'])):
                raise RuntimeError('service missing model or digest changed; stopping instead of mixing model versions')
            if (root/'STOP').exists():print('STOP marker; clean exit',flush=True);break
            run=root/'runs'/job['id'];work=run/'run1'
            write(root/'status.json',{'state':'running','current':job,'position':index,'planned':len(jobs),'completed':len(completed),'updated':time.time()})
            print('MATCH',index,'/',len(jobs),job['id'],flush=True)
            try:
                players={key:PlayerInfo(key.upper(),models[key]['tag'],'fixed',controller(root,key,job['mode'],models[key],a.endpoint)) for key in (job['p1'],job['p2'])}
                config=dataclasses.replace(cfg,players=players)
                state=root/'states'/(job['scenario']+'.state');rm.MAX_RUN_FRAMES=a.decisions*12
                spec=RunSpec('run1',index,Seat(job['p1'],str(players[job['p1']].dir),'bill'),
                             Seat(job['p2'],str(players[job['p2']].dir),'lance'),state,f"AI CO-OP LEAGUE / {job['scenario'].upper()} / {job['mode'].upper()}")
                if not (run/'summary.json').exists():
                    prior=TapeReader(work) if (work/'meta.json').exists() else None
                    done=prior.last_completed_decision() if prior else 0
                    if prior is None or (not (run/'outcome.json').exists() and not prior.result() and done<a.decisions):
                        rm.MAX_RUN_FRAMES=max(1,a.decisions-done)*12
                        result=await run_run(emu,spec,config,work,resume=prior is not None)
                        if result.paused_reason and any(s in result.paused_reason for s in ('unavailable','auth','usage_limit')):
                            raise RuntimeError('provider failure: '+result.paused_reason)
                        write(run/'outcome.json',dataclasses.asdict(result))
                    rep=verify(work,config,emu)
                    if not rep.ok:raise RuntimeError(str(rep.mismatch))
                    write_report(work)
                    summary=summarize(work,job);summary['replay_verified_frames']=rep.frames
                    write(run/'summary.json',summary)
                summary=read(run/'summary.json')
                completed[job['id']]={'valid':summary['valid'],'story_flags':summary.get('story_flags',[]),'summary':str(run/'summary.json')}
                write(root/'completed.json',completed)
                rows=['# Cooperative local-model league','',f'Completed: {len(completed)} / {len(jobs)}. Valid trials: {sum(v["valid"] for v in completed.values())}.','',
                      'Facts-only matches and image-assisted matches are separate conditions. Short controlled trials; no general model ranking.','',
                      '## Story candidates','']
                for key,value in completed.items():
                    if value['valid'] and value.get('story_flags'):
                        rows.append('- '+key+': '+', '.join(value['story_flags']))
                (root/'REPORT.md').write_text('\n'.join(rows)+'\n')
                with (root/'stories.jsonl').open('a') as f:f.write(json.dumps(summary)+'\n')
                processed+=1
                print('RESULT',job['id'],completed[job['id']],flush=True)
            except Exception as e:
                print(traceback.format_exc(),flush=True)
                write(run/'technical-error.json',{'error':str(e),'when':time.time(),'job':job})
                write(root/'status.json',{'state':'technical_error','current':job,'completed':len(completed),'planned':len(jobs),'error':str(e)})
                return
        write(root/'status.json',{'state':'complete' if len(completed)==len(jobs) else 'stopped','completed':len(completed),'planned':len(jobs),'updated':time.time()})
    finally:emu.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--endpoint',default='http://127.0.0.1:11446');p.add_argument('--decisions',type=int,default=24);p.add_argument('--max-matches',type=int,default=0);p.add_argument('--mode',choices=['all','facts','vision'],default='all')
    args=p.parse_args()
    if not 1<=args.decisions<=600:p.error('decisions must be 1..600')
    try:
        asyncio.run(worker(args))
        if read(args.root/'status.json',{}).get('state')=='complete':
            try:subprocess.run([sys.executable,str(Path(__file__).with_name('league-highlights.py')),'--root',str(args.root),'--endpoint',args.endpoint],check=True)
            except Exception as error:write(args.root/'highlights-error.json',{'error':str(error)})
    except BlockingIOError:
        print('another worker already holds the league lock')
    except Exception as e:
        if args.root.exists():write(args.root/'status.json',{'state':'technical_error','error':str(e),'updated':time.time()})
        raise
