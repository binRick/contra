"""Partner chat: what each player said to the other (to_partner), as the next decisions show it."""
from referee.tape import effective


def said(record: dict, side: str) -> str | None:
    """What side said to its partner in a decision record: its non-empty to_partner, or None."""
    return ((record.get("answers") or {}).get(side) or {}).get("to_partner") or None


def partner_said(records: list[dict], side: str, before_decision: int, limit: int) -> list[dict]:
    """[{"decision": d, "text": t}, ...] oldest first: the other side's non-empty to_partner from the effective
    decision records (voided ones dropped) numbered below before_decision, the last limit of them."""
    other = "P2" if side == "P1" else "P1"
    out = []
    for r in effective(records):
        if r["type"] != "decision" or r["decision"] >= before_decision:
            continue
        text = said(r, other)
        if text:
            out.append({"decision": r["decision"], "text": text})
    return out[-limit:] if limit > 0 else []
