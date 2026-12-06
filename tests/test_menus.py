import hashlib

import pytest

from referee.buttons import to_mask
from referee.menus import BOOT_SCRIPT, boot_state_path, boot_to_stage1, start_state_path

pytestmark = pytest.mark.rom


@pytest.fixture(scope="module")
def stage1(emu):
    return boot_to_stage1(emu)


def test_boot_is_deterministic(emu, stage1):
    assert boot_to_stage1(emu) == stage1


def _hashes(emu, state: bytes, p1_mask: int, frames: int = 60) -> list[str]:
    emu.load_state(state)
    out = []
    for _ in range(frames):
        emu.step_raw(p1_mask, 0)
        out.append(hashlib.sha1(emu.frame_rgb()).hexdigest())
    return out


def test_start_state_accepts_input(emu, stage1):
    assert _hashes(emu, stage1, to_mask(["right"])) != _hashes(emu, stage1, 0)


def test_boot_script_has_no_konami_code():
    # The Konami code (up up down down left right left right B A) would set 30 lives.
    lowered = BOOT_SCRIPT.lower()
    for b in ("up", "down", "left", "right", "jump", "fire"):
        assert b not in lowered


def test_state_paths(cfg):
    assert start_state_path(cfg) == cfg.start_states / "start-coop.state"
    assert boot_state_path(cfg) == cfg.states_dir / "start-coop.state"
