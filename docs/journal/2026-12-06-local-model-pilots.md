# Local-model content pilots

Richard directed use of available models on this host or mini and clarified that the objective is interesting
YouTube videos, analysis, findings, results and stories. We proceeded with separate experimental pilots instead of
waiting for Claude's quota or representing a small-model review as formal approval of the original series.

Qwen3 4B ran through mini's Ollama; Granite 3.3 2B through this host's Ollama. Model identifiers and installed-manifest
hashes are in `docs/content/2026-12-06-local-pilots/results.json`. Both had identical operator-written prompts,
separate macOS identities, facts and partner chat but no vision, no tools, and a fixed recent-history window.

## Setup and protocol failures retained

Initial small-model source-review requests exhausted their output limits without a usable final verdict. They were
not treated as approval. The content trials then exposed transport problems: truncated full-frame JSON, repeated
button masks, Qwen's multi-sentence reasons, and Granite's 4-frame plan where 12 were required. The first rescue
attempt paused after Qwen's ten failed replies. These raw tapes remain outside the repository.

The final shared schema constrains a single named button set to an explicit 12-frame duration and a single-sentence
reason. The adapter only expands the model's requested hold; no padding, policy fallback, button repair or chat
rewriting. Two adapter tests prove exact button/word preservation and refusal to repair invalid duration plans.
The schema is part of the experimental controller, not a claim of unrestricted or independently built agents.

## Captured results

Four runs completed their caps: two rescue runs and two Waterfall runs, with seats swapped for each scenario.
Each run contains 16 decisions and 192 game frames (about 3.195 seconds at the core's actual frame rate).
All 128 model replies across the four runs were valid. These are small controlled snapshots, not model rankings.

| Scenario | Trial | P1 | P2 | Observation |
|---|---|---|---|---|
| Rescue | 1 | Qwen | Granite | Eliminated Granite never jumped or rejoined. |
| Rescue | 2 | Granite | Qwen | Eliminated Qwen never jumped or rejoined. |
| Waterfall | 1 | Qwen | Granite | Vertical scroll stayed 0; no jumps by either. |
| Waterfall | 2 | Granite | Qwen | Vertical scroll stayed 0; no jumps by either. |

The rescue state was reached with the tested STEAL_SETUP input sequence, with P2 out and P1 holding one spare.
Both models' fixed prompt explicitly stated the jump-to-steal-life mechanic. A separate scripted jump from the same
save changed P2 from out to respawning within the first 12-frame block. That scripted control is clearly labeled
in the video and is not presented as an AI action.

Granite's trial-2 first private rationale called P2 “out of bounds.” Qwen, controlling out P2 in that trial,
submitted fire on 156 of 192 frames, with no jump. Neither out-player model used jump in its 16 decisions.

Waterfall starts at the assisted Stage 3 loading fixture, followed by 50 neutral settling frames. The models did
not clear earlier stages. No RAM assistance ran during model control. Qwen held right on all 192 frames of each
trial, while its last trial-1 rationale said “Continuing right to stay aligned with partner as we move forward in
stage 3.” The camera never scrolled vertically. This short, blind-controller result does not prove inability to
climb with other inputs, prompts, models or longer trials.

## Video production and verification

Drafts: `renders/local-pilots/rescue-draft.mp4` (47.57 s) and `waterfall-draft.mp4` (49.97 s), 1080x1920 at 30 fps.
Each includes the two actual trials at approximately 0.5x gameplay speed, analysis stills, captions, measured
outcomes, model labels and explicit setup/vision limits. Six narration lines per story are tracked in docs/content.

Kokoro af_heart generated narration locally using the shared pronunciation workflow. Every line's phonemes were
checked. A tail artifact in the original control line was replaced with “within twelve game frames,” rechecked,
trimmed and rendered again. The author has not listened to the generated speech; these are review drafts.

Encoding ran on mini. The renderer replayed and verified all 384 game frames per story, including saved-state
checks. Both vo_tails checks and final check_audio runs passed: clean audio, steady gain (0.1 dB largest swing),
quiet tail and no detected clicks at scene cuts. Scene QA images were inspected for legibility and provenance.
No videos were published in this task.

Targeted adapter/workspace/rules checks: 29 passed. Temporary artifacts from the earlier completed audit tests
were removed on mini after retaining their logs. They were generated test files only. The mini's Ollama server was
no longer listening by the end of production; start it again before another local-model run if needed.
