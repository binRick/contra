"""The rulebook, briefs and runbook say what the code does: every example message in rules/RULES.md is checked by the
real protocol and reply code, and the numbers in the text match contra.toml."""
import json
import re
import tomllib
from dataclasses import asdict
from pathlib import Path

from referee import protocol
from referee.buttons import GAME_BUTTONS, MENU_BUTTONS, validate_reply
from referee.config import load_config
from referee.facts import WEAPONS, Commando, Facts, Phase, accepts_input
from referee.player import DOWN_ERRORS, EXIT_POLL_S, MAX_LINE_BYTES, OVERLONG_PREFIX_BYTES
from referee.run import MAX_RUN_FRAMES
from referee.tape import shots_dir
from referee.workspaces import render_brief

REPO = Path(__file__).resolve().parent.parent
RULES = (REPO / "rules" / "RULES.md").read_text()
FLAT = " ".join(RULES.split())
RUNBOOK = (REPO / "rules" / "RUNBOOK.md").read_text()
CFG = load_config()
STATES = {"alive", "dying", "respawning", "out"}


def _blocks() -> list[dict]:
    """Every json block of RULES.md, parsed."""
    return [json.loads(b) for b in re.findall(r"```json\n(.*?)```", RULES, flags=re.S)]


def _of_type(kind: str) -> list[dict]:
    return [b for b in _blocks() if b.get("type") == kind]


def _replies() -> list[dict]:
    return [b for b in _blocks() if "type" not in b and "frames" in b]


def _commando(d: dict) -> Commando:
    assert set(d) == set(asdict(Commando(0, 0, None, None, "alive", False, "normal", False))), d
    c = Commando(**d)
    assert c.state in STATES and c.weapon in WEAPONS.values()
    return c


def test_rules_numbers_match_contra_toml():
    r = CFG
    assert (r.frames_per_decision, r.answer_timeout_s, r.down_after_failures) == (12, 20, 10)
    assert (r.why_max_chars, r.to_partner_max_chars, r.partner_said_max) == (120, 200, 5)
    for s in [f"{r.frames_per_decision} frames", f"{r.answer_timeout_s} seconds", f"{r.down_after_failures} decisions in a row",
              f"{r.why_max_chars} characters", f"{r.to_partner_max_chars} characters", f"last {r.partner_said_max}",
              f"{MAX_LINE_BYTES} bytes", f"{MAX_RUN_FRAMES} frames", f"first {OVERLONG_PREFIX_BYTES} bytes",
              "usage_limit", "auth", "unavailable"]:
        assert s in FLAT, s
    assert EXIT_POLL_S <= 0.05 and "nominal 0.05-second interval" in FLAT
    for key in ("claude", "chatgpt"):
        info = r.players[key]
        assert info.model in RULES and info.effort == "low"
    assert "REST 3" in RULES and "`lives` is 2" in FLAT
    for b in GAME_BUTTONS:
        assert f"`{b}`" in RULES, b
    for b in MENU_BUTTONS:
        assert b.capitalize() in RULES
    assert "NES A" in RULES and "NES B" in RULES


def test_the_hello_example_is_what_the_referee_sends():
    (hello,) = _of_type("hello")
    sent = protocol.hello(hello["player"], hello["side"], hello["character"], CFG)
    assert hello == sent
    assert hello["side"] in ("P1", "P2") and hello["character"] in ("bill", "lance")
    assert hello["buttons"] == list(GAME_BUTTONS)


def test_the_decide_example_is_what_the_referee_sends():
    (d,) = _of_type("decide")
    facts = d["facts"]
    f = Facts(facts["stage"], Phase(facts["phase"]), facts["scroll"], _commando(facts["p1"]), _commando(facts["p2"]))
    assert accepts_input(f.phase) and 1 <= f.stage <= 8
    assert f.to_json() == facts
    said = d["partner_said"]
    assert 0 < len(said) <= CFG.partner_said_max
    assert all(set(m) == {"decision", "text"} and m["decision"] < d["decision"] for m in said)
    sent = protocol.decide(d["decision"], d["run_id"], d["run"], d["side"], d["character"], Path(d["screenshot"]), f,
                           said, attempt=d["attempt"], last_retained_decision=d["last_retained_decision"])
    assert d == sent
    # the series layout: <shots>/<series folder>/<run folder>/<NNNNNN>.png (RULES.md section 3)
    expected = shots_dir(Path("/anywhere/series-1") / d["run_id"], Path("/Users/Shared/contra-shots")) / f"{d['decision']:06d}.png"
    assert Path(d["screenshot"]) == expected
    assert "`/Users/Shared/contra-shots/<series>/<run>/<NNNNNN>.png`" in RULES


def test_the_run_over_and_bye_examples_are_what_the_referee_sends():
    (over,) = _of_type("run_over")
    assert over == protocol.run_over(over["run_id"], over["outcome"], over["stage"])
    assert over["outcome"] in ("game_over", "ending")
    assert _of_type("bye") == [protocol.bye()]
    for outcome in ("game_over", "ending"):
        assert f"`{outcome}`" in RULES, outcome


def test_every_reply_example_is_valid_and_the_down_signal_is_a_known_error():
    replies = _replies()
    assert any("to_partner" in r for r in replies) and any("to_partner" not in r for r in replies)
    for r in replies:
        _, why = validate_reply(r, r["decision"], CFG.frames_per_decision, CFG.why_max_chars, CFG.to_partner_max_chars)
        assert why is None, (r, why)
    downs = [b for b in _blocks() if "error" in b]
    assert downs and all(b["error"] in DOWN_ERRORS and isinstance(b["decision"], int) for b in downs)


def test_rules_document_every_protocol_key_and_value():
    (hello,) = _of_type("hello")
    (d,) = _of_type("decide")
    keys = set(hello) | set(d) | set(d["facts"]) | set(d["facts"]["p1"]) | {"decision", "frames", "why", "to_partner", "error"}
    keys |= set(_of_type("run_over")[0])
    missing = {k for k in keys if f'"{k}"' not in RULES and f"`{k}`" not in RULES}
    assert not missing
    for p in Phase:
        assert f"`{p.value}`" in RULES, p
    for s in STATES | set(WEAPONS.values()) | {"bill", "lance", "P1", "P2"}:
        assert f"`{s}`" in RULES or f'"{s}"' in RULES, s


def test_reply_checks_in_the_rules_are_the_checks_in_the_code():
    base = {"decision": 3, "frames": [[] for _ in range(12)], "why": "A reason."}

    def check(**kw):
        return validate_reply({**base, **kw}, 3)[1]

    assert check() is None
    assert check(to_partner="") is None and check(to_partner="  \t ") is None  # blank is silent
    assert check(to_partner="Two sentences. Both fine.") is None  # to_partner is not held to one sentence
    assert check(to_partner="x" * 200) is None and check(to_partner="x" * 201) is not None
    assert check(to_partner="a\nb") is not None
    assert check(why="x" * 120) is None and check(why="x" * 121) is not None
    assert check(why="Two. Sentences.") is not None and check(why="  ") is not None
    assert check(frames=[["start"]] + base["frames"][1:]) is not None  # Start and Select are not buttons
    for s in ["exactly 12 entries", "silent", "is not checked to be one sentence", "never sent to your partner",
              "Start and Select"]:
        assert s in FLAT, s


def test_the_rules_say_who_plays_what_and_that_it_is_a_team():
    for s in ["P1 always plays Bill and P2 always plays Lance", "In run 1 of a series Claude is P1 (Bill)",
              "in run 2 ChatGPT is P1", "They are a team", "no continues", "Konami code", "the first game over",
              "pairs", "Life stealing"]:
        assert s in FLAT, s


def test_rules_publish_the_audit_fixes():
    for s in [
        "monotonic clock", "LINE SEPARATOR (U+2028)", "categories Pe, Pi and Pf", "nothing is trimmed first",
        "lower than the current one", "higher `decision`", "closes its standard output", "after its last answer",
        "`bye` without `run_over`", "starts again from 0 at each new run",
        "`last_retained_decision`", "screenshots of voided decisions are deleted",
        "Nothing is rolled back over a player's failures", "the 10th decision is completed",
        "its run starts again from 0 after its pause", "Each resume raises `attempt` by one",
        "never signal down, exit or close its output on purpose", "only when the CLI has actually reported",
        "referee crash", "timed by its line feed", "`NaN`, `Infinity` and `-Infinity` are not JSON",
        "always judged", "cannot write a `decide` message", "down at once",
        "the rest of the 12 frames are not run", "wherever it stands",
        "answers and then exits while the other side", "The frame that reaches 216000 is the last one run",
        "a JSON integer of at most 18 digits", "no fraction, exponent or leading zero",
        "Never read files owned by the other player's user wherever they are", "never inspect the other player's processes",
        "The decision closes at the later of the two sides' closing moments", "at or before the moment it closes",
        "The referee pauses at once; it does not wait for the other side's",
        "the run pauses right after its frames, before anything else is asked", "only the moments decide",
        "a run is scored, and counts, at the moment the referee saves its result, `result.json`",
        "`run_over` is sent to both players only after that",
        "makes sure nothing from an earlier attempt is still running for it", "every process of that user",
        "In this section, white space means any character Python's `str.isspace()` accepts",
        "A JSON integer of any length is read by its exact value", "more digits than Python's usual limit of 4300",
        "both players' users can read it",
        "`dummy:tape:<RUN_DIR>:<P1|P2>`", "`dummy:tape:tapes/training/<RUN>:<P1|P2>`",
    ]:
        assert s in FLAT, s
    assert f"Only the first {OVERLONG_PREFIX_BYTES} bytes of a longer line are looked at" in FLAT
    assert f"past byte {OVERLONG_PREFIX_BYTES}, the line is broken" in FLAT
    for gone in ["Scorpion", "Sub-Zero", "Mortal Kombat", "SNES", "rounds", "decider", "coin flip", "set1"]:
        assert gone not in RULES, gone


def test_rules_publish_the_talking_rules():
    section7 = " ".join(RULES.split("## 7.")[1].split("## 8.")[0].split())
    for s in ["**Buttons and words come from the model.**", "`to_partner` is written by the model, never by code",
              "No other channel to the partner", "Talk when you have something to say",
              "**No interference.** Never try to slow, stop, crash or signal the referee, the machine or the other "
              "player. Use only the CPU, memory, disk and network your own player and its model calls need.",
              "`records.jsonl`", "`logs/`"]:
        assert s in section7, s
    section8 = " ".join(RULES.split("## 8.")[1].split("## 9.")[0].split())
    assert "valid `to_partner` messages only from retained, completed decisions" in section8
    assert "partner text in pauses, incomplete or rolled-back decisions" in section8
    assert "python -m referee practice --p1 <PLAYER> --p2 <PLAYER> [--runs N] [--screen] [--port N] [--out DIR]" in section8


def test_briefs_identical_except_own_names():
    values = {
        "claude": ["Claude", "claude", "players/claude", "claude-opus-5-5"],
        "chatgpt": ["ChatGPT", "codex", "players/chatgpt", "gpt-6.2-astra"],
    }
    tokens = ["{AI}", "{CLI}", "{SIDE_DIR}", "{MODEL}"]

    def normal(side: str) -> str:
        text = render_brief(side)
        for value, token in sorted(zip(values[side], tokens), key=lambda p: -len(p[0])):  # longest first
            text = text.replace(value, token)
        return text

    assert normal("claude") == normal("chatgpt")
    template = (REPO / "rules" / "BRIEF-player.md").read_text()
    assert all(t in template for t in tokens)
    for side in values:
        assert "{" not in render_brief(side)
    flat = " ".join(template.split())
    assert "either seat" in flat and "Bill" in flat and "Lance" in flat and "to_partner" in flat
    assert "Mortal" not in template and "Scorpion" not in template
    audit = (REPO / "rules" / "BRIEF-audit.md").read_text()
    assert "Contra" in audit and "Mortal" not in audit and "to_partner" in audit


def test_runbook_keeps_players_and_tapes_out_of_the_repo():
    """Unsandboxed build and training sessions must find no built player and no tape with why or chat in the repo."""
    lines = [l for l in RUNBOOK.splitlines() if "python -m referee" in l or "python -m replay" in l or l.startswith("cp ")]
    runs = [l for l in lines if any(f"-m referee {c} " in l for c in ("practice", "series", "resume"))]
    assert len(runs) >= 3
    for l in runs:
        assert "--out ~/contra-operator/tapes/" in l or "resume ~/contra-operator/tapes/" in l, l
        assert " players/" not in l, l
    for l in lines:
        if "-m replay" in l:
            assert "tapes/" not in l.replace("~/contra-operator/tapes/", ""), l
        if "strip-why" in l:  # from the operator's tapes into the shared, why-free training folder
            src, dst = l.split()[-2:]
            assert src.startswith("~/contra-operator/tapes/") and dst.startswith("/Users/Shared/contra-training/"), l
        assert "strip-sentences" not in l and "--games" not in l and "referee match" not in l, l
    assert "which cannot read your\nhome folder" in RUNBOOK and "`~/contra-operator/`" in RUNBOOK


def test_runbook_runs_the_approved_players_as_their_own_users():
    runs = [l for l in RUNBOOK.splitlines() if "-m referee practice" in l or "-m referee series" in l]
    assert len(runs) >= 2
    for l in runs:  # exactly the folders contra.toml approves (and runs as run_as)
        flags = ("--claude", "--chatgpt") if "-m referee series" in l else ("--p1", "--p2")
        assert f"{flags[0]} {CFG.players['claude'].dir} {flags[1]} {CFG.players['chatgpt'].dir}" in l, l
    assert CFG.players["claude"].run_as == "mkclaude" and CFG.players["chatgpt"].run_as == "mkchatgpt"
    shots = tomllib.loads((REPO / "contra.toml").read_text())["dirs"]["shots"]  # conftest blanks CONTRA_SHOTS_ROOT
    assert shots == "/Users/Shared/contra-shots" and shots in RUNBOOK
    flat = " ".join(RUNBOOK.split())
    assert "pkill -KILL -u <user>" in RUNBOOK and "`pgrep -u <user>`" in flat and "`logs/<SEAT>.pid`" in flat
    assert '`CONTRA_SHOTS_ROOT=""`' in flat
    assert "`sudo -n -u <user> /bin/test -r <root> -a -x <root>`" in flat


def test_runbook_checks_the_shared_accounts_before_every_ai_step():
    flat = " ".join(RUNBOOK.split())
    assert "pgrep -lu mkclaude; pgrep -lu mkchatgpt" in RUNBOOK and 'pgrep -fl "python.*-m referee"' in RUNBOOK
    assert "stop and ask" in flat and "../mk" in RUNBOOK and "has no match running" in flat
    from referee.player import SYSTEM_AGENTS  # the agents the runbook says to ignore are the ones the code ignores

    assert "SYSTEM_AGENTS" in RUNBOOK and "referee/player.py" in RUNBOOK
    for agent in SYSTEM_AGENTS:
        assert agent.rsplit("/", 1)[1] in RUNBOOK, agent
    for step in ("rules review", "player builds", "practice", "series"):
        assert step in flat, step
    assert "both projects share those accounts and subscriptions" in flat
    assert "0.4 GB" in RUNBOOK and "little free space" in flat
    assert "replay from decision 0" in flat
    assert "pgrep -lu mkclaude" in RUNBOOK.split("## 1.")[0]
    for n in range(1, 9):  # the stage order of spec section 10, each step its own heading
        assert f"## {n}." in RUNBOOK, n


def test_journal_readme_says_what_to_log():
    text = " ".join((REPO / "docs" / "journal" / "README.md").read_text().split())
    for s in ["date", "finding", "numbers", "screenshot", "transcript", "build session"]:
        assert s in text, s


def test_readme_names_the_real_commands_and_media():
    readme = (REPO / "README.md").read_text()
    for s in ["referee practice", "referee series", "referee resume", "referee strip-why", "referee workspace", "referee boot",
              "referee doctor", "replay verify", "replay render", "replay stats", "replay moments", "replay short",
              "--layout vertical", "--no-cards"]:
        assert s in readme, s
    for gone in ["Mortal", "Scorpion", "referee match", "strip-sentences", "--games", "snes9x", "Snes9x"]:
        assert gone not in readme, gone
    for path in re.findall(r"docs/media/[\w.-]+", readme):
        assert (REPO / path).is_file(), path


def test_setup_player_users_is_contras_and_reuses_mks_users():
    script = (REPO / "ops" / "setup-player-users.sh").read_text()
    for s in ["ASSETS=/Users/Shared/contra-assets", "SHOTS=/Users/Shared/contra-shots", "fceumm_libretro.dylib",
              "Contra.zip", 'DEST="/Users/$U/workspace/contra"', "start-coop.state"]:
        assert s in script, s
    for s in ["mk-assets", "mk-shots", "snes9x", "repos/mk", "Mortal Kombat", "sysadminctl", "dseditgroup -o create",
              "/etc/sudoers.d", "write_env", "> /Users/mkclaude/.mk-env"]:
        assert s not in script, s  # the users, their logins and the sudo rule are mk's; this script never changes them
    runbook = (REPO / "rules" / "RUNBOOK.md").read_text()
    assert "sudo bash ~/repos/contra/ops/setup-player-users.sh" in runbook
