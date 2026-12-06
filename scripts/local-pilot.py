#!/usr/bin/env python3
"""Bounded local-model content pilot; distinct from the approved Claude/ChatGPT series."""
import argparse
import asyncio
import dataclasses
import json
import hashlib
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from referee.config import load_config, PlayerInfo
from referee.menus import start_state_path
from referee.emulator import Emulator
from referee.run import RunSpec, Seat, run_run
from referee import run as run_module
from replay.stats import write_report


async def pilot(out, decisions, runs, start=None, scenario="stage1"):
    cfg = load_config()
    cfg = dataclasses.replace(cfg, players={
        'qwen': PlayerInfo('QWEN', 'qwen3:4b', 'no thinking', Path('/Users/mkclaude/workspace/contra/players/local-qwen'), 'mkclaude'),
        'granite': PlayerInfo('GRANITE', 'granite3.3:2b', 'default', Path('/Users/mkchatgpt/workspace/contra/players/local-granite'), 'mkchatgpt')})
    if out.exists():
        raise ValueError('pilot output must be new')
    out.mkdir(parents=True, mode=0o700)
    manifest = {'kind': 'local facts-only pilot', 'referee_revision': '4dcbb425134e9c994d2610451e3314ecdb1c401c',
                'pilot_revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=cfg.root, text=True).strip(),
                'adapter_sha256': hashlib.sha256((cfg.root/'scripts/local-model-player.py').read_bytes()).hexdigest(),
                'scenario': scenario,
                'start_state_sha256': hashlib.sha256((start or start_state_path(cfg)).read_bytes()).hexdigest(),
                'decision_cap': decisions, 'game_seconds_cap_per_run': decisions * 12 / 60,
                'vision': False, 'trained': False, 'shared_prompt': True, 'seat_swap': True,
                'notes': 'Operator-built identical adapters; this is not the independently built official series.',
                'models': {'qwen': 'qwen3:4b', 'granite': 'granite3.3:2b'}}
    (out/'experiment.json').write_text(json.dumps(manifest, indent=2)+'\n')
    run_module.MAX_RUN_FRAMES = decisions * cfg.frames_per_decision
    emu = Emulator(cfg)
    try:
        for i in range(1, runs+1):
            first, second = ('qwen', 'granite') if i % 2 else ('granite', 'qwen')
            spec = RunSpec(f'run{i}', i, Seat(first, str(cfg.players[first].dir), 'bill'),
                           Seat(second, str(cfg.players[second].dir), 'lance'), (start or start_state_path(cfg)),
                           f'{scenario.upper()} PILOT · FACTS ONLY · RUN {i}')
            result = await run_run(emu, spec, cfg, out/spec.run_id)
            print(json.dumps(dataclasses.asdict(result)), flush=True)
            write_report(out/spec.run_id)
            if result.paused_player is not None:
                break
    finally:
        emu.close()



if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--start-state', type=Path); ap.add_argument('--scenario', default='stage1');
    ap.add_argument('--decisions', type=int, default=60); ap.add_argument('--runs', type=int, default=2)
    args = ap.parse_args()
    if not 1 <= args.decisions <= 600 or args.runs not in (1, 2):
        ap.error('decisions 1..600 and runs 1 or 2')
    asyncio.run(pilot(args.out.resolve(), args.decisions, args.runs, args.start_state, args.scenario))
