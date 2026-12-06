import pytest

from referee.buttons import GAME_BUTTONS, MENU_BUTTONS, is_one_sentence, to_mask, validate_reply


def test_mapping():
    assert to_mask(["jump", "fire"]) == (1 << 8) | (1 << 0)
    assert to_mask(["up", "right"]) == (1 << 4) | (1 << 7)
    assert GAME_BUTTONS == ("up", "down", "left", "right", "jump", "fire")
    assert MENU_BUTTONS == {"start": 3, "select": 2}


def test_unknown_button_raises():
    with pytest.raises(ValueError):
        to_mask(["start"])


def test_valid():
    r, e = validate_reply({"decision": 6, "frames": [["down", "fire"]] * 6 + [["down", "jump"]] * 6, "why": "Crouch and shoot, then jump."}, 6)
    assert e is None and r.frames[0] == frozenset({"down", "fire"}) and r.frames[11] == frozenset({"down", "jump"}) and r.to_partner == ""


@pytest.mark.parametrize("raw,reason", [
    ({"decision": 6, "frames": [[]] * 11, "why": "x."}, "frames:count"),
    ({"decision": 6, "frames": [["start"]] * 12, "why": "x."}, "frames:unknown:start"),
    ({"decision": 6, "frames": [["left", "right"]] * 12, "why": "x."}, "frames:opposite"),
    ({"decision": 6, "frames": [["up", "down"]] * 12, "why": "x."}, "frames:opposite"),
    ({"decision": 6, "frames": [[]] * 12, "why": ""}, "why:empty"),
    ({"decision": 6, "frames": [[]] * 12, "why": "a" * 121}, "why:too_long"),
    ({"decision": 6, "frames": [[]] * 12, "why": "Block. Then punch."}, "why:multi_sentence"),
    ({"decision": 5, "frames": [[]] * 12, "why": "x."}, "decision:mismatch"),
    ({"frames": [[]] * 12, "why": "x."}, "shape"),
    ({"decision": 6, "frames": [[]] * 12}, "shape"),
    ({"decision": 6, "frames": "no", "why": "x."}, "shape"),
    ({"decision": 6, "frames": [["fire", 3]] + [[]] * 11, "why": "x."}, "shape"),
    ("not a dict", "shape"),
])
def test_broken(raw, reason):
    assert validate_reply(raw, 6) == (None, reason)


@pytest.mark.parametrize("s,ok", [
    ("One sentence.", True), ("No full stop", True), ("Wait... what", False), ("He said \"go.\" Then left", False),
    ("Line\nbreak", False), ("Version 1.5 is fine", True), ("Trailing spaces.  ", True),
    ("He said 'go.' Then left", False), ("(Go!) Then left", False), ("[Go?] Then left", False),
    ("{Go.} Then left", False), ("«Go.» Then left", False), ("„Go.“ Then left", False), ("‘Go.’ Then left", False),
    ("Wait… then go", False), ("行く。 次", False), ("「行く。」 次", False), ("Go!) ) Then", False),
    ("Go.\tThen", False), ("Go." + chr(0xA0) + "Then", False),
])
def test_is_one_sentence(s, ok):
    assert is_one_sentence(s) is ok


@pytest.mark.parametrize("why, reason", [
    ("Block.\r", "why:line_break"), ("Block.\n", "why:line_break"), ("Block\r\nnow.", "why:line_break"),
    ("Block" + chr(0x2028) + "now.", "why:line_break"), ("Block" + chr(0x85), "why:line_break"),
    ("a" * 119 + "  ", "why:too_long"), (" " * 201, "why:empty"), (" \t ", "why:empty"),
    ("Bad " + chr(0xD800), "why:utf8"),
])
def test_say_is_checked_exactly_as_sent(why, reason):
    assert validate_reply({"decision": 6, "frames": [[]] * 12, "why": why}, 6) == (None, reason)


def test_say_is_kept_as_sent():
    r, e = validate_reply({"decision": 6, "frames": [[]] * 12, "why": "  Spaces kept.  "}, 6)
    assert e is None and r.why == "  Spaces kept.  "



def test_white_space_is_what_str_isspace_accepts():
    from referee.buttons import is_one_sentence, validate_reply

    for ws in (chr(0xA0), chr(0x3000), chr(0x1F), "\t", " "):  # no-break, ideographic, unit separator, tab, space
        assert ws.isspace()
        assert not is_one_sentence(f"Spear.{ws}Then uppercut"), repr(ws)
        assert validate_reply({"decision": 1, "frames": [[]] * 12, "why": ws * 3}, 1)[1] == "why:empty", repr(ws)
    assert is_one_sentence("Spear." + chr(0x200B) + "Then")  # a zero-width space is not white space


def test_integers_of_any_length_are_read_by_value():
    from referee.buttons import shown_json, strict_loads

    assert strict_loads('{"decision": -' + "9" * 5000 + "}")["decision"] == -(10 ** 5000 - 1)
    assert strict_loads('{"decision": 1' + "0" * 9000 + "}")["decision"] == 10 ** 9000
    assert strict_loads('{"decision": 12}')["decision"] == 12
    assert shown_json(10 ** 5000).startswith("<") and shown_json([1, "x"]) == '[1, "x"]'


def _with(**extra):
    return {"decision": 6, "frames": [[]] * 12, "why": "x.", **extra}


def test_why_blank_and_missing_reasons():
    assert validate_reply(_with(why="   "), 6) == (None, "why:empty")


def test_why_longest_allowed_is_accepted():
    assert validate_reply(_with(why="a" * 120), 6)[1] is None


def test_to_partner_absent_is_silent():
    r, e = validate_reply(_with(), 6)
    assert e is None and r.to_partner == ""


def test_to_partner_blank_counts_as_silent():
    r, e = validate_reply(_with(to_partner="  "), 6)
    assert e is None and r.to_partner == ""


def test_to_partner_is_trimmed_and_may_be_several_sentences():
    r, e = validate_reply(_with(to_partner="  Cover me. I jump now! Go?  "), 6)
    assert e is None and r.to_partner == "Cover me. I jump now! Go?"


@pytest.mark.parametrize("value, reason", [
    (5, "shape"), (None, "shape"), (["a"], "shape"),
    ("a" * 201, "to_partner:too_long"), ("Go\nnow", "to_partner:line_break"),
    ("Go" + chr(0x2028) + "now", "to_partner:line_break"), ("Bad " + chr(0xD800), "to_partner:utf8"),
])
def test_to_partner_rejections(value, reason):
    assert validate_reply(_with(to_partner=value), 6) == (None, reason)


def test_to_partner_longest_allowed_is_accepted():
    assert validate_reply(_with(to_partner="a" * 200), 6)[1] is None


def test_why_two_sentences_rejected_but_to_partner_ok():
    assert validate_reply(_with(why="One. Two."), 6) == (None, "why:multi_sentence")
