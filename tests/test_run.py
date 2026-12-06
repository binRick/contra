import asyncio
import dataclasses
import hashlib
import json
import os
import sys
import time
from dataclasses import asdict
from pathlib import Path

import pytest

from referee import protocol
from referee import run as run_mod
from referee.facts import Phase, read_facts
from referee.menus import start_state_path
from referee.run import RunResult, RunSpec, Seat, run_run
from referee.tape import TapeReader
from tests.rom_states import fixture_state

pytestmark = pytest.mark.rom


def spec(p1: str, p2: str, cfg, start: Path | None = None) -> RunSpec:
    path = start or start_state_path(cfg)
    if not path.exists():
        pytest.skip(f"{path.name} missing (make it with: uv run python -m referee boot)")
    return RunSpec(run_id="test-run", run_no=1, p1=Seat("dummy-p1", p1, "bill"), p2=Seat("dummy-p2", p2, "lance"),
                   start_state=path, header_label="TEST")


@pytest.fixture(scope="module")
def fixture_start(emu, cfg, tmp_path_factory):
    """fixture_start(name): a path holding the named fixture state of tests/rom_states.py, as a run's start state."""
    folder = tmp_path_factory.mktemp("fixture-starts")

    def get(name: str) -> Path:
        path = folder / f"{name}.state"
        if not path.exists():
            path.write_bytes(fixture_state(cfg, emu, name))
        return path

    return get


def records(run_dir) -> list[dict]:
    return [json.loads(l) for l in (run_dir / "records.jsonl").read_text().splitlines() if l.strip()]


def of_type(run_dir, kind: str) -> list[dict]:
    return [r for r in records(run_dir) if r["type"] == kind]


def effective_decisions(run_dir) -> list[dict]:
    return [r for r in TapeReader(run_dir).effective_records() if r["type"] == "decision"]


def recording_decide(monkeypatch) -> list[dict]:
    """Every decide message the referee builds, in order."""
    sent = []
    real = protocol.decide
    monkeypatch.setattr(protocol, "decide", lambda *a, **kw: sent.append(real(*a, **kw)) or sent[-1])
    return sent


def script_player(folder: Path, frames: list[list[str]], why: str = "Scripted.") -> str:
    """A player folder whose ./run answers every decide with the same frames. Returns its spec."""
    folder.mkdir(parents=True, exist_ok=True)
    run = folder / "run"
    run.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if m['type'] == 'bye': break\n"
        "    if m['type'] != 'decide': continue\n"
        f"    print(json.dumps({{'decision': m['decision'], 'frames': {frames!r}, 'why': {why!r}}}), flush=True)\n")
    run.chmod(0o755)
    return str(folder)


@pytest.fixture(scope="module")
def completed_run(emu, cfg, fixture_start, tmp_path_factory):
    """Both on their last life: P1 jumps in place until he dies, P2 stands until he dies; the run ends at the first
    game over. Shared by the tests that only read its tape. Notes what each player is told after the run, and whether
    result.json was on disk by then."""
    from referee.player import PlayerProcess

    run_dir = tmp_path_factory.mktemp("jump-vs-idle")
    seen = []
    real = PlayerProcess.notify

    async def notify(self, message):
        seen.append((self.side, message, (run_dir / "result.json").exists()))
        await real(self, message)

    t0 = time.monotonic()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(PlayerProcess, "notify", notify)
        r = asyncio.run(run_run(emu, spec("dummy:jump", "dummy:idle", cfg, fixture_start("both_last_life")), cfg,
                                run_dir))
    print(f"jump vs idle: {time.monotonic() - t0:.1f} s, {r.decisions} decisions")
    return r, run_dir, seen


def test_run_ends_at_game_over(completed_run, emu):
    r, run_dir, seen = completed_run
    assert r == RunResult("test-run", "complete", "game_over", 1, r.decisions, None, None)
    assert TapeReader(run_dir).result() == asdict(r) and r.decisions == len(effective_decisions(run_dir)) > 0
    # result.json is the scoring point: both players hear run_over only once it is on disk
    over = sorted((s, m, on_disk) for s, m, on_disk in seen if m["type"] == "run_over")
    msg = {"type": "run_over", "run_id": "test-run", "outcome": "game_over", "stage": 1}
    assert over == [("P1", msg, True), ("P2", msg, True)]
    # The run ends at the first GAME_OVER frame: the last block is cut there and nothing runs after it (no continue
    # is ever selected, the game never gets back to the title).
    last = effective_decisions(run_dir)[-1]
    assert records(run_dir)[-1] == last and len(last["frame_hashes"]) < 12
    tape = TapeReader(run_dir)
    emu.load_state(tape.start_state())
    phases = []
    for x in tape.effective_records():
        for a, b in (zip(x["applied"]["P1"], x["applied"]["P2"]) if x["type"] == "decision"
                     else [((), ())] * x["frames"]):
            emu.step(a, b)
            phases.append(read_facts(emu.ram()).phase)
    assert phases[-1] == Phase.GAME_OVER and Phase.GAME_OVER not in phases[:-1]


def test_meta(completed_run, cfg):
    meta = TapeReader(completed_run[1]).meta
    assert meta["rom_sha1"] == cfg.rom_sha1 and meta["core_sha1"] == cfg.core_sha1
    assert (meta["run_id"], meta["run_no"], meta["header_label"]) == ("test-run", 1, "TEST")
    assert meta["frames_per_decision"] == cfg.frames_per_decision
    assert meta["answer_timeout_s"] == cfg.answer_timeout_s and meta["fps"] > 59 and meta["sample_rate"] > 32000
    assert meta["seats"]["P1"] == {"player": "dummy-p1", "spec": "dummy:jump", "character": "bill",
                                   "model": None, "effort": None}
    assert meta["seats"]["P2"]["spec"] == "dummy:idle" and meta["seats"]["P2"]["character"] == "lance"
    assert isinstance(meta["started_wall"], int)


def test_tape_is_replayable_shape(completed_run, cfg):
    _, run_dir, _ = completed_run
    decisions = effective_decisions(run_dir)
    assert [d["decision"] for d in decisions] == list(range(1, len(decisions) + 1))
    for d in decisions:  # the last block stops on the frame the run ends
        n = cfg.frames_per_decision if d is not decisions[-1] else len(d["frame_hashes"])
        assert 1 <= n <= cfg.frames_per_decision and len(d["frame_hashes"]) == n
        assert all(len(d["applied"][s]) == n for s in ("P1", "P2"))
        assert all(a["status"] == "ok" and a["why"] and a["to_partner"] == "" for a in d["answers"].values())
        assert d["stage"] == d["facts"]["stage"] == 1 and d["facts"]["phase"] == "playing"
        png = (run_dir / d["screenshot"]).read_bytes()
        assert hashlib.sha1(png).hexdigest() == d["screenshot_sha1"]
        assert d["wall_asked"] <= d["wall_done"]
    assert any(any(f) for d in decisions for f in d["applied"]["P1"])
    assert not any(any(f) for d in decisions for f in d["applied"]["P2"])
    assert all(len(s["frame_hashes"]) == s["frames"] <= 600 for s in of_type(run_dir, "skip"))


def test_tape_replays_exactly(completed_run, emu):
    """start.state plus the applied buttons re-runs the run frame for frame."""
    _, run_dir, _ = completed_run
    tape = TapeReader(run_dir)
    emu.load_state(tape.start_state())
    for r in tape.effective_records():
        if r["type"] == "skip":
            got = [emu.step((), ()) for _ in range(r["frames"])]
        else:
            got = [emu.step(a, b) for a, b in zip(r["applied"]["P1"], r["applied"]["P2"])]
        assert got == r["frame_hashes"]


def test_states_are_pruned(completed_run):
    _, run_dir, _ = completed_run
    kept = sorted(int(p.name.split(".")[0]) for p in (run_dir / "states").glob("*.state.z"))
    last = TapeReader(run_dir).last_completed_decision()
    assert kept[-1] == last and all(d % 50 == 0 or d > last - 16 for d in kept)
    assert not list(run_dir.rglob("*.tmp"))


async def test_partner_sees_message_next_decision(emu, cfg, tmp_path, monkeypatch):
    """P1 says "decision 3" with its answer to decision 3: P2 is told at decision 4, not at 3."""
    sent = recording_decide(monkeypatch)
    r = await run_run(emu, spec("dummy:chatty", "dummy:crash:6", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.decisions == 5
    to_p2 = {m["decision"]: m["partner_said"] for m in sent if m["side"] == "P2"}
    assert to_p2[3] == [] and to_p2[4] == to_p2[5] == [{"decision": 3, "text": "decision 3"}]
    assert all(m["partner_said"] == [] for m in sent if m["side"] == "P1")
    assert effective_decisions(tmp_path)[2]["answers"]["P1"]["to_partner"] == "decision 3"


async def test_partner_said_survives_resume(emu, cfg, tmp_path, monkeypatch):
    """Ten decisions, a pause (P2 down at decision 11), a resume: decision 11's partner_said is rebuilt from the tape
    and is what a run with no pause sends."""
    sent = recording_decide(monkeypatch)
    straight = await run_run(emu, spec("dummy:chatty", "dummy:crash:12", cfg), cfg, tmp_path / "straight")
    assert straight.decisions == 11
    expected = {m["side"]: m["partner_said"] for m in sent if m["decision"] == 11}
    assert expected["P1"] == [] and [x["decision"] for x in expected["P2"]] == [3, 6, 9]
    first = await run_run(emu, spec("dummy:chatty", "dummy:crash:11", cfg), cfg, tmp_path / "paused")
    assert first.status == "paused" and first.decisions == 10
    sent.clear()
    await run_run(emu, spec("dummy:chatty", "dummy:crash:12", cfg), cfg, tmp_path / "paused", resume=True)
    after = {m["side"]: m["partner_said"] for m in sent if m["decision"] == 11}
    assert sent[0]["attempt"] == 2 and after == expected


async def test_run_continues_with_one_player_out(emu, cfg, tmp_path, fixture_start):
    """Both on their last life; P1 stands where nothing reaches him, P2 jumps in place until he is out. The run goes
    on: P2 is still asked, and his buttons (an out player's jump takes a partner's life) are still applied."""
    r = await run_run(emu, spec("dummy:crash:60", "dummy:jump", cfg, fixture_start("both_last_life")), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P1" and r.decisions == 59
    out = [d for d in effective_decisions(tmp_path) if d["facts"]["p2"]["state"] == "out"]
    assert len(out) >= 10 and out[-1]["decision"] == 59
    assert all(d["facts"]["phase"] == "playing" and d["facts"]["p1"]["state"] == "alive" for d in out)
    assert all(d["applied"]["P2"][0] == ["jump"] and d["answers"]["P2"]["status"] == "ok" for d in out)


async def test_block_stops_at_stage_clear(emu, cfg, tmp_path, fixture_start, monkeypatch):
    """Both shoot the stage 1 boss wall. The block in which it falls stops on the first frame of STAGE_CLEAR; the
    referee skips with no buttons until stage 2 takes input, then asks again."""
    monkeypatch.setattr(run_mod, "MAX_RUN_FRAMES", 1100)
    aim = [["up", "right", "fire"] if i % 8 < 4 else ["up", "right"] for i in range(cfg.frames_per_decision)]
    p = script_player(tmp_path / "aim", aim, "Shooting the core.")
    r = await run_run(emu, spec(p, p, cfg, fixture_start("pre_stage1_clear")), cfg, tmp_path / "run")
    assert r.status == "paused" and r.paused_reason == "stuck" and r.stage == 2
    recs = TapeReader(tmp_path / "run").effective_records()
    cut = [i for i, x in enumerate(recs) if x["type"] == "decision" and len(x["frame_hashes"]) < 12]
    i = cut[0]  # any other cut block is the last one, stopped by the frame cap
    last = max(j for j, x in enumerate(recs) if x["type"] == "decision")
    assert all(x["type"] == "decision" for x in recs[:i]) and cut[1:] in ([], [last])
    nxt = next(j for j in range(i + 1, len(recs)) if recs[j]["type"] == "decision")
    assert nxt > i + 1 and all(x["type"] == "skip" for x in recs[i + 1 : nxt])
    assert recs[i]["stage"] == 1 and recs[nxt]["stage"] == 2 and recs[nxt]["facts"]["phase"] == "playing"
    assert all(x["stage"] == x["facts"]["stage"] for x in recs if x["type"] == "decision")
    emu.load_state(TapeReader(tmp_path / "run").state_at(recs[i]["decision"]))  # the state after the cut block
    assert read_facts(emu.ram()).phase == Phase.STAGE_CLEAR


async def test_a_run_with_a_result_is_finished_on_resume(cfg, tmp_path, monkeypatch):
    """A crash after result.json is written but before run_over goes out: resume reads the result, plays nothing."""
    import referee.series as series_mod
    from referee.series import practice_state, run_series

    run_dir = tmp_path / "run1"
    run_dir.mkdir()
    (run_dir / "meta.json").write_text("{}")
    (run_dir / "result.json").write_text(json.dumps(asdict(
        RunResult("run1", "complete", "game_over", 3, 7, None, None))))

    async def never(*a, **kw):
        pytest.fail("a scored run was played again")

    monkeypatch.setattr(series_mod, "run_run", never)
    s = await run_series(cfg, tmp_path, practice_state(cfg, "dummy:idle", "dummy:idle", 1), emu=object())
    assert s.runs[0]["status"] == "complete" and s.runs[0]["stage"] == 3 and s.next_run() is None


async def test_players_get_screenshots_outside_the_tape(emu, cfg, tmp_path, monkeypatch):
    sent = recording_decide(monkeypatch)
    run_dir = tmp_path / "g"
    await run_run(emu, spec("dummy:random:1", "dummy:crash:4", cfg), cfg, run_dir)
    paths = {Path(m["screenshot"]) for m in sent}
    assert paths and all(p.parent == tmp_path / "g.shots" for p in paths)
    assert all(not p.is_relative_to(run_dir) for p in paths)
    kept = {p for p in paths if p.exists()}  # decision 4 found P2 down: it was voided and its screenshots deleted
    assert {p.name for p in paths - kept} == {"000004.png"} and len(kept) == 3
    assert sorted(p.name for p in (run_dir / "frames").iterdir()) == ["000001.png", "000002.png", "000003.png"]
    assert all(f.suffix == ".png" and f.is_file() for f in (tmp_path / "g.shots").iterdir())
    for d in effective_decisions(run_dir):  # the tape's own copy is the same picture
        assert (run_dir / d["screenshot"]).read_bytes() == (tmp_path / "g.shots" / f"{d['decision']:06d}.png").read_bytes()


async def test_broken_player_stands_still(emu, cfg, tmp_path):
    r = await run_run(emu, spec("dummy:crash:6", "dummy:broken:3", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.decisions == 5
    decisions = effective_decisions(tmp_path)
    for d in decisions[:3]:
        assert d["answers"]["P2"]["status"] == "broken" and d["answers"]["P2"]["reason"] == "json"
        assert d["applied"]["P2"] == [[]] * cfg.frames_per_decision
    assert all(d["answers"]["P2"]["status"] == "ok" for d in decisions[3:])


async def test_down_player_pauses_with_every_completed_decision_standing(emu, cfg, tmp_path):
    r = await run_run(emu, spec("dummy:random:1", "dummy:crash:40", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P2" and r.outcome is None and r.decisions == 39
    assert "P2" in r.paused_reason and "exit" in r.paused_reason and r.stage == 1
    assert not of_type(tmp_path, "rollback")
    pause = records(tmp_path)[-1]
    assert pause["type"] == "pause" and pause["player"] == "P2" and (pause["decision"], pause["at_decision"]) == (40, 39)
    assert TapeReader(tmp_path).last_completed_decision() == 39


async def test_error_reply_is_down(emu, cfg, tmp_path):
    r = await run_run(emu, spec("dummy:down", "dummy:idle", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P1" and "usage_limit" in r.paused_reason
    assert not of_type(tmp_path, "rollback") and r.decisions == 0


async def test_ten_failures_in_a_row_is_down_after_the_tenth(emu, cfg, tmp_path):
    """No rollback over the failures: all ten decisions stand and the run pauses after the tenth. On resume the
    down side's count starts again, so it is down again ten decisions later, not at once."""
    r = await run_run(emu, spec("dummy:random:1", "dummy:broken", cfg), cfg, tmp_path)
    n = cfg.down_after_failures
    assert r.status == "paused" and r.paused_player == "P2" and r.decisions == n
    assert str(n) in r.paused_reason and not of_type(tmp_path, "rollback")
    assert [d["decision"] for d in effective_decisions(tmp_path)] == list(range(1, n + 1))
    assert all(d["answers"]["P2"]["status"] == "broken" for d in effective_decisions(tmp_path))
    assert records(tmp_path)[-1]["at_decision"] == n
    again = await run_run(emu, spec("dummy:random:1", "dummy:broken", cfg), cfg, tmp_path, resume=True)
    assert again.paused_player == "P2" and again.decisions == 2 * n
    assert of_type(tmp_path, "resume")[-1]["failures"] == {"P1": 0, "P2": 0}


async def test_late_answers_stand_still_and_count_toward_down(emu, cfg, tmp_path):
    fast = dataclasses.replace(cfg, answer_timeout_s=0.2, down_after_failures=3)
    r = await run_run(emu, spec("dummy:idle", "dummy:slow:1", fast), fast, tmp_path)
    assert r.status == "paused" and r.paused_player == "P2" and "3" in r.paused_reason and r.decisions == 3
    kept = effective_decisions(tmp_path)
    assert [d["decision"] for d in kept] == [1, 2, 3]
    for d in kept:
        assert d["answers"]["P2"]["status"] == "late" and d["applied"]["P2"] == [[]] * cfg.frames_per_decision
    assert not of_type(tmp_path, "rollback")


async def test_missing_player_command_pauses_before_first_decision(emu, cfg, tmp_path):
    r = await run_run(emu, spec("players/does-not-exist", "dummy:idle", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.decisions == 0 and "P1" in r.paused_reason and r.paused_player == "P1"
    assert [x["type"] for x in records(tmp_path)] == ["pause"]


async def test_resume_continues_numbering(emu, cfg, tmp_path, fixture_start):
    start = fixture_start("both_last_life")
    first = await run_run(emu, spec("dummy:jump", "dummy:crash:40", cfg, start), cfg, tmp_path)
    assert first.status == "paused"
    meta = (tmp_path / "meta.json").read_bytes()
    r = await run_run(emu, spec("dummy:jump", "dummy:idle", cfg, start), cfg, tmp_path, resume=True)
    assert r.status == "complete" and r.outcome == "game_over"
    nums = [d["decision"] for d in effective_decisions(tmp_path)]
    assert nums == list(range(1, len(nums) + 1)) and len(nums) > 40 and r.decisions == len(nums)
    assert of_type(tmp_path, "resume") and (tmp_path / "meta.json").read_bytes() == meta


async def test_resume_first_kills_a_player_left_by_the_crashed_attempt(emu, cfg, tmp_path):
    """A referee that crashed never stopped its players. On resume, the old process group noted for the seat is
    killed before anything is started; one that can't be killed refuses the resume and leaves the tape alone."""
    import subprocess

    from referee.player import StalePlayerError, _start_time, write_pid_file

    await run_run(emu, spec("dummy:idle", "dummy:crash:3", cfg), cfg, tmp_path)
    old = subprocess.Popen(["/bin/sleep", "60"], start_new_session=True)
    write_pid_file(tmp_path / "logs" / "P1.pid", old.pid)
    r = await run_run(emu, spec("dummy:idle", "dummy:crash:5", cfg), cfg, tmp_path, resume=True)
    assert old.wait(timeout=5) == -9 and r.decisions == 4
    assert not (tmp_path / "logs" / "P1.pid").exists() and not (tmp_path / "logs" / "P2.pid").exists()
    if os.getuid() != 0:
        (tmp_path / "logs" / "P2.pid").write_text(json.dumps({"pgid": 1, "started": _start_time(1)}))
        before = (tmp_path / "records.jsonl").read_bytes()
        with pytest.raises(StalePlayerError, match="P2"):
            await run_run(emu, spec("dummy:idle", "dummy:idle", cfg), cfg, tmp_path, resume=True)
        assert (tmp_path / "records.jsonl").read_bytes() == before


async def test_a_run_as_seat_is_cleared_before_any_player_starts(emu, cfg, tmp_path, monkeypatch):
    from referee import series as series_mod
    monkeypatch.setattr(series_mod, "verify_player_shot", lambda cfg, path: None)
    seen = []

    async def fake_clear(label, *, run_as=None, pid_file=None):
        seen.append((label, run_as, pid_file))

    monkeypatch.setattr(run_mod, "clear_stale", fake_clear)
    monkeypatch.setattr(run_mod, "player_run_as", lambda s, c: "contraclaude" if s == "dummy:idle" else None)
    await run_run(emu, spec("dummy:idle", "dummy:crash:1", cfg), cfg, tmp_path)
    assert seen == [("P1 (dummy-p1)", "contraclaude", None), ("P2 (dummy-p2)", None, tmp_path / "logs" / "P2.pid")]


async def test_fresh_run_refuses_an_existing_tape(emu, cfg, tmp_path):
    await run_run(emu, spec("players/does-not-exist", "dummy:idle", cfg), cfg, tmp_path)
    with pytest.raises(FileExistsError):
        await run_run(emu, spec("dummy:idle", "dummy:idle", cfg), cfg, tmp_path)


async def test_stuck_run_pauses(emu, cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(run_mod, "MAX_RUN_FRAMES", 400)
    r = await run_run(emu, spec("dummy:idle", "dummy:idle", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.paused_reason == "stuck" and r.paused_player is None
    assert records(tmp_path)[-1] == {"type": "pause", "reason": "stuck", "player": None}
    ran = sum(len(x["frame_hashes"]) for x in TapeReader(tmp_path).effective_records() if "frame_hashes" in x)
    assert ran == 400  # exactly the cap: a block or skip that reaches it stops on that frame


async def test_exit_after_the_last_answer_is_down_before_scoring(emu, cfg, tmp_path, completed_run, fixture_start):
    """The jump-vs-idle run ends after a known number of decisions. P2 answers the last one and exits: the run is not
    scored; P2 is down and the run pauses after that last decision, as for any down. Resumed, it is scored."""
    last = completed_run[0].decisions
    start = fixture_start("both_last_life")
    r = await run_run(emu, spec("dummy:jump", f"dummy:quit:{last}", cfg, start), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P2" and "exit:0" in r.paused_reason
    # P2 exits right after its last answer: if that is before the decision closes, the decision is void
    assert records(tmp_path)[-1]["at_decision"] == r.decisions and r.decisions in (last - 1, last)
    assert TapeReader(tmp_path).result() is None
    again = await run_run(emu, spec("dummy:jump", "dummy:idle", cfg, start), cfg, tmp_path, resume=True)
    assert again.status == "complete" and again.outcome == "game_over" and again.decisions == last


async def test_exit_after_answering_while_the_other_side_thinks_voids_the_decision(emu, cfg, tmp_path):
    """P1 answers decision 3 and exits; P2 answers a second later. The decision closes only when both have answered,
    so P1 was down while it was being asked: decision 3 is void for both, and its frames never run."""
    r = await run_run(emu, spec("dummy:quit:3", "dummy:slow:1", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P1" and "exit:0" in r.paused_reason and r.decisions == 2
    pause = records(tmp_path)[-1]
    assert (pause["decision"], pause["at_decision"]) == (3, 2) and pause["answers"]["P1"]["status"] == "ok"
    assert [d["decision"] for d in effective_decisions(tmp_path)] == [1, 2]
    assert not (tmp_path / "frames" / "000003.png").exists()


async def test_a_lost_tenth_failure_pause_is_written_on_resume(emu, cfg, tmp_path):
    """The referee stops between recording the 4th failed decision (down after 4) and its pause. On resume the pause
    is reconstructed from the streaks: P2's count starts again, P1's goes on from the decisions kept."""
    four = dataclasses.replace(cfg, down_after_failures=4)
    r = await run_run(emu, spec("dummy:idle", "dummy:broken", four), four, tmp_path)
    assert r.decisions == 4 and r.paused_player == "P2"
    kept = []
    for x in records(tmp_path)[:-1]:  # drop the pause, as if the referee had crashed before writing it
        if x["type"] == "decision" and x["decision"] in (3, 4):
            x["answers"]["P1"]["status"] = "late"  # P1 two failures into its own run
        kept.append(json.dumps(x) + "\n")
    (tmp_path / "records.jsonl").write_text("".join(kept))
    r = await run_run(emu, spec("dummy:idle", "dummy:broken", four), four, tmp_path, resume=True)
    recovered = [x for x in of_type(tmp_path, "pause") if x.get("recovered")]
    assert len(recovered) == 1 and recovered[0]["player"] == "P2" and recovered[0]["at_decision"] == 4
    assert of_type(tmp_path, "resume")[-1]["failures"] == {"P1": 2, "P2": 0}
    assert r.paused_player == "P2" and r.decisions == 8  # P2 was not down again at once


async def test_resume_keeps_the_failure_streak(emu, cfg, tmp_path):
    """P2 is broken every time; P1 crashes at decision 3 with P2 two failures into its streak (down after 4). After
    the resume, P2's streak goes on from the retained decisions: it is down after decision 4, not 6. Its own down
    starts its count again: resumed once more, it is down after decision 8."""
    four = dataclasses.replace(cfg, down_after_failures=4)
    r = await run_run(emu, spec("dummy:crash:3", "dummy:broken", four), four, tmp_path)
    assert r.paused_player == "P1" and r.decisions == 2
    r = await run_run(emu, spec("dummy:idle", "dummy:broken", four), four, tmp_path, resume=True)
    assert r.status == "paused" and r.paused_player == "P2" and "4 failed answers" in r.paused_reason
    assert records(tmp_path)[-1]["at_decision"] == 4 and r.decisions == 4
    r = await run_run(emu, spec("dummy:idle", "dummy:broken", four), four, tmp_path, resume=True)
    assert r.paused_player == "P2" and r.decisions == 8


async def test_rollback_voids_screenshots_and_counts_attempts(emu, cfg, tmp_path, monkeypatch):
    sent = recording_decide(monkeypatch)
    run_dir = tmp_path / "g"
    await run_run(emu, spec("dummy:idle", "dummy:crash:4", cfg), cfg, run_dir)
    assert {(m["decision"], m["attempt"], m["last_retained_decision"]) for m in sent} == {(d, 1, 0) for d in (1, 2, 3, 4)}
    shots = tmp_path / "g.shots"
    assert sorted(p.name for p in shots.iterdir()) == ["000001.png", "000002.png", "000003.png"]
    assert sorted(p.name for p in (run_dir / "frames").iterdir()) == ["000001.png", "000002.png", "000003.png"]
    sent.clear()
    await run_run(emu, spec("dummy:idle", "dummy:crash:6", cfg), cfg, run_dir, resume=True)
    assert sorted({(m["decision"], m["attempt"], m["last_retained_decision"]) for m in sent}) == [(4, 2, 3), (5, 2, 3), (6, 2, 3)]
    assert sorted(p.name for p in shots.iterdir())[-1] == "000005.png"
    sent.clear()
    await run_run(emu, spec("dummy:idle", "dummy:crash:6", cfg), cfg, run_dir, resume=True)
    assert sent[0]["attempt"] == 3 and sent[0]["last_retained_decision"] == 5
    resumes = of_type(run_dir, "resume")
    assert [(x["attempt"], x["last_retained_decision"]) for x in resumes] == [(2, 3), (3, 5)]
    assert {d["attempt"] for d in effective_decisions(run_dir)} == {1, 2}


async def test_shots_root_is_readable_and_the_tape_is_private(emu, cfg, tmp_path):
    root = tmp_path / "shots"
    c = dataclasses.replace(cfg, shots_root=root)
    run_dir = tmp_path / "series-x" / "run1"
    await run_run(emu, spec("dummy:idle", "dummy:crash:3", c), c, run_dir)
    folder = root / "series-x" / "run1"
    assert sorted(p.name for p in folder.iterdir()) == ["000001.png", "000002.png"]
    for d in (root, root / "series-x", folder):
        assert d.stat().st_mode & 0o777 == 0o755, d
    assert all(p.stat().st_mode & 0o777 == 0o644 for p in folder.iterdir())
    assert run_dir.stat().st_mode & 0o777 == 0o700
    assert not (tmp_path / "series-x" / "run1.shots").exists()


async def test_resumed_stuck_run_gets_a_fresh_frame_budget(emu, cfg, tmp_path, monkeypatch, fixture_start):
    start = fixture_start("both_last_life")
    monkeypatch.setattr(run_mod, "MAX_RUN_FRAMES", 400)
    first = await run_run(emu, spec("dummy:jump", "dummy:idle", cfg, start), cfg, tmp_path)
    assert first.paused_reason == "stuck" and first.decisions > 0
    again = await run_run(emu, spec("dummy:jump", "dummy:idle", cfg, start), cfg, tmp_path, resume=True)
    assert again.paused_reason == "stuck"
    assert again.decisions >= first.decisions + 400 // cfg.frames_per_decision - 1  # not paused again at once
    monkeypatch.setattr(run_mod, "MAX_RUN_FRAMES", 216000)
    done = await run_run(emu, spec("dummy:jump", "dummy:idle", cfg, start), cfg, tmp_path, resume=True)
    assert done.status == "complete" and done.outcome == "game_over"  # the game over, reached across the resumes


async def test_a_start_failure_on_resume_pauses_like_a_down_in_play(emu, cfg, tmp_path):
    r = await run_run(emu, spec("dummy:idle", "dummy:crash:5", cfg), cfg, tmp_path)
    assert r.decisions == 4
    r = await run_run(emu, spec("players/does-not-exist", "dummy:idle", cfg), cfg, tmp_path, resume=True)
    assert r.status == "paused" and r.paused_player == "P1" and r.decisions == 4
    pause = records(tmp_path)[-1]
    assert pause["type"] == "pause" and pause["at_decision"] == 4 and pause["player"] == "P1"
    assert [d["decision"] for d in effective_decisions(tmp_path)] == [1, 2, 3, 4]
    r = await run_run(emu, spec("dummy:idle", "dummy:crash:6", cfg), cfg, tmp_path, resume=True)
    assert r.decisions == 5 and of_type(tmp_path, "resume")[-1]["attempt"] == 3


async def test_lone_surrogates_in_replies_are_recorded_not_fatal(emu, cfg, tmp_path):
    """Decision 1: a lone surrogate as a button name; decision 2: as an error value (the pause path: P2 is down at
    decision 2, so P1's answer goes into the pause record). The tape stays valid UTF-8 JSON."""
    r = await run_run(emu, spec("dummy:surrogate", "dummy:crash:2", cfg), cfg, tmp_path)
    assert r.status == "paused" and r.paused_player == "P2"
    data = (tmp_path / "records.jsonl").read_bytes()
    data.decode("utf-8")
    d1 = effective_decisions(tmp_path)[0]["answers"]["P1"]
    assert d1["status"] == "broken" and d1["reason"].startswith("frames:unknown:")
    pause = records(tmp_path)[-1]
    assert pause["type"] == "pause" and pause["answers"]["P1"]["reason"].startswith("error:")
    assert all(r["answers"]["P1"]["reason"].encode() for r in (effective_decisions(tmp_path)[0], pause))


class RecordingScreen:
    def __init__(self):
        self.calls = []

    def asked(self, decision, wall_ms, facts):
        assert set(facts) == {"stage", "phase", "scroll", "p1", "p2"}  # the screen's stats follow the facts
        self.calls.append(("asked", decision))

    def answered(self, decision, answers):
        self.calls.append(("answered", decision, sorted(answers)))

    def frame(self, n, png, frame_index, holding):
        assert png.startswith(b"\x89PNG") and set(holding) == {"P1", "P2"}
        self.calls.append(("frame", frame_index))

    def skipped(self, n, png):
        assert png.startswith(b"\x89PNG")
        self.calls.append(("skipped",))


async def test_screen_sees_each_decision_in_order(emu, cfg, tmp_path):
    screen = RecordingScreen()
    r = await run_run(emu, spec("dummy:random:1", "dummy:crash:4", cfg), cfg, tmp_path, screen=screen)
    assert r.status == "paused" and r.decisions == 3
    calls = screen.calls
    first = calls.index(("asked", 1))
    assert all(c == ("skipped",) for c in calls[:first])  # the start state already takes input: often none
    n = cfg.frames_per_decision
    for d in (1, 2, 3):
        at = calls.index(("asked", d))
        assert calls[at + 1] == ("answered", d, ["P1", "P2"])
        assert calls[at + 2: at + 2 + n] == [("frame", i) for i in range(n)]
    assert calls[-1] == ("asked", 4)


async def test_screen_with_game_started_hook_gets_the_spec_first(emu, cfg, tmp_path):
    class Hooked(RecordingScreen):
        def game_started(self, sp, real_time_ms=0):
            self.calls.append(("game_started", sp.run_id))

    screen = Hooked()
    sp = spec("dummy:random:1", "dummy:crash:3", cfg)
    await run_run(emu, sp, cfg, tmp_path, screen=screen)
    assert screen.calls[0] == ("game_started", sp.run_id)


async def test_a_failing_screen_does_not_change_the_run(emu, cfg, tmp_path):
    class Broken(RecordingScreen):
        def frame(self, *a):
            raise RuntimeError("screen bug")

    r = await run_run(emu, spec("dummy:random:1", "dummy:crash:3", cfg), cfg, tmp_path, screen=Broken())
    assert r.status == "paused" and r.decisions == 2
