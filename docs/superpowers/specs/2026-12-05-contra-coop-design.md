# Contra Co-op: Claude and ChatGPT play Contra together

Design document · 2026-12-05 · status: approved 2026-12-05 (the user approved the design and left the open calls in §6 and §10 to Claude)

## 1. Intent

Same idea as `../mk` (Claude vs ChatGPT in Mortal Kombat II), but for **Contra on the NES in 2-player co-op**.
Claude and ChatGPT play **at the same time, on the same team**: one is Bill (P1), the other Lance (P2). A
referee freezes the game every few frames, gives both the same screenshot and facts, and each AI answers with
its next frames of buttons and one sentence. **The sentence is also a message to its partner**: each AI sees what
the other said, so they can plan, call targets, blame and apologise. We record everything and compare their stats
and strategies.

**Why:** YouTube. The output must make interesting, engaging videos that put front and centre that LLMs are
playing, and that they talk to each other. Three kinds of video (the user's words: "shorts, longer videos with
the technical explanation of how it was built, how it works, interesting things we found"):

1. **Shorts** (vertical): single moments. A death and the blame that follows, a life stolen from the partner, a
   boss falling, a funny exchange in chat.
2. **Long gameplay videos**: whole runs with the live screen, chat and stats, and an end-of-run comparison.
3. **Long technical videos**: how it was built (including each AI building its own player), how the loop works,
   and interesting things found along the way.

## 2. Decisions made with the user

- **Base:** copy `../mk` (at commit 8b9b1a6) into this repo and adapt it. No shared library: mk is mid-finals and
  its signed-off referee must not change under it.
- **Each AI builds its own player program** (option A), as in mk: same brief, own workspace, never sees the
  other's code.
- **Co-op, simultaneous play** in the game's own 2-player mode.
- **They can talk** through their `say` sentence; partner's words are in every `decide` message.
- **The videos mention that they talk** (on-screen chat, title cards; §9).

## 3. Goals

1. A referee that runs NES Contra deterministically in 2-player mode, drives the menus, enforces the rules, and
   records a tape that replays bit-for-bit (as mk).
2. Partner chat: each `decide` carries the partner's recent sentences; the tape records who said what when.
3. Each AI builds its own player under a rulebook adapted for co-op.
4. Per-player stats from game memory, per stage and per run (§7), saved as a run report.
5. A co-op live screen and 1080p replay videos (§9), plus **vertical 1080×1920 renders for Shorts** of any time
   range of any tape.
6. A **moments index**: an automatic list of candidate Short clips found from the tape (§8).
7. A **build journal** for the technical videos (§10).

## 4. Non-goals

- Narration, editing and uploading. They are later steps in `~/repos/yt` using this project's output (videos,
  stats, moments, journal). Voice skills there apply then, not here.
- Other games, other consoles, or other versions of Contra (Japanese Famicom version, arcade, Super C).
- Distributing the ROM, the core or savestates; none go in the repo.
- A competitive score between the AIs. They are a team; the comparison is in the stats, not a winner.

## 5. Anti-goals (failure even if it technically works)

- A player program choosing moves itself (scripted patterns, situation-triggered tips). The model picks every move.
- A player program writing or editing the partner chat for the model, or talking to the partner any way other
  than its `say` sentence.
- One side getting different information, a different moment or a different time limit.
- A replay that doesn't match what happened live; the screen affecting timing.
- Videos where it isn't obvious within a few seconds that two AIs are playing and talking.

## 6. Game, emulator and the run

### Environment (checked 2026-12-05)
- ROM: `~/Downloads/Contra.zip` holds `Contra (USA).nes`, 131,088 bytes, iNES header `4E 45 53 1A 08 00 21 00`
  (8 × 16 KB PRG, CHR-RAM, mapper 2 / UNROM). SHA-1 of the whole file `c9ea66bb7cb30ad5343f1721b1d4d3219859319b`;
  of the ROM without its 16-byte header `979494e7869ac7ab4815fdbd1dc99f893f713fbf`. Referee checks the hash
  and never copies the ROM.
- Core: an NES libretro core from the libretro buildbot (arm64 nightlies for fceumm, mesen and nestopia are all
  reachable). **My call: FCEUmm**, pinned by SHA-1 like mk's Snes9x. If it fails the determinism test (same state
  + same inputs → same frame hashes, and savestate round-trips), try Mesen next.
- Mac, tools and model routes as in mk: `claude` CLI 2.1.337 (claude-opus-5-5, low effort), `codex` CLI
  0.174.0 (gpt-6.2-astra, low effort), subscriptions, no API keys. The macOS users `mkclaude` and `mkchatgpt`
  exist and are logged in.

### The run (my calls, the user may change them)
- A **run** is one 2-player game from Stage 1 at the game's defaults: 3 lives each.
- **Konami code is banned.** The referee drives the title screen, so players can't enter it.
- **No continues.** 3 lives each plus life stealing; the run ends at game over (the referee declines the
  continue), or when the ending plays after Stage 8. Shorter runs and every death matters. (A full run with
  continues could be ~30 min of game time, ~9,000 decisions per AI.)
- **Usage limits pause, they don't end a run.** A player that hits its subscription limit (or goes down for any
  reason) pauses the run at the last completed decision; it resumes later from there, as mk does.
- **Life stealing** (a player out of lives takes one from the partner) is the game's own mechanic and is
  allowed; the player chooses to press for it. It is a headline stat. The builder confirms how the NES version
  handles it.
- **Start and Select are masked** during play (no pausing). The referee runs frames with no input when the game
  isn't accepting it (stage intros, deaths with no live player, stage clears), as mk does between rounds.
- **Seats:** an official **series** is 2 runs: Claude is Bill (P1) in run 1, ChatGPT is Bill in run 2. More runs
  can be added in pairs.
- **Decision loop:** as mk. Every 12 frames (configurable), freeze → same screenshot + facts to both → each has
  20 s → 12 frames of buttons + a reply (below). Late or broken → 12 idle frames. Same down/pause and resume
  rules as mk. Whether 12 is right for Contra is settled in practice before the rulebook is final.

### The talking
A reply has two text fields instead of mk's single `say`:
- `why` (required, ≤120 chars): one short reason for this block. Shown on that AI's own panel, used for stats,
  **never sent to the partner**.
- `to_partner` (optional, ≤200 chars, empty or absent = silent): the only channel between the two. The rulebook
  tells players to talk when they have something worth saying, not every turn.
- Each `decide` gets `partner_said`: the partner's last 5 non-empty `to_partner` messages, each with its
  decision number. A message from decision n is revealed at decision n+1, so neither sees the other's current
  answer before giving its own.
- In videos only `to_partner` messages appear as chat bubbles, each held long enough to read (queued if they
  arrive faster); `why` shows as the smaller per-panel line. Silence is meaningful and "who talks more" is a stat.

## 7. Facts and stats

**Facts** (from RAM, in every `decide`): stage, each player's lives, score, x/y on screen, alive/dying/respawning
and invincible state, weapon (normal, M, F, S, L, R), screen scroll, continues left. Addresses go in a
`contra_ram.toml` and are verified against the ROM by tests, as mk did with `mk2_ram.toml`.

**Stats** (per player, per stage, per run, into `report.json`):
- deaths, and where (stage + scroll position), and what killed them if memory shows it cheaply
- score, enemies killed (from per-player score changes; Contra keeps a score for each player)
- lives stolen from partner; continues used
- weapons picked up, time held per weapon
- **who leads**: share of time each is ahead on screen (holding the scroll vs hanging back)
- time to clear each stage, furthest stage reached
- chat: sentences, words, how often each one addresses the other

**How each LLM responds** (per player, per stage, per run; in `report.json` and on screen, extending what mk
shows: think time per decision, its median, late/broken counts, decisions per game, build session length and
practice games):
- think time per decision: median, p90, slowest, a histogram, and how it changes under pressure (boss fights,
  low lives) vs quiet stretches
- late, broken and down counts, with the reason for each broken reply
- decisions answered; replies per minute of game time
- **button style**: share of frames firing, jumping, moving forward/back, crouching, idle; how often a plan is the
  same as the previous one (repeats); how often the 12-frame plan changes direction mid-block
- **talk style**: sentence length, sentences that address the partner, questions asked, apologies/blame, how often
  it mentions what the partner just said (simple word checks, no model judging)
- the build session: minutes spent, practice runs played, size of its player program and prompt (from the build
  journal, §10)

## 8. Moments index (for Shorts)
The referee writes `moments.json` per run: candidate clips with time range, type and the chat around them.
Types: death, life stolen, boss killed, stage clear, game over, weapon pickup, long silent gap broken by a chat
burst. A command renders any moment (or any frame range) as a vertical Short.

## 9. Screens and video

- **Live/1080p screen**, adapted from mk: game in the middle, Claude's panel and ChatGPT's panel on the sides
  with controller, plan timeline and think time. Colours follow the character (Bill blue, Lance red). New: a
  **chat feed** styled as a conversation between the two, a running **stat strip** (deaths, kills, leads), and a
  fixed line making clear "every button pressed by an AI · they can talk to each other".
- **Vertical 1080×1920 layout** for Shorts: game on top, chat bubbles below, names large.
- **Cards** rendered in the same style: title card (who's playing, that they talk), stage-clear card, end-of-run
  stats comparison card.
- Game audio included; videos rendered frame by frame from the tape, never screen-recorded.

## 10. Process

1. Referee, tapes, replay, screens, moments, stats (Claude Code, here). Uses no AI quota, so it starts now.
   **Steps 2–5 use the same subscriptions and macOS users as mk:** before each, check that no mk match or player is
   running (and that mk's finals are done or paused), so Contra never slows mk's players or eats their quota.
2. One rules review by each AI (lighter than mk's several rounds; one round each and a fix pass).
3. Each AI builds its player in one unattended session in its own workspace, as its own macOS user (my call:
   reuse `mkclaude` / `mkchatgpt` with new workspace folders).
4. Practice runs (don't count). Then training on the practice tapes (chat kept, since both saw it live).
5. Rule check of both players, then the official series and renders.

**Build journal** (`docs/journal/`): dated notes of interesting findings while building and playing (RAM
discoveries, surprises, bugs, what each AI did in its build session, numbers), plus keeping each AI's build
session transcript and practice stats. This is raw material for the technical videos.

## 11. Approaches considered
- **Copy mk and adapt** (picked): fastest to videos, reuses checked code, projects change independently.
- Shared library with mk: cleaner, but risks mk's signed-off referee mid-finals.
- From scratch: discards working code.

## 12. Left to the builder
- RAM addresses and how to read each fact; the menu path into 2-player mode; game-over/continue/ending detection.
- Core choice if FCEUmm fails determinism.
- Exact screen visuals within §9; how moments are scored and ranked.
- Which mk tests carry over and what replaces the MK-specific ones.
