#!/usr/bin/env python3
"""Evidence for editing: distinguish valid chat, chosen buttons, facts and protocol failures."""
import argparse
import json
import statistics
import sys
from collections import Counter
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from referee.tape import TapeReader


def analyze(folder):
    experiment = json.loads((folder/'experiment.json').read_text())
    runs = []
    for run in sorted(folder.glob('run*')):
        if not (run/'meta.json').exists():
            continue
        reader = TapeReader(run)
        decisions = [r for r in reader.effective_records() if r['type']=='decision' and 'frame_hashes' in r]
        if not decisions:
            continue
        first, last = decisions[0]['facts'], decisions[-1].get('facts_after', decisions[-1]['facts'])
        item = {'run': run.name, 'decisions': len(decisions), 'game_seconds': sum(len(r['frame_hashes']) for r in decisions)/reader.meta['fps'],
                'initial_facts': first, 'final_facts': last, 'players': {},
                'terminal_record': reader._raw_records()[-1]}
        for side in ('P1','P2'):
            name = reader.meta['seats'][side]['player']
            answers = [r['answers'][side] for r in decisions]
            counts, jump_edges, previous = Counter(), 0, False
            evidence = []
            for i, r in enumerate(decisions):
                a = r['answers'][side]; frames = r['applied'][side]
                for buttons in frames:
                    counts.update(set(buttons))
                    held = 'jump' in buttons; jump_edges += held and not previous; previous = held
                evidence.append({'decision': r['decision'], 'status': a['status'], 'reason': a['reason'],
                                 'why': a.get('why'), 'to_partner': a.get('to_partner'),
                                 'chat_delivered_at_decision': decisions[i+1]['decision'] if i+1<len(decisions) and a['status']=='ok' and a.get('to_partner') else None,
                                 'applied': frames, 'facts_before': r['facts'][side.lower()],
                                 'facts_after': r.get('facts_after', r['facts'])[side.lower()]})
            item['players'][name] = {'side': side, 'model': reader.meta['seats'][side]['model'],
                'statuses': dict(Counter(a['status'] for a in answers)), 'button_frames': dict(counts),
                'jump_press_edges': jump_edges, 'median_reply_seconds': statistics.median(a['seconds'] for a in answers),
                'initial_state': first[side.lower()]['state'], 'final_state': last[side.lower()]['state'],
                'evidence': evidence}
        runs.append(item)
    return {'experiment': experiment, 'runs': runs,
            'limits': 'Tiny capped controlled trials; text facts only; shared operator-written controller; no model ranking or autonomous stage-clear claim.'}


if __name__ == '__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('folder',type=Path); args=ap.parse_args()
    data=analyze(args.folder)
    (args.folder/'analysis.json').write_text(json.dumps(data,indent=2)+'\n')
    for run in data['runs']:
        print(run['run'],run['game_seconds'],'seconds',[(name,p['statuses'],p['jump_press_edges'],p['initial_state'],p['final_state']) for name,p in run['players'].items()])
