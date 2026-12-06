"""read_facts against the real game, from the start state and the fixture states of tests/rom_states.py."""
import pytest

from referee.devtools import parse_script, run_script
from referee.facts import Phase, read_facts
from tests.rom_states import GAME_OVER_SCRIPT, STAGE_CLEAR_SCRIPT, fixture_state, start_state

# 1896 frames of the game over run (both still on 2 lives), then P1 walks on alone while P2 stands still:
# P2 is out at frame 2687 with P1 alive on 1 life left.
STEAL_SETUP = ";".join(GAME_OVER_SCRIPT.split(";")[:474] + ["4:right+fire|-;4:right|-"] * 101)

pytestmark = pytest.mark.rom


def facts_along(emu, script):
    seen = []
    run_script(emu, parse_script(script), lambda _n: seen.append(read_facts(emu.ram())))
    return seen


def test_start_state(emu, cfg):
    emu.load_state(start_state(cfg))
    f = read_facts(emu.ram())
    assert (f.phase, f.stage) == (Phase.PLAYING, 1)
    for p in (f.p1, f.p2):
        assert p.state == "alive"
        assert p.lives == 2  # the 2-player default ("REST 3"): no Konami code
        assert (p.score, p.weapon, p.rapid, p.invincible) == (0, "normal", False, False)
    assert (f.p1.x, f.p1.y) == (48, 100) and (f.p2.x, f.p2.y) == (32, 100)


def test_p2_walks_into_first_enemy_and_dies(emu, cfg):
    emu.load_state(start_state(cfg))
    states = facts_along(emu, "400:-|right")
    p2 = [f.p2.state for f in states]
    first_dying = p2.index("dying")
    assert "respawning" in p2[first_dying:]
    assert states[0].p2.lives == 2 and states[-1].p2.lives == 1
    assert states[-1].p1.lives == 2


def test_p1_shoots_first_soldier(emu, cfg):
    emu.load_state(start_state(cfg))
    f = facts_along(emu, ";".join(["4:right+fire|right;4:right|right"] * 20))[-1]
    assert f.p1.score >= 100 and f.p2.score == 0


def test_both_die_until_game_over(emu, cfg):
    emu.load_state(start_state(cfg))
    phases = [f.phase for f in facts_along(emu, GAME_OVER_SCRIPT)]
    assert phases[-1] == Phase.GAME_OVER
    assert set(phases[: phases.index(Phase.GAME_OVER)]) == {Phase.PLAYING}
    f = read_facts(emu.ram())
    assert (f.p1.state, f.p2.state, f.p1.x, f.p2.x) == ("out", "out", None, None)


def test_both_last_life_fixture(emu, cfg):
    emu.load_state(fixture_state(cfg, emu, "both_last_life"))
    f = read_facts(emu.ram())
    assert f.phase == Phase.PLAYING and (f.p1.lives, f.p2.lives) == (0, 0)
    assert "out" not in (f.p1.state, f.p2.state)


def test_p2_about_to_die_fixture(emu, cfg):
    emu.load_state(fixture_state(cfg, emu, "p2_about_to_die"))
    assert read_facts(emu.ram()).p2.state == "alive"
    assert "dying" in [f.p2.state for f in facts_along(emu, "30:-|right")]


def test_life_steal(emu, cfg):
    """A player who is out takes a life from the partner by pressing A (jump)."""
    emu.load_state(start_state(cfg))
    run_script(emu, parse_script(STEAL_SETUP))
    before = read_facts(emu.ram())
    assert (before.p2.state, before.p1.lives, before.p1.state) == ("out", 1, "alive")
    run_script(emu, parse_script("4:-|fire;30:-|-"))
    assert read_facts(emu.ram()).p2.state == "out"  # B does nothing
    run_script(emu, parse_script("4:-|jump;30:-|-"))
    after = read_facts(emu.ram())
    assert after.p2.state in ("respawning", "alive") and after.p2.lives == 0
    assert after.p1.lives == 0
    from replay.stats import stole

    assert stole([{"facts": before.to_json()}, {"facts": after.to_json()}], 1, "p2", "p1")


def test_stage1_clear_then_stage2_intro(emu, cfg):
    emu.load_state(fixture_state(cfg, emu, "pre_stage1_clear"))
    f = read_facts(emu.ram())
    assert (f.phase, f.stage, f.scroll) == (Phase.PLAYING, 1, 12 * 256)
    seen = facts_along(emu, STAGE_CLEAR_SCRIPT + ";900:-|-")
    phases = [f.phase for f in seen]
    clear = phases.index(Phase.STAGE_CLEAR)
    assert clear < 180  # a few seconds of firing at the core
    intro = phases.index(Phase.STAGE_INTRO, clear)
    assert seen[intro].stage == 2 and seen[clear].stage == 1
    assert seen[-1].phase == Phase.PLAYING and seen[-1].stage == 2
    assert seen[-1].p1.score - f.p1.score >= 10000


def test_barrier_pickup_has_its_own_protection_timer(emu, cfg):
    from tests.rom_states import BARRIER_PICKUP_FRAME, STAGE1_ROUTE, _route_frames

    emu.load_state(fixture_state(cfg, emu, "pre_barrier_pickup"))
    assert emu.ram()[0xAE] == emu.ram()[0xB0] == 0
    emu.step(*_route_frames(STAGE1_ROUTE)[BARRIER_PICKUP_FRAME - 1])
    f = read_facts(emu.ram())
    assert (emu.ram()[0xAE], emu.ram()[0xB0]) == (0, 128)
    assert f.p1.invincible and f.p1.state == "alive"


def test_stage3_scroll_boundary_is_continuous(emu, cfg):
    emu.load_state(fixture_state(cfg, emu, "stage3_start"))
    for _ in range(50):
        emu.step([], [])
    emu.step(["jump"], ["jump"])
    for a in (0x31A, 0x31B):
        emu.poke_ram(a, 72)  # place both jumping commandos at the vertical camera trigger
    emu.poke_ram(0x65, 235)  # exercise the next screen boundary without climbing a whole screen
    values = []
    for _ in range(3):
        values.append((emu.ram()[0x64], emu.ram()[0x65], read_facts(emu.ram()).scroll))
        emu.step([], [])
    assert values == [(0, 235, 235), (0, 239, 239), (1, 3, 243)]


def test_stage8_ends_on_the_actual_final_boss_destroyed_frame(emu, cfg):
    emu.load_state(fixture_state(cfg, emu, 'pre_stage8_clear'))
    before = read_facts(emu.ram())
    assert before.stage == 8 and before.phase == Phase.PLAYING
    emu.step([], [])
    after = read_facts(emu.ram())
    assert emu.ram()[0x2C] == 8 and after.phase == Phase.ENDING
    assert after.p1.score + after.p2.score >= 500000  # boss award precedes the clear flag by one frame
