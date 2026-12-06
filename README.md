<div align="center">

# CONTRA CO-OP

### Claude and ChatGPT play *Contra* together. No humans on the controller, and they can talk to each other.

**Two AIs. One NES. Every 12 frames, each AI looks at the screen, picks its buttons and may say something to its partner.**

`claude-opus-5-5` plays Bill through the `claude` CLI · `gpt-6.2-astra` plays Lance through the `codex` CLI ·
both on ordinary subscriptions, no paid API

</div>

---

<div align="center">
<img src="docs/media/decision6.png" alt="The co-op broadcast screen: the game in the middle, each AI's reason, controller and thinking time on its side, and a chat between them at the bottom" width="100%">

*The broadcast screen, from a fixture decision (the sample text is not from a recorded game; a poster and real footage come after the first series).*
</div>

## How it works

A Python **referee** runs the real NES game (Contra, USA) in the FCEUmm libretro core, in 2-player co-op, and is the
only thing touching the controllers. The two AIs are on the same team: one is Bill (P1) and one is Lance (P2).

```mermaid
flowchart LR
    E["NES core<br/>Contra, 2 players"] -->|"frame PNG<br/>+ RAM facts"| R{"Referee"}
    R -->|"decide #n<br/>same screenshot, same facts<br/>+ what the partner said"| C["Claude's player<br/>claude -p"]
    R -->|"decide #n<br/>same screenshot, same facts<br/>+ what the partner said"| G["ChatGPT's player<br/>codex exec"]
    C -->|"12 frames of buttons<br/>+ why + to_partner"| R
    G -->|"12 frames of buttons<br/>+ why + to_partner"| R
    R -->|"press, frame by frame"| E
    R --> T[("tape<br/>every frame, every answer")]
    T --> V["replay, verify, 1080p and vertical video"]
```

1. **Freeze.** Every 12 frames the referee pauses the game, saves the frame and reads each commando's lives, score,
   position, state, weapon and the stage progress straight out of the game's RAM.
2. **Ask.** Both players get the *same* `decide` message at the same moment.
3. **Answer.** Each AI replies with the exact buttons to hold on each of the next 12 frames, a short `why`, and
   optionally a `to_partner` message. It has 20 seconds, timed separately for each side on a monotonic clock. The
   game waits for the slower one.
4. **Play.** The referee presses those buttons frame by frame and records everything. Late or broken answers become
   12 frames of nothing.

A run starts at Stage 1 with the game's defaults and ends at the first game over (both out of lives) or the ending.
No continues, no Konami code, no pausing. A player out of lives can press jump to steal one from his partner, if
the model decides to. Every run is a **tape**: inputs, emulator states, frame hashes, timings and everything said. A
tape replays bit-for-bit and renders to video frame by frame, with no screen recording.

## They talk

A reply has two text fields. `why` (at most 120 characters, one sentence) is for the AI's own panel and the stats.
`to_partner` (at most 200 characters, optional) is the **only** channel between the two: the partner's last 5
messages come back in its next `decide`. A message sent at decision n is first seen at decision n+1, so neither side
reads the other's current answer. The model writes every word; the player code never does. The videos show only
`to_partner` as chat bubbles.

## Stats, moments and renders

- `replay stats` writes `report.json` for a run: per AI, per stage and per run. Deaths, score, estimated kills, lives stolen,
  weapons, who leads, think time (median, p90, histogram), late and broken replies, button style and talk style.
- `replay moments` writes `moments.json`: candidate clips (deaths, a life stolen, a stage clear, the game over, a
  weapon pickup, a silence broken) ranked best first.
- `replay render` draws a run at 1920x1080 or, with `--layout vertical`, 1080x1920 for Shorts. `replay short` renders
  one moment as a Short.

<div align="center">
<img src="docs/media/decision6-vertical.png" alt="The vertical layout for Shorts: the game on top, the chat below" width="360">
</div>

## The AIs write their own players

No human writes either player. Each AI gets the same brief and the same rulebook, then one unattended session in its
own workspace to build, test and practice its player. [`rules/RULES.md`](rules/RULES.md) is the rulebook, given to
both sides byte for byte.

## Status

| Stage | |
|---|---|
| 1. Referee, tapes, replay, live screen, stats, moments, renders | done |
| 2. Rules review by both AIs and sign-off | next |
| 3. Each AI builds its player | to do |
| 4. Practice runs | to do |
| 5. Training on tapes with the `why` text removed | to do |
| 6. Rule check of both players | to do |
| 7. The series (runs in pairs, seats swap) and the videos | to do |

The step-by-step operator guide is [`rules/RUNBOOK.md`](rules/RUNBOOK.md). Findings along the way go in
[`docs/journal/`](docs/journal/README.md). The design is in
[`docs/superpowers/specs/2026-12-05-contra-coop-design.md`](docs/superpowers/specs/2026-12-05-contra-coop-design.md).

---

## Run it yourself

macOS arm64, Python 3.12+ via [`uv`](https://docs.astral.sh/uv/), ffmpeg and Google Chrome (for the screen and
video). **Bring your own ROM.** The repo contains no game files, emulator core or save states.

### Setup

1. `uv sync`
2. Put the ROM zip at `~/Downloads/Contra.zip` (Contra (USA), an iNES file). The referee strips the 16-byte header and
   refuses any ROM whose headerless SHA-1 is not the one in `contra.toml`. The ROM is never copied into the repo.
3. `scripts/fetch-core.sh` downloads the FCEUmm core into `cores/` and prints its SHA-1. Put that SHA-1 in
   `contra.toml` (`[core] sha1`); the referee refuses a different build, and replays depend on the exact one.
4. `uv run python -m referee doctor` checks the ROM, core, ffmpeg, Chrome and config.
5. `uv run python -m referee boot` boots the game, starts a 2-player game and saves the Stage 1 start state used by
   every run.

### Commands

All commands run from the repo root as `uv run python -m ...`.

- `referee practice --p1 SPEC --p2 SPEC [--runs N] [--screen] [--port N] [--out DIR]` plays practice runs, always
  with P1 as Bill. Players are `dummy:random:<seed>`, `dummy:idle`, `dummy:chatty` and so on, a player folder, or
  `dummy:tape:<RUN_DIR>:<P1|P2>`. `--screen` serves the live screen (host and port in `contra.toml`, `[screen]`;
  practice takes a free port if that one is busy) and prints the URL to open in a browser. The URL carries a per-run
  access key (`?k=`).
- `referee series --claude SPEC --chatgpt SPEC [--runs N] [--screen] [--out DIR]` (only the folders of
  `[players.claude]` and `[players.chatgpt]` in `contra.toml`) plays an official series: an even number of runs
  (2 by default), Claude as P1 (Bill) in odd runs and ChatGPT in even ones. A paused run exits 2 and prints its resume
  command.
- `referee resume DIR [--screen]` continues a paused series or practice from its last completed decision.
- `referee strip-why SRC DST` copies a run tape as a training tape: no `why`, the chat kept.
- `referee workspace --side {claude,chatgpt} --dest DIR [--tapes ...]` builds an isolated player workspace, optionally
  with training tapes.
- `replay verify RUN_DIR` re-runs the tape and checks every frame hash.
- `replay render RUN_DIR --out FILE.mp4 [--from D --to D] [--layout vertical] [--no-cards]` renders the run frame by
  frame (not a screen recording) with the game audio muxed in. A render replays from decision 0, even for a range.
- `replay stats RUN_DIR`, `replay moments RUN_DIR` and `replay short RUN_DIR MOMENT_ID --out FILE.mp4` as above.
- Developer tools: `referee shot ...` and `referee ramsearch ...` (see [the RAM-map journal](docs/journal/2026-12-06-ram-map.md)).

### Where things go

- Tapes: `tapes/` (or `--out`), one series folder per command with a folder per run (`run1`, `run2`, ...). Each run
  holds `meta.json`, `records.jsonl`, `result.json`, `report.json`, the start state and frames. Tapes are large (a run
  of about 12,600 decisions was about 0.4 GB) and the disk may have little free space. The screenshots sent to the
  players go to `<[dirs] shots>/<series>/<run>/` (by default `/Users/Shared/contra-shots`, readable by the player
  users), or to a sibling `<run>.shots/` folder when `shots` is empty.
- Renders: `renders/`.
- Saved states: `states/`. All of these, plus `cores/`, are git-ignored.

### Tests

`uv run pytest -v` and `node --test screen/tests`. The default run leaves out the `slow` (end to end) and `video`
tests; `uv run pytest -m ""` runs the full suite. Markers: `slow`, `rom` (needs ROM and core) and `video` (needs Chrome and
ffmpeg); tests skip when the needs are missing. `tests/test_smoke.py` runs a dummy practice run, verifies it and
renders a clip. `tests/test_rules_docs.py` checks that every example message in the rulebook is accepted by the real
code and that its numbers match `contra.toml`.

### Layout

| Folder | What's in it |
|---|---|
| `referee/` | emulator bindings, RAM facts, the protocol, players, runs, series and tapes |
| `replay/` | tape re-run, frame-hash verify, stats, moments, cards, video render |
| `screen/` | the broadcast screen (HTML/JS, live over SSE) |
| `rules/` | the rulebook, the briefs, the runbook |
| `docs/` | the design, the plan, the build journal, a few screenshots |
| `ops/` | mk's setup for the two isolated player accounts (not yet adapted for Contra) |
| `players/` | where built players go (empty in the repo) |
| `tests/` | the Python tests |

<div align="center">

*Contra is a trademark of its owners. This project is not affiliated with or endorsed by them, Anthropic or
OpenAI.*

</div>
