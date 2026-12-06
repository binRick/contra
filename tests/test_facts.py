import pytest

from referee.facts import (
    DEFAULT_RAM_MAP, RAM_MAP_PATH, RUN_ENDED, Commando, Phase, RamEntry, accepts_input, load_ram_map, read_facts,
)  # fmt: skip

GAME = {"title": 1, "game": 5}
LEVEL = {"card": 2, "drop_in": 3, "play": 4, "next": 5, "continue_screen": 6, "boss_destroyed": 8,
         "walk_off": 9, "game_over": 10}  # fmt: skip
STATE = {"dropping": 0, "alive": 1, "dead": 2}


def ram_with(**values) -> bytes:
    """2 KB of NES work RAM, in play by default, with the named map entries set (little-endian)."""
    ram = bytearray(0x800)
    values = {"game_routine": GAME["game"], "level_routine": LEVEL["play"],
              "p1_state": STATE["alive"], "p2_state": STATE["alive"], **values}  # fmt: skip
    for name, v in values.items():
        e = DEFAULT_RAM_MAP[name]
        ram[e.offset : e.offset + e.width] = (v % (1 << (8 * e.width))).to_bytes(e.width, "little")
    return bytes(ram)


def test_entry_encodings():
    ram = bytes([0x99, 0x00, 0xFE, 0xFF, 9, 0, 4, 0])
    assert RamEntry(0, 1, "bcd").value(ram) == 99
    assert RamEntry(2, 2).value(ram) == 0xFFFE
    assert RamEntry(2, 2, signed=True).value(ram) == -2
    assert RamEntry(4, 2, "digits", digits=2).value(ram) == 94
    assert RamEntry(4, 2, map={9: "nine"}).name(ram) == "nine"
    assert RamEntry(6, 2, map={9: "nine"}).name(ram) == "unknown:4"


def test_read_facts_fields():
    f = read_facts(ram_with(stage=0, scroll_screen=3, scroll=47, p1_lives=2, p2_lives=1, p1_score=13, p2_score=300,
                            p1_x=48, p1_y=100, p2_x=176, p2_y=96, p1_weapon=0x13, p2_weapon=4,
                            p2_invincible=90))  # fmt: skip
    assert (f.stage, f.phase, f.scroll) == (1, Phase.PLAYING, 3 * 256 + 47)
    assert f.p1 == Commando(lives=2, score=1300, x=48, y=100, state="alive", invincible=False, weapon="S", rapid=True)
    assert f.p2 == Commando(lives=1, score=30000, x=176, y=96, state="respawning", invincible=True, weapon="L",
                            rapid=False)  # fmt: skip


@pytest.mark.parametrize("code, name", [(0, "normal"), (1, "M"), (2, "F"), (3, "S"), (4, "L"), (0x10, "normal")])
def test_weapons(code, name):
    assert read_facts(ram_with(p1_weapon=code)).p1.weapon == name


@pytest.mark.parametrize(
    "values, state, on_screen",
    [
        ({"p1_state": STATE["alive"]}, "alive", True),
        ({"p1_state": STATE["dead"]}, "dying", True),
        ({"p1_state": STATE["dropping"], "p1_x": 0, "p1_y": 0}, "respawning", False),
        ({"p1_state": STATE["alive"], "p1_invincible": 127}, "respawning", True),
        ({"p1_state": STATE["alive"], "p1_barrier": 128}, "alive", True),
        ({"p1_state": STATE["dropping"], "p1_lives": 0, "p1_game_over": 1, "p1_x": 0, "p1_y": 0}, "out", False),
        ({"p1_state": STATE["dropping"], "p1_lives": 0, "p1_game_over": 1, "p1_x": 20, "p1_y": 30}, "out", False),
    ],
)
def test_commando_state(values, state, on_screen):
    p1 = read_facts(ram_with(**{"p1_x": 40, "p1_y": 100, **values})).p1
    assert p1.state == state
    assert (p1.x is not None, p1.y is not None) == (on_screen, on_screen)


def test_barrier_protects_both_seats_without_marking_a_respawn():
    f = read_facts(ram_with(p1_barrier=128, p2_barrier=1))
    assert f.p1.invincible and f.p2.invincible
    assert f.p1.state == f.p2.state == "alive"


def test_vertical_scroll_has_240_pixel_screens():
    before = read_facts(ram_with(stage=2, scroll_screen=0, scroll=239))
    after = read_facts(ram_with(stage=2, scroll_screen=1, scroll=3))
    assert (before.scroll, after.scroll) == (239, 243)


@pytest.mark.parametrize(
    "values, phase",
    [
        ({"game_routine": GAME["title"]}, Phase.TITLE),
        ({"level_routine": LEVEL["card"]}, Phase.STAGE_INTRO),
        ({"level_routine": LEVEL["drop_in"]}, Phase.STAGE_INTRO),
        ({"level_routine": LEVEL["play"]}, Phase.PLAYING),
        ({"level_routine": LEVEL["play"], "p1_game_over": 1}, Phase.PLAYING),  # P2 plays on
        ({"level_routine": LEVEL["boss_destroyed"]}, Phase.STAGE_CLEAR),
        ({"level_routine": LEVEL["walk_off"]}, Phase.STAGE_CLEAR),
        ({"level_routine": LEVEL["walk_off"], "stage": 7}, Phase.ENDING),
        ({"level_routine": LEVEL["game_over"], "p1_game_over": 1, "p2_game_over": 1}, Phase.GAME_OVER),
        ({"level_routine": LEVEL["next"], "p1_game_over": 1, "p2_game_over": 1}, Phase.GAME_OVER),
        ({"level_routine": LEVEL["continue_screen"], "p1_game_over": 1, "p2_game_over": 1}, Phase.GAME_OVER),
    ],
)
def test_phase_rule(values, phase):
    assert read_facts(ram_with(**values)).phase == phase


def test_accepts_input_and_run_ended():
    assert [p for p in Phase if accepts_input(p)] == [Phase.PLAYING]
    assert RUN_ENDED == {Phase.GAME_OVER, Phase.ENDING}


def test_to_json():
    j = read_facts(ram_with(p1_lives=2)).to_json()
    assert set(j) == {"stage", "phase", "scroll", "p1", "p2"}
    assert j["phase"] == "playing" and j["p1"]["lives"] == 2
    assert set(j["p1"]) == {"lives", "score", "x", "y", "state", "invincible", "weapon", "rapid"}


@pytest.mark.parametrize("entry", ["stage", "p2_lives", "scroll", "level_routine", "p1_game_over"])
def test_missing_entry_refused(tmp_path, entry):
    path = tmp_path / "map.toml"
    text = RAM_MAP_PATH.read_text()
    assert f"[{entry}]" in text
    path.write_text(text.replace(f"[{entry}]", f"[{entry}_renamed]"))
    with pytest.raises(ValueError, match=entry):
        load_ram_map(path)
