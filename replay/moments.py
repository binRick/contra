"""The moments of a finished run worth a clip: python -m replay moments RUN_DIR writes RUN_DIR/moments.json.

Read from the tape's effective decisions with the same definitions as replay/stats.py. Facts in a decision record are the
state at the start of that decision, so an event is dated to the first decision whose facts show it.
The RAM map has no boss flag, so stage_clear stands in for boss_killed.
"""
import json
from pathlib import Path

from referee.tape import SIDES, TapeReader
from replay.stats import died

BEFORE, AFTER = 15, 25  # the window around an event, in decisions (about 3 s before, 5 s after)
BURST_MESSAGES, BURST_SPAN, BURST_SILENCE = 3, 10, 50
SCORE = {"life_stolen": 3, "death": 2, "stage_clear": 2, "game_over": 1, "weapon_pickup": 0, "chat_burst": 0}
CHAT_POINTS = 2


def _messages(decisions: list[dict], keys: dict) -> list[dict]:
    out = []
    for r in decisions:
        for s in SIDES:  # P1 first, as on the screen
            if t := (r["answers"].get(s) or {}).get("to_partner"):
                out.append({"decision": r["decision"], "side": s, "ai": keys[s], "text": t})
    return out


def _events(decisions: list[dict], msgs: list[dict], keys: dict) -> list[tuple[str, int, list[str], str]]:
    """(type, decision, players, tag) for every event; tag tells apart events of one type in one decision."""
    ev = []
    for i, r in enumerate(decisions):
        f, d, phase = r["facts"], r["decision"], r["facts"]["phase"]
        prev = decisions[i - 1] if i else None
        for s in SIDES:
            o = "P2" if s == "P1" else "P1"
            me, you = s.lower(), o.lower()
            if prev is None:
                continue
            pc, po, c, oc = prev["facts"][me], prev["facts"][you], f[me], f[you]
            if died(pc, c):
                ev.append(("death", d, [keys[s]], s))
            if c["lives"] > pc["lives"]:
                nxt = decisions[i + 1]["facts"][you]["lives"] if i + 1 < len(decisions) else oc["lives"]
                if oc["lives"] < po["lives"] or nxt < oc["lives"]:
                    ev.append(("life_stolen", d, [keys[s], keys[o]], s))
            if c["weapon"] != pc["weapon"] and c["weapon"] != "normal":
                ev.append(("weapon_pickup", d, [keys[s]], s))
        before = prev["facts"]["phase"] if prev else None
        if phase == "stage_clear" and before != "stage_clear":
            ev.append(("stage_clear", d, [keys["P1"], keys["P2"]], ""))
        if phase == "game_over" and before != "game_over":
            ev.append(("game_over", d, [keys["P1"], keys["P2"]], ""))
    first = decisions[0]["decision"] if decisions else 0
    last_talk = None
    for k, m in enumerate(msgs):
        d = m["decision"]
        silent = (d - last_talk - 1) if last_talk is not None else (d - first)
        if d != last_talk and silent >= BURST_SILENCE:
            burst = [x for x in msgs[k:] if x["decision"] < d + BURST_SPAN]
            if len(burst) >= BURST_MESSAGES:
                ev.append(("chat_burst", d, sorted({x["ai"] for x in burst}, key=list(keys.values()).index), ""))
        last_talk = d
    return ev


def find_moments(run_dir: Path) -> list[dict]:
    """Every moment, best Short first (score, then earliest), and written to RUN_DIR/moments.json."""
    reader = TapeReader(Path(run_dir))
    meta = reader.meta
    decisions = [r for r in reader.effective_records() if r["type"] == "decision"]
    keys = {s: meta["seats"][s]["player"] for s in SIDES}
    msgs = _messages(decisions, keys)
    stage_of = {r["decision"]: r["stage"] for r in decisions}
    lo, hi = (decisions[0]["decision"], decisions[-1]["decision"]) if decisions else (0, 0)
    moments = []
    for kind, d, players, tag in _events(decisions, msgs, keys):
        a, b = max(lo, d - BEFORE), min(hi, d + AFTER)
        chat = [m for m in msgs if a <= m["decision"] <= b]
        moments.append({"id": f"{kind}-{d}" + (f"-{tag.lower()}" if tag else ""), "type": kind, "decision": d,
                        "decision_from": a, "decision_to": b, "stage": stage_of[d], "players": players, "chat": chat,
                        "score": SCORE[kind] + CHAT_POINTS * len(chat)})
    moments.sort(key=lambda m: (-m["score"], m["decision"], m["id"]))
    (Path(run_dir) / "moments.json").write_text(json.dumps(moments, indent=1))
    return moments
