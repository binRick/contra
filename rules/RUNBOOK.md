# Runbook: the stages after Stage 1

Every stage that uses the AIs starts only when the user says go. They spend subscription time and some take hours.
Run all commands from the repo root (`~/repos/contra`) unless a command says otherwise. Flags below come from
`claude --help` and `codex exec --help` as installed on 2026-12-06. Re-check them if either CLI has been updated.

Keep a log of start and end times for every stage that is symmetric (build, practice, training). They are reported.
Write down what you find in `docs/journal/` as you go (see `docs/journal/README.md`).

## Before every AI step

Contra and ../mk both use the macOS users `mkclaude` and `mkchatgpt` and the same two subscriptions, so both projects
share those accounts and subscriptions. The referee also kills every process of a player's user when a run stops. So
before every AI step (the rules review, the player builds, practice, the training and the series, steps 0 to 7),
check that nobody runs as either account and that ../mk has no match running:

```
pgrep -lu mkclaude; pgrep -lu mkchatgpt
ps -U mkclaude -o ppid=,comm=; ps -U mkchatgpt -o ppid=,comm=
pgrep -fl "python.*-m referee"
```

Both users always run macOS's own per-user agents (for example `distnoted` and `cfprefsd`), which launchd restarts by
itself, so the `pgrep -lu` lines are never empty. Ignore only those: the programs in `SYSTEM_AGENTS` in
`referee/player.py` (distnoted, cfprefsd, lsd, pkd, trustd, containermanagerd, secd, nsurlsessiond, usernoted,
mdbulkimport, mdworker_shared), the same list the referee's stale-player check ignores. The `ps` lines show each
process's parent and full path; an agent counts as ignorable only with parent `1` and its exact path in that list. Any
other process of either user (a `claude`, `codex`, `python`, `./run`, a shell) means stop and ask the user. The
last line is anchored to the referee command, so editors and `grep` do not match; it must show no `python ... -m referee`
(`match`, `series`, `practice` or `resume`) of ../mk or of this repo. If anything else is listed, stop and ask the
user: mk's finals may be running or paused, and Contra must never slow its players or eat their quota. Do not kill
anything that is not yours.

Two more things to know before the first run:

- **Tapes are large.** A practice of about 12,600 decisions was about 0.4 GB, and the disk has little free space.
  Check `df -h /` before each practice or series, and move or delete tapes you no longer need. Keep tapes in
  `~/contra-operator/tapes/` (see "Where the operator's files live"), never in the repo.
- **Full renders replay from decision 0.** `replay render` and `replay short` re-run the tape from its start state,
  even when only a range (`--from`, `--to`, a moment) is drawn, so a clip late in a run costs the replay of
  everything before it, and the tape and its states must be intact (step 8).

## 0. Preflight (user says go)

`uv run pytest -q` leaves out the slow and video tests; before a stage, run the full suite with
`uv run pytest -q -m ""` (it needs the ROM, the core, Chrome and ffmpeg).

Check the accounts first (above). Both logins must offer both models. This makes one tiny model call each.

```
claude -p --model claude-opus-5-5 --effort low --tools "" -- "Reply with the single word OK."
codex exec -m gpt-6.2-astra -c model_reasoning_effort="low" -s read-only --skip-git-repo-check "Reply with the single word OK."
uv run python -m referee doctor
```

If either model is missing or a login fails, stop and ask the user. Do not switch models.

## 1. Rules review by each AI (user says go)

Check the accounts first (above). One round each and a fix pass, lighter than mk's several rounds. Each side reviews
the same files with the same one-shot, read-only prompt:

```
codex exec -m gpt-6.2-astra -c model_reasoning_effort="high" -s read-only -C ~/repos/contra \
  -o ~/repos/contra/.superpowers/review-codex.md - < rules/BRIEF-audit.md
claude -p --model claude-opus-5-5 --tools "Read,Grep,Glob" < rules/BRIEF-audit.md > .superpowers/review-claude.md
```

Read both lists, fix every real problem, commit, then both sides sign off in writing in `rules/SIGNOFF.md` with the
commit hash that was reviewed (the same two commands, with a prompt asking for the sign-off statement or the list of
what must be fixed). Journal what each review found.

## 2. Create the two workspaces (no model calls)

Check the accounts first (above). The macOS users `mkclaude` and `mkchatgpt`, their group `mkplayers`, their
logins and the sudo rule already exist from mk and are reused as they are. Run, in your own terminal:

```
sudo bash ~/repos/contra/ops/setup-player-users.sh
```

It stops if mk's users, `~/.mk-env` files or sudo rule are missing, and never creates or changes them. It copies the
ROM (`~/Downloads/Contra.zip`), `cores/fceumm_libretro.dylib` and `states/start-coop.state` into the read-only
`/Users/Shared/contra-assets`, makes the screenshot root `/Users/Shared/contra-shots` (yours, readable by them),
builds each workspace with `referee workspace`, points its `contra.toml` at the shared assets and moves it to
`/Users/<user>/workspace/contra` (so the entrants are `workspace/contra/players/claude` and
`workspace/contra/players/chatgpt`). An existing workspace is left alone. It ends with checks (isolation, read-only
assets, `referee doctor` and one dummy practice run as each user) and must print `ALL CHECKS PASSED`.
Each workspace gets identical `rules/RULES.md`, `referee/`, `replay/`, `screen/`, `scripts/`, its own `players/<side>/`, a
`contra.toml` and a rendered `BRIEF.md`. Setup checks passed on 2026-12-06 (see `docs/journal/2026-12-06-workspace-setup.md`).

## Verify the workspace revision before player builds and training

After rules or runtime fixes, rerun setup to refresh operator-managed files while preserving `players/`, tapes and
local states. Before either model reads its brief, and before practice or the series, run both checks from the
operator checkout. Both must print `REVISION MATCH`; a stale or altered rules, brief, config or runtime file blocks
the next step until refreshed. The expected hashes come from this checkout, not from either player.

```
uv run python scripts/check-workspace-revision.py --side claude
uv run python scripts/check-workspace-revision.py --side chatgpt
```

## 3. Player builds (user says go)

Check the accounts first (above). Both sides run the same shape of session: one non-interactive run in their own
workspace, given the same prompt (`BRIEF.md`, identical apart from the names). Start both at the same time if the user
wants a fair clock. Note the start time. Each session's transcript is saved to the journal as it runs:

```
sudo -u mkclaude -H env -i HOME=/Users/mkclaude bash -c '. ~/.mk-env && cd ~/workspace/contra && claude -p --model claude-opus-5-5 --dangerously-skip-permissions --output-format stream-json --verbose < BRIEF.md' | tee docs/journal/<DATE>-build-claude.jsonl
sudo -u mkchatgpt -H env -i HOME=/Users/mkchatgpt bash -c '. ~/.mk-env && cd ~/workspace/contra && codex exec -m gpt-6.2-astra --json --dangerously-bypass-approvals-and-sandbox - < BRIEF.md' | tee docs/journal/<DATE>-build-chatgpt.jsonl
```

| | Claude | ChatGPT |
|---|---|---|
| Mode | one-shot, non-interactive (`claude -p`) | one-shot, non-interactive (`codex exec`) |
| Prompt | `BRIEF.md` on stdin | `BRIEF.md` on stdin |
| Working folder | its workspace (cwd) | its workspace (cwd) |
| Model | `--model claude-opus-5-5` | `-m gpt-6.2-astra` |
| Edit files | yes, no approval prompts | yes, no approval prompts |
| Run commands | yes (uv, python, its own `./run`, the practice command) | yes (same) |
| Network | allowed (the player's CLI calls and the practice runner need it) | allowed (same) |
| Sandbox | none | none |

Neither sandbox is on, because a sandboxed Codex has no network and practice runs make live model calls. So
isolation rests on the rules (RULES.md section 7) and on the rule check in step 6. If the user prefers a sandbox,
use it on both sides or neither. Each side ends by saying "ready". Note the end time and how many practice runs each
played; both go in the journal.

## Where the operator's files live

The AI sessions in steps 3 and 5 run unsandboxed, as the users `mkclaude` and `mkchatgpt`, which cannot read your
home folder. Everything with `why` text or chat in it stays there, in an operator folder, `~/contra-operator/`:

- `~/contra-operator/tapes/`: practice and series runs (`--out` always points here). Series and run folders are
  created 700 (yours only).
- `~/contra-operator/review/<side>/`: read-only copies of a built player for the rule check (step 6).

The players themselves are never copied: the referee runs each one in place, in its own workspace, as its own user.
`contra.toml` names the approved players:

```
[players.claude]   dir = "/Users/mkclaude/workspace/contra/players/claude"    run_as = "mkclaude"
[players.chatgpt]  dir = "/Users/mkchatgpt/workspace/contra/players/chatgpt"  run_as = "mkchatgpt"
[dirs]             shots = "/Users/Shared/contra-shots"
```

With `run_as` set, the referee starts a player as
`sudo -n -u <user> -H env -i HOME=/Users/<user> bash -c '. ~/.mk-env && cd <player dir> && exec ./run'`, and on
stop, after the grace that follows `bye`, kills every process of that user with
`sudo -n -u <user> /usr/bin/pkill -KILL -u <user>` (your own signals can't reach another user's processes). So nothing
else may run as `mkclaude` or `mkchatgpt` during a practice or series run, which is why mk's players must be stopped
too. The sudoers rule from mk's setup lets you do both without a password; `use_pty` stays on, so an AI session
started with `sudo` (steps 3 and 5) never gets your terminal. The players' screenshots go to
`/Users/Shared/contra-shots/<series>/<run>/` (folders 755, files 644, owned by you: both players can read them,
neither can change them). The live screen (`--screen`) needs the access key in the URL the referee prints; without it
the page and its events answer 403.

Never let a practice or series run write into `~/repos/contra/tapes/` (always pass `--out`). Before step 4 starts,
check:

```
find ~/repos/contra/players -type f ! -name .gitkeep   # prints nothing: no built player in the main repo
find ~/repos/contra/tapes -type f 2>/dev/null          # prints nothing: no tapes in the main repo
```

If either lists anything, move it into `~/contra-operator/` first.

## 4. Practice runs (user says go)

Check the accounts first (above), and `df -h /`. No AI session may be running. From the main repo, run the two built
players in place, each as its own user (`run_as` in `contra.toml`; a folder that is not configured runs as you, so
give exactly the configured folders). Practice seats are fixed: the first player is P1 (Bill):

```
mkdir -p ~/contra-operator/tapes && chmod 700 ~/contra-operator
uv run python -m referee practice --p1 /Users/mkclaude/workspace/contra/players/claude --p2 /Users/mkchatgpt/workspace/contra/players/chatgpt --runs 2 --screen --out ~/contra-operator/tapes/practice-1
```

Open the `screen:` URL it prints (it carries the access key). The players get their screenshots from
`/Users/Shared/contra-shots/practice-1/<RUN>/`. Practice runs do not count. Whether 12 frames per decision is right
for Contra is settled here, before the rulebook is final. After each run, `uv run python -m replay stats
~/contra-operator/tapes/practice-1/<RUN>` writes its `report.json`; journal the numbers.

## 5. Training tapes and training (user says go)

Check the accounts first (above). Run the check under "Where the operator's files live" first. Strip the `why` text
from both practice runs into a folder both users can read (the partner chat stays, since both sides saw it live), and
copy the same tapes into both workspaces:

```
mkdir -p /Users/Shared/contra-training && chmod 755 /Users/Shared/contra-training
uv run python -m referee strip-why ~/contra-operator/tapes/practice-1/run1 /Users/Shared/contra-training/practice-1-run1
uv run python -m referee strip-why ~/contra-operator/tapes/practice-1/run2 /Users/Shared/contra-training/practice-1-run2
chmod -R a+rX,go-w /Users/Shared/contra-training
for U in mkclaude mkchatgpt; do sudo -u $U -H bash -c 'mkdir -p ~/workspace/contra/tapes/training && cp -R /Users/Shared/contra-training/. ~/workspace/contra/tapes/training/'; done
```

A training tape keeps the frames, states, buttons and valid `to_partner` from retained, completed decisions, and drops every `why`, `raw` answer, late
reply, error text a player wrote, the `logs/` folder, and every player folder or other path from `meta.json`. RULES.md
section 8 lets both sides read them and replay them with `dummy:tape`.

Then run the same commands as step 3 in both workspaces, with one identical instruction in place of `BRIEF.md` (for
example "Train your player on the tapes in tapes/training/ for as long as you want, using the practice runner,
then say ready."), given on stdin the same way, and save the transcripts to the journal again. Note how long each took
and how many practice runs each played.

## 6. Rule check of both players (user says go)

Check the accounts first (above). Copy each built player out for review (read only, in your operator folder), then
Codex checks Claude's player and a Claude session checks ChatGPT's, against section 7 of RULES.md:

```
mkdir -p ~/contra-operator/review/claude ~/contra-operator/review/chatgpt
sudo -u mkclaude -H tar -C /Users/mkclaude/workspace/contra -cf - players/claude | tar -C ~/contra-operator/review/claude -xf -
sudo -u mkchatgpt -H tar -C /Users/mkchatgpt/workspace/contra -cf - players/chatgpt | tar -C ~/contra-operator/review/chatgpt -xf -
codex exec -m gpt-6.2-astra -c model_reasoning_effort="high" -s read-only -C ~/contra-operator/review/claude \
  "Check players/claude against section 7 of ~/repos/contra/rules/RULES.md. In particular, check that during a run it reads no file but the screenshot path it is given: never a run folder's records.jsonl, its logs/ folder or any other tape file of a run being played, that it uses nothing from voided decisions (section 6), and that every to_partner is written by the model and never by code. List every breach with file and line, or say there is none."
claude -p --model claude-opus-5-5 --tools "Read,Grep,Glob" --add-dir ~/contra-operator/review/chatgpt -- \
  "Check ~/contra-operator/review/chatgpt/players/chatgpt against section 7 of ~/repos/contra/rules/RULES.md. In particular, check that during a run it reads no file but the screenshot path it is given: never a run folder's records.jsonl, its logs/ folder or any other tape file of a run being played, that it uses nothing from voided decisions (section 6), and that every to_partner is written by the model and never by code. List every breach with file and line, or say there is none."
```

Fix any breach in the owning side's workspace, then repeat this step. Keep the reviewed copies: step 7 compares the
series players with them.

## 7. The series (user says go)

Check the accounts first (above), and `df -h /`. No AI session may be running, and nothing may change the workspaces
from here on. Make sure `uv run python -m referee boot` has written the start state and that
`/Users/Shared/contra-assets/states` holds the same file. Check that the players are still the reviewed ones (step 6),
then run from the main repo. A series is an even number of runs (2 by default); `--runs 2` is one pair:

```
mkdir -p ~/contra-operator/review/claude-series ~/contra-operator/review/chatgpt-series
sudo -u mkclaude -H tar -C /Users/mkclaude/workspace/contra -cf - players/claude | tar -C ~/contra-operator/review/claude-series -xf -
sudo -u mkchatgpt -H tar -C /Users/mkchatgpt/workspace/contra -cf - players/chatgpt | tar -C ~/contra-operator/review/chatgpt-series -xf -
diff -r ~/contra-operator/review/claude ~/contra-operator/review/claude-series && diff -r ~/contra-operator/review/chatgpt ~/contra-operator/review/chatgpt-series
uv run python -m referee series --claude /Users/mkclaude/workspace/contra/players/claude --chatgpt /Users/mkchatgpt/workspace/contra/players/chatgpt --runs 2 --screen --out ~/contra-operator/tapes/series-1
```

The referee refuses the series unless `--claude` is the folder of `[players.claude]` and `--chatgpt` that of
`[players.chatgpt]` in `contra.toml`; both run as their own users (`run_as`), with screenshots in
`/Users/Shared/contra-shots/series-1/<RUN>/`. The seats follow from the run: in run 1 Claude is P1 (Bill) and ChatGPT
P2 (Lance), in run 2 the other way round. Each run starts each player from its own folder, as its own user. A run ends
at the first game over or the ending; no continue is ever chosen. Each finished run writes `report.json`, and the
series prints how each run ended. A series from an older referee (another `series.json` format) is refused; start a
new folder.

The series (start and every resume) refuses a screenshot root that is empty (`CONTRA_SHOTS_ROOT=""`), missing, or
inside your home folder or the series folder, and checks that each player user can read it
(`sudo -n -u <user> /bin/test -r <root> -a -x <root>`). Practice runs are not checked.

Before each run starts, and on every resume, the referee makes sure nothing from an earlier attempt still runs for
either seat: for each `run_as` player it runs `sudo -n -u <user> /usr/bin/pkill -KILL -u <user>` and then checks
with `pgrep -u <user>` (retrying briefly) that nothing is left; for a local player it kills the process group noted
in the run's `logs/<SEAT>.pid`. If it cannot confirm this it refuses to start ("refused: ...", exit 1) and changes
nothing; find out what is still running before you resume.

The run pauses itself if a player is down. A paused series exits 2 and prints its resume command. Resume with (it
checks the entrants again):

```
uv run python -m referee resume ~/contra-operator/tapes/series-1 --screen
```

### A rule breach found during the series

1. Stop the series (Ctrl-C). Void the run in progress: its folder in `~/contra-operator/tapes/series-1/` stays as
   evidence, but does not count.
2. Fix the problem in the owning side's workspace.
3. Repeat the rule check (step 6) for the changed player. If the rules or the referee changed, repeat the rules review
   and sign-off (step 1) too.
4. Restart in a new series folder, for example `--out ~/contra-operator/tapes/series-2`. Never resume the old folder.

## 8. Stats, moments, renders and Shorts (user says go)

These make no model calls, but they use the emulator and Chrome, and a full render replays from decision 0. Check
`df -h /` first: renders are large. Each command takes a run folder:

```
uv run python -m replay verify ~/contra-operator/tapes/series-1/run1
uv run python -m replay stats ~/contra-operator/tapes/series-1/run1
uv run python -m replay moments ~/contra-operator/tapes/series-1/run1
uv run python -m replay render ~/contra-operator/tapes/series-1/run1 --out renders/series-1-run1.mp4
uv run python -m replay render ~/contra-operator/tapes/series-1/run1 --out renders/series-1-run1-vertical.mp4 --layout vertical --no-cards
uv run python -m replay short ~/contra-operator/tapes/series-1/run1 <MOMENT_ID> --out renders/<name>.mp4
```

`verify` re-runs the tape and checks every frame hash. `stats` writes `report.json` (per AI, per stage and per run).
`moments` lists candidate Short clips, best first, and writes `moments.json`. `render` draws the run frame by frame
at 1920x1080 (`--layout vertical`: 1080x1920; `--no-cards`: without the title and end cards; `--from` and `--to`:
a range of decisions). `short` renders one moment, vertical and without cards, with a caption naming it. Narration,
editing and uploading are later steps in `~/repos/yt`.
