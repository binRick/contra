# Local-model content pilots

Richard authorized available open-source models on 2026-12-06: the priority is interesting results, analysis and
stories for YouTube, rather than waiting for Claude's quota. These pilots use Qwen3 4B on mini and Granite 3.3 2B
on this host via Ollama. They are separate from the planned Claude/ChatGPT official series and its approval gate.

Both entrants use the same operator-written prompt and adapter, separate macOS users, no tools during decisions,
and the same facts and partner-message interface. These are text-only models: neither sees screenshots or enemies.
Their output selects one named button set with explicit duration 12, held for the entire 12-frame block. No policy fallback repairs
moves or invents chat. The original model response is logged to stderr; the tape retains the decoded action plan.
The adapter expands that explicit duration exactly; it does not pad short plans. Models can release jump in a later block. All actions and words are model-selected.

The fixed prompt mentions rightward Stage 1 progress, jump edge presses, and the jump-to-steal-life mechanic. This is
an instructed control test, not a claim that either model discovered the mechanic. There is no training or adaptation
between the two runs, apart from each run's fixed recent-history window; history resets at each new run.

## First stories to test

- **Rescue:** same Stage 1 saved state, P2 out and P1 holding one spare. Swap models between P1 and P2. Does the out
  model press jump, and does its chat agree with its buttons? The state was reached with the tested STEAL_SETUP input
  sequence, not by these models. The recipient's spare count can stay zero after stealing: it gains a current life.
- **Waterfall:** start at an assisted Stage 3 load fixture, settle 50 frames, then swap seats across two short runs.
  Measure vertical camera progress, deaths, repeated actions and claims unsupported by the facts. This does not mean
  the models cleared Stages 1 and 2. No RAM assistance runs while the models control the game.

These small, capped trials are exploratory examples, not model rankings. A cap produces a paused tape, not a win,
game over, or stage-clear result. Preserve all failed replies in the analysis. Separate what was said, pressed and
observed; do not infer an enemy kill solely from a score rise.

## Reproduce

Check that mk users and any ../mk match are idle before starting; the referee cleans up their processes.
Keep the installed models and services available. Qwen's host-side port is forwarded with:

```
ssh -fN -o ExitOnForwardFailure=yes -L 127.0.0.1:11435:127.0.0.1:11434 mini
uv run python scripts/install-local-players.py
uv run python scripts/local-pilot.py --out /absolute/new/output --start-state /absolute/saved.state --scenario rescue --decisions 16 --runs 2
```

The pilot manifest records revision, adapter hash, scenario, start-state hash, limits and model names. Keep model
weight IDs and setup provenance in the journal. Render and encode on mini. Videos must label the models, facts-only
input, controlled setup and capped duration. Review drafts before publishing.

Early protocol smoke trials used bit masks and then variable-duration segments. Qwen produced multi-sentence
reasons rejected by the referee, and Granite produced a 4-frame plan where 12 were required. Those trials are retained
as protocol failures. The final pilot schema constrains one segment to duration 12 and a one-sentence reason, with
the same constraints for both models. This improves transport reliability without selecting their buttons.

## Render these story drafts

The guarded renderer targets the recorded 2026-12-06 findings and refuses mismatched counts. The full analysis JSON
stays beside each tape; compact results and narration sources are tracked in `docs/content/2026-12-06-local-pilots/`.
Generate/check narration with the Kokoro skill, run vo_tails trimming/checks, then on mini:

```
uv run --with soundfile python scripts/render-local-stories.py --story rescue --tapes /absolute/tapes --assets /absolute/assets --out /absolute/rescue-draft.mp4
```

Use `--story waterfall` for the second draft. The assets directory contains the narration text and six trimmed WAV
clips in `voice/`. Final audio checks require the mixing-glitch-free-voiceovers workflow. Start Ollama services and
reuse an existing SSH forward if present before capturing new trials.
