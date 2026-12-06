"""Per-AI stats for a finished run: python -m replay stats RUN_DIR writes RUN_DIR/report.json.

Everything is read from the tape's effective (non-voided) records. Players are keyed by the AI in the seat
(meta.json seats), never by P1/P2, so a series that swaps seats still adds up per AI. Facts in a decision record are
the ones the players saw when asked, i.e. the state at the start of the decision.

Events within a decision block use its post-block facts, including the final shortened block. Older tapes
without post-block facts count transitions at the later decision. Events land in the decision's stage. A death (died()) is an alive commando going to dying, respawning or out,
or a protected respawning commando going to dying or out. "down" counts the pause records naming the AI's seat (a player down after too many failed
answers in a row, or lost); they are read from the raw tape, since a resume voids them. Continues are not applicable:
a run ends at its first game over, so no run ever uses one.
"""
import json
import re
from pathlib import Path
from statistics import mean, median

from referee.tape import SIDES, TapeReader

VERTICAL_STAGES = frozenset({3})  # the waterfall: progress is up the screen
LEAD_PX = 16
THINK_BINS = 10
THINK_BIN_S = 2.0  # 10 bins over 0-20 s; slower answers land in the last bin
APOLOGIES = ("sorry", "my bad", "oops")
BLAME = ("you died", "your fault", "why did you")
# The RAM map has no boss flag, so pressure is lives == 0 only.


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower())


def _has_phrase(text: str, phrases) -> bool:
    low = text.lower()
    return any(p in low for p in phrases)


def _percentile(xs: list[float], q: float) -> float | None:
    """Nearest-rank percentile (no interpolation): the value at index int(q * n) of the sorted list."""
    if not xs:
        return None
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


def _median(xs):
    return round(median(xs), 3) if xs else None


def _think(xs: list[float]) -> dict:
    hist = [0] * THINK_BINS
    for x in xs:
        hist[min(THINK_BINS - 1, int(x // THINK_BIN_S))] += 1
    return {"median": _median(xs), "p90": _percentile(xs, 0.9), "max": max(xs) if xs else None, "hist": hist}


def died(prev: dict, cur: dict) -> bool:
    """A new death, including a pit death during protection; dying-to-drop-in adds no death."""
    return (prev["state"] == "alive" and cur["state"] in ("dying", "respawning", "out")
            or prev["state"] == "respawning" and cur["state"] in ("dying", "out"))


def scored(prev: dict, cur: dict) -> bool:
    """The score went up between two decisions: counted as one kill (kills_est)."""
    return cur["score"] > prev["score"]


def stole(decisions: list[dict], i: int, me: str, you: str) -> bool:
    """An out commando rejoined while the partner spent a spare, then or by the next decision.

    The stolen life becomes the current life: the recipient's spare counter stays zero.
    """
    pc, po = decisions[i - 1]["facts"][me], decisions[i - 1]["facts"][you]
    c, o = decisions[i]["facts"][me], decisions[i]["facts"][you]
    if pc["state"] != "out" or c["state"] == "out":
        return False
    nxt = decisions[i + 1]["facts"][you]["lives"] if i + 1 < len(decisions) else o["lives"]
    return o["lives"] < po["lives"] or nxt < o["lives"]


def ahead(c: dict, o: dict, stage: int) -> bool:
    """c leads o by LEAD_PX or more along the stage's direction of progress, both alive (lead_share counts these)."""
    if c["state"] != "alive" or o["state"] != "alive":
        return False
    if stage in VERTICAL_STAGES:
        return c["y"] is not None and o["y"] is not None and o["y"] - c["y"] >= LEAD_PX
    return c["x"] is not None and o["x"] is not None and c["x"] - o["x"] >= LEAD_PX


def _dirs(frame: list[str]) -> tuple:
    return tuple(b for b in ("up", "down", "left", "right") if b in frame)


def _talk(msgs: list[tuple[int, str]], partner_msgs: list[tuple[int, str]], partner_ai: str, whys: list[str]) -> dict:
    partner_ai = partner_ai.lower()
    t = {"messages": len(msgs), "sentences": 0, "words": 0, "questions": 0, "addresses_partner": 0, "mentions_partner_words": 0,
         "apologies": 0, "blame": 0, "why_words_mean": round(mean(len(_words(w)) for w in whys), 2) if whys else None}
    for d, text in msgs:
        ws = _words(text)
        t["words"] += len(ws)
        t["sentences"] += sum(1 for s in re.split(r"[.!?]+", text) if s.strip())
        t["questions"] += "?" in text
        t["addresses_partner"] += bool(partner_ai in text.lower() or "you" in ws or "your" in ws)
        t["apologies"] += _has_phrase(text, APOLOGIES)
        t["blame"] += _has_phrase(text, BLAME)
        prev = [m for pd, m in partner_msgs if pd < d]
        if prev:
            long = {w for w in _words(prev[-1]) if len(w) >= 4}
            t["mentions_partner_words"] += bool(long & {w for w in ws if len(w) >= 4})
    return t


def _player_stats(side: str, decisions: list[dict], fps: float, fpd: int, game_s: float, final: bool,
                  outcome: str | None, lo: int = 0, hi: int | None = None) -> dict:
    """Stats over decisions[lo:hi]; the decision before lo still serves as the previous one for its events."""
    hi = len(decisions) if hi is None else hi
    other = "P2" if side == "P1" else "P1"
    me, you = side.lower(), other.lower()
    deaths, weapons, pickups = [], {}, 0
    kills = lead = playing = stolen = 0
    think, pressure, quiet, whys = [], [], [], []
    late = broken = 0
    broken_reasons: dict[str, int] = {}
    frames = {"fire": 0, "jump": 0, "forward": 0, "back": 0, "crouch": 0, "idle": 0}
    total_frames = ok_replies = repeats = changes = 0
    prev_plan = None
    prev = decisions[lo - 1] if lo > 0 else None
    msgs, pmsgs = [], []
    for i in range(lo, hi):
        r = decisions[i]
        f = r["facts"]
        c, o, stage = f[me], f[you], r["stage"]
        transitions = []
        if prev is not None:
            before = prev.get("facts_after", prev["facts"])[me]
            transitions.append((before, c))
            if "facts_after" not in prev:
                stolen += stole(decisions, i, me, you)
        after = r.get("facts_after")
        if after is not None:
            transitions.append((c, after[me]))
            stolen += stole([{"facts": f}, {"facts": after}], 1, me, you)
        for before, after_commando in transitions:
            if died(before, after_commando):
                deaths.append({"decision": r["decision"], "stage": stage, "scroll": f["scroll"]})
            if scored(before, after_commando):
                kills += 1
            if after_commando["weapon"] != before["weapon"] and after_commando["weapon"] != "normal":
                pickups += 1
        played = len(r["frame_hashes"]) if "frame_hashes" in r else fpd
        weapons[c["weapon"]] = round(weapons.get(c["weapon"], 0) + played / fps, 3)
        if f["phase"] == "playing":
            playing += 1
            lead += ahead(c, o, stage)
        ans = r["answers"].get(side) or {}
        status = ans.get("status")
        if status in ("ok", "late") and ans.get("seconds") is not None:
            think.append(ans["seconds"])
            (pressure if c["lives"] == 0 else quiet).append(ans["seconds"])
        late += status == "late"
        if status == "broken":
            broken += 1
            reason = ans.get("reason") or ""
            broken_reasons[reason] = broken_reasons.get(reason, 0) + 1
        if status == "ok":
            ok_replies += 1
            if ans.get("why"):
                whys.append(ans["why"])
            plan = (r.get("applied") or {}).get(side) or []
            repeats += plan == prev_plan
            prev_plan = plan
            changes += sum(_dirs(a) != _dirs(b) for a, b in zip(plan, plan[1:]))
        fwd, back = ("up", "down") if stage in VERTICAL_STAGES else ("right", "left")
        for fr in (r.get("applied") or {}).get(side) or []:
            total_frames += 1
            frames["fire"] += "fire" in fr
            frames["jump"] += "jump" in fr
            frames["forward"] += fwd in fr
            frames["back"] += back in fr
            frames["crouch"] += stage not in VERTICAL_STAGES and "down" in fr
            frames["idle"] += not fr
        if t := ans.get("to_partner"):
            msgs.append((r["decision"], t))
        if t := (r["answers"].get(other) or {}).get("to_partner"):
            pmsgs.append((r["decision"], t))
        prev = r
    if final and outcome == "game_over" and hi > lo:
        last = decisions[hi - 1]
        if "facts_after" not in last and last["facts"][me]["state"] == "alive" and last["facts"][me]["lives"] == 0:
            # the killing blow lands during the last decision, after the facts it recorded
            deaths.append({"decision": last["decision"], "stage": last["stage"], "scroll": last["facts"]["scroll"]})
    return {
        "deaths": deaths, "score": decisions[hi - 1].get("facts_after", decisions[hi - 1]["facts"])[me]["score"] if hi > lo else 0, "kills_est": kills,
        "lives_stolen": stolen, "weapons": weapons, "pickups": pickups,
        "lead_share": round(lead / playing, 4) if playing else None, "think": _think(think),
        "think_under_pressure": {"median": _median(pressure)}, "think_quiet": {"median": _median(quiet)},
        "decisions_answered": ok_replies, "late": late, "broken": broken, "broken_reasons": broken_reasons,
        "replies_per_game_minute": round(ok_replies / (game_s / 60), 3) if game_s else None,
        "buttons": {k: round(v / total_frames, 4) if total_frames else None for k, v in frames.items()},
        "plan_repeat_share": round(repeats / ok_replies, 4) if ok_replies else None,
        "plan_direction_changes_per_block": round(changes / ok_replies, 3) if ok_replies else None,
        "_msgs": msgs, "_whys": whys,
    }


def _players(decisions: list[dict], keys: dict, meta: dict, game_s: float, final: bool, outcome,
             lo: int = 0, hi: int | None = None, pauses: list[dict] | None = None) -> dict:
    fps, fpd = meta.get("fps") or 60.0, meta.get("frames_per_decision") or 12
    raw = {s: _player_stats(s, decisions, fps, fpd, game_s, final, outcome, lo, hi) for s in SIDES}
    if pauses is not None:
        for s in SIDES:
            reasons: dict[str, int] = {}
            for p in pauses:
                if s in (p.get("player") or "").split(","):
                    reasons[p.get("reason") or ""] = reasons.get(p.get("reason") or "", 0) + 1
            raw[s]["down"], raw[s]["down_reasons"] = sum(reasons.values()), reasons
    msgs = {s: raw[s].pop("_msgs") for s in SIDES}
    out = {}
    for s in SIDES:
        o = "P2" if s == "P1" else "P1"
        st = raw[s]
        st["talk"] = _talk(msgs[s], msgs[o], keys[o], st.pop("_whys"))
        out[keys[s]] = {"seat": s, "character": meta["seats"][s].get("character"), **st}
    return out


def build_report(run_dir: Path) -> dict:
    reader = TapeReader(Path(run_dir))
    meta, result = reader.meta, reader.result()
    recs = reader.effective_records()
    decisions = [r for r in recs if r["type"] == "decision"]
    fps = meta.get("fps") or 60.0
    keys = {s: meta["seats"][s]["player"] for s in SIDES}
    if keys["P1"] == keys["P2"]:
        keys = {s: f"{keys[s]}#{s}" for s in SIDES}
    outcome = result.get("outcome") if result else None

    def secs(rs):
        return sum(len(r.get("frame_hashes") or []) for r in rs) / fps

    game_s = secs(recs)
    stages = []
    i = 0
    while i < len(decisions):  # runs of decisions in one stage, in tape order
        j = i
        while j < len(decisions) and decisions[j]["stage"] == decisions[i]["stage"]:
            j += 1
        sub_s = secs(decisions[i:j])
        stages.append({"stage": decisions[i]["stage"], "game_seconds": round(sub_s, 3),
                       "players": _players(decisions, keys, meta, sub_s, j == len(decisions), outcome, i, j)})
        i = j
    pauses = [r for r in reader._raw_records() if r["type"] == "pause" and r.get("player")]
    return {
        "run_id": meta.get("run_id"), "outcome": outcome,
        "stage_reached": result["stage"] if result else (decisions[-1]["stage"] if decisions else None),
        "decisions": len(decisions), "game_seconds": round(game_s, 3),
        "real_seconds": round(sum(r["wall_done"] - r["wall_asked"] for r in decisions
                                  if "wall_done" in r and "wall_asked" in r) / 1000, 3),
        "players": _players(decisions, keys, meta, game_s, True, outcome, pauses=pauses), "stages": stages,
    }


def write_report(run_dir: Path) -> Path:
    path = Path(run_dir) / "report.json"
    path.write_text(json.dumps(build_report(run_dir), indent=1))
    return path
