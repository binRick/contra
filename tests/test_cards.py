"""replay.cards: the card states drawn between game frames."""
from referee.screen_state import TAGLINE
from replay.video import video_chat
from replay.cards import caption_card, end_card, stage_clear_card, title_card

META = {"header_label": "PRACTICE", "run_no": 2,
        "seats": {"P1": {"player": "claude", "character": "bill", "model": "opus", "effort": "high"},
                  "P2": {"player": "chatgpt", "character": "lance", "model": "gpt", "effort": ""}}}


def _player(ai, seat, **kw):
    base = {"seat": seat, "deaths": [{"decision": 3}], "score": 1200, "kills_est": 9, "lead_share": 0.4,
            "lives_stolen": 1, "talk": {"messages": 4}, "think": {"median": 2.5}}
    return {**base, **kw}


REPORT = {"outcome": "game_over", "stage_reached": 1,
          "players": {"claude": _player("claude", "P1"), "chatgpt": _player("chatgpt", "P2", lead_share=None)},
          "stages": [{"stage": 1, "players": {"claude": _player("claude", "P1"), "chatgpt": _player("chatgpt", "P2")}}]}


def test_title_card():
    c = title_card(META)
    assert c["kind"] == "title" and c["tagline"] == "Every button pressed by an AI · they can talk to each other"
    assert [p["ai"] for p in c["players"]] == ["claude", "chatgpt"]
    assert c["players"][0]["color"] == "#4ea8ff" and c["players"][1]["color"] == "#ff5a5a"
    assert c["players"][0]["model"] == "opus" and c["players"][1]["character_label"] == "LANCE"


def test_end_card_rows_from_report():
    c = end_card(META, REPORT)
    rows = dict(c["players"][0]["rows"])
    assert rows == {"Deaths": "1", "Score": "1200", "Kills": "9", "Lead": "40%", "Lives stolen": "1",
                    "Messages": "4", "Median think": "2.50 s"}
    assert dict(c["players"][1]["rows"])["Lead"] == "—"


def test_stage_clear_and_caption():
    s = stage_clear_card(META, 1, REPORT)
    assert s["kind"] == "stage_clear" and s["stage"] == 1 and dict(s["players"][0]["rows"])["Score"] == "1200"
    assert caption_card(META, "life_stolen") == {"kind": "caption", "text": "LIFE STOLEN", "tagline": TAGLINE,
                                                 "players": title_card(META)["players"]}


def test_every_card_carries_the_full_tagline():
    cards = [title_card(META), stage_clear_card(META, 1, REPORT), end_card(META, REPORT), caption_card(META, "death")]
    assert all(c["tagline"] == TAGLINE for c in cards)


def test_video_chat_runs_on_the_video_clock():
    chat = [{"decision": 3, "side": "P1", "ai": "claude", "text": "a", "wall_ms": 1_700_000_000_000},
            {"decision": 5, "side": "P2", "ai": "chatgpt", "text": "b", "wall_ms": 1_700_000_009_000}]
    assert [m["wall_ms"] for m in video_chat(chat, {3: 3000.0, 4: 3200.0, 5: 3400.0})] == [3000.0, 3400.0]
    assert video_chat(chat, {5: 0.0}) == [{**chat[1], "wall_ms": 0.0}]  # decisions not rendered are left out
