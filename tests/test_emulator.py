import io
import random

import pytest
from PIL import Image

from referee.emulator import Emulator, EmulatorError

pytestmark = pytest.mark.rom

# libretro joypad bits of the NES pad: B, SELECT, START, up, down, left, right, A. Start is never pressed, so a
# scripted run cannot pause the game or leave the title screen differently.
PAD_BITS = (1 << 0, 1 << 2, 1 << 4, 1 << 5, 1 << 6, 1 << 7, 1 << 8)  # B, SELECT, up, down, left, right, A


def scripted_inputs(seed: int, frames: int) -> list[tuple[int, int]]:
    """Seeded random raw pad masks for both players, one pair per frame (Start excluded)."""
    rng = random.Random(seed)

    def pick() -> int:
        return sum(b for b in PAD_BITS if rng.random() < 0.2)

    return [(pick(), pick()) for _ in range(frames)]


def run(emu, script):
    return [emu.step_raw(p1, p2) for p1, p2 in script]


def test_geometry_and_timing(emu):
    assert (emu.width, emu.height) == (256, 240) and 60.0 < emu.fps < 60.2 and emu.sample_rate >= 32000


def test_ram_is_2k(emu):
    assert len(emu.ram()) == 2048


def test_same_inputs_same_hashes(emu):
    script = scripted_inputs(seed=1, frames=600)
    emu.power_on()
    a = run(emu, script)
    emu.power_on()  # a fresh power-on stands in for a fresh emulator: libretro cores are global per process
    b = run(emu, script)
    assert a == b and len(set(a)) > 1


def test_state_roundtrip(emu):
    script = scripted_inputs(seed=2, frames=600)
    emu.power_on()
    run(emu, script[:300])
    s = emu.save_state()
    a = run(emu, script[300:])
    emu.load_state(s)
    b = run(emu, script[300:])
    assert a == b


def test_audio_per_frame(emu):
    emu.take_audio()
    n = 120
    for _ in range(n):
        emu.step_raw(0, 0)
    samples = len(emu.take_audio()) / 4  # 16-bit stereo
    assert samples / n == pytest.approx(emu.sample_rate / emu.fps, rel=0.02)


def test_wrong_core_hash_refused(cfg_with_bad_core_sha1):
    with pytest.raises(EmulatorError, match="core"):
        Emulator(cfg_with_bad_core_sha1)


def test_png_roundtrip(emu):
    img = Image.open(io.BytesIO(emu.frame_png()))
    assert img.size == (256, 240)


def test_load_state_restores_frame(emu):
    for _ in range(5):
        emu.step((), ())
    png, s = emu.frame_png(), emu.save_state()
    for p1, p2 in scripted_inputs(seed=7, frames=120):
        emu.step_raw(p1, p2)
    assert emu.frame_png() != png  # the screen moved on, so the restore is what brings it back
    emu.load_state(s)
    assert emu.frame_png() == png


def test_load_state_discards_audio(emu):
    s = emu.save_state()
    for _ in range(30):
        emu.step((), ())
    emu.load_state(s)
    assert emu.take_audio() == b""


def test_load_state_restores_frame_count(emu):
    s, n = emu.save_state(), emu.frame_count
    for _ in range(10):
        emu.step((), ())
    emu.load_state(s)
    assert emu.frame_count == n


def test_load_state_rejects_foreign_blob(emu):
    with pytest.raises(EmulatorError, match="magic"):
        emu.load_state(b"XXXX" + bytes(100))


def test_power_on_replays_the_boot(emu):
    emu.power_on()
    assert emu.frame_count == 0
    a = [emu.step((), ()) for _ in range(300)]
    for p1, p2 in scripted_inputs(seed=5, frames=60):
        emu.step_raw(p1, p2)
    emu.power_on()
    b = [emu.step((), ()) for _ in range(300)]
    assert a == b and len(set(a)) > 1


@pytest.mark.parametrize("with_system", [True, False])
def test_emulator_starts_from_a_read_only_core_folder(cfg, tmp_path, with_system):
    """Players share one root-owned, read-only copy of the core (ops/setup-player-users.sh), with or without its
    system/ folder: the emulator must start and run without writing there."""
    import os
    import shutil
    import subprocess
    import sys

    ro = tmp_path / "assets"
    ro.mkdir()
    shutil.copy2(cfg.core_path, ro / cfg.core_path.name)
    if with_system:
        (ro / "system").mkdir(mode=0o555)
    os.chmod(ro, 0o555)
    try:
        code = (
            "import dataclasses, sys; from pathlib import Path\n"
            "from referee.config import load_config; from referee.emulator import Emulator\n"
            "cfg = dataclasses.replace(load_config(), core_path=Path(sys.argv[1]))\n"
            "e = Emulator(cfg); [e.step((), ()) for _ in range(60)]; print('ran', e.frame_count)\n")
        p = subprocess.run([sys.executable, "-c", code, str(ro / cfg.core_path.name)], cwd=cfg.root,
                           capture_output=True, text=True, timeout=120)
        assert p.returncode == 0 and "ran 60" in p.stdout, p.stdout + p.stderr
        assert sorted(x.name for x in ro.iterdir()) == sorted([cfg.core_path.name] + (["system"] if with_system else []))
        if with_system:
            assert not list((ro / "system").iterdir())
    finally:
        os.chmod(ro, 0o755)
