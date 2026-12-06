"""Named fixture states for ROM tests, built on demand from the start state by scripted input.

    state = fixture_state(cfg, emu, "pre_stage1_clear")

Each fixture is generated once from states/start-coop.state and cached as
states/fixtures/<name>-<start sha1[:8]>-<definition hash>.state (gitignored): a new start state, or an edit to
the fixture's script/route or builder code, gives a new file name and so regenerates it.
fixture_state leaves the emulator wherever generation left it; load the returned state yourself.

Fixtures (frame counts are from the start state):
- "p2_about_to_die": P2 has walked right for 200 frames; the first rifle soldier kills him at frame 218
  if he keeps walking right. P1 stands at the left edge. Both on 2 lives.
- "both_last_life": both commandos alive on their last life (lives 0) on screen 7 of stage 1, frame 2560 of
  P1 walking right firing and P2 walking right behind him (the run in GAME_OVER_SCRIPT; both are out by 2791).
- "pre_stage1_clear": both commandos at the stage 1 boss wall (screen 12), lives 2 each, about 2 seconds of
  "up+right+fire" from destroying it (the boss dies 125 frames into STAGE_CLEAR_SCRIPT). Made by replaying
  STAGE1_ROUTE, a route found by a search bot over 16-frame segments. During the route the new-life
  invincibility timers ($AE, $AF) are written to 127 every frame, so enemies cannot kill either commando
  (pits still can; the route avoids them): the positions, scroll, score and lives are real play, the
  invincibility is not. The timers count down normally from the moment the fixture is saved.
"""
import hashlib
import inspect
from collections.abc import Callable
from pathlib import Path

import pytest

from referee.config import Config
from referee.devtools import parse_script, run_script
from referee.emulator import Emulator
from referee.menus import start_state_path

# P1 walks right firing (4 frames on, 4 off), P2 walks right behind him: both die by frame 2791.
GAME_OVER_SCRIPT = ";".join(["4:right+fire|right;4:right|right"] * 400)
# At the boss wall: aim up-right and fire at the core.
STAGE_CLEAR_SCRIPT = ";".join(["4:up+right+fire|up+right+fire;4:up+right|up+right"] * 40)

# Stage 1 route, start state to the boss wall: "P1.P2" action pairs of 16 frames each, "*n" repeats.
# r: right, rj: right + jump, j: jump, s: stand, l: left. Jump is held for the first 4 frames of a segment;
# fire is pressed 4 frames on, 4 off throughout.
STAGE1_ROUTE = (
    "r.r*35 l.r r.r*85 r.rj rj.r r.r*2 r.rj rj.r r.r*3 r.s r.r rj.rj r.r*3 rj.rj r.r*7 rj.rj l.l r.r*7 "
    "rj.rj r.r*5 rj.rj r.r l.l r.r*3 rj.rj l.l r.r*2 l.rj r.r rj.r l.r j.r r.r rj.r r.r*9 r.j r.rj r.r*4 "
    "j.r rj.rj r.r*5 rj.r r.r*18"
)
ROUTE_ACTIONS = {"r": ["right"], "rj": ["right", "jump"], "j": ["jump"], "s": [], "l": ["left"]}
SEGMENT = 16
INVINCIBLE = (0xAE, 0xAF)  # contra_ram.toml p1_invincible, p2_invincible


def _route_frames(route: str) -> list[tuple[list[str], list[str]]]:
    frames = []
    for tok in route.split():
        pair, _, n = tok.partition("*")
        a1, a2 = pair.split(".")
        for _ in range(int(n or 1)):
            for i in range(SEGMENT):
                def side(a: str) -> list[str]:
                    held = [b for b in ROUTE_ACTIONS[a] if b != "jump" or i < 4]
                    return held + (["fire"] if i % 8 < 4 else [])

                frames.append((side(a1), side(a2)))
    return frames


def _scripted(script: str) -> Callable[[Emulator], None]:
    return lambda emu: run_script(emu, parse_script(script))


def _pre_stage1_clear(emu: Emulator) -> None:
    for p1, p2 in _route_frames(STAGE1_ROUTE):
        for a in INVINCIBLE:
            emu.poke_ram(a, 0x7F)
        emu.step(p1, p2)


P2_ABOUT_TO_DIE_SCRIPT = "200:-|right"
BOTH_LAST_LIFE_SCRIPT = ";".join(GAME_OVER_SCRIPT.split(";")[:640])

# name -> (recipe, builder). The recipe is every input the builder replays, so editing it changes the cache key.
FIXTURES: dict[str, tuple[str, Callable[[Emulator], None]]] = {
    "p2_about_to_die": (P2_ABOUT_TO_DIE_SCRIPT, _scripted(P2_ABOUT_TO_DIE_SCRIPT)),
    "both_last_life": (BOTH_LAST_LIFE_SCRIPT, _scripted(BOTH_LAST_LIFE_SCRIPT)),
    "pre_stage1_clear": (repr((STAGE1_ROUTE, ROUTE_ACTIONS, SEGMENT, INVINCIBLE)), _pre_stage1_clear),
}
# Builder code is part of the key too (segment timing, poke values live in it).
_BUILDER_CODE = inspect.getsource(_route_frames) + inspect.getsource(_scripted) + inspect.getsource(_pre_stage1_clear)


def fixture_key(name: str) -> str:
    """Hash of the fixture's definition: its recipe text and the builder code."""
    recipe, _ = FIXTURES[name]
    return hashlib.sha1(f"{recipe}\n{_BUILDER_CODE}".encode()).hexdigest()[:8]


def start_state(cfg: Config) -> bytes:
    path = start_state_path(cfg)
    if not path.exists():
        pytest.skip(f"{path.name} missing (make it with: uv run python -m referee boot)")
    return path.read_bytes()


def fixture_path(cfg: Config, name: str, start: bytes) -> Path:
    return cfg.states_dir / "fixtures" / f"{name}-{hashlib.sha1(start).hexdigest()[:8]}-{fixture_key(name)}.state"


def fixture_state(cfg: Config, emu: Emulator, name: str) -> bytes:
    """The named fixture state (see the module docstring), generated with emu if not cached."""
    if name not in FIXTURES:
        raise KeyError(f"unknown fixture {name!r} (have {', '.join(FIXTURES)})")
    start = start_state(cfg)
    path = fixture_path(cfg, name, start)
    if not path.exists():
        emu.load_state(start)
        FIXTURES[name][1](emu)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(emu.save_state())
    return path.read_bytes()
