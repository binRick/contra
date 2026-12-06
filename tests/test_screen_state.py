import json

from referee.buttons import Reply
from referee.player import Answer
from referee.screen_state import ScreenModel, SeatInfo, tape_real_time_ms
from tests.test_stats import ans, cmd, dec, rep

PNG = b"\x89PNG fake"


def ok(why, seconds, frames=None, to_partner=""):
    frames = frames or [frozenset({"down", "jump"})] * 12
    return Answer("ok", Reply(1, tuple(frames), why, to_partner), "{}", None, seconds)


def late():
    return Answer("late", None, None, "late", 20.0)


def broken():
    return Answer("broken", None, "x", "shape", 1.0)


def model(p1_char="bill", p2_char="lance", **kw):
    return ScreenModel("SERIES · RUN 2 OF 3", 2,
                       SeatInfo("CLAUDE", "claude-opus-5-5", "low", "P1", p1_char),
                       SeatInfo("CHATGPT", "gpt-6.2-astra", "low", "P2", p2_char), 60.0, "live", **kw)


def ask_answer(m, d, a1, a2, wall=1000):
    m.asked(d, wall)
    m.answered(d, {"P1": a1, "P2": a2})


def panels(m):
    s = m.state()
    return s["panels"]["left"], s["panels"]["right"]


def test_answered_rotates_and_stats():
    m = model()
    ask_answer(m, 1, ok("A.", 1.5), ok("B.", 4.0))
    ask_answer(m, 2, ok("C.", 1.0), late())
    L, R = panels(m)
    assert L["current"]["why"] == "C." and L["previous"][0]["why"] == "A."
    assert R["current"]["status"] == "late"
    assert R["stats"] == {"answered": 1, "total": 2, "median_s": 4.0, "late": 1, "broken": 0}


def test_previous_keeps_two_newest_first():
    m = model()
    for d in range(1, 5):
        ask_answer(m, d, ok(f"s{d}.", 1.0), ok("x.", 1.0))
    L, _ = panels(m)
    assert [p["why"] for p in L["previous"]] == ["s3.", "s2."]


def test_colours_follow_character():
    assert panels(model(p1_char="lance", p2_char="bill"))[0]["color"] == "#ff5a5a"
    L, R = panels(model())
    assert (L["color"], R["color"]) == ("#4ea8ff", "#ff5a5a")
    assert (L["character_label"], R["character_label"]) == ("BILL", "LANCE")
    assert panels(model(p1_char="Bill"))[0]["color"] == "#4ea8ff"


def test_spark_caps_at_36_oldest_first():
    m = model()
    for d in range(1, 50):
        ask_answer(m, d, ok("a.", float(d)), ok("b.", 1.0))
    L, _ = panels(m)
    assert len(L["spark"]) == 36 and L["spark"][0] == 14.0 and L["spark"][-1] == 49.0


def test_asked_sets_pending_and_answered_clears_it():
    m = model()
    m.asked(1, 5000)
    L, R = panels(m)
    assert L["pending_since_ms"] == R["pending_since_ms"] == 5000 and L["plan_status"] == "pending"
    m.answered(1, {"P1": ok("A.", 1.0), "P2": broken()})
    L, R = panels(m)
    assert L["pending_since_ms"] is None and L["plan_status"] == "ok" and R["plan_status"] == "broken"
    assert L["plan"] == [["down", "jump"]] * 12 and R["plan"] == [[]] * 12
    assert R["stats"]["broken"] == 1


def test_asked_without_answered_leaves_thinking_up():
    m = model()
    ask_answer(m, 1, ok("A.", 1.0), ok("B.", 1.0))
    m.asked(2, 9000)
    L, _ = panels(m)
    assert L["pending_since_ms"] == 9000 and L["current"]["why"] == "A."


def test_frames_holding_and_times():
    m = model()
    m.skipped(100, PNG)
    m.asked(1, 2000)
    m.asked(2, 5500)
    m.frame(220, PNG, 3, {"P1": {"jump", "down"}, "P2": set()})
    s = m.state()
    assert s["frame"]["n"] == 220 and s["frame"]["src"].startswith("data:image/png;base64,")
    assert s["tape"] == {"decision": 2, "decisions_total": None, "frame_index": 3}
    assert s["header"]["fight_time_s"] == 2.0 and s["header"]["real_time_s"] == 3.5
    assert s["panels"]["left"]["holding"] == ["down", "jump"] and s["panels"]["right"]["holding"] == []
    m.skipped(221, PNG)
    assert m.state()["tape"]["frame_index"] is None and m.state()["panels"]["left"]["holding"] == []


def test_real_time_seed_and_pure_json():
    m = model(real_time_ms=4000)
    m.asked(1, 90000)  # the first question of a (resumed) stretch adds nothing
    assert m.state()["header"]["real_time_s"] == 4.0
    m.asked(2, 91500)
    assert m.state()["header"]["real_time_s"] == 5.5
    assert m.state()["header"]["run"] == 2 and "games_won" not in m.state()["panels"]["left"]
    json.dumps(m.state())


def test_real_time_leaves_out_the_pause():
    """REAL TIME sums the gaps between questions; the gap across a pause and its resume is not counted."""
    m = model()
    for d, wall in [(1, 1000), (2, 3000), (3, 6000)]:
        ask_answer(m, d, ok("A.", 1.0), ok("B.", 1.0), wall)
    assert m.state()["header"]["real_time_s"] == 5.0
    m.resumed()
    m.asked(4, 3_600_000)  # an hour later
    assert m.state()["header"]["real_time_s"] == 5.0
    m.asked(5, 3_602_000)
    assert m.state()["header"]["real_time_s"] == 7.0


def test_tape_real_time_matches_the_model():
    recs = [{"type": "decision", "wall_asked": 1000}, {"type": "skip"}, {"type": "decision", "wall_asked": 3000},
            {"type": "resume", "wall": 50000}, {"type": "decision", "wall_asked": 60000},
            {"type": "decision", "wall_asked": 64000}]
    m = model()
    for r in recs:
        if r["type"] == "resume":
            m.resumed()
        elif r["type"] == "decision":
            m.asked(1, r["wall_asked"])
    assert tape_real_time_ms(recs) == m.real_ms == 6000 and tape_real_time_ms([]) == 0


def facts(n=1, **kw):
    return dec(n, **kw)["facts"]


def test_tagline_header_and_v2():
    m = model()
    m.asked(1, 1000, facts(stage=3))
    s = m.state()
    assert s["v"] == 2 and s["tagline"] == "Every button pressed by an AI · they can talk to each other"
    assert s["header"]["run"] == 2 and s["header"]["stage"] == s["stage"] == 3 and "score" not in s["header"]


def test_why_shown_as_current_line():
    m = model()
    ask_answer(m, 1, ok("Clear the turret first.", 1.0, to_partner="Cover me"), ok("Jumping the gap.", 2.0))
    L, R = panels(m)
    assert L["current"]["why"] == "Clear the turret first." and R["current"]["why"] == "Jumping the gap."
    assert "say" not in L["current"]


def test_why_not_in_chat():
    m = model()
    m.asked(1, 10_000)
    m.answered(1, {"P1": ok("secret plan", 1.5, to_partner="Go left, I've got the top"), "P2": ok("my why", 2.0)})
    m.asked(2, 20_000)
    m.answered(2, {"P1": late(), "P2": ok("also why", 0.25, to_partner="On it")})
    chat = m.state()["chat"]
    assert chat == [
        {"decision": 1, "side": "P1", "ai": "CLAUDE", "text": "Go left, I've got the top", "wall_ms": 11_500},
        {"decision": 2, "side": "P2", "ai": "CHATGPT", "text": "On it", "wall_ms": 20_250},
    ]
    assert not any(w in json.dumps(chat) for w in ("secret plan", "my why", "also why"))


def test_chat_keeps_every_message_p1_first():
    m = model()
    for d in range(1, 31):
        ask_answer(m, d, ok("w", 1.0, to_partner=f"a{d}"), ok("w", 1.0, to_partner=f"b{d}"))
    texts = [c["text"] for c in m.state()["chat"]]
    assert len(texts) == 60 and texts[:2] == ["a1", "b1"] and texts[-1] == "b30"


def test_stats_match_the_report(tmp_path):
    """Fed decision by decision, the screen's run stats equal replay.stats on the same tape."""
    records = [
        dec(1, p1=cmd(x=100), p2=cmd(x=150)),
        dec(2, p1=cmd(x=100, score=5), p2=cmd(x=150)),
        dec(3, p1=cmd(state="dying", score=7), p2=cmd(x=90)),
        dec(4, p1=cmd(state="respawning", lives=1, score=7), p2=cmd(x=200, score=3), phase="playing"),
        dec(5, p1=cmd(lives=1, score=7, x=300), p2=cmd(x=200, score=3), phase="stage_clear"),
    ]
    m = model()
    for r in records:
        m.asked(r["decision"], r["wall_asked"], r["facts"])
    report = rep(tmp_path, records, result=False)["players"]
    got = m.state()["stats"]
    for side, ai in (("P1", "claude"), ("P2", "chatgpt")):
        want = report[ai]
        assert got[side] == {"deaths": len(want["deaths"]), "score": want["score"], "kills_est": want["kills_est"],
                             "lead_share": want["lead_share"]}
    assert got["P1"]["deaths"] == 1 and got["P1"]["kills_est"] == 2 and got["P2"]["lead_share"] == 0.5


def test_stats_before_any_facts():
    assert model().state()["stats"] == {s: {"deaths": 0, "score": 0, "kills_est": 0, "lead_share": None}
                                        for s in ("P1", "P2")}
