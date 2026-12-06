"""Messages the referee sends to a player process (one JSON object per line)."""
from pathlib import Path
from typing import Literal

from referee.buttons import GAME_BUTTONS
from referee.config import Config
from referee.facts import Facts


def hello(player: str, side: str, character: str, cfg: Config) -> dict:
    return {
        "type": "hello",
        "player": player,
        "side": side,
        "character": character,
        "buttons": list(GAME_BUTTONS),
        "frames_per_decision": cfg.frames_per_decision,
        "answer_timeout_s": cfg.answer_timeout_s,
        "why_max_chars": cfg.why_max_chars,
        "to_partner_max_chars": cfg.to_partner_max_chars,
    }


def decide(decision: int, run_id: str, run_no: int, side: str, character: str, screenshot: Path, facts: Facts,
           partner_said: list[dict], *, attempt: int = 1, last_retained_decision: int = 0) -> dict:
    """attempt: 1, plus one for each resume of this run. last_retained_decision: the decision the attempt went on
    from; decisions numbered above it in earlier attempts were asked but never completed, and are void.
    partner_said: the partner's recent to_partner messages, oldest first (chat.partner_said)."""
    return {
        "type": "decide",
        "decision": decision,
        "attempt": attempt,
        "last_retained_decision": last_retained_decision,
        "run_id": run_id,
        "run": run_no,
        "side": side,
        "character": character,
        "screenshot": str(Path(screenshot).absolute()),
        "facts": facts.to_json(),
        "partner_said": partner_said,
    }


def run_over(run_id: str, outcome: Literal["game_over", "ending"], stage: int) -> dict:
    return {"type": "run_over", "run_id": run_id, "outcome": outcome, "stage": stage}


def bye() -> dict:
    return {"type": "bye"}
