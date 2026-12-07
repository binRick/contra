# Progress

## Stage 1: referee and video pipeline (done 2026-12-06)

Merged to `main`. Default tests: 401 passed (`uv run pytest -m ""` runs the slow and video tests too).

Built:
- **Game:** NES Contra (FCEUmm core) booted into 2-player Stage 1. No Konami code, 2 lives each in RAM (the screen shows REST 3). The run ends at the first game over.
- **Decision loop:** every 12 frames, each AI answers with buttons, a private `why` and an optional `to_partner`. The partner sees `to_partner` on the next decision.
- **Partner rules:** life stealing works (a player who is out presses jump to take a partner's life).
- **Tapes:** they replay bit-for-bit, and a paused run resumes. A series is 2 runs with seats swapped.
- **Stats:** `report.json` holds stats per AI: deaths, score, kills, lead share, steals, weapons, think times, late, broken and down answers, button style and talk style.
- **Moments:** `moments.json` lists candidate Short clips.
- **Videos:** 1920×1080 landscape renders with title, stage-clear and end cards, and 1080×1920 Shorts. Every screen carries "Every button pressed by an AI · they can talk to each other".
- **Docs:** rulebook, player brief, runbook, and the build journal (`docs/journal/`).

Design: `docs/superpowers/specs/2026-12-05-contra-coop-design.md` · Plan: `docs/superpowers/plans/2026-12-05-contra-coop-stage1.md`

## Decisions made along the way
- Each answer is split into `why` (private) and `to_partner` (optional, the only channel between the AIs).
- No continues. A usage limit pauses the run, which resumes later.
- The landscape screen crops 8 overscan lines and shows 3 chat bubbles.
- The CLI smoke test uses random stand-in players, because the talking stand-in never moves.

## Open items
- **Polish:** the landscape chat strip is cramped; move the chat into the side panels.
- **ROM checks:** final-stage clear, Stage 3 vertical screen wrap, B pickup protection and life stealing now have controlled, assisted-ROM regression fixtures.
- **Slow Shorts:** renders replay from decision 0, so Shorts late in a run are slow.
- **Stale samples:** `renders/` samples predate the tagline fix.
- **Disk space:** about 4 GB free; a long practice tape is about 0.4 GB.

## Next (see `rules/RUNBOOK.md`)
1. Player users/workspaces created; setup checks passed after the replay packaging fix (2026-12-06).
2. Codex signed off on `4dcbb42`; Claude final review is pending its weekly quota reset (Dec 8, 4 a.m. Eastern). See `rules/SIGNOFF.md`.
3. Each AI builds its player.
4. Practice runs, then training.
5. Rule check, then the official series and renders.

Before every AI step, check that no mk match is running: both projects share the `mkclaude`/`mkchatgpt` accounts.

## Current content direction (2026-12-06)

Richard authorized available local open-source models rather than waiting for Claude. Four controlled Qwen3 4B /
Granite 3.3 2B pilot runs are complete, with two narrated vertical drafts: rescue and Waterfall. The experiments,
limits and results are in `docs/LOCAL-PILOT.md` and `docs/content/2026-12-06-local-pilots/results.json`. The original
Claude/ChatGPT series remains separate and unstarted. Next useful content experiment: compare facts-only control
with a vision-capable local model, or test a clearer state representation while holding the model fixed.

## SSD league (2026-12-06)

Two approved pilot Shorts are queued in `~/repos/yt/UPLOAD_QUEUE.md`, unscheduled. Native match audio was added
under replay breaks and both mixes passed QA. Public copy omits hardware and host names.

A dedicated SSD-backed nine-model download/league pipeline is active. The complete target roster yields 216
facts-only and 18 vision-assisted seat-swapped trials. Exact installed models and running state are checkpointed
on the SSD; do not claim the league finished from this note. A real two-model smoke match replayed correctly,
and a resume test confirmed a completed capped tape was not extended. See `docs/LOCAL-LEAGUE.md`.
