from referee.chat import partner_said


def decision(d: int, p1: str | None = "", p2: str | None = "") -> dict:
    return {"type": "decision", "decision": d, "frame_hashes": ["x"],
            "answers": {"P1": {"status": "ok", "to_partner": p1}, "P2": {"status": "ok", "to_partner": p2}}}


def test_only_the_other_side_s_messages_oldest_first():
    records = [decision(1, p1="Go right.", p2="Cover me."), decision(2, p1="On it.")]
    assert partner_said(records, "P2", 3, 5) == [{"decision": 1, "text": "Go right."}, {"decision": 2, "text": "On it."}]
    assert partner_said(records, "P1", 3, 5) == [{"decision": 1, "text": "Cover me."}]


def test_skips_empty_and_missing_messages():
    records = [decision(1, p1=""), decision(2, p1=None), {"type": "skip", "frames": 3}, decision(3, p1="Jump.")]
    assert partner_said(records, "P2", 4, 5) == [{"decision": 3, "text": "Jump."}]


def test_honours_the_limit():
    records = [decision(d, p1=f"m{d}") for d in range(1, 9)]
    assert [m["decision"] for m in partner_said(records, "P2", 9, 3)] == [6, 7, 8]
    assert partner_said(records, "P2", 9, 0) == []


def test_nothing_from_the_decision_asked_or_later():
    records = [decision(d, p1=f"m{d}") for d in range(1, 6)]
    assert [m["decision"] for m in partner_said(records, "P2", 3, 5)] == [1, 2]
    assert partner_said(records, "P2", 1, 5) == []


def test_voided_decisions_are_ignored():
    """A rollback to decision 2 voids the old decisions 3 and 4; the 3 asked again stands."""
    records = [decision(1, p1="a"), decision(2, p1="b"), decision(3, p1="void 3"), decision(4, p1="void 4"),
               {"type": "pause", "reason": "x"}, {"type": "rollback", "to_decision": 2, "reason": "resume"},
               decision(3, p1="c")]
    assert [m["text"] for m in partner_said(records, "P2", 5, 5)] == ["a", "b", "c"]
