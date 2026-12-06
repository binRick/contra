"""replay.moments on hand-built tapes."""
import json

from replay.moments import find_moments
from tests.test_stats import ans, cmd, dec, tape


def quiet(n, last, **kw):
    return [dec(i, **kw) for i in range(n, last + 1)]


def test_death_gives_one_death_moment_with_clamped_window(tmp_path):
    recs = quiet(1, 4) + [dec(5, p1=cmd(state="dying"))] + quiet(6, 40)
    ms = find_moments(tape(tmp_path, recs))
    assert len(ms) == 1
    m = ms[0]
    assert m["type"] == "death" and m["players"] == ["claude"] and m["stage"] == 1
    assert (m["decision_from"], m["decision_to"]) == (1, 30)  # 15 before is clamped to the first decision
    assert m["score"] == 2 and m["chat"] == []
    assert json.loads((tmp_path / "moments.json").read_text()) == ms


def test_window_clamped_at_the_end(tmp_path):
    recs = quiet(1, 29) + [dec(30, p2=cmd(state="dying"))] + quiet(31, 35)
    (m,) = find_moments(tape(tmp_path, recs))
    assert (m["decision_from"], m["decision_to"]) == (15, 35) and m["players"] == ["chatgpt"]


def test_life_stolen_ranks_above_a_lone_death(tmp_path):
    out = dict(lives=0, state="out")
    recs = (quiet(1, 10) + [dec(11, p1=cmd(state="dying"))] + quiet(12, 80, p2=cmd(**out))  # P2 is out from 12, then takes one of P1's lives
            + [dec(81, p1=cmd(lives=1), p2=cmd(lives=0, state="respawning"))] + quiet(82, 90, p1=cmd(lives=1), p2=cmd(lives=0)))
    ms = find_moments(tape(tmp_path, recs))
    types = [m["type"] for m in ms]
    assert "life_stolen" in types and types.index("life_stolen") < types.index("death")
    steal = next(m for m in ms if m["type"] == "life_stolen")
    assert steal["players"] == ["chatgpt", "claude"] and steal["score"] == 3


def test_chat_burst_after_silence(tmp_path):
    talk = lambda t: ans(to_partner=t)
    recs = (quiet(1, 59) + [dec(60, a1=talk("go"))] + quiet(61, 63) + [dec(64, a2=talk("ok")), dec(65, a1=talk("now"))]
            + quiet(66, 100))
    ms = find_moments(tape(tmp_path, recs))
    (b,) = [m for m in ms if m["type"] == "chat_burst"]
    assert (b["decision_from"], b["decision_to"]) == (45, 85) and b["score"] == 6
    assert [c["text"] for c in b["chat"]] == ["go", "ok", "now"] and b["chat"][1]["ai"] == "chatgpt"


def test_no_burst_without_silence_before(tmp_path):
    talk = ans(to_partner="hi")
    recs = quiet(1, 9) + [dec(i, a1=talk) for i in range(10, 13)] + quiet(13, 40)
    assert [m["type"] for m in find_moments(tape(tmp_path, recs))] == []


def test_stage_clear_game_over_and_weapon(tmp_path):
    recs = (quiet(1, 5) + [dec(6, p1=cmd(weapon="S"))] + quiet(7, 9) + [dec(10, phase="stage_clear"), dec(11, phase="stage_clear")]
            + quiet(12, 20, stage=2) + [dec(21, stage=2, phase="game_over")])
    types = sorted(m["type"] for m in find_moments(tape(tmp_path, recs)))
    assert types == ["game_over", "stage_clear", "weapon_pickup"]


def test_ids_stable(tmp_path):
    recs = quiet(1, 4) + [dec(5, p1=cmd(state="dying"), p2=cmd(state="dying"))] + quiet(6, 20)
    t = tape(tmp_path, recs)
    a, b = find_moments(t), find_moments(t)
    assert [m["id"] for m in a] == [m["id"] for m in b] and len({m["id"] for m in a}) == 2


def test_one_ai_in_both_seats_gets_seat_suffixed_names(tmp_path):
    recs = quiet(1, 4) + [dec(5, p1=cmd(state="dying"))] + quiet(6, 10)
    (m,) = find_moments(tape(tmp_path, recs, seats=("claude", "claude")))
    assert m["players"] == ["claude#P1"]
