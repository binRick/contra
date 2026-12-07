#!/usr/bin/env python3
"""Wait for the checkpointed roster, then run the league without any assistant/API dependency."""
import argparse,json,subprocess,sys,time,importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('models',Path(__file__).with_name('league-models.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--decisions',type=int,default=24);a=p.parse_args()
start=time.monotonic()
while True:
 m.mounted()
 if (a.root/'STOP').exists():raise SystemExit('stopped before league')
 roster=json.loads((a.root/'roster.json').read_text()) if (a.root/'roster.json').exists() else {}
 if len(roster)==len(m.ROSTER) and all(r['status'] in ('ready','unavailable') for r in roster.values()):break
 m.save(a.root/'status.json',{'state':'downloading','resolved':len(roster),'target_models':len(m.ROSTER),'updated':time.time()})
 if time.monotonic()-start>21600:raise SystemExit('roster still incomplete after six hours; inspect downloads.log and resume')
 time.sleep(20)
subprocess.run([sys.executable,str(Path(__file__).with_name('local-league.py')),'--root',str(a.root),'--decisions',str(a.decisions)],check=True)

