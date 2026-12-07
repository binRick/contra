# SSD-backed local league and native match audio

Richard requested more local models for a large tournament, prioritizing interesting findings and YouTube stories,
minimizing Codex use, and omitting host/hardware names from public video copy. The follow-up requested natural game
audio during selected match moments. The reference link returned unavailable through the video tool; no claim was
made that its timing was inspected or reproduced.

The two approved pilot Shorts were added to `~/repos/yt/UPLOAD_QUEUE.md` with approved/unscheduled status. No upload
or schedule was created. Their refreshed versions now contain actual recorded match audio, stretched to the labeled
0.5x replay, quiet beneath narration and foregrounded during the narration-free replay interval. No unrelated effects
or loops substitute for gameplay. Both audio checks passed clean with steady gain; footage still replay-verifies
384 frames per cut. Release copies match the exports by SHA-256 and retain hash history. Public copy has no host names.

The SSD was reidentified as the mounted external 2 TB APFS SharedSSD, UUID
C655A2F6-DC3D-41CE-B259-CD107B54BCA2, about 1.8 TiB available. A selected source/assets working copy was placed at
`/Volumes/SharedSSD/projects/contra-league/repo` on the storage host. The initial checksum dry-run found no differences.
Source files were retained, no symlinks installed, no deletion or reclaimed-space claim. The separate global
model/container migration and services were not modified. A detailed addendum is in the canonical SSD repository.

A dedicated loopback Ollama service on port 11446 uses the league's own SSD model store, with at most two loaded
models and one parallel request per runner. Downloads checkpoint actual tags, digests and capabilities. Target:
Qwen3 4B/8B, Llama 3.2 3B, Gemma 3 4B, Granite 3.3 2B, SmolLM2 1.7B, Mistral 7B, Qwen3-VL 4B and LLaVA 7B.
Only successfully installed models enter the actual draw. Full roster: up to 234 short cooperative trials, split
into facts-only and image-assisted conditions, each scenario in both seat orders. Main caps are 24 decisions.

The shared controller has a clearer fixed prompt defining eliminated state, rescue and vertical/horizontal stages;
this differs from the first pilots. It supplies only current unannotated images in vision mode, keeps prior history
text-only, and never supplies private partner rationale. All move selection and words remain model output; no
policy fallback or plan repair. Deadlines are 120 seconds, not the original series' 20 seconds. Models have no tools.
These fixed experimental controllers use the operator account, not independently built/OS-isolated player agents.

Five targeted tests passed, including nine-model draw counts, both seat orders, exclusion of unavailable models,
exact action expansion and explicit current-image transport. A real Llama 3.2 / Qwen3 smoke match produced valid
replies and replayed exactly. A copied-tape resume check preserved its records hash, proving that a finished capped
trial was not extended. Smoke data is separate from the main league. Larger models and the full vision draw remain
subject to actual download/capability outcomes; no finished tournament or model winner is claimed.

The launcher waits for all target tags to resolve, then runs locally without additional Codex calls. File locks,
fixed digests/prompt/controller/budget, SSD checks, checkpoints, and technical-error records support unattended work.
Objective story flags, summaries and REPORT.md update automatically. After gameplay completes, a local model can
produce unverified editorial outlines and raw native-audio highlights. No tournament output uploads automatically.

A real Gemma 3 image-input self-play smoke test also passed with valid replies and exact replay verification.
The isolated postprocessor produced an unverified local-model outline and a native-audio raw highlight from the
smoke data. These smoke artifacts are excluded from the main draw. Resumed interrupted trials are marked ineligible
for simple comparisons because controller history resets; finished capped tapes remain unchanged on resume.
