#!/usr/bin/env python3
"""Install identical local-pilot adapters in separate existing player-user workspaces."""
import json
import subprocess
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from referee.player import run_as_check, run_as_leftovers

INSTALL = '''import sys,json
from pathlib import Path
x=json.load(sys.stdin); root=Path(x['root']); assert not root.is_symlink(); root.mkdir(parents=True,exist_ok=True)
for name in ['player.py','settings.json','run']: assert not (root/name).is_symlink()
(root/'player.py').write_text(x['source']); (root/'settings.json').write_text(json.dumps(x['settings']))
(root/'run').write_text('#!/bin/sh\\ncd "$(dirname "$0")"\\nexec /usr/bin/python3 player.py settings.json\\n'); (root/'run').chmod(0o755)
'''

if __name__ == '__main__':
    source = (Path(__file__).resolve().parent/'local-model-player.py').read_text()
    targets = [('mkclaude', 'local-qwen', 'qwen3:4b', 11435), ('mkchatgpt', 'local-granite', 'granite3.3:2b', 11434)]
    for user, *_ in targets:
        result = subprocess.run(run_as_check(user), capture_output=True, text=True)
        if run_as_leftovers(result.returncode, result.stdout, result.stderr) != []:
            raise SystemExit(f'{user} has active or unverifiable processes; refusing to replace player files')
    for user, folder, model, port in targets:
        data = {'root': f'/Users/{user}/workspace/contra/players/{folder}', 'source': source,
                'settings': {'model': model, 'endpoint': f'http://127.0.0.1:{port}'}}
        subprocess.run(['sudo', '-n', '-u', user, '/usr/bin/python3', '-c', INSTALL],
                       input=json.dumps(data), text=True, check=True, cwd='/')
        print(user, folder, 'installed')
