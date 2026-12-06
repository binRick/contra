import asyncio
import dataclasses
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

import referee.series as series_mod
from referee.config import load_config
from referee.menus import start_state_path
from referee.run import RunResult
from referee.series import (EntrantError, SeriesFormatError, SeriesState, ShotsRootError, practice_state,
                            resume_series, run_series, series_state, verify_series_entrants,
                            verify_series_shots_root)

SHOTS = Path(tempfile.mkdtemp(prefix="contra-shots-"))  # a shared screenshot root, outside the home folder


@pytest.fixture(autouse=True)
def players_can_read_shots(monkeypatch):
    """No player users here: the player users' read check passes, unless a test says otherwise."""
    monkeypatch.setattr(series_mod, "_user_can_read", lambda user, root: True)
    monkeypatch.setattr(series_mod, "_user_can_write", lambda user, root: False)
    monkeypatch.setattr(series_mod, "_user_uid", lambda user: {"contraclaude": 5011, "contrachatgpt": 5012}.get(user, 5013))


def series_cfg():
    """contra.toml with the approved entrants in this repo's players/ folders (the real one names the player users')."""
    cfg = load_config()
    players = {k: dataclasses.replace(p, dir=cfg.root / "players" / k, run_as=f"contra{k}")
               for k, p in cfg.players.items()}
    return dataclasses.replace(cfg, players=players, shots_root=SHOTS)


def series(runs: int = 2) -> SeriesState:
    return series_state(series_cfg(), "players/claude", "players/chatgpt", runs=runs)


def result(run_id: str, status: str = "complete", reason: str | None = None, player: str | None = None) -> RunResult:
    return RunResult(run_id, status, "game_over" if status == "complete" else None, 1, 10, reason, player)


def play(s: SeriesState, n: int = 1) -> None:
    for _ in range(n):
        spec = s.next_run()
        assert spec is not None, "series ended early"
        s.record(result(spec.run_id))


def seats(spec) -> tuple:
    return (spec.p1.player, spec.p1.character, spec.p2.player, spec.p2.character)


# --- the schedule ---

def test_series_alternates_p1_and_keeps_the_characters():
    s = series(runs=4)
    specs = []
    while (spec := s.next_run()) is not None:
        specs.append(spec)
        s.record(result(spec.run_id))
    assert [sp.p1.player for sp in specs] == ["claude", "chatgpt", "claude", "chatgpt"]
    assert [sp.p2.player for sp in specs] == ["chatgpt", "claude", "chatgpt", "claude"]
    assert {(sp.p1.character, sp.p2.character) for sp in specs} == {("bill", "lance")}
    assert [sp.run_id for sp in specs] == ["run1", "run2", "run3", "run4"]
    assert [sp.run_no for sp in specs] == [1, 2, 3, 4]
    assert all(sp.start_state == start_state_path(series_cfg()) for sp in specs)
    assert specs[1].header_label == "SERIES · RUN 2 OF 4"


def test_each_run_launches_each_entrant_from_its_own_folder():
    from referee.player import player_command

    cfg = series_cfg()
    s = series()
    play(s)
    spec = s.next_run()  # run 2: chatgpt is P1
    assert (spec.p1.spec, spec.p2.spec) == ("players/chatgpt", "players/claude")
    for seat, key in ((spec.p1, "chatgpt"), (spec.p2, "claude")):
        cmd, _ = player_command(seat.spec, cfg)
        assert cmd[:4] == ["sudo", "-n", "-u", f"contra{key}"] and str(cfg.players[key].dir) in cmd[-1]


@pytest.mark.parametrize("runs", [0, 1, 3, -2])
def test_series_runs_must_be_even(runs):
    with pytest.raises(SeriesFormatError, match="even"):
        series(runs=runs)


def test_paused_run_resumes_as_the_same_run_id_and_complete_is_not_rewritten():
    s = series()
    spec = s.next_run()
    s.record(result(spec.run_id, "paused", "P2 down: x", "P2"))
    assert s.paused()["paused_player"] == "P2"
    again = s.next_run()
    assert again.run_id == "run1" and seats(again) == seats(spec)
    s.record(result("run1"))
    assert s.paused() is None and s.next_run().run_id == "run2"
    s.record(result("run1", "paused", "late", "P1"))  # a finished run is never rewritten
    assert s.runs[0]["status"] == "complete" and len(s.runs) == 1


def test_record_refuses_a_run_that_is_not_next():
    s = series()
    with pytest.raises(ValueError, match="not the next run"):
        s.record(result("run2"))


def test_practice_runs_any_players_in_fixed_seats():
    s = practice_state(series_cfg(), "players/chatgpt", "dummy:idle", 3)
    specs = []
    while (spec := s.next_run()) is not None:
        specs.append(spec)
        s.record(result(spec.run_id))
    assert [sp.run_id for sp in specs] == ["run1", "run2", "run3"]
    assert {seats(sp) for sp in specs} == {("chatgpt", "bill", "dummy-p2", "lance")}
    assert specs[0].header_label == "PRACTICE · RUN 1"


def test_save_load_roundtrip(tmp_path):
    s = series(runs=4)
    play(s)
    spec = s.next_run()
    s.record(result(spec.run_id, "paused", "P1 down: exit:3", "P1"))
    s.save(tmp_path)
    t = SeriesState.load(series_cfg(), tmp_path)
    assert t.to_json() == s.to_json() and t.next_run().run_id == "run2" and t.paused()["run_id"] == "run2"


def test_an_unknown_series_json_is_refused(tmp_path):
    (tmp_path / "series.json").write_text(json.dumps({"format": 99, "kind": "series"}))
    with pytest.raises(SeriesFormatError, match="new series folder"):
        SeriesState.load(series_cfg(), tmp_path)
    p = subprocess.run([sys.executable, "-m", "referee", "resume", str(tmp_path)], cwd=load_config().root,
                       capture_output=True, text=True)
    assert p.returncode == 1 and "refused" in p.stderr


# --- the run loop ---

def _tape_stub(run_dir, outcome="game_over"):
    """A finished run folder as the run loop leaves it (only what the series runner reads)."""
    run_dir.mkdir(parents=True)
    (run_dir / "meta.json").write_text("{}")
    (run_dir / "result.json").write_text(json.dumps(dataclasses.asdict(
        RunResult(run_dir.name, "complete", outcome, 2, 3, None, None))))


def test_run_series_skips_a_complete_run_and_stops_at_the_first_pause(tmp_path, monkeypatch):
    cfg = load_config()
    _tape_stub(tmp_path / "run1")
    played = []

    async def fake(emu, spec, cfg, run_dir, screen=None, resume=False):
        played.append((spec.run_id, resume))
        return result(spec.run_id, "paused", "P2 down: x", "P2")

    monkeypatch.setattr(series_mod, "run_run", fake)
    out = asyncio.run(run_series(cfg, tmp_path, practice_state(cfg, "dummy:idle", "dummy:idle", 3), emu=object()))
    assert played == [("run2", False)] and out.paused()["run_id"] == "run2"
    assert [r["status"] for r in SeriesState.load(cfg, tmp_path).runs] == ["complete", "paused"]
    (tmp_path / "run2").mkdir()
    (tmp_path / "run2" / "meta.json").write_text("{}")  # the paused run's tape: resumed, not started again
    asyncio.run(resume_series(cfg, tmp_path, emu=object()))
    assert played[-1] == ("run2", True)


# --- the series entrants ---

@pytest.mark.parametrize("claude, chatgpt, message", [
    ("players/chatgpt", "players/claude", "claude must be claude's player"),
    ("players/claude", "players/claude", "same player"),
    ("dummy:idle", "players/chatgpt", "dummy"),
    ("players/claude", "dummy:random:1", "dummy"),
    ("/tmp/elsewhere/claude", "players/chatgpt", "not a configured player folder"),
])
def test_series_refuses_wrong_entrants(claude, chatgpt, message):
    with pytest.raises(EntrantError, match=message):
        series_state(series_cfg(), claude, chatgpt)


def _run_as(cfg, claude, chatgpt):
    players = {**cfg.players, "claude": dataclasses.replace(cfg.players["claude"], run_as=claude),
               "chatgpt": dataclasses.replace(cfg.players["chatgpt"], run_as=chatgpt)}
    return dataclasses.replace(cfg, players=players)


@pytest.mark.parametrize("claude, chatgpt, message", [
    (None, "contrachatgpt", r"\[players.claude\] has no run_as"),
    ("contraclaude", None, r"\[players.chatgpt\] has no run_as"),
    ("contraplayer", "contraplayer", "two different users"),
    ("OPERATOR", "contrachatgpt", "operator's own user"),
])
def test_series_needs_each_player_on_its_own_user(tmp_path, claude, chatgpt, message):
    me = series_mod._operator()
    cfg = _run_as(series_cfg(), *(me if u == "OPERATOR" else u for u in (claude, chatgpt)))
    with pytest.raises(EntrantError, match=message):
        series_state(cfg, "players/claude", "players/chatgpt")
    series().save(tmp_path)
    with pytest.raises(EntrantError, match=message):  # resuming is refused the same way
        asyncio.run(resume_series(cfg, tmp_path, emu=object()))


def test_series_entrants_are_the_configured_players():
    cfg = series_cfg()
    verify_series_entrants(cfg, str(cfg.players["claude"].dir), str(cfg.players["chatgpt"].dir))


def test_resume_reverifies_the_entrants(tmp_path):
    series().save(tmp_path)
    cfg = series_cfg()
    moved = dataclasses.replace(cfg, players={**cfg.players, "claude": dataclasses.replace(
        cfg.players["claude"], dir=Path("/elsewhere"))})
    with pytest.raises(EntrantError):
        asyncio.run(resume_series(moved, tmp_path, emu=object()))


def test_series_cli_refuses_dummies_and_odd_runs(tmp_path):
    for extra in (["--claude", "dummy:idle", "--chatgpt", "dummy:idle"],
                  ["--claude", "players/claude", "--chatgpt", "players/chatgpt", "--runs", "3"]):
        p = subprocess.run([sys.executable, "-m", "referee", "series", *extra, "--out", str(tmp_path / "s")],
                           cwd=load_config().root, capture_output=True, text=True)
        assert p.returncode == 1 and "refused" in p.stderr and not (tmp_path / "s").exists(), p.stderr


@pytest.mark.rom
def test_practice_cli_pauses_with_exit_2(tmp_path):
    p = subprocess.run([sys.executable, "-m", "referee", "practice", "--p1", "dummy:idle", "--p2", "dummy:down",
                        "--out", str(tmp_path / "s")], cwd=load_config().root, capture_output=True, text=True)
    assert p.returncode == 2 and "resume with:" in p.stdout and "P2" in p.stdout


# --- the series' screenshot root ---

def _shots(root):
    return dataclasses.replace(series_cfg(), shots_root=root)


def test_series_needs_a_shared_screenshot_root(tmp_path, monkeypatch):
    series_dir = tmp_path / "series-1"
    verify_series_shots_root(_shots(SHOTS), series_dir)
    with pytest.raises(ShotsRootError, match="empty"):
        verify_series_shots_root(_shots(None), series_dir)
    with pytest.raises(ShotsRootError, match="not a folder"):
        verify_series_shots_root(_shots(tmp_path / "missing"), series_dir)
    (series_dir / "shots").mkdir(parents=True)
    with pytest.raises(ShotsRootError, match="inside the series folder"):
        verify_series_shots_root(_shots(series_dir / "shots"), series_dir)
    home = Path(series_mod.pwd.getpwuid(os.getuid()).pw_dir)
    with pytest.raises(ShotsRootError, match="inside the operator's home folder"):
        verify_series_shots_root(_shots(home), series_dir)
    asked = []
    monkeypatch.setattr(series_mod, "_user_can_read",
                        lambda user, root: asked.append((user, root)) or user != "contrachatgpt")
    with pytest.raises(ShotsRootError, match=r"contrachatgpt \(\[players.chatgpt\]\) cannot read"):
        verify_series_shots_root(_shots(SHOTS), series_dir)
    assert asked == [("contraclaude", SHOTS.resolve()), ("contrachatgpt", SHOTS.resolve())]


def test_series_start_and_resume_refuse_a_bad_screenshot_root(tmp_path):
    cfg = _shots(None)
    with pytest.raises(ShotsRootError):
        asyncio.run(run_series(cfg, tmp_path, series(), emu=object()))
    series().save(tmp_path)
    with pytest.raises(ShotsRootError):
        asyncio.run(resume_series(cfg, tmp_path, emu=object()))


def test_practice_keeps_screenshots_beside_the_tapes(tmp_path, monkeypatch):
    played = []

    async def fake(emu, spec, cfg, run_dir, screen=None, resume=False):
        played.append(spec.run_id)
        return result(spec.run_id)

    monkeypatch.setattr(series_mod, "run_run", fake)
    cfg = dataclasses.replace(load_config(), shots_root=None)
    asyncio.run(run_series(cfg, tmp_path, practice_state(cfg, "dummy:idle", "dummy:idle", 1), emu=object()))
    assert played == ["run1"]


def test_series_cli_refuses_an_empty_screenshot_root(tmp_path):
    cfg = load_config()
    import pwd
    try:
        for info in cfg.players.values():
            pwd.getpwnam(info.run_as)
    except KeyError:
        pytest.skip("requires configured player accounts on the operator Mac")
    if series_mod._operator() in (cfg.players["claude"].run_as, cfg.players["chatgpt"].run_as):
        pytest.skip("run by a player user")
    p = subprocess.run([sys.executable, "-m", "referee", "series", "--claude", str(cfg.players["claude"].dir),
                        "--chatgpt", str(cfg.players["chatgpt"].dir), "--out", str(tmp_path / "s")],
                       cwd=cfg.root, capture_output=True, text=True, env={**os.environ, "CONTRA_SHOTS_ROOT": ""})
    assert p.returncode == 1 and "refused" in p.stderr and "screenshot root" in p.stderr
    assert not (tmp_path / "s").exists()


def test_series_rejects_account_aliases_with_same_uid(monkeypatch):
    monkeypatch.setattr(series_mod, '_user_uid', lambda user: 5011)
    with pytest.raises(EntrantError, match='two different users'):
        series_state(series_cfg(), 'players/claude', 'players/chatgpt')


def test_series_refuses_writable_screenshot_root(tmp_path, monkeypatch):
    monkeypatch.setattr(series_mod, '_user_can_write', lambda user, root: True)
    with pytest.raises(ShotsRootError, match='can write'):
        verify_series_shots_root(_shots(SHOTS), tmp_path)


def test_new_series_does_not_adopt_an_old_run(tmp_path):
    _tape_stub(tmp_path / 'run1')
    with pytest.raises(series_mod.SeriesFormatError, match='empty output'):
        asyncio.run(run_series(series_cfg(), tmp_path, series(), emu=object()))


def test_series_tape_identity_requires_matching_seats_rules_and_state(tmp_path):
    from referee.run import _meta
    from referee.tape import TapeWriter, TapeReader
    cfg = series_cfg(); spec = series().next_run()
    class E:
        fps = 60
        sample_rate = 44100
    meta = _meta(spec, cfg, E())
    w = TapeWriter(tmp_path, meta, spec.start_state.read_bytes())
    series_mod._verify_run_tape(cfg, spec, TapeReader(tmp_path))
    meta['seats']['P1']['player'] = 'chatgpt'
    (tmp_path / 'meta.json').write_text(json.dumps(meta))
    with pytest.raises(series_mod.SeriesFormatError, match='approved entrant'):
        series_mod._verify_run_tape(cfg, spec, TapeReader(tmp_path))


def test_actual_png_must_be_readable_and_not_writable(tmp_path, monkeypatch):
    monkeypatch.setattr(series_mod, '_user_can_read_file', lambda user, path: False)
    with pytest.raises(ShotsRootError, match='read-only access'):
        series_mod.verify_player_shot(series_cfg(), tmp_path / '000001.png')
    monkeypatch.setattr(series_mod, '_user_can_read_file', lambda user, path: True)
    series_mod.verify_player_shot(series_cfg(), tmp_path / '000001.png')
    monkeypatch.setattr(series_mod, '_user_can_write', lambda user, path: path.name == '000001.png')
    with pytest.raises(ShotsRootError, match='read-only access'):
        series_mod.verify_player_shot(series_cfg(), tmp_path / '000001.png')
