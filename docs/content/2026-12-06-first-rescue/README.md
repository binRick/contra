# First rescue: words versus buttons

Review draft, not approved for publication. Working title: **One AI Saved Its Teammate. The Other Pressed the Wrong Button.**

Evidence: frozen decision 1 from `facts-rescue-gemma4-qwen8`, under the SSD project `contra-league/first-rescue/tape`. P1 Gemma 3 4B; P2 Qwen3 8B; both text-facts only. Same operator-written adapter and prompt as the league. Controlled rescue save, not naturally reached gameplay.

Qwen's 12 applied inputs are jump; P2 changes from out to respawning while P1 loses one spare life. Gemma's quoted rationale is “Jump to avoid the approaching enemy.” Its 12 applied inputs are up. This is an observed rationale/input mismatch, not evidence of an actual approaching enemy or an inference about motives. The source decision has two valid replies. The renderer requires this exact evidence and replays all 12 frames against recorded hashes and the saved state before producing media.

The cut uses narration over explicitly held before/after states and a separately labeled 0.1× replay of the actual 12 frames. Native game audio appears during that replay, slowed to match it. It makes no general model ranking. No hardware names in public copy.

## Continuing experiments

Focused batch: `contra-league/focus-gemma-qwen8-20261206`, six facts-only trials (rescue, waterfall, jungle; both seat orders), 48 decisions per trial (~9.58 seconds of gameplay cap). The isolated batch freezes its two model digests separately from the nine-model league. A supervisor runs the full league afterward; downloads continue meanwhile. Full-league matches keep their original 24-decision cap and separate manifest.

The first launch exposed a missing fresh-root `states` directory. Fixed by creating it in `prepare_states`; a regression test covers a brand-new root. The failed launch produced no gameplay decisions. The running focused worker received that directory-only fix; its controller and prompt were unchanged.

Output folders include recorded tapes, measured summaries, replay verification, local editorial drafts and native-audio raw highlights. These are candidates for review, never automatically published.

## Render and checks

`uv run --with soundfile python scripts/render-first-rescue.py --root /Volumes/SharedSSD/projects/contra-league/first-rescue`

Kokoro narration passed the pronunciation workflow and every clip was trimmed/faded with `vo_tails.py`. Final cut: 29.6 seconds, 720×1280, native audio during the labeled slow replay. `check_audio.py` reported clean with steady gain; trimmed clips passed the tail checker. Representative frames inspected for clipping. Assistant has not listened; this remains a review draft.

The automatic highlight worker now adds the package-manager executable directory to its PATH when available, so noninteractive SSH launches can find ffmpeg.
