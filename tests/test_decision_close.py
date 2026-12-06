"""When a decision closes, and what a player going down before or after that moment does to it (RULES.md section 6).

Real player processes, timed on the monotonic clock; no emulator: only the asking of one decision is exercised."""
import pytest
import asyncio
import json
import sys
import time
from pathlib import Path

from referee import protocol
from referee import run as run_mod
from referee.player import PlayerProcess
from referee.run import RunSpec, Seat

IDLE = 'json.dumps({"decision": n, "frames": [[]] * 12, "why": "Standing still."})'


def player(before: float = 0.0, after: float | None = None, reply: str = IDLE) -> list[str]:
    """A player that, for each decide, waits before seconds, prints reply, and then exits after seconds (if given)."""
    return [sys.executable, "-c", (
        "import json, sys, time\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if m['type'] != 'decide': continue\n"
        "    n = m['decision']\n"
        f"    time.sleep({before})\n"
        f"    print({reply}, flush=True)\n"
        + (f"    time.sleep({after}); sys.exit(0)\n" if after is not None else "")
    )]


async def game(cfg, tmp_path, p1: list[str], p2: list[str]):
    spec = RunSpec("t", 1, Seat("a", "dummy:idle", "bill"), Seat("b", "dummy:idle", "lance"), Path("x"), "T")
    g = run_mod._Run(None, spec, cfg, tmp_path, None)
    g.players = {s: PlayerProcess(s, s, cmd, tmp_path, tmp_path / f"{s}.log") for s, cmd in (("P1", p1), ("P2", p2))}
    for s, p in g.players.items():
        await p.start(protocol.hello(s, s, "bill", cfg), grace_s=0.2)
    return g


def messages() -> dict:
    return {s: {"type": "decide", "decision": 1} for s in ("P1", "P2")}


async def ask_with_a_busy_referee(g, busy_s: float):
    """Ask, then keep the event loop busy for busy_s (as a slow tape write would), so that every event is already
    over when the referee looks: only the recorded moments can decide."""
    task = asyncio.create_task(g._ask_both(messages()))
    await asyncio.sleep(0.05)
    time.sleep(busy_s)
    return await task


async def stop(g):
    await asyncio.gather(*(p.stop() for p in g.players.values()))


async def test_an_exit_after_the_close_keeps_the_decision(cfg, tmp_path):
    """P1 answers at once and exits 0.4 s later; P2 answers after 0.15 s. The decision closed at P2's answer, before
    P1's exit, so it stands, even though the referee only looks after both."""
    g = await game(cfg, tmp_path, player(after=0.4), player(before=0.15))
    try:
        answers, down = await ask_with_a_busy_referee(g, 0.8)
        assert down == {} and {a.status for a in answers.values()} == {"ok"}
        assert not g.players["P1"].alive and g.players["P1"].down_at > answers["P2"].received
    finally:
        await stop(g)


async def test_an_exit_before_the_close_voids_the_decision(cfg, tmp_path):
    """P1 answers at once and exits 0.1 s later; P2 answers after 0.5 s. P1 went down while the decision was open."""
    g = await game(cfg, tmp_path, player(after=0.1), player(before=0.5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 0.9)
        assert set(down) == {"P1"} and ("exit" in down["P1"] or "stdout_closed" in down["P1"])
        assert answers["P1"].status == "ok"
    finally:
        await stop(g)


async def test_a_down_during_the_decision_pauses_at_once(cfg, tmp_path):
    """P1 answers and exits; P2 would answer only after 5 s. The referee does not wait for P2."""
    g = await game(cfg, tmp_path, player(after=0.05), player(before=5))
    try:
        t0 = time.monotonic()
        answers, down = await g._ask_both(messages())
        assert set(down) == {"P1"} and time.monotonic() - t0 < 2 and "P2" not in answers
    finally:
        await stop(g)


async def test_a_down_signal_pauses_at_once(cfg, tmp_path):
    g = await game(cfg, tmp_path, player(reply='json.dumps({"decision": n, "error": "usage_limit"})'),
                   player(before=5))
    try:
        t0 = time.monotonic()
        answers, down = await g._ask_both(messages())
        assert down == {"P1": "P1 down: usage_limit"} and time.monotonic() - t0 < 2
        assert answers["P1"].status == "down" and "P2" not in answers
    finally:
        await stop(g)


async def test_an_exit_after_the_other_side_s_deadline_keeps_the_decision(cfg, tmp_path):
    """P2 never answers in time (its deadline is 0.3 s); P1 answers at once and exits after 0.7 s. The decision
    closed at P2's deadline, so it stands, with P2 late."""
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.3)
    g = await game(fast, tmp_path, player(after=0.7), player(before=5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert down == {} and answers["P1"].status == "ok" and answers["P2"].status == "late"
    finally:
        await stop(g)


async def test_an_exit_before_the_other_side_s_deadline_voids_it(cfg, tmp_path):
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.6)
    g = await game(fast, tmp_path, player(after=0.1), player(before=5))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert set(down) == {"P1"} and (answers.get("P2") is None or answers["P2"].status == "late")
    finally:
        await stop(g)


async def test_a_side_that_misses_its_deadline_and_then_exits_does_not_void_it(cfg, tmp_path):
    """P1 answers at once; P2 gives no reply by its deadline (0.3 s) and exits at about 0.45 s. The decision closed at
    P2's deadline, before its exit, so P1's move stands even though the referee only looks after both."""
    import dataclasses

    fast = dataclasses.replace(cfg, answer_timeout_s=0.3)
    g = await game(fast, tmp_path, player(), player(before=0.45, reply="sys.exit(0)"))
    try:
        answers, down = await ask_with_a_busy_referee(g, 1.0)
        assert down == {} and answers["P1"].status == "ok" and answers["P2"].status in ("late", "down")
    finally:
        await stop(g)


@pytest.mark.parametrize('blocked', ['P1', 'P2'])
async def test_undelivered_question_voids_both_seats(cfg, tmp_path, monkeypatch, blocked):
    import dataclasses
    fast = dataclasses.replace(cfg, answer_timeout_s=0.1)
    g = await game(fast, tmp_path, player(), player())
    async def blocked_write(payload):
        await asyncio.Event().wait()
    monkeypatch.setattr(g.players[blocked], '_write', blocked_write)
    try:
        answers, down = await g._ask_both(messages())
        assert set(down) == {blocked}
        assert answers[blocked].status == 'down' and not answers[blocked].delivered
        assert answers['P2' if blocked == 'P1' else 'P1'].status == 'ok'
    finally:
        await stop(g)


@pytest.mark.parametrize('exit_first', [True, False])
async def test_earlier_eof_wins_regardless_of_callback_order(cfg, tmp_path, monkeypatch, exit_first):
    from referee.player import Answer
    g = await game(cfg, tmp_path, player(), player())
    now = time.monotonic()
    early, later = now - 0.2, now - 0.05
    async def p1_ask(message, timeout):
        p = g.players['P1']
        if exit_first:
            p._mark_down(later)
            p._post(('eof', early))
        else:
            p._post(('eof', early))
            p.sync()
            p._mark_down(later)
        return Answer('ok', None, None, None, 0.1, dispatched=now-1, received=now-0.3)
    async def p2_ask(message, timeout):
        return Answer('ok', None, None, None, 0.1, dispatched=now-1, received=now-0.1)
    monkeypatch.setattr(g.players['P1'], 'ask', p1_ask)
    monkeypatch.setattr(g.players['P2'], 'ask', p2_ask)
    try:
        answers, down = await g._ask_both(messages())
        assert set(down) == {'P1'} and g.players['P1'].down_at == early
    finally:
        await stop(g)


def test_process_down_precedes_a_later_error_signal(cfg, tmp_path):
    from types import SimpleNamespace
    from referee.player import Answer
    spec = RunSpec('t', 1, Seat('a', 'dummy:idle', 'bill'), Seat('b', 'dummy:idle', 'lance'), Path('x'), 'T')
    g = run_mod._Run(None, spec, cfg, tmp_path, None)
    g.players = {'P1': SimpleNamespace(down_at=10), 'P2': SimpleNamespace(down_at=None)}
    assert g._down_times({'P1': Answer('down', None, None, 'usage_limit', 1, received=11)}) == {'P1': 10}


@pytest.mark.parametrize('side', ['P1', 'P2'])
@pytest.mark.parametrize('scenario', ['handoff', 'late', 'two_closures'])
async def test_eof_reader_handoff_and_post_deadline_close(cfg, tmp_path, side, scenario):
    """Exercise the real pipe reader, including EOF stamped before publication and an alive parent after EOF."""
    import dataclasses
    import os
    import threading
    from types import SimpleNamespace
    other = 'P2' if side == 'P1' else 'P1'
    fast = dataclasses.replace(cfg, answer_timeout_s=0.12 if scenario == 'late' else 2)
    spec = RunSpec('t', 1, Seat('a', 'dummy:idle', 'bill'), Seat('b', 'dummy:idle', 'lance'), Path('x'), 'T')
    g = run_mod._Run(None, spec, fast, tmp_path, None)
    writers, threads = {}, []
    stamped, release, both_queued = threading.Event(), threading.Event(), threading.Event()
    wire = (json.dumps({'decision': 1, 'frames': [[]] * 12, 'why': 'Wait.', 'to_partner': 'Hold here.'})+'\n').encode()
    for s in (side, other):
        p = PlayerProcess(s, s, [], tmp_path, tmp_path / (s+'.log'))
        p._proc = SimpleNamespace(returncode=None)
        p._loop = asyncio.get_running_loop()
        g.players[s] = p
        fd, writers[s] = os.pipe()
        if scenario != 'late':
            original_post = p._post
            def paused_post(item, original=original_post, seat=s):
                if item[0] == 'eof' and seat == side:
                    stamped.set()
                    assert release.wait(3)
                original(item)
                if item[0] == 'eof' and seat == other:
                    both_queued.set()
            p._post = paused_post
        thread = threading.Thread(target=p._read_stdout, args=(fd,), daemon=True)
        thread.start(); threads.append(thread)
        async def write(payload, seat=s):
            if scenario == 'handoff':
                if seat == side:
                    os.write(writers[seat], wire)
                    os.close(writers.pop(seat))
                else:
                    while not stamped.is_set():
                        await asyncio.sleep(0.001)
                    os.write(writers[seat], wire)
            elif scenario == 'two_closures':
                if seat == side:
                    os.write(writers[seat], wire)
            elif seat == other:
                os.write(writers[seat], wire)
        p._write = write
    if scenario == 'two_closures':
        original_sync = g.players['P1'].sync
        triggered = False
        def delayed_sync():
            nonlocal triggered
            early = g.players[side]
            if not triggered and early._dispatched and early.deadline is None:
                triggered = True
                os.close(writers.pop(side))
                assert stamped.wait(1)
                os.write(writers[other], wire)
                os.close(writers.pop(other))
                assert both_queued.wait(1)
            original_sync()
        g.players['P1'].sync = delayed_sync
    task = asyncio.create_task(g._ask_both(messages()))
    try:
        if scenario != 'late':
            while not stamped.is_set():
                await asyncio.sleep(0.001)
            await asyncio.sleep(0.03)
            assert not task.done(), 'must settle timestamped EOF before accepting both answers'
            release.set()
        else:
            await asyncio.sleep(0.025)
            time.sleep(0.16)  # both deadlines pass while the referee is busy
            os.close(writers.pop(side))
            time.sleep(0.04)  # EOF is observed after the deadline, before the referee resumes
        answers, down = await asyncio.wait_for(task, 3)
        if scenario != 'late':
            assert side in down
        else:
            assert down == {} and answers[side].status == 'late' and answers[other].status == 'ok'
    finally:
        release.set()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        for writer in writers.values():
            os.close(writer)
        for thread in threads:
            thread.join(0.5)
