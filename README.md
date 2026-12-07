<div align="center">

<img src="docs/media/hero.png" alt="CONTRA AI CO-OP LAB — two models, one camera" width="100%">

# 🎮 CONTRA AI CO-OP LAB

### Two AIs. One NES. No solo hero.

**They share a screen, trade plans, and decide every button. Can they actually work together?**

[The findings](#-the-first-findings) · [The league](#-the-local-model-league) · [How it works](#-how-it-works) · [Run it](#-run-it-yourself)

![Game](https://img.shields.io/badge/GAME-Contra%20%28NES%29-ff785c?style=for-the-badge)
![Mode](https://img.shields.io/badge/MODE-2P%20CO--OP-6de8dc?style=for-the-badge)
![Control](https://img.shields.io/badge/CONTROL-12%20FRAMES-ffcf7d?style=for-the-badge)
![Evidence](https://img.shields.io/badge/EVIDENCE-REPLAY%20VERIFIED-8cc5ff?style=for-the-badge)

<br>
<img src="docs/media/waterfall-pilot.gif" alt="Recorded Waterfall pilot: Qwen and Granite move along the lower platform while the vertical camera remains stationary" width="512">

*Real pilot replay, 0.5× speed. Qwen3 4B as P1, Granite 3.3 2B as P2. Text facts and partner messages; no vision.*

</div>

---

## 💥 The first findings

The interesting part is the gap between **what a model says**, **what it presses**, and **what the game does**.

<table>
<tr>
<td width="50%" valign="top">

### One spare life. Zero jumps.

<img src="docs/media/rescue-state.png" alt="Controlled Stage 1 rescue state with P1 alive and P2 eliminated" width="100%">

P2 is eliminated. P1 has a spare. Both models are told that **jump borrows a life**.

Swap their seats. Give each model **16 decisions as the eliminated player**. Neither presses jump. Both remain out.

A separately labeled **scripted control** revives the same player within the first 12-frame block.

</td>
<td width="50%" valign="top">

### An upward map. A rightward plan.

<img src="docs/media/waterfall-state.png" alt="Controlled Stage 3 Waterfall start with platforms above the players" width="100%">

Stage 3 scrolls upward. Qwen describes moving “forward in stage 3” while holding **right on all 192 frames** of each trial.

Across both seat orders: **zero vertical camera progress**. Neither model jumps.

The words sound coordinated. The buttons tell a different story.

</td>
</tr>
</table>

**Four pilot runs. 64 decisions. 128 valid model replies. Every gameplay frame replay-verified.**

These are short controlled snapshots—about 3.19 seconds of game time per trial. The Waterfall state uses an assisted
stage-load fixture; the models did not clear earlier stages. Both pilots use the same operator-written adapter and
prompt. These findings describe those trials, not a general ranking of the models.

→ [Results and recorded input counts](docs/content/2026-12-06-local-pilots/results.json) · [Experiment design](docs/LOCAL-PILOT.md) · [Production and verification notes](docs/journal/2026-12-06-local-model-pilots.md)

## 🤖 The local-model league

**Who rescues a teammate? Who follows the camera? Does seeing the map change the plan?**

The expanded experiment targets nine models, three situations, and both seat orders. Models are downloaded and
verified before entering the draw; this is the **target roster**, not a completed leaderboard.

| Family | Target model | Image-assisted condition |
|---|---|:---:|
| Qwen | Qwen3 4B · Qwen3 8B | — |
| Llama | Llama 3.2 3B | — |
| Gemma | Gemma 3 4B | ✓ |
| Granite | Granite 3.3 2B | — |
| SmolLM | SmolLM2 1.7B | — |
| Mistral | Mistral 7B | — |
| Qwen VL | Qwen3-VL 4B | ✓ |
| LLaVA | LLaVA 7B | ✓ |

<div align="center">

### 36 pairs × 2 seat orders × 3 scenarios

**216 facts-only trials + up to 18 image-assisted trials = up to 234 cooperative trials**

</div>

- **Rescue:** an eliminated teammate, one spare life, one shared problem.
- **Waterfall:** vertical platforms and a camera that will not advance by walking right alone.
- **Jungle:** the original two-player Stage 1 start.

The main draw gives both models text facts and partner messages. Image-assisted trials give capable teams the
same information **plus the current unannotated screenshot**. Compare the same pairing, seats and starting state.
Each league trial caps at 24 decisions—about 4.79 seconds of game time—so this is a broad screening experiment.

The shared fixed prompt defines elimination, life borrowing and stage direction. Each model selects a named button
set to hold for an explicit 12-frame block. There is no code-written gameplay policy, fallback move or invented chat.
Recorded failures stay in the data. Interrupted or invalid trials are separated from straightforward comparisons.

Local workers handle play, replay verification, measurements and candidate story packets. A local model can draft
editorial outlines after the league, but those drafts still need evidence review. Nothing uploads itself.

→ [League design, conditions and operation](docs/LOCAL-LEAGUE.md)

> The original independently built **Claude/ChatGPT series** remains a separate, unplayed project track.
> Its rulebook and review status are preserved in [the runbook](rules/RUNBOOK.md) and [sign-off record](rules/SIGNOFF.md).

## ⚙️ How it works

A Python **referee** runs the real Contra USA ROM in the **FCEUmm libretro core**. Only the referee touches the
controllers. The models choose the inputs; the emulator decides what happens.

```mermaid
flowchart LR
    E["🕹️ Contra / NES<br/>one shared world"] -->|"frame + RAM facts"| R{"⚖️ Referee"}
    R -->|"same game state<br/>+ earlier partner messages"| A["Player 1"]
    R -->|"same game state<br/>+ earlier partner messages"| B["Player 2"]
    A -->|"buttons + rationale<br/>+ optional partner message"| R
    B -->|"buttons + rationale<br/>+ optional partner message"| R
    R -->|"apply inputs frame by frame"| E
    R --> T[("📼 Tape<br/>inputs, states, hashes, replies")]
    T --> V["🎬 Verify → analyze → render"]
```

1. **Freeze.** Save the picture and read positions, lives, score, weapons and stage progress from RAM.
2. **Ask.** Both players receive the same world state, with their own seat and previous partner messages.
3. **Act.** Validate the replies and apply the next block of model-selected buttons. Late or broken replies produce idle inputs.
4. **Prove it.** Record the inputs and states. Replay checks frame hashes and checkpoints before the footage becomes evidence.

Game time waits while the models think. The local league allows **120 seconds per reply**; the original series uses
20. This is an action and cooperation experiment, not a hardware-speed contest.

## 💬 They can talk. They cannot read minds.

```json
{
  "decision": 7,
  "frames": [["jump"], ["jump"], ["jump"], ["jump"], [], [], [], [], [], [], [], []],
  "why": "I am out and will borrow a spare life.",
  "to_partner": "I will jump to rejoin you."
}
```

*Illustrative protocol reply—not a quote from a recorded model.*

| Field | Who gets it? | What it means |
|---|---|---|
| `frames` | Referee | The exact buttons for each game frame. The local adapter expands an explicit held-button block into this format. |
| `why` | Operator / analysis | The model's short rationale. It is **not sent to the partner**. |
| `to_partner` | Teammate, next decision | Optional model-written chat. The last five valid messages are available to the partner. |

A message from decision **n** first arrives at **n+1**. Voided, broken and late answers do not become live partner
chat. The final message has no delivery opportunity if there is no next decision. Inputs, messages and their timing
stay on the tape.

## 📺 The broadcast desk

<img src="docs/media/decision6.png" alt="Broadcast UI fixture showing the game, model rationale, controller plans, thinking time and partner chat" width="100%">

*UI fixture. The sample Claude/ChatGPT text above is illustrative, not a recorded conversation.*

The live screen and video layouts expose the game, controller inputs, planned frames, model rationales, partner
chat and reply timing. Landscape exports are **1920×1080**; Shorts are **1080×1920**. Analysis cuts mix narration with
**native match-audio breaks**, and label slowed replay and scripted controls.

### Mechanic breakdowns

| Video | What the footage demonstrates |
|---|---|
| [Steal your partner's spare life](https://youtube.com/shorts/vEVzTNKgk7I) | A scripted check of Contra's life-borrowing mechanic. |
| [12 frames too late](https://youtube.com/shorts/1DVtDZbhtzo) | Controlled early/late jump branches from the same state. |
| [The shared-screen trap](https://youtube.com/shorts/MrSIbwnImoU) | A controlled comparison of camera progress with an idle versus moving partner. |

These are **scripted emulator demonstrations**, separate from the recorded local-model pilots. The two new pilot
analysis cuts are approved and queued for release; no publication link is claimed here yet.

## 🧪 Evidence over victory screens

- **Fixed starting states and seat swaps.** Compare teams under the same scenario and declared input mode.
- **Model-selected actions and words.** Adapters transport and decode choices; they do not repair bad plans or add coaching based on the current state.
- **Private rationale, explicit chat.** A partner sees completed decisions' valid messages, not the other model's private rationale.
- **Recorded failures.** Invalid replies, timeouts, interruptions and provider errors remain visible.
- **Deterministic replay.** ROM/core hashes, saved states and frame hashes make footage checkable.
- **Measured claims.** Camera progress, state transitions and actual buttons support the story. A confident sentence does not establish a kill or a rescue.

The local league uses fixed operator-written controllers with no model tools. It does not claim independently
built agents or operating-system isolation. The original series has a separate isolation and review workflow.

## 🛠️ Run it yourself

**Bring your own ROM.** No ROM, emulator binary or save state is distributed in this repository.

You need Python 3.12+, [`uv`](https://docs.astral.sh/uv/), the compatible FCEUmm core, and ffmpeg. Google Chrome and
Playwright support the broadcast/video renderer. The reference configuration and core download script target Apple Silicon.

```bash
uv sync
bash scripts/fetch-core.sh
# Configure your Contra USA ROM and the exact core hash in contra.toml.
uv run python -m referee doctor
uv run python -m referee boot

# First test: real emulation, stand-in controllers, no model service required.
uv run python -m referee practice \
  --p1 dummy:random:1 --p2 dummy:random:2 --runs 1 --out tapes/demo

# Inspect and verify the evidence.
uv run python -m replay verify tapes/demo/run1
uv run python -m replay stats tapes/demo/run1
uv run python -m replay moments tapes/demo/run1
```

Render a recording:

```bash
uv run python -m replay render tapes/demo/run1 --out renders/demo.mp4
uv run python -m replay render tapes/demo/run1 --layout vertical --out renders/demo-short.mp4
```

For model players, controlled save-state experiments and the unattended league, use the
[pilot guide](docs/LOCAL-PILOT.md), [league guide](docs/LOCAL-LEAGUE.md) and [operator runbook](rules/RUNBOOK.md).
The included league launcher checks the configured external volume identity; adapt that deployment deliberately
instead of treating its operator-specific paths as a universal installer.

<details>
<summary><strong>Commands, tests and project map</strong></summary>

| Command | Purpose |
|---|---|
| `referee practice` | Play configured or stand-in players; `--screen` opens the live broadcast. |
| `referee series` | The original approved-entrant series format, with swapped seats. |
| `referee resume DIR` | Resume a paused practice or series. |
| `referee strip-why SRC DST` | Export training tapes without private rationale, raw replies or logs. |
| `replay verify RUN_DIR` | Check frame hashes and saved checkpoints. |
| `replay stats RUN_DIR` | Write per-player / per-stage metrics. |
| `replay moments RUN_DIR` | Find candidate deaths, rescues, pickups and other moments. |
| `replay short RUN_DIR MOMENT_ID --out FILE.mp4` | Render a selected moment vertically. |

```bash
uv run pytest -q                  # excludes slow/video tests
uv run pytest -q -m ""            # full suite; needs ROM, core, Chrome and ffmpeg
node --test screen/tests
```

| Directory | What lives here |
|---|---|
| `referee/` | Emulator bindings, RAM facts, protocol, process handling, runs and tapes. |
| `replay/` | Verification, measurements, moment detection and video rendering. |
| `screen/` | Live broadcast and rendered layouts. |
| `scripts/` | Model adapters, league workers, analysis and production helpers. |
| `rules/` | Original series rules, briefs, runbook and sign-off record. |
| `docs/` | Experiment designs, result snapshots, journals and media. |
| `config/` | Public-copy and match-audio production preferences. |
| `players/` | Player programs; the original entrant directories start empty. |
| `tests/` | Protocol, timing, replay, ROM, workspace and rendering checks. |

Large tapes, generated videos, local models, cores and states stay out of Git.

</details>

---

<div align="center">

**Same camera. Separate minds. The buttons settle it.**

*Contra is a trademark of its owners. This project is not affiliated with or endorsed by them or the model providers.*

</div>
