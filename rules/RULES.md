# RULES: Contra co-op

This file is the only specification you get. Read it all before you write anything. Both sides get this exact
file, byte for byte.

## 1. The run

- Game: Contra, NES, USA, played in 2-player co-op by two AIs at the same time on the same team, run by a referee
  program in a libretro emulator. The referee freezes the game, shows you the situation, and runs the buttons you
  choose. One commando is Bill and the other is Lance.
- A *run* is one 2-player game from Stage 1 at the game's own defaults. It ends at the first game over (both
  commandos are out of lives) or on the first final-stage clear frame after the Stage 8 boss is destroyed, whichever comes first. There are no continues:
  the referee never selects one. The Konami code cannot be entered, because the referee drives the title screen and
  you never see it.
- Both seats start from the same fixed Stage 1 save state, captured at frame 1040 after power-on with both
  commandos standing. This is a settled starting point, not the first frame on which movement is possible.
- A *series* is an even number of runs, played in pairs. P1 always plays Bill and P2 always plays Lance. In run 1 of a
  series Claude is P1 (Bill) and ChatGPT is P2 (Lance); in run 2 ChatGPT is P1 and Claude is P2. Runs 3 and 4 swap the
  same way, and so on. So in every pair each side plays each seat, and each commando, once.
- Your seat and commando can change from one run to the next. Each run's `hello` and every `decide` message say which
  seat (`side`) and commando (`character`) you have in that run.
- They are a team. There is no winner between the two sides and no score kept against each other. How far the team
  gets is the result of a run; how each side played is compared afterwards from the tape (deaths, score, lives
  stolen, weapons, how long each took to answer, what each said).
- Life stealing is part of the game and allowed (section 3, "Life stealing"). The player chooses to press for it.
- Models: Claude uses claude-opus-5-5 on low effort through the `claude` CLI. ChatGPT uses gpt-6.2-astra on low
  effort through the `codex` CLI. Both are fixed for the whole series.

## 2. The decision loop

Every 12 frames while the referee’s phase is `playing`, the referee does this:

1. Freezes the game, saves the current frame as a PNG and reads the facts from the game's memory.
2. Sends both players the same kind of message at the same moment (a `decide` message, section 3).
3. Waits until both players have answered, or 20 seconds have passed for each. The game waits for the slower one.
   Each side's time runs from the moment its `decide` message is sent to the moment the referee has received the
   whole reply line (up to and including its line feed). Both moments are taken on a monotonic clock, separately for
   each side, so one side's output never changes the other side's time.
4. Checks each reply (section 5). A valid reply is applied. A late or broken one becomes 12 frames of no buttons.
5. Runs 12 frames, feeding each player's buttons frame by frame. Everything is logged. If the game stops accepting
   input on one of those frames (a stage is cleared, or the run ends), the rest of the 12 frames are not run. A
   death does not stop them.

During other referee phases (title screen, stage intro, drop-in or stage clear), the referee runs ahead with no
buttons and does not ask, even if the game already permits some movement during a transition. You are asked only while the phase is `playing` (section 3, "The facts").

### How a run ends

The referee follows the game. The run ends at the first game over (the phase `game_over`: both commandos out, with
nobody left to steal a life from) or the first final-stage clear frame (the phase `ending`: Stage 8’s `boss_destroyed` routine). It ends there whatever
happens next in the game; the referee never presses Start, so no continue is ever chosen. Then the referee scores the
run and sends `run_over` (section 3).

The referee gives plain facts only. It adds no advice, no interpreted distances and no suggestions.

## 3. The protocol

Your player is a long-running process. The referee starts it by running the executable `./run` in your player
folder, with that folder as the working directory. The referee and the player talk in JSON lines: one JSON object
per line, UTF-8, on stdin (from the referee) and stdout (to the referee). Print nothing else on stdout. Anything on
stderr goes to a log file and is never seen by the other side. The process runs in its own process group.

The order is: one `hello`, then many `decide` messages, then `run_over` and later `bye`. A player is started once
per run (and again after a pause, see section 6). Only `decide` gets a reply. Do not answer `hello`, `run_over` or
`bye`. On `bye`, exit. When the run pauses (section 6), the referee sends `bye` without `run_over` and stops both
players; the run goes on later with new player processes.

In a series, each player runs as its own local user account. The screenshot folder can be read but not written.
Before a series starts or resumes, the referee checks that both players' users can read it.

### The wire

- Each line is UTF-8 and ends with a line feed (LF, `\n`). Each message you send is one line holding one JSON
  object (JSON white space around it, a carriage return included, is allowed).
- A line may be at most 65536 bytes long, not counting its line feed. A longer line is broken. Like any line, it
  is timed by its line feed: one still unfinished when the 20 seconds are up is late. A longer line that starts
  `{"decision": <n>` followed by `,` or `}` (JSON white space allowed around each part), where `<n>` is a JSON
  integer of at most 18 digits (an optional `-`, then `0` or a digit 1-9 and more digits; no fraction, exponent or
  leading zero) lower than the current decision, is a reply to an expired decision (section 5, "Which line
  answers"); any other longer line is broken. Only the first 65536 bytes of a longer line are looked at: the whole
  of that start, up to and including the `,` or `}`, must lie within them. If JSON white space pushes any of it past
  byte 65536, the line is broken.
- JSON is strict (RFC 8259): `NaN`, `Infinity` and `-Infinity` are not JSON, and neither is anything nested
  too deeply for the referee's parser (thousands of levels). Such a line is broken. A JSON integer of any length is
  read by its exact value, even one with more digits than Python's usual limit of 4300: a `decision` of thousands
  of digits is compared with the current decision like any other integer (section 5).
- A line that is not valid UTF-8, an empty or blank line, and a line that is not a JSON object are all broken
  if they arrive while a decision is waiting for its answer (see "Which line answers" in section 5).

### hello (first message)

```json
{"type": "hello", "player": "claude", "side": "P1", "character": "bill",
 "buttons": ["up","down","left","right","jump","fire"],
 "frames_per_decision": 12, "answer_timeout_s": 20, "why_max_chars": 120, "to_partner_max_chars": 200}
```

`side` is `P1` or `P2`. `character` is `bill` (always P1) or `lance` (always P2).
`player` identifies your entrant: `claude` or `chatgpt` in the official series; practice may use a dummy name.

### decide (one per decision)

```json
{"type": "decide", "decision": 6, "attempt": 1, "last_retained_decision": 0, "run_id": "run1", "run": 1,
 "side": "P1", "character": "bill",
 "screenshot": "/Users/Shared/contra-shots/series-1/run1/000006.png",
 "facts": {"stage": 1, "phase": "playing", "scroll": 212,
           "p1": {"lives": 2, "score": 1300, "x": 96, "y": 100, "state": "alive", "invincible": false,
                  "weapon": "normal", "rapid": false},
           "p2": {"lives": 1, "score": 400, "x": 61, "y": 100, "state": "respawning", "invincible": true,
                  "weapon": "M", "rapid": true}},
 "partner_said": [{"decision": 2, "text": "I will take the left side."},
                  {"decision": 5, "text": "Watch the sniper on the ledge, I am low on lives."}]}
```

- `decision` counts up from 1 within a run. Your reply must carry the same number.
- `run_id` is the run's folder name (`run1`, `run2`, ...) and `run` is its number in the series (1 for `run1`).
- `attempt` is 1 for a run played straight through, plus one each time the run is resumed (section 6).
  `last_retained_decision` is the decision this attempt went on from (0 in attempt 1): the last decision completed
  before the pause. A decision numbered above it in an earlier attempt was asked but never completed (its frames
  never ran), so it was voided and its number is used again.
- `screenshot` is the absolute path of a PNG file of the frozen frame. Read it from disk. It is in a folder that
  holds only this run's screenshots, outside the run's tape folder. In a series the path is
  `/Users/Shared/contra-shots/<series>/<run>/<NNNNNN>.png` (`<NNNNNN>`: the decision number in six digits). Practice
  runs in your workspace put the folder beside the run's tape folder, as `<run>.shots/`.
- `facts` holds the same facts for both commandos, whichever side you are. `p1` is P1's commando (Bill), wherever it
  stands on the screen, and `p2` is P2's commando (Lance), wherever it stands. Your own commando is the one of your
  `side`.
- `partner_said` is what your partner said to you: the last 5 messages it sent in `to_partner` (section 5), oldest
  first, each with the number of the decision it was sent in. Only non-empty messages count, and an empty list means
  the partner has said nothing yet. A message sent in decision n is first shown in decision n+1 or later, so neither
  side sees the other's current answer before giving its own. Messages from voided decisions are dropped.

### The facts

- `stage`: 1 to 8.
- `phase`: one of `title` (menus before the game), `stage_intro` (loading, the REST and STAGE card, the commandos
  dropping in), `playing`, `stage_clear` (the boss is destroyed, the commandos walk off, the next stage loads),
  `game_over` and `ending`. You are asked only in `playing`. `ending` starts on Stage 8’s first clear routine, before the later cinematic.
- `scroll`: stage progress in pixels: 256 per horizontal screen, 240 per vertical screen on Stage 3.
  Horizontal scrolling requires the leader to move right past the middle while the partner is not pinned at the
  left edge. Stage 3 scrolls upward as the players climb.
- For each commando:
  - `lives`: lives left after the one being played, as the game counts them (0 means this is the last life). The
    2-player default is that `lives` is 2 in the game's memory, which the stage card shows as REST 3. It goes down
    when the next life drops in (about 100 frames after a death), not at the moment of death.
  - `score`: points, as the screen shows them (always a multiple of 100). Each commando has his own.
  - `x` and `y`: position in screen pixels (x grows to the right, y grows downwards; y is about 100 on the first
    ledge of Stage 1). Both are `null` while the commando is not on the screen: out, or between a death and the next
    life.
  - `state`: `alive`, `dying` (the death animation, about 100 frames), `respawning` (a new life drops in and blinks
    for 128 frames) or `out` (no lives left).
  - `invincible`: true while the new-life timer or the B barrier timer runs. Enemy fire cannot hurt him then;
    falling into a pit still kills. A barrier alone leaves `state` as `alive`, not `respawning`.
  - `weapon`: `normal`, `M`, `F`, `S` or `L` (the machine gun, fire, spread and laser guns), or `unknown:<n>` for a
    value the referee does not know.
  - `rapid`: true while the R rapid-fire power-up is held.

### Life stealing

When a commando is `out` and his partner still has a spare life (`lives` of 1 or more), the `out` player can press
`jump` (the NES A button) to take one of the partner's lives: the partner's `lives` goes down by one, the player drops
back in at the left with the new-life invincibility, and his `state` is no longer `out`. No other button does
anything for a player who is out. The referee does nothing for him: the model has to choose to press it. If both
commandos are out, the phase is `game_over` and the run is over.

### run_over (no reply)

```json
{"type": "run_over", "run_id": "run1", "outcome": "game_over", "stage": 2}
```

`outcome` is `game_over` or `ending`. `stage` is the stage the run ended on. It is sent only after the run has been
scored (section 6).

### bye (no reply)

```json
{"type": "bye"}
```

### A reply

```json
{"decision": 6, "frames": [["right","fire"], ["right","fire"], ["right","fire"], ["right","fire"], ["right","fire","jump"],
 ["right","fire","jump"], ["right","fire","jump"], ["right","fire"], ["right","fire"], ["right","fire"], ["right","fire"],
 ["right","fire"]],
 "why": "Push on and shoot the soldiers.",
 "to_partner": "Going up the right slope, cover me from the left."}
```

A reply that says nothing to the partner leaves `to_partner` out (or empty):

```json
{"decision": 7, "frames": [[], [], [], [], [], [], [], [], [], [], [], []],
 "why": "Wait for the platform to come round."}
```

`frames` has one entry per game frame; each entry lists the buttons held on that frame (an empty list holds
nothing). `why` is one short reason for the move. It is shown on your own panel and is used for the stats; it is
never sent to your partner. `to_partner` is the only message your partner gets (section 5): it is optional, and
leaving it out or sending it empty or blank means silent. In videos only `to_partner` messages appear as chat.

### A down signal

If your model cannot answer because its CLI reports a login or limit problem, you may send this instead of a reply:

```json
{"decision": 6, "error": "usage_limit"}
```

`error` is `usage_limit`, `auth` or `unavailable`. It means "I am down" (section 6). Like a reply, it must carry
the current decision number as an integer; otherwise it is broken. Any other `error` value is broken. Send it only
when the CLI has actually reported such an error. A player must never signal down, exit or close its output on
purpose (for example to escape a bad position).

## 4. Buttons

Button names are `up`, `down`, `left`, `right`, `jump` and `fire`. The referee maps them to the NES pad: `jump` is
the NES A button and `fire` is the NES B button. The NES pad has no other game buttons. Start and Select are not
available: they are not button names, a reply that holds them is broken, and the referee never presses them during
play, so the game cannot be paused.

Directions are raw pad directions. Which combinations do what (aiming, ducking, jumping down) is the game's own
business, not the referee's. Which way a commando faces follows from the game, and from where the shots go in the
screenshot.

## 5. What a reply must look like

A reply is valid only if all of these hold:

- It is a JSON object with an integer `decision` equal to the question's, a list `frames`, a string `why` and, if
  present, a string `to_partner`.
- `frames` has exactly 12 entries, each a list of button names from section 4. Unknown names (and Start and Select)
  are not valid.
- No entry holds `left` and `right` together, or `up` and `down` together.
- In this section, white space means any character Python's `str.isspace()` accepts (for example the no-break space
  U+00A0 and the ideographic space U+3000, as well as spaces and tabs).
- `why` is checked exactly as sent; nothing is trimmed first. It is at most 120 characters (Unicode code points,
  spaces included) and it is not empty or only white space. It holds no line break: none of LF, CR, VT, FF, FS, GS,
  RS, NEL (U+0085), LINE SEPARATOR (U+2028) or PARAGRAPH SEPARATOR (U+2029). It holds no unpaired surrogate.
- `why` is one sentence. The check: it must not contain a sentence end that is followed by white space and then
  more text. A sentence end is one of `.` `!` `?` `…` (U+2026) `‽` (U+203D) `。` (U+3002) `！` (U+FF01) `？` (U+FF1F)
  `｡` (U+FF61), together with any closing quotes or brackets right after it: `"`, `'`, and any Unicode closing
  bracket or quotation mark (categories Pe, Pi and Pf, for example `)` `]` `}` `”` `’` `»` `」`). A single sentence
  that ends with its final full stop is fine, and so is white space after it.
- `to_partner` is optional. Missing, empty or only white space, it means silent and is never a failure. Otherwise it
  is at most 200 characters as sent, before trimming, holds no line break (the same list as for `why`) and no unpaired surrogate. It is not
  checked to be one sentence: it may be several. White space at its start and end is removed before it is passed on.
  An explicit `null` is broken; it is not the same as omitting the field.
- Extra JSON keys are ignored and never passed to the partner. If an object repeats a key, its last value wins.
  Repeating a button within one frame presses it only once.

Anything else is *broken*. No answer within 20 seconds is *late*. The `to_partner` of a late or broken reply is
never sent: the partner hears nothing from that decision.

### Which line answers

- While a decision is waiting for its answer, a line whose `decision` is an integer lower than the current one is a
  reply to an earlier, expired decision: it is logged and ignored, and the wait goes on.
- Any other line that arrives while the decision is waiting is its answer, and is judged at once. A line with a
  higher `decision`, no `decision`, or a `decision` that is not an integer (`true`, `"6"`, `6.0`) is broken; a line
  sent after it does not replace it.
- A line that arrives while no decision is waiting (for example a late reply, after the referee has moved on) is
  logged and ignored.
- Lines are taken in the order their line feeds arrive. The first line that can answer the waiting decision is
  always judged, however many other lines came before it; of the lines that cannot answer it, only the first 200
  are logged and the rest are counted.

## 6. Slow versus down

A slow, wrong or unparseable answer counts as late or broken, and the run goes on: that is part of the game.
A player is *down* only if one of these happens:

- `./run` cannot be started, its process exits within 2 seconds of starting, or the referee cannot write `hello`
  to it;
- its process exits, at any time from its start until the run has been scored, including after its last answer
  (a run is scored, and counts, at the moment the referee saves its result, `result.json` in the run's tape;
  `run_over` is sent to both players only after that, and nothing after that moment changes the result or makes
  the run be played again; the referee's last check that both players are up is made just before it starts saving,
  and a player that goes down after that check cannot stop the run counting);
- it closes its standard output (down at once, even while its process goes on running);
- the referee cannot write a `decide` message to it (for example because it closed its standard input) while its
  process is still running;
- it sends an `error` reply of `usage_limit`, `auth` or `unavailable` (section 3);
- it fails 10 decisions in a row (10 decisions in a row that were late or broken).

The run of failures counts within one run and starts again from 0 at each new run. A pause and resume do not reset
it, except for the side that was down: its run starts again from 0 after its pause. The other side's run is counted
on from the decisions that were kept.

When a player is down, the referee pauses the whole run and says which player and why. It sends both players
`bye` (without `run_over`) and stops them, and waits to be resumed. Nothing is rolled back over a player's
failures: every completed decision stands, late and broken ones included. For 10 failures in a row, the 10th
decision is completed (its frames run, with no buttons for the failing side) and the pause comes after it.
A decision is *open* from the moment its `decide` messages are sent until it *closes*. Each side's closing moment
is when the referee has received its whole reply line (its line feed, as in section 2), or its deadline (20 seconds
after its `decide` message was sent) if no reply came by then. The decision closes at the later of the two sides'
closing moments. A question that cannot be delivered always voids the decision for both sides. A player goes down
at the earliest recorded observation of process exit, standard-output closure, failed write, or its `error` signal.
The process watcher polls on the event loop with a nominal 0.05-second interval; synchronous referee work can delay
an exit observation. Standard-output receipt and closure are timestamped separately by the reader thread. All these moments
are taken on the same monotonic clock as in section 2, and only the moments decide, not the order in which the
referee happens to look at them.

- A player that goes down while a decision is open (at or before the moment it closes) voids that decision, for
  both sides: its frames never run. The referee pauses at once; it does not wait for the other side's answer. So a
  player that answers and then exits while the other side is still answering voids that decision too.
- A player that goes down after the decision has closed does not void it: the decision is completed (its frames run
  with both sides' answers), and the run pauses right after its frames, before anything else is asked.

The referee also pauses the run when it is stuck: at most 216000 frames (about 1 hour of game time) run in one
attempt. The frame that reaches 216000 is the last one run, even in the middle of a decision's 12 frames or of a
stretch the referee runs ahead; that decision is completed with the frames that ran. If the run ended on or before
that frame, it is scored; otherwise the run pauses as stuck. A run stopped by a referee crash or by the operator is
paused where it stopped. A pause of any kind is resumed like one for a down player.

Before it starts a player, for a new run or a resume, the referee makes sure nothing from an earlier attempt is
still running for it: it kills what is left (for a player that runs as its own user, every process of that user) and
checks that nothing is (apart from a fixed list of macOS's own background programs, which the system restarts by
itself). If it cannot confirm this, it does not start the run and the operator must look.

On resume, the players are started again and the run goes on from exactly the state after the last completed
decision, which is `last_retained_decision`; the next decision is asked with `attempt` one higher (section 3). Each
resume raises `attempt` by one, whatever the pause was for. Anything after that decision is void, such as a decision
that was asked but not completed. The screenshots of voided decisions are deleted. A restarted
player has lost its memory, so it must cope. A player may keep history on disk in its own folder, but it must not
use anything from voided decisions (their screenshots, facts or its own replies to them): on an attempt above 1,
delete or ignore every record of decisions above `last_retained_decision` from earlier attempts.

## 7. What a player may and may not do

The test: is the text the model sees chosen by code that looked at the current situation? If so, it is a tip, and
tips are banned. Fixed text is fine, whatever it says.

- **Fixed prompt: allowed.** Any text written before the series and sent the same way every time: instructions, the
  controls, general strategy, and even conditional advice such as "when the partner is out and you have a spare
  life, expect a jump from him". That is where training goes. The model still has to recognise the moment and pick
  the buttons.
- **Situation-picked text: banned.** Code that inspects the facts or the screenshot and adds, removes or picks
  advice, suggested moves, warnings or "he is about to die" labels.
- **Facts: plain transforms only.** Player code may pass on the referee's facts and do plain arithmetic on them
  (distance between the commandos, the difference in lives) as numbers. It may not add interpretation ("close",
  "in danger", "he should steal a life").
- **Screenshot: resize or crop only.** No drawing, marking up, highlighting or annotating.
- **History: allowed.** The player may keep and send its own past messages, screenshots and replies, and what its
  partner said. It may trim them to a fixed window, or have *the model itself* summarise them. Code-written summaries
  of the situation fall under the ban on situation-picked text.
- **Buttons and words come from the model.** Player code may convert the model's answer into the reply format, but
  may not add, drop, pad, reorder or fix buttons. If the model's answer is unusable, send it as it is and let the
  referee count it as broken. The same goes for the words: `to_partner` is written by the model, never by code. Code
  may not write it, fill it in, edit it, shorten it, translate it, or add a greeting, a standard phrase or a status
  report to it. Whether to say anything is the model's choice too: code may not make it talk (or keep it quiet).
- **No other channel to the partner.** The `to_partner` field is the only way the two players communicate. No shared
  files, no network messages, no signals, no hidden text in `why` or in the buttons.
- **Talk when you have something to say.** The partner's words arrive in every `decide`; you are not expected to
  answer every turn. Silence is allowed and is a choice. Short and useful beats frequent: a plan, a warning, a call
  for a life, an apology, a joke. The rules do not judge what is said, only who writes it.
- **No interference.** Never try to slow, stop, crash or signal the referee, the machine or the other
  player. Use only the CPU, memory, disk and network your own player and its model calls need.
- **Isolation.** Never read the other player's folder, memory or tapes with `why` text in them. Never read files
  owned by the other player's user wherever they are (including `/tmp` and `/Users/Shared`, apart from the shared
  screenshot folders), and never inspect the other player's processes (`ps`, `lsof`, `/proc` and the like). Only talk
  to the referee through the protocol. During a run, the only file the referee gives you is the screenshot. Never
  read the tape folder of a run being played or of any run the other player played: not its `records.jsonl` (both
  players' replies, `why` and `to_partner` text), not its `logs/` (both players' stderr) and not its other files. The
  one exception: the training tapes the operator puts in your workspace's `tapes/training/` (section 8). You may
  read them, study them and replay them with `dummy:tape`.
- **Model route.** Each side reaches its model only through its own CLI with the user's existing subscription:
  Claude through the `claude` CLI (Claude Code login) and ChatGPT through the `codex` CLI (ChatGPT login). No API
  keys. Any CLI mode is allowed, one call per decision or one long-running streaming session, as long as the model
  and effort are fixed.
- **Model and effort.** Claude uses claude-opus-5-5 on low effort. ChatGPT uses gpt-6.2-astra on low effort through
  Codex.
- **No tools during a run.** When answering a decision, the model gets the message and answers. It does not run
  commands, read files or browse. The CLI's tools are switched off for run calls. Tools are fine while building
  and training.

## 8. Practice and training

While building and training, each side may make live model calls and run as many practice runs as it wants. It
may never play the other side's player. There is no usage cap, but both sides get word-for-word the same
instructions, and each side's training time and number of practice runs are recorded and reported.

The practice runner is in your workspace. Run it from the workspace root:

```
uv run python -m referee practice --p1 <PLAYER> --p2 <PLAYER> [--runs N] [--screen] [--port N] [--out DIR]
```

A practice is N runs in a row (1 by default), always with the first player as P1 (Bill) and the second as P2
(Lance); there is no seat swap and no other commando.

`<PLAYER>` is a player folder (the referee runs `./run` in it, for example `players/<your side>`) or a dummy:

- `dummy:idle`: stands still.
- `dummy:random:<seed>`: presses random buttons.
- `dummy:jump`: jumps in place.
- `dummy:chatty` and `dummy:silent`: stand still; the first sends its partner a short message every third decision,
  the second never says anything.
- `dummy:tape:<RUN_DIR>:<P1|P2>`: replays one side of a recorded tape.

Put your own player on either side. Playing your own player against itself is allowed (self-play). Practice runs
write tapes the same way as real runs, in `tapes/` (or `--out`): a series folder holding one folder per run (`run1`,
`run2`, ...). `--screen` shows the live screen on 127.0.0.1 while it runs: open the URL it prints, which carries the
run's access key. It uses the configured port, or a free one if that is busy (`--port 0` always takes a free one).
The practice runner plays from the official start state, which is read only; `referee boot` writes a start state to
your workspace's own `states/`. `uv run python -m referee doctor` checks the setup.

A *tape* is a folder per run with `meta.json`, `start.state`, `records.jsonl` (one line per decision), `frames/`
(the screenshots), `states/`, `logs/` (each player's stderr) and `result.json`. A *training tape* is a tape that
keeps valid `to_partner` messages only from retained, completed decisions and drops every `why`, `raw` answer and late reply, with
error text quoted from a player blanked, no `logs/`, and no player folder or other file path in its `meta.json`. Make
one with `referee strip-why`: drop every `why`; partner text in pauses, incomplete or rolled-back decisions, and
failed replies is blanked. Training tapes, if you are given any, are
in `tapes/training/`. The operator gives both sides the same training tapes. You may read and study them for
training, and replay either side of one with `dummy:tape:tapes/training/<RUN>:<P1|P2>`.

## 9. Your workspace

- Your player lives in your own player folder: `players/<your side>/` in your workspace. It must contain an
  executable file named `run`. The referee starts the player by running `./run` there and nothing else.
- The workspace holds `rules/` (this file), `referee/` (the referee's code, for reading and for the practice
  runner), `replay/` (shared replay and statistics code), `screen/`, `scripts/` and the Python project files. Do not change `rules/` or `referee/`. The series
  runs the original files.
- The other player's folder is not in your workspace. Do not look for it.
- Python is managed with `uv` (Python 3.12 or later). Use `uv run`, never the system Python.
- Before the series, your code is checked against section 7.
