# Cooperative local-model league

Purpose: produce grounded Shorts and longer YouTube stories from model behavior, contrasting teammates, rescue
attempts, camera coordination and vision differences. This is an operator-built controlled experiment, separate
from the planned independently built Claude/ChatGPT series. No Codex inference or judging runs in the league.

## Target roster and draw

Qwen3 4B, Qwen3 8B, Llama 3.2 3B, Gemma 3 4B, Granite 3.3 2B, SmolLM2 1.7B, Mistral 7B,
Qwen3-VL 4B and LLaVA 7B. The downloader verifies actual tags, digests and capabilities; unavailable tags are
recorded and excluded. These are target models, not a claim that all downloads already finished.

With all nine available: 36 pairs × two seat orders × three scenarios = **216 facts-only matches**.
The three image-capable models add three pairs × two seat orders × three scenarios = **18 image-assisted
matches**, for **234 total**. Capability checks determine the actual vision draw. Each trial caps at 24 decisions
of 12 game frames, about 4.79 seconds of game time. The draw is cooperative; avoid inventing an overall adversarial
winner from unrelated task scores. Compare the same team, seats and state between facts and vision conditions.

Scenarios:

- Rescue: prepared Stage 1 state with P2 out and P1 holding one spare, reached by the tested scripted input sequence.
- Waterfall: assisted Stage 3 loading fixture followed by 50 neutral frames. Models did not clear earlier stages.
- Jungle: the original two-player Stage 1 initial state.

No RAM assistance runs during model control. Short caps are screening snapshots; they do not establish general
playing ability. Preserve failures and report sample sizes. Successful or surprising teams can justify longer
follow-up runs after inspection, rather than silently changing conditions midway.

## Controller and fairness

All models use the same fixed prompt and schema. The prompt explicitly defines out as eliminated, states the
jump-to-borrow-life mechanic, and describes horizontal Stage 1 versus vertical Stage 3. This is a clearer new
prompt than the earlier two-model pilots; do not attribute a difference from those pilots solely to model choice.
One model-selected named button set is held for an explicit 12-frame duration. No repair, padding, policy fallback
or code-written partner chat. Each process keeps only its own recent text history and receives partner messages
through the referee. Models have no tools or arbitrary filesystem interface. These fixed controllers share the
operator account in this experimental league; do not claim independently built agents or OS-user isolation here.

Main draw: facts and chat only. Vision draw: the same prompt plus the unannotated current screenshot. Earlier images
are not retained; earlier facts and the model's own replies use the same fixed history window. No private partner
rationale is supplied. Public editing may quote recorded rationales after the run, clearly identified as rationale.

Every model has the same 120-second reply deadline, 110-second HTTP limit, context 4096, temperature 0.2, seed 17
and 256-token output cap. This is a different timing condition from the original 20-second series. Do not rank
hardware speed. Invalid or failed responses make a trial ineligible for straightforward gameplay comparisons.

## Operation and storage

Private operational root: `mini:/Volumes/SharedSSD/projects/contra-league`.
Dedicated loopback service: port 11446, its own `models/` directory, two resident models maximum and one parallel
request per model runner. It does not change global service settings or the separate model/container migration.
The external APFS UUID is checked before setup, downloads and each match; missing storage is a refusal, never a
fallback internal folder.

- `scripts/league-models.py`: checkpointed downloads to the dedicated service.
- `scripts/league-launch.py`: wait for the resolved roster, then run without assistant turns.
- `scripts/local-league.py`: freeze schedule/model digests/prompt/controller, run matches, replay-verify, checkpoint,
  extract measured metrics and append editorial story flags. A file lock prevents duplicate workers.
- `roster.json`, `status.json`, `schedule.json`: installation, progress and fixed experimental conditions.
- `runs/<match>/`: original tapes, logs, reports, verified summaries and technical-error records.
- `stories.jsonl`, `REPORT.md`: automatically refreshed findings/candidates; they are not approved video scripts.
- `scripts/league-highlights.py`: after completion, a local model drafts up to six evidence-based outlines, then the dedicated runners unload and raw native-audio highlights render. Drafts remain unverified and require editorial review.

The launch command, from the copied repository with a mounted SSD, is:

```
caffeinate -i /opt/homebrew/bin/uv run python scripts/league-launch.py --root /Volumes/SharedSSD/projects/contra-league --decisions 24
```

Use nohup and a log for unattended execution. A `STOP` file in the root stops after the current match. Resume with
the same command and unchanged conditions. A changed controller/prompt/budget or provider model digest is a refusal;
start a separately identified league instead of mixing versions. Technical failures stop for inspection. Existing
checkpoints are preserved; a completed capped trial is not extended on resume.

## Content rules

Do not mention Mac, macOS, mini or host names in public videos, titles, captions or descriptions. Keep those in
private operational records only. Use native recorded match audio during selected action/replay breaks, with
narration stepping back; do not substitute unrelated game effects. Match any audio stretching to labeled slow
replay. Fade and check every mix. These preferences are recorded in `config/content-style.json`.

New story candidates require evidence review and final video approval. They do not upload or schedule themselves.
The two already approved pilot Shorts are in the shared release queue, still unscheduled.
