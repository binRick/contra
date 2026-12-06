# Build journal

Raw material for the technical videos: dated notes of what we found while building and playing. One file per topic
or per day, named `YYYY-MM-DD-<topic>.md` (see `2026-12-06-ram-map.md` for the shape).

## What to log

Each entry has:

- **The date** (in the file name and at the top of the entry).
- **The finding**: what was surprising, what broke, what we learned, in a few plain sentences. RAM discoveries,
  bugs and how they were found, what an AI did that we did not expect, a decision and why.
- **The numbers**: counts, durations, addresses, frames, decisions, think times. Say where each number came from
  (a command, a tape, a `report.json`) so it can be checked before it goes into a video.
- **The screenshot path** when there is something to see: the PNG, tape frame or render that shows it (for example
  `renders/qa/...` or a `frames/<NNNNNN>.png` of a run folder), with the decision number.

Keep it honest and short. A wrong number in a journal becomes a wrong number in a video.

## What to save here

- **Each AI build session's transcript**, as soon as the session ends: `<DATE>-build-claude.jsonl` and
  `<DATE>-build-chatgpt.jsonl` (the runbook step 3 and 5 commands write them with `tee`), plus a short note with the
  build session's start and end time, how many practice runs it played, and the size of its player program and prompt.
- **Practice stats**: the `report.json` numbers of each practice run (think times, late and broken counts, deaths,
  lives stolen, who talked) and what stood out.
- **The rules review**: what each AI found in `rules/` and `referee/`, and what was fixed.
- **Series notes**: for each run, how it ended, the moments worth a Short (`python -m replay moments`), and anything
  funny or strange in the chat.
