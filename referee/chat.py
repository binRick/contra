"""Partner chat: what each player said to the other (to_partner), as the next decisions show it."""
from referee.tape import effective


def partner_said(records: list[dict], side: str, before_decision: int, limit: int) -> list[dict]:
    """[{"decision": d, "text": t}, ...] oldest first: the other side's non-empty to_partner from the effective
    decision records (voided ones dropped) numbered below before_decision, the last limit of them."""
    other = "P2" if side == "P1" else "P1"
    said = []
    for r in effective(records):
        if r["type"] != "decision" or r["decision"] >= before_decision:
            continue
        text = ((r.get("answers") or {}).get(other) or {}).get("to_partner")
        if text:
            said.append({"decision": r["decision"], "text": text})
    return said[-limit:] if limit > 0 else []
