import json
from pathlib import Path

import pytest

from referee import protocol
from referee.facts import Commando, Facts, Phase, accepts_input


@pytest.fixture
def sample_facts():
    bill = Commando(2, 1200, 40, 160, "alive", False, "S", True)
    lance = Commando(0, 300, None, None, "out", False, "normal", False)
    return Facts(1, Phase.PLAYING, 512, bill, lance)


def test_decide_message_shape(sample_facts):
    said = [{"decision": 3, "text": "Cover me."}]
    m = protocol.decide(6, "run2", 2, "P1", "bill", Path("/t/frames/000006.png"), sample_facts, said)
    assert list(m) == ["type", "decision", "attempt", "last_retained_decision", "run_id", "run", "side", "character",
                       "screenshot", "facts", "partner_said"]
    assert m["type"] == "decide" and (m["run_id"], m["run"], m["character"]) == ("run2", 2, "bill")
    assert m["screenshot"] == "/t/frames/000006.png" and m["facts"]["phase"] == "playing"
    assert m["facts"]["p2"]["state"] == "out" and m["partner_said"] == said
    assert (m["attempt"], m["last_retained_decision"]) == (1, 0)
    json.dumps(m)


def test_other_messages_are_json_ready(cfg):
    hello = protocol.hello("claude", "P1", "bill", cfg)
    for m in (hello, protocol.run_over("run1", "game_over", 3), protocol.bye()):
        json.dumps(m)
    assert hello["frames_per_decision"] == 12 and "say_max_chars" not in hello
    assert hello["buttons"] == ["up", "down", "left", "right", "jump", "fire"]
    assert (hello["why_max_chars"], hello["to_partner_max_chars"]) == (cfg.why_max_chars, cfg.to_partner_max_chars)
    assert protocol.run_over("run1", "ending", 8) == {"type": "run_over", "run_id": "run1", "outcome": "ending",
                                                      "stage": 8}
    assert protocol.bye() == {"type": "bye"}


def test_accepts_input():
    assert [p for p in Phase if accepts_input(p)] == [Phase.PLAYING]
