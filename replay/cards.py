"""Card states: the full-screen title, stage-clear, end and caption cards a video shows between game frames.

Every card carries the screen's tagline, as every layout does. Each is a plain dict drawn by screen/cards.mjs in the screen's visual style. Cards are silent: replay/video.py writes
each one as a still for its duration with matching silence in the audio.
"""
from referee.screen_state import COLORS, FALLBACK_COLOR, LABELS, TAGLINE
from referee.tape import SIDES

TITLE_S, STAGE_S, END_S, CAPTION_S = 3.0, 3.0, 6.0, 1.5


def _players(meta: dict) -> list[dict]:
    out = []
    for s in SIDES:
        seat = meta["seats"][s]
        ch = (seat.get("character") or "").lower()
        out.append({"ai": seat["player"], "side": s, "model": seat.get("model") or "", "effort": seat.get("effort") or "",
                    "character_label": LABELS.get(ch, ch.upper()), "color": COLORS.get(ch, FALLBACK_COLOR)})
    return out


def _lead(x) -> str:
    return "—" if x is None else f"{round(x * 100)}%"


def _think(x) -> str:
    return "—" if x is None else f"{x:.2f} s"


def _rows(st: dict | None) -> list[list[str]]:
    st = st or {}
    return [["Deaths", str(len(st.get("deaths") or []))], ["Score", str(st.get("score", 0))],
            ["Kills", str(st.get("kills_est", 0))], ["Lead", _lead(st.get("lead_share"))],
            ["Lives stolen", str(st.get("lives_stolen", 0))], ["Messages", str((st.get("talk") or {}).get("messages", 0))],
            ["Median think", _think((st.get("think") or {}).get("median"))]]


def _with_rows(meta: dict, stats: dict) -> list[dict]:
    """The report's players are keyed by AI (with #P1/#P2 when one AI holds both seats)."""
    out = []
    for p in _players(meta):
        st = stats.get(p["ai"]) or stats.get(f"{p['ai']}#{p['side']}")
        out.append({**p, "rows": _rows(st)})
    return out


def title_card(meta: dict) -> dict:
    return {"kind": "title", "label": meta.get("header_label") or "", "tagline": TAGLINE,
            "players": _players(meta)}


def stage_clear_card(meta: dict, stage: int, report: dict) -> dict:
    st = next((s["players"] for s in report.get("stages") or [] if s["stage"] == stage), {})
    return {"kind": "stage_clear", "stage": stage, "tagline": TAGLINE, "players": _with_rows(meta, st)}


def end_card(meta: dict, report: dict) -> dict:
    return {"kind": "end", "outcome": report.get("outcome"), "stage_reached": report.get("stage_reached"), "tagline": TAGLINE,
            "players": _with_rows(meta, report.get("players") or {})}


def caption_card(meta: dict, moment_type: str) -> dict:
    return {"kind": "caption", "text": moment_type.replace("_", " ").upper(), "tagline": TAGLINE, "players": _players(meta)}
