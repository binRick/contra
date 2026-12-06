"""The run loop: one co-op run of Contra, asking both players each decision, applying their buttons and writing the
tape (spec §7.5). A run ends at the first game over (or the ending)."""
import asyncio
import hashlib
import logging
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal, Protocol

from referee import chat, protocol
from referee.buttons import GAME_BUTTONS
from referee.config import Config
from referee.emulator import Emulator
from referee.facts import RUN_ENDED, Facts, Phase, accepts_input, read_facts

from referee.player import (Answer, PlayerDown, PlayerProcess, clear_stale, player_command, player_run_as,
                            run_as_cleanup)
from referee.screen_state import tape_real_time_ms
from referee.tape import TapeReader, TapeWriter, shots_dir

SIDES = ("P1", "P2")
MAX_SKIP_FRAMES = 600  # most frames in one skip record
MAX_RUN_FRAMES = 216000  # 1 h of game time per attempt (a run, or its part after a resume) before pausing as "stuck"
SCORING_SETTLE_S = 0.2  # before a run is scored, time for a player's exit to be noticed

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Seat:
    player: str  # "claude", "chatgpt" or a dummy label
    spec: str  # player folder or dummy spec, as for player_command
    character: str  # "bill" | "lance"


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    run_no: int
    p1: Seat
    p2: Seat
    start_state: Path
    header_label: str


@dataclass(frozen=True)
class RunResult:
    run_id: str
    status: Literal["complete", "paused"]
    outcome: Literal["game_over", "ending"] | None  # None while paused
    stage: int  # the stage the run ended (or paused) on
    decisions: int  # completed decisions on the tape (after any rollback)
    paused_reason: str | None
    paused_player: str | None  # "P1", "P2", "P1,P2", or None when no player is to blame


class ScreenSink(Protocol):
    """Where the live screen gets its news. Every method returns at once; it must never block the referee."""

    def asked(self, decision: int, wall_ms: int, facts: dict | None = None) -> None: ...

    def answered(self, decision: int, answers: dict[str, Answer]) -> None: ...

    def frame(self, n: int, png: bytes, frame_index: int, holding: dict[str, set]) -> None: ...

    def skipped(self, n: int, png: bytes) -> None: ...


def _make_readable_dirs(folder: Path, root: Path | None) -> None:
    """Create folder (and its parents up to root) as 755 folders. Folders of other users are left alone."""
    folder.mkdir(parents=True, exist_ok=True)
    top = root if root is not None else folder
    for d in [folder, *folder.parents]:
        if d.stat().st_uid == os.getuid():
            os.chmod(d, 0o755)
        if d == top or d == d.parent:
            break


def _wall_ms() -> int:
    return int(time.time() * 1000)


def _answer_record(a: Answer) -> dict:
    """seconds is from dispatch to the complete reply line, both on the monotonic clock (t_dispatch, t_receipt)."""
    return {"status": a.status, "delivered": a.delivered, "seconds": round(a.seconds, 3), "raw": a.raw,
            "why": a.reply.why if a.reply else None,
            "to_partner": a.reply.to_partner if a.reply else None, "reason": a.error, "discarded": a.discarded,
            "t_dispatch": None if a.dispatched is None else round(a.dispatched, 4),
            "t_receipt": None if a.received is None else round(a.received, 4)}


def _applied(a: Answer, n_frames: int) -> list[list[str]]:
    """The buttons held on each frame: the reply's if it is valid, otherwise nothing (a bad answer stands still)."""
    if a.status != "ok":
        return [[] for _ in range(n_frames)]
    return [[b for b in GAME_BUTTONS if b in held] for held in a.reply.frames]


def _meta(spec: RunSpec, cfg: Config, emu: Emulator) -> dict:
    def seat(s: Seat) -> dict:
        info = cfg.players.get(s.player)
        return {"player": s.player, "spec": s.spec, "character": s.character,
                "model": info.model if info else None, "effort": info.effort if info else None}

    return {
        "rom_sha1": cfg.rom_sha1, "core_sha1": cfg.core_sha1, "run_id": spec.run_id, "run_no": spec.run_no,
        "header_label": spec.header_label,
        "seats": {"P1": seat(spec.p1), "P2": seat(spec.p2)}, "fps": emu.fps, "sample_rate": emu.sample_rate,
        "frames_per_decision": cfg.frames_per_decision, "answer_timeout_s": cfg.answer_timeout_s,
        "rules_sha256": hashlib.sha256((cfg.root / "rules/RULES.md").read_bytes()).hexdigest(),
        "start_state_sha256": hashlib.sha256(spec.start_state.read_bytes()).hexdigest(),
        "started_wall": _wall_ms(),
    }


async def run_run(emu: Emulator, spec: RunSpec, cfg: Config, run_dir: Path, screen: ScreenSink | None = None,
                  resume: bool = False) -> RunResult:
    """Play one run (or the rest of a paused one) to its first game over (or the ending), or until a player is down.
    Players are always stopped before this returns."""
    return await _Run(emu, spec, cfg, Path(run_dir), screen).run(resume)


class _Run:
    def __init__(self, emu: Emulator, spec: RunSpec, cfg: Config, run_dir: Path, screen: ScreenSink | None):
        self.emu, self.spec, self.cfg, self.dir, self.screen = emu, spec, cfg, run_dir, screen
        self.seats = {"P1": spec.p1, "P2": spec.p2}
        self.commands = {side: player_command(seat.spec, cfg) for side, seat in self.seats.items()}
        self._shots_verified = False
        self.stage = 1  # the stage of the last facts read
        self.decisions: list[dict] = []  # the effective decision records so far (the tape's, then this attempt's)
        # What each side has said to its partner in those records, oldest first: the next decide message's
        # partner_said is the tail of the other side's list (the same as chat.partner_said over self.decisions,
        # without a pass over the whole run on every decision).
        self.said: dict[str, list[dict]] = {s: [] for s in SIDES}
        self.failures = dict.fromkeys(SIDES, 0)  # failed answers in a row, per side (reset at each new run)
        self.d = 0  # last completed decision
        self.attempt = 1  # 1, then one more for each resume (after a pause, a down or a crash of the referee)
        self.retained = 0  # the last decision kept from earlier attempts: later decision numbers were voided
        self.cap_from = 0  # frame_count where this attempt began: the stuck cap counts from here
        self.tape: TapeWriter | None = None
        self.real_time_ms = 0  # REAL TIME this run had before a resume
        self.players: dict[str, PlayerProcess] = {}

    async def run(self, resume: bool) -> RunResult:
        # Nothing from an earlier attempt may still run for either seat (a crashed referee never cleaned up): checked
        # for both before the tape is touched or either player starts; StalePlayerError refuses to go on.
        for side, seat in self.seats.items():
            user = player_run_as(seat.spec, self.cfg)
            await clear_stale(f"{side} ({seat.player})", run_as=user, pid_file=None if user else self._pid_file(side))
        self._open_tape(resume)
        if hasattr(self.screen, "game_started"):  # optional: lets a live screen follow the series from run to run
            self._show("game_started", self.spec, self.real_time_ms)
        if resume and hasattr(self.screen, "resumed"):  # the wait since the pause is not REAL TIME
            self._show("resumed")
        n = self.cfg.frames_per_decision
        self.players = {
            side: PlayerProcess(seat.player, side, *self.commands[side], self.dir / "logs" / f"{side}.log",
                                frames_per_decision=n, why_max=self.cfg.why_max_chars,
                                to_partner_max=self.cfg.to_partner_max_chars,
                                cleanup=self._cleanup(seat),
                                pid_file=None if player_run_as(seat.spec, self.cfg) else self._pid_file(side))
            for side, seat in self.seats.items()
        }
        try:
            started = await asyncio.gather(
                *(p.start(protocol.hello(self.seats[s].player, s, self.seats[s].character, self.cfg))
                  for s, p in self.players.items()), return_exceptions=True)
            for e in started:
                if e is not None and not isinstance(e, PlayerDown):
                    raise e
            down = {s: f"{s} down: {e.reason}" for s, e in zip(SIDES, started) if isinstance(e, PlayerDown)}
            if down:  # paused like a down during play: from the last completed decision
                return self._down(self.d, down)
            return await self._loop()
        finally:
            await asyncio.gather(*(p.stop() for p in self.players.values()))

    def _open_tape(self, resume: bool) -> None:
        """Set up the tape and load the state the run goes on from."""
        if resume:
            reader = TapeReader(self.dir)
            self.d = reader.last_completed_decision()
            state = reader.state_at(self.d)
            if state is None:
                raise FileNotFoundError(f"{self.dir}: no saved state for decision {self.d}")
            records = reader.effective_records()
            self.real_time_ms = tape_real_time_ms(records)
            # A side that was down starts a new run of failures after its pause (a pause record names it and the
            # decision it came after); any other side's run goes on from the decisions kept.
            resets: dict[int, set[str]] = {}
            for r in reader._raw_records():
                if r["type"] == "pause" and r.get("player") and "at_decision" in r:
                    resets.setdefault(r["at_decision"], set()).update(r["player"].split(","))
            self._reset_streaks(resets.get(0, ()))
            for r in records:
                if r["type"] == "decision":
                    self._keep(r)
                    self.stage = r.get("stage", self.stage)
                    for s, a in r["answers"].items():  # the failure streaks still count after a resume
                        self.failures[s] = 0 if a["status"] == "ok" else self.failures[s] + 1
                    self._reset_streaks(resets.get(r["decision"], ()))
            lost_pause = [s for s in SIDES if self.failures[s] >= self.cfg.down_after_failures]
            self.emu.load_state(state)
            self.cap_from = self.emu.frame_count  # a resume gets a fresh MAX_RUN_FRAMES budget
            self.tape = TapeWriter(self.dir, reader.meta)
            if lost_pause:  # the referee stopped between a 10th failure and its pause: the pause is owed, write it
                reason = "; ".join(f"{s} down: {self.failures[s]} failed answers in a row" for s in lost_pause)
                self.tape.append({"type": "pause", "reason": reason, "player": ",".join(lost_pause),
                                  "decision": self.d, "at_decision": self.d, "recovered": True})
                self._reset_streaks(lost_pause)
            # Anything after the last completed decision (a skip, a pause) is void: the run goes on from its state.
            self.tape.append({"type": "rollback", "to_decision": self.d, "reason": "resume"})
            self.attempt = 1 + sum(r["type"] == "resume" for r in reader._raw_records()) + 1
            self.retained = self.d
            self.tape.append({"type": "resume", "wall": _wall_ms(), "attempt": self.attempt,
                              "last_retained_decision": self.d, "failures": dict(self.failures)})
            self._void_shots(self.d)
            return
        if (self.dir / "meta.json").exists():
            raise FileExistsError(f"{self.dir} already holds a tape (resume it instead)")
        start = Path(self.spec.start_state).read_bytes()
        self.tape = TapeWriter(self.dir, _meta(self.spec, self.cfg, self.emu), start_state=start)
        self._void_shots(0)  # a shots folder left by an older match of the same name
        self.emu.load_state(start)
        self.cap_from = self.emu.frame_count

    async def _loop(self) -> RunResult:
        while True:
            await asyncio.sleep(0)  # lets the players' exit watchers run between decisions and skips
            lost = await self._lost()
            if lost:
                return self._down(self.d, lost)
            f = read_facts(self.emu.ram())
            self.stage = f.stage
            if f.phase in RUN_ENDED:  # the first game over ends the run: no continue is ever selected
                return await self._finish(f.phase)
            if self._at_cap():
                return self._pause("stuck", None)
            if not accepts_input(f.phase):
                await self._skip()
                continue
            paused = await self._decide(f)
            if paused:
                return paused

    def _keep(self, record: dict) -> None:
        """Note an effective decision record (in decision order)."""
        self.decisions.append(record)
        for s in SIDES:
            if text := chat.said(record, s):
                self.said[s].append({"decision": record["decision"], "text": text})

    def _partner_said(self, side: str) -> list[dict]:
        """The other side's last partner_said_max messages, all from decisions before the one being asked."""
        limit = self.cfg.partner_said_max
        return [dict(m) for m in self.said["P2" if side == "P1" else "P1"][-limit:]] if limit > 0 else []

    async def _skip(self) -> None:
        """Run with no buttons while the game ignores input, then log that it did."""
        frame_start, hashes = self.emu.frame_count, []
        while len(hashes) < MAX_SKIP_FRAMES:
            hashes.append(self.emu.step((), ()))
            await asyncio.sleep(0)  # exit polling must keep running during long intros and clears
            if self.screen:
                self._show("skipped", self.emu.frame_count, self.emu.frame_png())
            phase = read_facts(self.emu.ram()).phase
            if accepts_input(phase) or phase in RUN_ENDED or self._at_cap():
                break
        self.tape.append({"type": "skip", "frame_start": frame_start, "frames": len(hashes), "frame_hashes": hashes})

    async def _decide(self, f: Facts) -> RunResult | None:
        """One decision: freeze, ask both, run 12 frames. Returns a result if a player is down."""
        d, n = self.d + 1, self.cfg.frames_per_decision
        png = self.emu.frame_png()
        shot = self.tape.write_screenshot(d, png)
        player_shot = self._player_screenshot(d, png)
        wall_asked = _wall_ms()
        self._show("asked", d, wall_asked, f.to_json())
        messages = {s: protocol.decide(d, self.spec.run_id, self.spec.run_no, s, self.seats[s].character,
                                       player_shot, f,
                                       self._partner_said(s),
                                       attempt=self.attempt, last_retained_decision=self.retained)
                    for s in SIDES}
        answers, down = await self._ask_both(messages)
        if down:  # a player went down while this decision was open: it is void (its frames never run)
            return self._down(d, down, answers)
        for s, a in answers.items():
            self.failures[s] = 0 if a.status == "ok" else self.failures[s] + 1
        self._show("answered", d, answers)

        applied = {s: _applied(a, n) for s, a in answers.items()}
        frame_start, hashes = self.emu.frame_count, []
        for i in range(n):
            hashes.append(self.emu.step(applied["P1"][i], applied["P2"][i]))
            await asyncio.sleep(0)
            if self.screen:
                holding = {s: set(applied[s][i]) for s in SIDES}
                self._show("frame", self.emu.frame_count, self.emu.frame_png(), i, holding)
            if read_facts(self.emu.ram()).phase != Phase.PLAYING or self._at_cap():
                break  # the game stopped taking input on this frame (stage clear, game over), or the frame cap is
                # reached: the rest never runs. Deaths stay PLAYING.
        applied = {s: b[: len(hashes)] for s, b in applied.items()}
        self.tape.write_state(d, self.emu.save_state())  # before the record, so a record never lacks its state
        record = {
            "type": "decision", "decision": d, "attempt": self.attempt, "stage": f.stage, "frame_start": frame_start,
            "facts": f.to_json(), "facts_after": read_facts(self.emu.ram()).to_json(),
            "screenshot": shot, "screenshot_sha1": hashlib.sha1(png).hexdigest(),
            "wall_asked": wall_asked, "answers": {s: _answer_record(a) for s, a in answers.items()}, "applied": applied,
            "frame_hashes": hashes, "wall_done": _wall_ms(),
        }
        self.tape.append(record)
        self._keep(record)
        self.d = d
        out = {s: f"{s} down: {self.failures[s]} failed answers in a row" for s in SIDES
               if self.failures[s] >= self.cfg.down_after_failures}
        if out:  # the failing decision stands; the match pauses after it (on resume, from the streaks if need be)
            await asyncio.sleep(0)
            out.update(await self._lost())
            return self._down(d, out)
        return None

    async def _ask_both(self, messages: dict[str, dict]) -> tuple[dict[str, Answer], dict[str, str]]:
        """Ask both players at once. Returns (answers, down): down names the players that went down while the decision
        was open, and is empty when it closed first.

        Each side's closing moment is when its reply line was received, or its deadline if no answer came in time.
        The decision closes at the later of the two. A side goes down at the moment its exit is seen, its stdout
        closes, a write to it fails or its error signal is received, all on the one monotonic clock. A down at or
        before the close voids the decision, and is acted on at once: the other side is not waited for. A down after
        the close leaves the decision standing; the run loop pauses after its frames."""
        tasks = {s: asyncio.create_task(self.players[s].ask(messages[s], self.cfg.answer_timeout_s)) for s in SIDES}
        watch = [asyncio.create_task(p.down_event.wait()) for p in self.players.values()]
        try:
            await asyncio.sleep(0)  # both asks dispatch before anything is judged
            while True:
                observed = time.monotonic()
                await asyncio.gather(*(p.caught_up(observed) for p in self.players.values()))
                for p in self.players.values():
                    p.sync()
                answers = {s: t.result() for s, t in tasks.items() if t.done()}
                if len(answers) == len(SIDES):
                    closing = max(self._closes_at(s, a, self._down_times(answers)) for s, a in answers.items())
                    await asyncio.gather(*(p.caught_up(closing) for p in self.players.values()))
                    for p in self.players.values():
                        p.sync()
                downs = self._down_times(answers)
                if downs:
                    cutoff = min(downs.values())
                    for s in SIDES:
                        if s not in answers and (a := await self._settle(s, tasks[s], cutoff)) is not None:
                            answers[s] = a
                    downs = self._down_times(answers)
                    if len(answers) == len(SIDES):
                        closed = max(self._closes_at(s, a, downs) for s, a in answers.items())
                        void = any(not a.delivered for a in answers.values()) or any(t <= closed for t in downs.values())
                    else:
                        void = True  # a side was still being waited for when the first down came
                    if not void:
                        return answers, {}  # every down came after the close: the decision stands
                    reasons = {}
                    for s in SIDES:
                        if s in downs:
                            a = answers.get(s)
                            why = a.error if a is not None and a.status == "down" and a.received is not None \
                                else await self.players[s].down_reason()
                            reasons[s] = f"{s} down: {why}"
                    return answers, reasons
                if len(answers) == len(SIDES):
                    return answers, {}
                await asyncio.wait([t for t in (*tasks.values(), *watch) if not t.done()],
                                   return_when=asyncio.FIRST_COMPLETED)
        finally:
            for t in (*tasks.values(), *watch):
                t.cancel()
            await asyncio.gather(*tasks.values(), *watch, return_exceptions=True)

    def _down_times(self, answers: dict[str, Answer]) -> dict[str, float]:
        """{side: the monotonic moment it went down} for the sides that are down: an error signal (at its receipt),
        or its process down (exit seen, stdout closed, write failed)."""
        out = {}
        for s in SIDES:
            a, p = answers.get(s), self.players[s]
            times = [p.down_at] if p.down_at is not None else []
            if a is not None and a.status == "down" and a.received is not None:
                times.append(a.received)
            if times:
                out[s] = min(times)
            elif a is not None and a.status == "down":
                out[s] = time.monotonic()
        return out

    def _closes_at(self, side: str, a: Answer, downs: dict[str, float]) -> float:
        """A side's closing moment: its reply line's receipt, or its deadline when it gave none in time."""
        if a.status == "down":
            down = downs.get(side, time.monotonic())
            if a.dispatched is not None:  # no reply by its deadline: it closed then, even if it went down later
                down = min(down, a.dispatched + self.cfg.answer_timeout_s)
            return down
        if a.received is not None:
            return a.received
        return a.dispatched + self.cfg.answer_timeout_s

    async def _settle(self, side: str, task: asyncio.Task, cutoff: float) -> Answer | None:
        """The other side's answer, if it already had one at cutoff (the first down): a reply line received by then,
        or a deadline passed by then. Otherwise None: it was still being waited for."""
        p = self.players[side]
        if not task.done():
            if p.deadline is not None and p.deadline <= cutoff:  # its time was up before the down: it is due now
                await asyncio.wait({task}, timeout=self.cfg.answer_timeout_s)
            else:
                await p.caught_up(cutoff)
                p.sync()
                for _ in range(5):  # a reply already handed over resolves within a few loop turns
                    if task.done():
                        break
                    await asyncio.sleep(0)
        if task.done() and not task.cancelled():
            return task.result()
        return None

    def _at_cap(self) -> bool:
        """This attempt has run MAX_RUN_FRAMES frames: no more run, and unless the run is over it is stuck."""
        return self.emu.frame_count - self.cap_from >= MAX_RUN_FRAMES

    def _reset_streaks(self, sides) -> None:
        for s in sides:
            if s in self.failures:
                self.failures[s] = 0

    def _player_screenshot(self, d: int, png: bytes) -> Path:
        """The copy of the screenshot the players are given: in a folder that holds only this run's screenshots,
        outside the tape (under the shots root when one is configured), so the path a player gets never leads into
        the tape (records.jsonl, logs/). Folders are 755 and files 644, owned by the referee's user: players can read
        them but not change them. The tape keeps its own copy in frames/; nothing reads this folder back."""
        folder = shots_dir(self.dir, self.cfg.shots_root)
        _make_readable_dirs(folder, self.cfg.shots_root)
        path = folder / f"{d:06d}.png"
        tmp = folder / f".{d:06d}.png.tmp"
        tmp.write_bytes(png)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)  # a player never sees a half-written file
        if not self._shots_verified and any(player_run_as(seat.spec, self.cfg) for seat in self.seats.values()):
            from referee.series import verify_player_shot

            verify_player_shot(self.cfg, path)
            self._shots_verified = True
        return path

    def _void_shots(self, after: int) -> None:
        """Delete every screenshot of voided decisions (numbers above after): the players' copies and the tape's."""
        for folder in (shots_dir(self.dir, self.cfg.shots_root), self.dir / "frames"):
            for p in folder.glob("*.png") if folder.is_dir() else ():
                if p.stem.isdigit() and int(p.stem) > after:
                    p.unlink()

    def _pid_file(self, side: str) -> Path:
        """Where a local player's process group is noted while it runs (operator-only, beside its log)."""
        return self.dir / "logs" / f"{side}.pid"

    def _cleanup(self, seat: Seat) -> list[str] | None:
        user = player_run_as(seat.spec, self.cfg)
        return run_as_cleanup(user) if user else None

    async def _lost(self) -> dict[str, str]:
        """The players whose process has gone (exit or closed stdout), as {side: reason}."""
        gone = [s for s, p in self.players.items() if not p.alive]
        return {s: f"{s} down: {await self.players[s].down_reason()}" for s in gone}

    def _down(self, d: int, down: dict[str, str], answers: dict[str, Answer] | None = None) -> RunResult:
        """Pause; the run will go on from the last completed decision (self.d). Every completed decision stands,
        failed answers included. d is the decision that found a player down before its frames ran (it is void, and so
        is its screenshot), or self.d when the down came after a completed decision. The pause record names the
        decision the run goes on from (at_decision): a resume starts the down side's failure count afresh there."""
        reason = "; ".join(down.values())
        self._void_shots(self.d)
        detail = {"decision": d, "at_decision": self.d}
        if answers is not None:
            detail["answers"] = {s: _answer_record(a) for s, a in answers.items()}
        return self._pause(reason, ",".join(s for s in SIDES if s in down), **detail)

    def _pause(self, reason: str, player: str | None, **detail) -> RunResult:
        self.tape.append({"type": "pause", "reason": reason, "player": player, **detail})
        return RunResult(self.spec.run_id, "paused", None, self.stage, self.d, reason, player)

    async def _finish(self, phase: Phase) -> RunResult:
        """Score the run, unless a player was lost after its last answer: then it is down like any other. Saving
        result.json is the scoring point: the run counts from then on (a resume finds it finished), and only then
        is run_over sent to the players."""
        await asyncio.sleep(SCORING_SETTLE_S)
        lost = await self._lost()
        if lost:
            return self._down(self.d, lost)
        outcome = phase.value  # "game_over" | "ending"
        result = RunResult(self.spec.run_id, "complete", outcome, self.stage, self.d, None, None)
        self.tape.write_result(asdict(result))  # the scoring point
        try:
            from replay.stats import write_report

            write_report(self.dir)
        except Exception:
            log.exception("report.json failed")  # never changes the run's result
        await asyncio.gather(*(p.notify(protocol.run_over(self.spec.run_id, outcome, self.stage))
                               for p in self.players.values()))
        self.tape.prune_states()
        return result

    def _show(self, method: str, *args) -> None:
        """Tell the screen, if there is one. A failing screen is logged and never changes the run."""
        if self.screen is None:
            return
        try:
            getattr(self.screen, method)(*args)
        except Exception:
            log.exception("screen.%s failed", method)
