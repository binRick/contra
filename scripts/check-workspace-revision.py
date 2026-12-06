#!/usr/bin/env python3
"""Operator gate: compare a player's managed workspace with the current referee and rules."""
import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from referee.workspaces import COPY_DIRS, COPY_FILES, _workspace_toml, render_brief


def expected_files(side):
    expected = {}
    for folder in (*COPY_DIRS, 'rules'):
        files = [REPO / 'rules/RULES.md'] if folder == 'rules' else (REPO / folder).rglob('*')
        for p in files:
            if p.is_file() and not any(x in p.parts for x in ['__pycache__', 'node_modules', '.pytest_cache']) and p.name != '.DS_Store':
                expected[str(p.relative_to(REPO))] = hashlib.sha256(p.read_bytes()).hexdigest()
    for name in COPY_FILES:
        if (REPO / name).is_file():
            expected[name] = hashlib.sha256((REPO / name).read_bytes()).hexdigest()
    expected['BRIEF.md'] = hashlib.sha256(render_brief(side, REPO).encode()).hexdigest()
    expected['contra.toml'] = hashlib.sha256(_workspace_toml(REPO, Path('/Users/Shared/contra-assets')).encode()).hexdigest()
    return expected


CHECK = r'''
import hashlib,json,os,sys
from pathlib import Path
root=Path(sys.argv[1]); expected=json.load(sys.stdin); bad=[]
for name,want in expected.items():
    p=root/name
    if p.is_symlink() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=want:
        bad.append(name)
for folder in ['referee','replay','screen','scripts','rules']:
    for p in (root/folder).rglob('*'):
        if any(x in p.parts for x in ['__pycache__','node_modules','.pytest_cache']) or p.name=='.DS_Store': continue
        if p.is_file() and str(p.relative_to(root)) not in expected: bad.append('unexpected '+str(p.relative_to(root)))
print('STALE: '+', '.join(bad) if bad else 'REVISION MATCH')
raise SystemExit(bool(bad))
'''

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--side', choices=['claude', 'chatgpt'], required=True)
    a = ap.parse_args(); user = 'mk' + a.side
    result = subprocess.run(['sudo', '-n', '-u', user, '/usr/bin/python3', '-c', CHECK,
                             f'/Users/{user}/workspace/contra'], input=json.dumps(expected_files(a.side)), text=True, cwd="/")
    raise SystemExit(result.returncode)
