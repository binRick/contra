"""End to end with dummy players: practice run -> tape -> replay verify -> video."""
import json
import subprocess

import pytest

pytestmark = [pytest.mark.rom, pytest.mark.video, pytest.mark.slow]


TIMEOUT_S = 900  # a hang fails instead of stalling the suite


def _run(args):
    return subprocess.run(["uv", "run", "python", *args], capture_output=True, text=True, timeout=TIMEOUT_S)


def _has_audio(path) -> bool:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return any(s["codec_type"] == "audio" for s in json.loads(out)["streams"])


def test_smoke(tmp_path):
    r = _run(["-m", "referee", "practice", "--p1", "dummy:random:1", "--p2", "dummy:random:2",
              "--runs", "1", "--screen", "--out", str(tmp_path / "m")])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "practice over: run1 game_over" in r.stdout, r.stdout
    game = tmp_path / "m" / "run1"
    assert json.loads((game / "result.json").read_text())["outcome"] == "game_over"
    v = _run(["-m", "replay", "verify", str(game)])
    assert v.returncode == 0, v.stdout + v.stderr
    out = tmp_path / "g.mp4"
    # a short clip keeps the test quick; the full run renders the same way
    rr = _run(["-m", "replay", "render", str(game), "--out", str(out), "--from", "1", "--to", "20"])
    assert rr.returncode == 0, rr.stdout + rr.stderr
    assert out.exists() and _has_audio(out)
