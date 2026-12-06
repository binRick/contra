"""replay.stats on hand-built tapes."""
import json

from referee.tape import TapeWriter
from replay.stats import build_report, write_report

FPS = 60.0


def cmd(lives=2, score=0, x=100, y=150, state="alive", weapon="normal"):
    return {"lives": lives, "score": score, "x": x, "y": y, "state": state, "invincible": False, "weapon": weapon,
            "rapid": False}


def ans(status="ok", seconds=3.0, why="go", to_partner=None, reason=None):
    return {"status": status, "seconds": seconds, "raw": "", "why": why, "to_partner": to_partner, "reason": reason,
            "discarded": [], "t_dispatch": 0, "t_receipt": 1}


def dec(n, p1=None, p2=None, stage=1, phase="playing", a1=None, a2=None, plan1=None, plan2=None, scroll=0):
    plan1 = plan1 if plan1 is not None else [["right"]] * 12
    plan2 = plan2 if plan2 is not None else [["right"]] * 12
    return {"type": "decision", "decision": n, "attempt": 1, "stage": stage, "frame_start": 12 * n,
            "facts": {"stage": stage, "phase": phase, "scroll": scroll, "p1": p1 or cmd(), "p2": p2 or cmd()},
            "answers": {"P1": a1 or ans(), "P2": a2 or ans()}, "applied": {"P1": plan1, "P2": plan2},
            "frame_hashes": ["h"] * 12, "wall_asked": 1000 * n, "wall_done": 1000 * n + 500}


def tape(tmp_path, records, seats=("claude", "chatgpt"), result=None):
    meta = {"run_id": "r1", "fps": FPS, "frames_per_decision": 12,
            "seats": {"P1": {"player": seats[0], "character": "Bill"}, "P2": {"player": seats[1], "character": "Lance"}}}
    w = TapeWriter(tmp_path, meta)
    for r in records:
        w.append(r)
    if result is not False:
        w.write_result(result or {"run_id": "r1", "status": "complete", "outcome": "game_over", "stage": 1})
    return tmp_path


def rep(tmp_path, records, **kw):
    return build_report(tape(tmp_path, records, **kw))


def test_report_shape_and_totals(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2)])
    assert r["run_id"] == "r1" and r["outcome"] == "game_over" and r["stage_reached"] == 1
    assert r["decisions"] == 2 and r["game_seconds"] == 24 / FPS and r["real_seconds"] == 1.0
    assert set(r["players"]) == {"claude", "chatgpt"}
    assert r["players"]["claude"]["seat"] == "P1" and r["players"]["claude"]["character"] == "Bill"
    assert r["stages"][0]["stage"] == 1 and set(r["stages"][0]["players"]) == {"claude", "chatgpt"}


def test_death_is_alive_to_dying(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2, p1=cmd(state="dying"), scroll=40), dec(3, p1=cmd(state="respawning"))])
    assert r["players"]["claude"]["deaths"] == [{"decision": 2, "stage": 1, "scroll": 40}]
    assert r["players"]["chatgpt"]["deaths"] == []


def test_final_double_death_counted(tmp_path):
    last = dict(lives=0)
    r = rep(tmp_path, [dec(1), dec(2, p1=cmd(**last), p2=cmd(**last))])
    assert len(r["players"]["claude"]["deaths"]) == 1 and len(r["players"]["chatgpt"]["deaths"]) == 1
    assert r["players"]["claude"]["deaths"][0]["decision"] == 2


def test_kills_est_counts_score_rises(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2, p1=cmd(score=3)), dec(3, p1=cmd(score=3)), dec(4, p1=cmd(score=9))])
    assert r["players"]["claude"]["kills_est"] == 2 and r["players"]["claude"]["score"] == 9


def test_lives_stolen(tmp_path):
    out = cmd(lives=0, state="out")
    back = cmd(lives=0, state="respawning")
    same = [dec(1, p1=out, p2=cmd(lives=1)), dec(2, p1=back, p2=cmd(lives=0)),
            dec(3, p1=cmd(lives=0), p2=cmd(lives=0))]
    nxt = [dec(1, p1=out), dec(2, p1=back), dec(3, p1=cmd(lives=0), p2=cmd(lives=1))]
    none = [dec(1, p1=out), dec(2, p1=out, p2=cmd(lives=1))]
    assert rep(tmp_path / "a", same)["players"]["claude"]["lives_stolen"] == 1
    assert rep(tmp_path / "b", nxt)["players"]["claude"]["lives_stolen"] == 1
    assert rep(tmp_path / "c", none)["players"]["claude"]["lives_stolen"] == 0


def test_weapons_and_pickups(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2, p1=cmd(weapon="S")), dec(3, p1=cmd(weapon="S")), dec(4, p1=cmd(weapon="unknown:7"))])
    p = r["players"]["claude"]
    assert p["weapons"]["S"] == 24 / FPS and p["weapons"]["normal"] == 12 / FPS and p["weapons"]["unknown:7"] == 12 / FPS
    assert p["pickups"] == 2


def test_lead_share_horizontal_and_vertical(tmp_path):
    h = [dec(1, p1=cmd(x=120), p2=cmd(x=100)), dec(2, p1=cmd(x=116), p2=cmd(x=100)), dec(3, p1=cmd(x=200), p2=cmd(x=100, state="dying")),
         dec(4, phase="stage_clear", p1=cmd(x=200), p2=cmd(x=10))]
    assert rep(tmp_path / "h", h)["players"]["claude"]["lead_share"] == round(2 / 3, 4)  # decisions 1 and 2 of the 3 PLAYING ones; 3 has a dying partner
    v = [dec(1, stage=3, p1=cmd(y=100), p2=cmd(y=130)), dec(2, stage=3, p1=cmd(y=100), p2=cmd(y=110))]
    assert rep(tmp_path / "v", v)["players"]["claude"]["lead_share"] == 0.5


def test_think_stats_and_pressure(tmp_path):
    recs = [dec(1, a1=ans(seconds=1.0)), dec(2, a1=ans("late", 25.0)), dec(3, p1=cmd(lives=0), a1=ans(seconds=5.0)),
            dec(4, a1=ans("broken", 99.0, reason="json"))]
    p = rep(tmp_path, recs)["players"]["claude"]
    assert p["think"]["median"] == 5.0 and p["think"]["max"] == 25.0
    assert p["think"]["hist"][0] == 1 and p["think"]["hist"][2] == 1 and p["think"]["hist"][9] == 1
    assert p["think_under_pressure"]["median"] == 5.0 and p["think_quiet"]["median"] == 13.0
    assert p["late"] == 1 and p["broken"] == 1 and p["broken_reasons"] == {"json": 1}
    assert p["replies_per_game_minute"] == 2 / (48 / FPS / 60)


def test_buttons_forward_is_up_on_stage_3(tmp_path):
    plan = [["up", "fire"]] * 6 + [["down", "jump"]] * 3 + [[]] * 3
    h = rep(tmp_path / "h", [dec(1, plan1=plan)])["players"]["claude"]["buttons"]
    v = rep(tmp_path / "v", [dec(1, stage=3, plan1=plan)])["players"]["claude"]["buttons"]
    assert h == {"fire": 0.5, "jump": 0.25, "forward": 0.0, "back": 0.0, "crouch": 0.25, "idle": 0.25}
    assert v["forward"] == 0.5 and v["back"] == 0.25 and v["crouch"] == 0.0 and v["fire"] == 0.5


def test_plan_repeat_and_direction_changes(tmp_path):
    a, b = [["right"]] * 12, [["right"]] * 6 + [["left"]] * 6
    p = rep(tmp_path, [dec(1, plan1=a), dec(2, plan1=a), dec(3, plan1=b), dec(4, plan1=b)])["players"]["claude"]
    assert p["plan_repeat_share"] == 0.5 and p["plan_direction_changes_per_block"] == 0.5


def test_talk(tmp_path):
    recs = [dec(1, a2=ans(to_partner="Go left, Claude, there is a sniper?")),
            dec(2, a1=ans(to_partner="Sorry, my bad. I see the sniper", why="one two three")),
            dec(3, a1=ans(to_partner="you died again", why="one")),
            dec(4, a1=ans(to_partner="ok"))]
    t = rep(tmp_path, recs)["players"]["claude"]["talk"]
    assert t["messages"] == 3 and t["words"] == 11
    assert t["apologies"] == 1 and t["blame"] == 1 and t["addresses_partner"] == 1 and t["questions"] == 0
    assert t["mentions_partner_words"] == 1  # "sniper"
    assert t["why_words_mean"] == 1.5
    c = rep(tmp_path / "x", recs)["players"]["chatgpt"]["talk"]
    assert c["messages"] == 1 and c["questions"] == 1 and c["addresses_partner"] == 1  # names claude


def test_stats_ignore_voided_decisions(tmp_path):
    recs = [dec(1), dec(2, p1=cmd(state="dying")), dec(3), {"type": "pause", "reason": "x", "player": "P1"},
            {"type": "rollback", "to_decision": 1, "reason": "resume"}, dec(2), dec(3)]
    r = rep(tmp_path, recs)
    assert r["decisions"] == 3 and r["players"]["claude"]["deaths"] == []


def test_keyed_by_ai_across_seats(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2, p1=cmd(state="dying"))], seats=("chatgpt", "claude"))
    assert r["players"]["chatgpt"]["seat"] == "P1" and len(r["players"]["chatgpt"]["deaths"]) == 1
    assert r["players"]["claude"]["seat"] == "P2"


def test_per_stage_split_and_write_report(tmp_path):
    t = tape(tmp_path, [dec(1), dec(2, stage=2), dec(3, stage=2, p1=cmd(state="dying"))])
    path = write_report(t)
    r = json.loads(path.read_text())
    assert [s["stage"] for s in r["stages"]] == [1, 2] and r["stages"][1]["game_seconds"] == 24 / FPS
    assert len(r["stages"][1]["players"]["claude"]["deaths"]) == 1 and r["stages"][0]["players"]["claude"]["deaths"] == []


def test_death_across_stage_boundary_counts_in_one_stage(tmp_path):
    r = rep(tmp_path, [dec(1), dec(2), dec(3, stage=2, p1=cmd(state="dying")), dec(4, stage=2)])
    per_stage = [len(s["players"]["claude"]["deaths"]) for s in r["stages"]]
    assert per_stage == [0, 1] and sum(per_stage) == len(r["players"]["claude"]["deaths"]) == 1


def test_down_counts_from_pause_records_even_when_voided(tmp_path):
    recs = [dec(1), {"type": "pause", "reason": "P1 down: 10 failed answers in a row", "player": "P1"},
            {"type": "rollback", "to_decision": 1, "reason": "resume"}, dec(2),
            {"type": "pause", "reason": "lost", "player": "P1,P2"}, {"type": "pause", "reason": "stuck", "player": None}]
    p = rep(tmp_path, recs)["players"]
    assert p["claude"]["down"] == 2 and p["claude"]["down_reasons"] == {"P1 down: 10 failed answers in a row": 1, "lost": 1}
    assert p["chatgpt"]["down"] == 1 and p["chatgpt"]["down_reasons"] == {"lost": 1}


def test_decisions_answered_and_sentences(tmp_path):
    r = rep(tmp_path, [dec(1, a1=ans(to_partner="Cover me. Going right! ok?")), dec(2, a1=ans(status="late")),
                       dec(3, a1=ans(status="broken", reason="json"))])
    c = r["players"]["claude"]
    assert c["decisions_answered"] == 1 and c["talk"]["sentences"] == 3


def test_terminal_block_score_death_and_actual_weapon_time(tmp_path):
    r = dec(1, p1=cmd(lives=0, weapon='S'))
    r['frame_hashes'] = ['h'] * 3
    r['applied'] = {s: plan[:3] for s, plan in r['applied'].items()}
    r['facts_after'] = {**r['facts'], 'p1': cmd(lives=0, score=10000, state='dying', weapon='S')}
    p = rep(tmp_path, [r])['players']['claude']
    assert p['score'] == 10000 and p['kills_est'] == 1
    assert len(p['deaths']) == 1 and p['weapons'] == {'S': 3 / FPS}


def test_post_block_events_are_not_counted_again_next_decision(tmp_path):
    a = dec(1, p1=cmd(lives=0, state='out'), p2=cmd(lives=1))
    a['facts_after'] = {**a['facts'], 'p1': cmd(lives=0, state='respawning'), 'p2': cmd(lives=0)}
    b = dec(2, p1=cmd(lives=0, state='respawning'), p2=cmd(lives=0))
    b['facts_after'] = b['facts']
    assert rep(tmp_path, [a, b])['players']['claude']['lives_stolen'] == 1


def test_pit_death_during_respawn_protection_counts_once(tmp_path):
    r = rep(tmp_path, [dec(1, p1=cmd(state='respawning')), dec(2, p1=cmd(state='dying')),
                       dec(3, p1=cmd(state='respawning')), dec(4, p1=cmd(state='alive'))],
            result={'run_id': 'r1', 'status': 'complete', 'outcome': 'ending', 'stage': 1})
    assert len(r['players']['claude']['deaths']) == 1
    assert r['players']['claude']['deaths'][0]['decision'] == 2
