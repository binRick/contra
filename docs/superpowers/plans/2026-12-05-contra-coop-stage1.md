# Contra Co-op Stage 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A referee that plays NES Contra in 2-player co-op with two AI player processes that can talk to each other, records bit-exact tapes, computes per-player and per-model stats, finds Short-worthy moments, and renders 1080p landscape and 1080×1920 vertical videos — plus the rulebook, brief and workspace tooling the AIs need for the later stages.

**Architecture:** Copy `../mk` at commit `8b9b1a6` and adapt it. Game-agnostic parts (libretro wrapper, player process, decision closing, tape, screen server, rerun, video pipeline) stay as they are apart from renames. Game-specific parts (ROM, buttons, RAM map, facts, menus, game loop end conditions, match format, screen layout, rules) are rewritten for Contra. New modules: `replay/stats.py`, `replay/moments.py`, `replay/cards.py`.

**Tech Stack:** Python 3.12 via uv, numpy, pillow, pytest + pytest-asyncio, playwright (Chrome) for capture, ffmpeg, FCEUmm libretro core (arm64), plain ES modules for the screen.

**Spec:** `docs/superpowers/specs/2026-12-05-contra-coop-design.md`

## Global Constraints

- ROM: `~/Downloads/Contra.zip` → `Contra (USA).nes`; strip the 16-byte iNES header; headerless SHA-1 `979494e7869ac7ab4815fdbd1dc99f893f713fbf`. Never copy the ROM into the repo; `.gitignore` covers `*.nes`, `*.state`, `cores/`, `states/`, `tapes/`, `renders/`.
- Core: FCEUmm from `https://buildbot.libretro.com/nightly/apple/osx/arm64/latest/fceumm_libretro.dylib.zip`, pinned by SHA-1 in `contra.toml`. If it fails Task 2's determinism tests, use Mesen (`mesen_libretro`) and record why in the journal.
- Config file is `contra.toml` (env override prefix `CONTRA_`, e.g. `CONTRA_SHOTS_ROOT`). Shots root `/Users/Shared/contra-shots`.
- Models: claude-opus-5-5 (`claude` CLI) and gpt-6.2-astra (`codex` CLI), both effort low. Player users: reuse `mkclaude` / `mkchatgpt`, workspaces `/Users/mkclaude/workspace/contra/players/claude` and `/Users/mkchatgpt/workspace/contra/players/chatgpt`.
- Rules defaults: `frames_per_decision = 12`, `answer_timeout_s = 20`, `down_after_failures = 10`, `why_max_chars = 120`, `to_partner_max_chars = 200`, `partner_said_max = 5`.
- Run: 2 players, 3 lives each, no Konami code, no continues (run ends at game over or ending), Start/Select never reach the game during play, life stealing allowed.
- Series: 2 runs; Claude is P1 (Bill) in run 1, ChatGPT is P1 in run 2. Colours: Bill `#4ea8ff`, Lance `#ff5a5a`.
- Videos: landscape 1920×1080, vertical 1080×1920, game audio muxed, rendered frame by frame from tapes. Every layout carries the line "Every button pressed by an AI · they can talk to each other".
- This stage uses no AI quota. Nothing here starts `claude` or `codex` except player smoke tests with dummies.

## Review Focus

1. **One player out of lives while the other plays on.** Expect: the out player is still asked every decision (facts show `lives: 0`, `state: "out"`), its buttons are applied (so it can steal a life), and the run does not end. Test in Task 6 (`test_run_continues_with_one_player_out`).
2. **Stage transitions and death animations mid-block.** Expect: when the game stops accepting input partway through a 12-frame block, the block stops there like mk's game-over break, the referee skips frames until input resumes, and replay still matches. Test in Task 6 (`test_block_stops_at_stage_clear`) and Task 7 (`test_replay_across_stage_clear`).
3. **A burst of `to_partner` messages faster than they can be read.** Expect: the chat feed queues them with a minimum hold of 2.5 s of video time each, none dropped, and the queue is a pure function of the tape. Test in Task 9 (`chat queue holds bursts`).
4. **A run hours long, paused for a usage limit and resumed.** Expect: `partner_said` after a resume holds the same messages it would have without the pause (rebuilt from the tape), and stats count across attempts without double-counting voided decisions. Test in Task 6 (`test_partner_said_survives_resume`) and Task 8 (`test_stats_ignore_voided_decisions`).
5. **Life-stealing input with lives at 0 on both sides / game over at the same frame as a death.** Expect: GAME_OVER ends the run at once and `report.json` still records both deaths. Test in Task 8 (`test_final_double_death_counted`).

---

## File map

| File | Responsibility | From mk |
|---|---|---|
| `referee/rom.py` | load .nes (zip or bare), strip iNES header, SHA-1 check | adapt |
| `referee/libretro.py`, `referee/emulator.py` | core wrapper, stepping, states, audio | keep |
| `referee/config.py`, `contra.toml` | config | adapt |
| `referee/buttons.py` | NES buttons, reply validation (`why`, `to_partner`) | adapt |
| `referee/contra_ram.toml`, `referee/facts.py` | RAM map, `Facts`, phases | rewrite |
| `referee/menus.py` | power-on → 2-player Stage 1 start state | rewrite |
| `referee/protocol.py` | hello/decide/run_over/bye | adapt |
| `referee/chat.py` | partner_said from records | new |
| `referee/game.py` → `referee/run.py` | the decision loop for one run | adapt |
| `referee/match.py` → `referee/series.py` | series of runs, seats, practice | rewrite |
| `referee/player.py`, `referee/dummies.py`, `referee/tape.py` | as mk; reply fields renamed; `strip_why` | adapt |
| `referee/screen_state.py`, `referee/screen_server.py` | screen model incl. chat and stats | adapt |
| `replay/rerun.py`, `replay/video.py` | replay, render (layouts, ranges, cards) | adapt |
| `replay/stats.py` | `report.json` | new |
| `replay/moments.py` | `moments.json` | new |
| `replay/cards.py` | title / stage-clear / end-of-run card states | new |
| `screen/*` | co-op landscape + vertical layouts, chat feed, stat strip, cards | adapt |
| `rules/RULES.md`, `rules/BRIEF-player.md`, `rules/BRIEF-audit.md`, `rules/RUNBOOK.md` | co-op rulebook and process | rewrite |
| `docs/journal/` | build journal | new |

---

### Task 1: Copy mk and rename

**Files:** whole tree from `../mk` at `8b9b1a6`; Modify: `pyproject.toml`, `.gitignore`, `referee/config.py`; Create: `contra.toml`

**Interfaces:**
- Produces: `load_config(path: Path | None = None) -> Config` reading `contra.toml`; `Config` loses `say_max_chars`, gains `why_max_chars: int`, `to_partner_max_chars: int`, `partner_said_max: int`.

- [ ] **Step 1:** `git -C ../mk archive 8b9b1a6 | tar -x -C .` then delete `docs/media`, `docs/superpowers` (mk's own), `players/*` (keep `.gitkeep`), `.superpowers`, `rules/SIGNOFF.md`, `referee/mk2_ram.toml`, `tests/test_facts_rom.py`, `tests/test_match_rom.py`, `tests/test_menus.py`. Keep this repo's `docs/superpowers/`. Rename `mk.toml` → `contra.toml`; pyproject name `contra-referee`, description "AI co-op Contra referee". Add `*.nes` to `.gitignore`.
- [ ] **Step 2: Write the failing test** `tests/test_config.py::test_contra_rules`: `cfg = load_config()`; assert `cfg.rom_sha1 == "979494e7869ac7ab4815fdbd1dc99f893f713fbf"`, `cfg.why_max_chars == 120`, `cfg.to_partner_max_chars == 200`, `cfg.partner_said_max == 5`, `cfg.frames_per_decision == 12`, `cfg.rom_path.name == "Contra.zip"`.
- [ ] **Step 3:** Run `uv run pytest tests/test_config.py -v` → FAIL.
- [ ] **Step 4:** Update `contra.toml` (`[rom] path = "~/Downloads/Contra.zip"`, `[core] path = "cores/fceumm_libretro.dylib"`, `[rules]` per Global Constraints, `[dirs] shots = "/Users/Shared/contra-shots"`, players per Global Constraints) and `load_config` (env `CONTRA_SHOTS_ROOT`).
- [ ] **Step 5:** `uv sync && uv run pytest -m "not rom and not video" -q`. Tests that reference MK-only names (`say`, `scorpion`, `Phase.FINISH_HIM`, sets/decider) will fail: mark each failing module with `pytestmark = pytest.mark.skip(reason="ported in Task N")` naming the task that ports it. Everything else passes.
- [ ] **Step 6:** Commit `chore: copy mk referee at 8b9b1a6 as the Contra base`.

### Task 2: NES ROM, core and determinism

**Files:** Modify `referee/rom.py`, `scripts/fetch-core.sh`, `referee/__main__.py` (`doctor`); Test `tests/test_rom.py`, `tests/test_emulator.py`

**Interfaces:**
- Produces: `load_rom(path, expected_sha1) -> RomImage` where `RomImage.had_copier_header` is renamed `had_header` and `RomImage.data` is the **whole file** (iNES header included, because libretro NES cores need it) while `sha1` is of the headerless bytes. `ROM_EXTS = (".nes",)`.

- [ ] **Step 1: Write failing tests** in `tests/test_rom.py`: a synthetic file `b"NES\x1a" + bytes(12) + payload` loads with `sha1 == sha1(payload)`, `had_header is True`, `data` starting `b"NES\x1a"`; a zip with two `.nes` raises `RomError("several .nes in zip ...")`; wrong hash raises `RomError` containing both hashes. Marked `rom`: the real zip loads with `len(data) == 131088`.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement (header present iff `data[:4] == b"NES\x1a"`).
- [ ] **Step 4:** `fetch-core.sh` downloads `fceumm_libretro.dylib.zip`; run it, put the SHA-1 in `contra.toml`.
- [ ] **Step 5: Determinism tests** (`rom`), `tests/test_emulator.py`: `test_same_inputs_same_hashes` — power on, run 600 frames of a fixed random input script (seed 1, both pads, Start excluded) twice in fresh emulators; frame hash lists equal. `test_state_roundtrip` — save at frame 300, run 300 more, load, run the same 300: hashes equal. `test_audio_per_frame` — `take_audio()` returns ~`sample_rate/fps` stereo samples per frame (±2%). Fix `Emulator` only if needed (FCEUmm may need `retro_set_controller_port_device` to RETRO_DEVICE_JOYPAD for port 2).
- [ ] **Step 6:** `uv run python -m referee doctor` prints OK for ROM, core, ffmpeg, Chrome. Commit `feat: NES ROM loading and FCEUmm core`.

### Task 3: NES buttons and the two-field reply

**Files:** Modify `referee/buttons.py`, `referee/player.py` (pass new limits), `referee/dummies.py`; Test `tests/test_buttons.py`, `tests/test_player.py`

**Interfaces:**
- Produces: `GAME_BUTTONS = ("up", "down", "left", "right", "jump", "fire")` (`jump` = NES A = libretro `JOYPAD_A`; `fire` = NES B = `JOYPAD_B`). `MENU_BUTTONS = {"start": JOYPAD_START, "select": JOYPAD_SELECT}` used only by menus/devtools. `@dataclass(frozen=True) class Reply: decision: int; frames: tuple[frozenset[str], ...]; why: str; to_partner: str` (`""` when absent). `validate_reply(raw, expected_decision, n_frames=12, why_max=120, to_partner_max=200) -> tuple[Reply | None, str | None]`.

- [ ] **Step 1: Failing tests:** `to_mask(["jump","fire"]) == (1<<8)|(1<<0)`; `"start"` in a reply → `"frames:unknown:start"`; missing `why` → `"shape"`; blank `why` → `"why:empty"`; 121-char `why` → `"why:too_long"`; `why` with two sentences → `"why:multi_sentence"`; `to_partner` absent → `Reply.to_partner == ""`; `to_partner` `"  "` → `""` (blank counts as silent); `to_partner` non-string → `"shape"`; 201 chars → `"to_partner:too_long"`; line break → `"to_partner:line_break"`; `to_partner` may be several sentences. Keep mk's opposite-direction, decision-mismatch, count and utf8 tests with renamed fields.
- [ ] **Step 2:** Run → FAIL. **Step 3:** Implement. `to_partner` is trimmed of surrounding white space before storing.
- [ ] **Step 4:** Update dummies (`random` uses `GAME_BUTTONS`, writes `why`; add `chatty` dummy that sends `to_partner: "decision N"` every 3rd decision and `silent` dummy that never does). `_answer_record` in game loop stores `why` and `to_partner` instead of `say`.
- [ ] **Step 5:** `uv run pytest tests/test_buttons.py tests/test_player.py -q` → PASS. Commit `feat: NES buttons, why and to_partner replies`.

### Task 4: RAM map and facts

**Files:** Create `referee/contra_ram.toml`; Rewrite `referee/facts.py`; Test `tests/test_facts.py`, `tests/test_facts_rom.py`; Journal `docs/journal/2026-12-xx-ram-map.md`

**Interfaces:**
- Produces:
```python
class Phase(str, Enum): TITLE="title"; STAGE_INTRO="stage_intro"; PLAYING="playing"; STAGE_CLEAR="stage_clear"; GAME_OVER="game_over"; ENDING="ending"
@dataclass(frozen=True)
class Commando:  # one player
    lives: int            # lives left after the current one (as the game counts; 0 + alive = last life)
    score: int
    x: int | None; y: int | None   # screen pixels, None while not on screen
    state: str            # "alive" | "dying" | "respawning" | "out"
    invincible: bool
    weapon: str           # "normal" | "M" | "F" | "S" | "L"
    rapid: bool           # R power-up held
@dataclass(frozen=True)
class Facts:
    stage: int            # 1..8
    phase: Phase
    scroll: int           # stage progress in pixels (horizontal or vertical stages alike)
    p1: Commando; p2: Commando
    def to_json(self) -> dict
def accepts_input(phase: Phase) -> bool   # PLAYING only
def read_facts(ram: bytes, ram_map: RamMap | None = None) -> Facts
RUN_ENDED = frozenset({Phase.GAME_OVER, Phase.ENDING})
```
`RamEntry`/`RamMap`/`load_ram_map` carry over unchanged (`RAM_MAP_PATH` → `contra_ram.toml`).

- [ ] **Step 1: Find addresses** with `referee ramsearch` / `referee shot` from Task 5's start state (do Task 5 Step 1 first if needed). For each fact, record in `contra_ram.toml` the offset, encoding and the evidence (frames and screenshots), as mk's map does. Public Contra RAM notes may be used as leads but every address is confirmed in the emulator. Required: `stage`, `p1_lives`, `p2_lives`, `p1_score`, `p2_score`, `p1_x`, `p1_y`, `p2_x`, `p2_y`, `p1_state`, `p2_state`, `p1_invincible`, `p2_invincible`, `p1_weapon`, `p2_weapon`, `scroll`, and whatever bytes `read_facts` needs to derive `phase`. Confirm and write down how life stealing works in this ROM (which button, when, what RAM changes).
- [ ] **Step 2: Failing unit tests** (`tests/test_facts.py`, synthetic RAM built from the map): each field decodes; `state` "out" when lives are spent and the player is gone; `to_json()` keys exactly `{"stage","phase","scroll","p1","p2"}`; `load_ram_map` rejects a map missing any required entry.
- [ ] **Step 3: Failing ROM tests** (`tests/test_facts_rom.py`, `rom`), each from the start state plus a scripted input: start state → `Phase.PLAYING`, stage 1, both `lives == 2` (or the game's own count, as found), scores 0, weapons `"normal"`; P2 walks into the first enemy and dies → `p2.state` goes `"dying"` then `"respawning"`, `p2.lives` drops by 1; P1 shoots the first soldier → `p1.score` rises and `p2.score` doesn't; run both into death until game over → `Phase.GAME_OVER`; a stage-1 clear state (made with a devtools script or a found save path) → `STAGE_CLEAR` then `STAGE_INTRO` stage 2.
- [ ] **Step 4:** Implement `read_facts`. **Step 5:** Tests pass. Commit `feat: Contra RAM map and facts`.

### Task 5: Menus and the start state

**Files:** Rewrite `referee/menus.py`, `referee/__main__.py` (`boot`); Test `tests/test_menus.py`

**Interfaces:**
- Produces: `BOOT_SCRIPT: str` (devtools script syntax, menu buttons allowed), `boot_to_stage1(emu: Emulator) -> bytes`, `start_state_path(cfg) -> Path` = `cfg.start_states / "start-coop.state"`, `boot_state_path(cfg) -> Path`.

- [ ] **Step 1:** Find the menu path: power-on → title → select "2 PLAYERS" → Start → stage 1 intro → first frame where input is accepted. Take the start state a few frames into `Phase.PLAYING` (record frame numbers in a comment as mk does). The Konami code is never part of the script.
- [ ] **Step 2: Failing tests** (`rom`): `boot_to_stage1` twice → identical state bytes; facts from it: `phase == PLAYING`, `stage == 1`, both players `alive`, lives at the game's 2-player default; and both players' lives equal the 2-player default (the Konami code would have raised them to 30).
- [ ] **Step 3:** Implement; `uv run python -m referee boot` writes `states/start-coop.state`. **Step 4:** PASS. Commit `feat: boot to 2-player Stage 1`.

### Task 6: The run loop, chat and protocol

**Files:** Create `referee/chat.py`; Rename `referee/game.py` → `referee/run.py` and adapt; Modify `referee/protocol.py`; Test `tests/test_run.py` (from `test_game.py`), `tests/test_decision_close.py`, `tests/test_protocol.py`, `tests/test_chat.py`

**Interfaces:**
- Consumes: `Reply.why/to_partner` (Task 3), `Facts`, `accepts_input`, `RUN_ENDED` (Task 4), `start_state_path` (Task 5).
- Produces:
```python
# referee/chat.py
def partner_said(records: list[dict], side: str, before_decision: int, limit: int) -> list[dict]
    # [{"decision": d, "text": t}, ...] oldest first: the other side's non-empty to_partner from effective decision
    # records with decision < before_decision, the last `limit` of them
# referee/protocol.py
def hello(player, side, character, cfg) -> dict   # buttons GAME_BUTTONS, why_max_chars, to_partner_max_chars
def decide(decision, run_id, run_no, side, character, screenshot, facts, partner_said, *, attempt=1,
           last_retained_decision=0) -> dict
def run_over(run_id: str, outcome: Literal["game_over","ending"], stage: int) -> dict
def bye() -> dict
# referee/run.py
@dataclass(frozen=True) class Seat: player: str; spec: str; character: str   # character "bill" | "lance"
@dataclass(frozen=True) class RunSpec: run_id: str; run_no: int; p1: Seat; p2: Seat; start_state: Path; header_label: str
@dataclass(frozen=True) class RunResult: run_id: str; status: Literal["complete","paused"]; outcome: Literal["game_over","ending"] | None; stage: int; decisions: int; paused_reason: str | None; paused_player: str | None
async def run_run(emu, spec: RunSpec, cfg, run_dir: Path, screen=None, resume=False) -> RunResult
MAX_RUN_FRAMES = 216000  # 1 h of game time per attempt before pausing as "stuck"
```
`ScreenSink` keeps mk's four methods.

- [ ] **Step 1: Failing tests** (dummy players, `rom` where they need the game):
  - `test_protocol.py`: `decide(...)` has keys `type, decision, attempt, last_retained_decision, run_id, run, side, character, screenshot, facts, partner_said`; `hello` has no `say_max_chars`.
  - `test_chat.py`: `partner_said` returns only the other side's messages, skips `""`, honours `limit`, returns nothing from decision ≥ `before_decision`, ignores voided records (uses effective records).
  - `test_run.py::test_partner_sees_message_next_decision`: P1 `chatty`, P2 logging dummy; P2's decide for decision 4 has `partner_said == [{"decision": 3, "text": "decision 3"}]` and its decide for decision 3 has none from decision 3.
  - `test_run.py::test_partner_said_survives_resume`: run 10 decisions, pause (dummy `down`), resume; the decide after resume carries the same `partner_said` as an unpaused run at that decision.
  - `test_run.py::test_run_continues_with_one_player_out` (`rom`): P2 idle in front of enemies until `out`, P1 dummy that jumps in place; decisions keep coming with `facts.p2.state == "out"` and P2's buttons in `applied`.
  - `test_run.py::test_block_stops_at_stage_clear` (`rom`, from a pre-clear state): the decision whose frames clear the stage has fewer than 12 `frame_hashes`; the next record is `skip` until `PLAYING` resumes; `decision` records carry `stage`.
  - `test_run.py::test_run_ends_at_game_over` (`rom`): both idle → `RunResult.status == "complete"`, `outcome == "game_over"`; `result.json` written before `run_over` is sent; no continue is ever selected (the run ends at the first `GAME_OVER` phase).
  - mk's decision-close tests carry over unchanged apart from names.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Adapt the loop: remove `_Rounds`/round counting; break a block when `read_facts(...).phase` is not `PLAYING` (deaths stay `PLAYING`; stage clear, game over and ending break it); skip frames with empty input while `not accepts_input`; end on `RUN_ENDED`. Build each side's `partner_said` from the tape's effective records plus the in-memory records of this attempt. Records add `stage`; answers store `why`, `to_partner`. Start/Select bits can't occur (validation rejects them).
- [ ] **Step 4:** PASS. Commit `feat: co-op run loop with partner chat`.

### Task 7: Series, practice, CLI and replay

**Files:** Rewrite `referee/match.py` → `referee/series.py`; Modify `referee/__main__.py`, `referee/tape.py`, `referee/workspaces.py`, `replay/rerun.py`; Test `tests/test_series.py`, `tests/test_tape.py`, `tests/test_replay.py`, `tests/test_workspaces.py`

**Interfaces:**
- Produces: `SeriesState` (`runs: list[dict]`, `next_run() -> RunSpec | None`, `record(result)`, `save/load`, `paused()`); `series_state(cfg, claude_spec, chatgpt_spec, runs=2)` (run k odd: Claude P1/Bill; even: ChatGPT P1); `practice_state(cfg, p1_spec, p2_spec, runs)`; `async run_series(cfg, series_dir, state, screen=None)`, `resume_series(...)`. Tape: `strip_why(src, dst)` replaces `strip_sentences` — empties `why`, `raw`, `discarded`, keeps `to_partner`. CLI: `referee practice --p1 SPEC --p2 SPEC [--runs N] [--screen]`, `referee series --claude SPEC --chatgpt SPEC [--runs N] [--screen]`, `referee resume DIR`, `referee strip-why SRC DST`, `referee workspace ...` (training tapes go through `strip_why`).

- [ ] **Step 1: Failing tests:** `series_state(..., runs=4)` gives P1 players `["claude","chatgpt","claude","chatgpt"]`, characters always P1 `bill` / P2 `lance`, run ids `run1..run4`; a paused run resumes as the same run id; `runs` must be even for `series` (`SeriesFormatError`); `strip_why` keeps every `to_partner` and leaves no `why` text (scan all strings); `test_replay_across_stage_clear` (`rom`): a practice run with `dummy:random:7` on both sides from a pre-clear state replays with `verify(...).ok`.
- [ ] **Step 2:** FAIL → **Step 3:** implement (mk's finals checks — shots root readable by player users, entrants from configured folders, stale-player clearing — carry over) → **Step 4:** PASS.
- [ ] **Step 5:** End-to-end: `uv run python -m referee practice --p1 dummy:random:1 --p2 dummy:chatty --runs 1` finishes with a game over; `uv run python -m replay verify tapes/<practice>/run1` prints `OK`. Commit `feat: co-op series, practice and replay`.

### Task 8: Stats report

**Files:** Create `replay/stats.py`; Modify `replay/__main__.py` (`stats` command) and `referee/run.py` (write `report.json` after `result.json`); Test `tests/test_stats.py`

**Interfaces:**
- Consumes: tape records (`decision` with `facts`, `answers`, `applied`, `stage`; `skip`; `pause`), `meta.json`.
- Produces: `build_report(run_dir: Path) -> dict` and `python -m replay stats RUN_DIR` writing `RUN_DIR/report.json`:
```
{"run_id","outcome","stage_reached","decisions","game_seconds","real_seconds",
 "players": {"claude": PlayerStats, "chatgpt": PlayerStats},   # keyed by AI, with "seat" and "character" inside
 "stages": [{"stage", "game_seconds", "players": {"claude": PlayerStats, "chatgpt": PlayerStats}}]}
PlayerStats = {"seat","character","deaths":[{"decision","stage","scroll"}],"score","kills_est","lives_stolen",
  "weapons":{"M":secs,...},"pickups","lead_share","think":{"median","p90","max","hist":[...10 bins 0-20s]},
  "think_under_pressure":{"median"},"think_quiet":{"median"},"late","broken","broken_reasons":{reason:count},
  "replies_per_game_minute",
  "buttons":{"fire","jump","forward","back","crouch","idle"},   # share of applied frames
  "plan_repeat_share","plan_direction_changes_per_block",
  "talk":{"messages","words","questions","addresses_partner","mentions_partner_words","apologies","blame",
          "why_words_mean"}}
```
Definitions to implement exactly: a **death** is `state` going `alive` → `dying`; `kills_est` counts decisions whose score rose (one per rise; documented as an estimate); `lives_stolen` is a player's `lives` rising while the partner's falls in the same or next decision; `lead_share` is the share of `PLAYING` decisions where the player's `x` (or `-y` on vertical stages, stage 3) is ahead of the partner's by ≥ 16 px, both alive; "forward" is `right` on horizontal stages and `up` on stage 3; "pressure" is any decision where the player has `lives == 0` or a boss is on screen if the RAM map has a boss flag (else lives only); `plan_repeat_share` is the share of ok replies whose `frames` equal the previous ok reply's; `addresses_partner` = message contains the partner's AI name, "you" or "your"; `questions` = contains "?"; apologies/blame from fixed word lists in `stats.py` (`sorry`, `my bad`, `oops` / `you died`, `your fault`, `why did you`); `mentions_partner_words` = shares a word ≥ 4 letters with the partner's previous message. Only effective (non-voided) decisions count; think times only from `ok` and `late` answers.

- [ ] **Step 1: Failing tests** on hand-built tapes (fixtures under `tests/fixtures/stats/`): each definition above with one test; `test_stats_ignore_voided_decisions` (a paused-and-resumed tape counts each decision once); `test_final_double_death_counted` (both die in the last decision before `GAME_OVER` → each has the death); `test_keyed_by_ai_across_seats` (ChatGPT as P1 appears under `"chatgpt"`).
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS. Commit `feat: per-AI stats report`.

### Task 9: Co-op screen and chat feed

**Files:** Modify `referee/screen_state.py`, `screen/model.mjs`, `screen/render.mjs`, `screen/screen.css`, `screen/index.html`, `screen/controller.mjs` (NES pad: d-pad, B fire, A jump; no shoulder buttons); Create `screen/chat.mjs`; Test `tests/test_screen_state.py`, `screen/tests/model.test.mjs`, `screen/tests/chat.test.mjs`, `tests/visual/shoot_fixture.py`

**Interfaces:**
- Produces: ScreenState v2 = mk v1 minus rounds/health plus `chat: [{"decision","side","ai","text","wall_ms"}]` (all `to_partner` messages so far, newest last), `stats: {"P1": {...}, "P2": {...}}` (deaths, score, kills_est, lead_share — computed incrementally with the same definitions as Task 8, importing helpers from `replay/stats.py`), `stage`, `tagline` fixed text. `screen/chat.mjs`: `export function chatQueue(messages, videoMs, holdMs = 2500, maxShown = 4)` → the bubbles visible at `videoMs`, where message k appears at `max(its own time, previous appearance + holdMs)`. Query `layout=landscape|vertical`.

- [ ] **Step 1: Failing tests:** `chatQueue`: 5 messages in the same frame appear 2.5 s apart in order, none dropped (`chat queue holds bursts`); same input → same output (pure); `why` text never enters `chat` (`test_screen_state.py::test_why_not_in_chat`); panels show `why` as the current line; colours Bill `#4ea8ff` / Lance `#ff5a5a`; the tagline is exactly "Every button pressed by an AI · they can talk to each other".
- [ ] **Step 2:** FAIL → **Step 3:** implement. Landscape: game centre (NES 256×240, integer-scaled ×4 = 1024×960, pixelated), Claude's and ChatGPT's panels left/right **by seat** (P1 left) with AI name large, model, `why` line, NES pad, 12-frame plan track, think-time sparkline; chat feed under the game as alternating bubbles coloured by speaker; stat strip across the top (stage, deaths, score, kills, lead %). Vertical: game top (×4 = 1024 wide, centred), both names in a header, chat bubbles beneath (larger type), compact stat strip at the bottom; no plan tracks.
- [ ] **Step 4:** PASS; `uv run python tests/visual/shoot_fixture.py` writes landscape and vertical PNGs into `renders/qa/`; look at both and fix overlap or unreadable text. Commit `feat: co-op screen with chat feed and vertical layout`.

### Task 10: Moments, cards and video renders

**Files:** Create `replay/moments.py`, `replay/cards.py`, `screen/cards.mjs`; Modify `replay/video.py`, `replay/__main__.py`; Test `tests/test_moments.py`, `tests/test_video.py`

**Interfaces:**
- Produces: `find_moments(run_dir: Path) -> list[dict]` → `moments.json`: `{"id","type","decision_from","decision_to","stage","players","chat":[...],"score"}`, types `death`, `life_stolen`, `boss_killed` (if the map has a boss flag; else `stage_clear` covers it), `stage_clear`, `game_over`, `weapon_pickup`, `chat_burst` (≥3 messages within 10 decisions after ≥50 silent decisions). Window: 15 decisions before to 25 after the event (≈ 3 s / 5 s), clamped. `score` ranks for Shorts: +2 per chat message in the window, +3 life_stolen, +2 death, +2 boss/stage clear, +1 game_over.
- `render_video(run_dir, out, cfg, emu, start_decision=None, end_decision=None, layout="landscape", cards=True)`; viewport 1920×1080 or 1080×1920 by layout. With `cards`, a 3 s title card before the run (AI names, models, "they can talk to each other"), a 3 s stage-clear card after each `STAGE_CLEAR`, and a 6 s end card from `report.json` (side-by-side per-AI stats: deaths, score, kills, lead %, lives stolen, messages, median think time). Cards are silent video frames generated from `replay/cards.py` states; audio gets matching silence so A/V stays in step.
- CLI: `python -m replay render RUN_DIR --out F [--from D --to D] [--layout vertical] [--no-cards]`, `python -m replay moments RUN_DIR`, `python -m replay short RUN_DIR MOMENT_ID --out F` (= vertical, the moment's range, no title/end cards, a 1.5 s opening caption naming the moment type).

- [ ] **Step 1: Failing tests:** moments on fixture tapes (a death yields one `death` moment with clamped window; a steal yields `life_stolen` ranked above a lone death; a chat burst after silence detected; ids stable across runs of `find_moments`). `video`-marked: a 30-decision practice tape renders landscape at 1920×1080 and vertical at 1080×1920 (`ffprobe` width/height), audio duration within 1 frame of video duration with cards on.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Render one practice run landscape and its top moment as a Short; open both and check by eye. Commit `feat: moments, cards, landscape and vertical renders`.

### Task 11: Rulebook, briefs, runbook, journal, README

**Files:** Rewrite `rules/RULES.md`, `rules/BRIEF-player.md`, `rules/BRIEF-audit.md`, `rules/RUNBOOK.md`, `README.md`; Create `docs/journal/README.md`; Modify `tests/test_rules_docs.py`

- [ ] **Step 1:** RULES.md, keeping mk's structure and its wire, timing, slow-vs-down and workspace sections word for word where they still apply, and changing: §1 a run and a series (spec §6), both are a team, no winner between them; §3 messages (`hello`, `decide` with `run_id`, `run`, `stage`, `partner_said`; `run_over`; reply with `why` and optional `to_partner`); §4 buttons `up down left right jump fire`, Start/Select not available; facts reference (every field from Task 4, life stealing as found); §7 what a player may do — the model picks every move; `to_partner` is written by the model, never by code; no other channel to the partner; no reading or interfering with the other side's files or processes; "talk when you have something to say"; §8 practice/training (training tapes keep `to_partner`, `why` stripped).
- [ ] **Step 2:** `test_rules_docs.py` checks every example message in RULES.md validates with the real code (as mk's does) and that RULES numbers match `contra.toml`. Run → PASS.
- [ ] **Step 3:** RUNBOOK: the stage order from spec §10, with **before every AI step: `pgrep -u mkclaude; pgrep -u mkchatgpt` show nothing and `../mk` has no running match**. Journal README: what to log (date, finding, numbers, screenshot path) and that each AI build session's transcript is saved there.
- [ ] **Step 4:** README in mk's style (poster later), status table for the stages. Run full suite `uv run pytest -q` → all pass (rom/video tests run, since ROM and core are present). Commit `docs: co-op rulebook, briefs, runbook and journal`.
