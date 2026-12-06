"""ScreenState v2: what the co-op broadcast screen draws, as a pure function of the referee's events.

No I/O and no clock reads: callers pass wall_ms, so a replay fed the same events gives the same states as the live run.

REAL TIME is per game: the wall time between consecutive asked() events, summed, leaving out the gap across a pause
and its resume (the first question after a resume adds nothing). Live and replay both use exactly this.
"""
import base64
import statistics
from dataclasses import dataclass

from referee.buttons import GAME_BUTTONS
from referee.player import Answer
from replay.stats import ahead, died, scored

SPARK_MAX = 36
PREVIOUS_MAX = 2
SIDES = ("P1", "P2")
COLORS = {"bill": "#4ea8ff", "lance": "#ff5a5a"}
LABELS = {"bill": "BILL", "lance": "LANCE"}
TAGLINE = "Every button pressed by an AI · they can talk to each other"
FALLBACK_COLOR = "#aaaaaa"


@dataclass(frozen=True)
class SeatInfo:
    ai: str
    model: str
    effort: str
    side: str  # "P1" or "P2"
    character: str


def _ordered(buttons) -> list[str]:
    return [b for b in GAME_BUTTONS if b in buttons]


class _Side:
    def __init__(self, seat: SeatInfo):
        self.seat = seat
        self.current: dict | None = None
        self.previous: list[dict] = []
        self.holding: list[str] = []
        self.plan: list[list[str]] = []
        self.plan_status = "pending"
        self.pending_since_ms: int | None = None
        self.spark: list[float] = []
        self.ok_seconds: list[float] = []
        self.total = self.late = self.broken = 0
        # Run stats, same definitions as replay/stats.py, fed one decision's facts at a time.
        self.deaths = self.kills = self.score = self.lead = self.playing = 0
        self.last_facts: dict | None = None

    def facts(self, me: dict, you: dict, stage: int, phase: str) -> None:
        if self.last_facts is not None:
            self.deaths += died(self.last_facts, me)
            self.kills += scored(self.last_facts, me)
        if phase == "playing":
            self.playing += 1
            self.lead += ahead(me, you, stage)
        self.score, self.last_facts = me["score"], me

    def run_stats(self) -> dict:
        return {"deaths": self.deaths, "score": self.score, "kills_est": self.kills,
                "lead_share": round(self.lead / self.playing, 4) if self.playing else None}

    def asked(self, wall_ms: int) -> None:
        self.pending_since_ms = wall_ms
        self.plan_status = "pending"  # the old plan stays until the new answer replaces it

    def answered(self, decision: int, a: Answer, n_frames: int) -> None:
        status = a.status if a.status in ("ok", "late") else "broken"
        if self.current is not None:
            self.previous = ([self.current] + self.previous)[:PREVIOUS_MAX]
        why = a.reply.why if status == "ok" and a.reply else ""
        self.current = {"decision": decision, "why": why, "seconds": a.seconds, "status": status}
        self.plan = [_ordered(f) for f in a.reply.frames] if status == "ok" else [[] for _ in range(n_frames)]
        self.plan_status = status
        self.pending_since_ms = None
        self.spark = (self.spark + [a.seconds])[-SPARK_MAX:]
        self.total += 1
        if status == "ok":
            self.ok_seconds.append(a.seconds)
        elif status == "late":
            self.late += 1
        else:
            self.broken += 1

    def panel(self) -> dict:
        s, ch = self.seat, self.seat.character
        return {
            "ai": s.ai, "model": s.model, "effort": s.effort, "side": s.side, "character": ch,
            "character_label": LABELS.get(ch.lower(), ch.upper()), "color": COLORS.get(ch.lower(), FALLBACK_COLOR),
            "current": dict(self.current) if self.current else None,
            "previous": [dict(p) for p in self.previous], "holding": list(self.holding),
            "plan": [list(f) for f in self.plan], "plan_status": self.plan_status,
            "pending_since_ms": self.pending_since_ms, "spark": list(self.spark),
            "stats": {"answered": len(self.ok_seconds), "total": self.total,
                      "median_s": statistics.median(self.ok_seconds) if self.ok_seconds else None,
                      "late": self.late, "broken": self.broken},
        }


def tape_real_time_ms(records: list[dict]) -> int:
    """REAL TIME, in ms, after the given effective tape records: what a ScreenModel fed them shows."""
    total, last = 0, None
    for r in records:
        if r["type"] == "resume":
            last = None
        elif r["type"] == "decision":
            if last is not None:
                total += max(0, r["wall_asked"] - last)
            last = r["wall_asked"]
    return total


class ScreenModel:
    """One game's worth of screen state. Implements the ScreenSink calls and nothing else."""

    def __init__(self, header_label: str, run_no: int, p1: SeatInfo, p2: SeatInfo, fps: float, mode: str,
                 *, real_time_ms: int = 0, frames_per_decision: int = 12):
        """real_time_ms: REAL TIME already played in this game before now (non-zero when a paused game resumes)."""
        self.header_label, self.run_no, self.fps, self.mode = header_label, run_no, fps, mode
        self.stage: int | None = None
        self.chat: list[dict] = []  # every to_partner message so far, newest last
        self._asked_ms = 0
        self.real_ms = real_time_ms
        self._last_asked_ms: int | None = None  # None: the next asked() starts a stretch of play
        self.n_frames = frames_per_decision
        self.sides = {"P1": _Side(p1), "P2": _Side(p2)}
        self.decision = 0
        self.frame_index: int | None = None
        self.first_n: int | None = None
        self.frame_n: int | None = None
        self.png: bytes | None = None

    def asked(self, decision: int, wall_ms: int, facts: dict | None = None) -> None:
        """facts: Facts.to_json() as the players were shown it (the run stats and the stage follow it)."""
        if self._last_asked_ms is not None:
            self.real_ms += max(0, wall_ms - self._last_asked_ms)
        self._last_asked_ms = wall_ms
        self.decision, self._asked_ms = decision, wall_ms
        for s in self.sides.values():
            s.asked(wall_ms)
        if facts is not None:
            self.stage = facts["stage"]
            self.sides["P1"].facts(facts["p1"], facts["p2"], facts["stage"], facts["phase"])
            self.sides["P2"].facts(facts["p2"], facts["p1"], facts["stage"], facts["phase"])

    def resumed(self) -> None:
        """The game went on after a pause: the gap until the next asked() is not REAL TIME."""
        self._last_asked_ms = None

    def answered(self, decision: int, answers: dict[str, Answer]) -> None:
        self.decision = decision
        for side in SIDES:  # P1's message first when both spoke in the same decision
            if (a := answers.get(side)) is None:
                continue
            self.sides[side].answered(decision, a, self.n_frames)
            if a.status == "ok" and a.reply and a.reply.to_partner:
                self.chat.append({"decision": decision, "side": side, "ai": self.sides[side].seat.ai,
                                  "text": a.reply.to_partner, "wall_ms": self._asked_ms + round(a.seconds * 1000)})

    def frame(self, n: int, png: bytes, frame_index: int | None, holding: dict[str, set]) -> None:
        if self.first_n is None:
            self.first_n = n
        self.frame_n, self.png, self.frame_index = n, png, frame_index
        for side, s in self.sides.items():
            s.holding = _ordered(holding.get(side, ()))

    def skipped(self, n: int, png: bytes) -> None:
        self.frame(n, png, None, {})

    def state(self) -> dict:
        fight = 0.0 if self.first_n is None else (self.frame_n - self.first_n) / self.fps
        real = self.real_ms / 1000
        src = "" if self.png is None else "data:image/png;base64," + base64.b64encode(self.png).decode()
        return {
            "v": 2, "mode": self.mode, "tagline": TAGLINE, "stage": self.stage,
            "header": {"label": self.header_label, "run": self.run_no, "stage": self.stage,
                       "fight_time_s": round(fight, 3), "real_time_s": round(real, 3)},
            "frame": {"n": self.frame_n, "src": src},
            "tape": {"decision": self.decision, "decisions_total": None, "frame_index": self.frame_index},
            "panels": {"left": self.sides["P1"].panel(), "right": self.sides["P2"].panel()},
            "chat": [dict(m) for m in self.chat],
            "stats": {s: self.sides[s].run_stats() for s in SIDES},
        }
