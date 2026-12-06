# Rules and referee audit

Both initial reviews withheld approval. Claude's earlier review and Codex's review of `7e3b177` identified timing, game-facts, isolation and reporting issues. Player builds and practice have not started.

The fix pass preserves timestamped replies across process exit, classifies failed decide delivery as down, yields during emulation for process monitoring, and records lost seats before a failure-streak pause. Training exports retain partner chat only from valid answers on completed, retained decisions.

Workspace refresh preserves player code and training data while replacing managed rules/runtime files. A revision gate compares their bytes with the operator revision. Series preflight checks distinct unprivileged numeric identities and read-only screenshot access; run metadata binds resumed results to seats, rules and official start state. New series reject occupied output folders.

Controlled USA-ROM evidence:

- A B pickup writes the separate $B0/$B1 protection timer, rather than the new-life $AE/$AF timer. The fixture substitutes kind 5 for an actual Stage 1 R pickup. Protection sets invincible without making an alive player respawning.
- Stage 3 wraps at 240 pixels. The observed camera sequence (screen, pixel, total) is (0,235,235), (0,239,239), (1,3,243).
- An assisted Stage 8 route reaches the actual final-boss clear transition. The referee stops on the first boss_destroyed frame, before the cinematic. Assisted fixtures use RAM substitutions and are explicitly test fixtures, not evidence of autonomous player performance.
- A stolen life becomes the recipient's current life; spare lives remain zero. Statistics now recognize the rejoin and include post-block terminal facts and actual played-frame counts.
- The official initial state remains frame 1040. Earlier movement is possible; the rulebook now describes a fixed settled start rather than the earliest input-accepting frame.

Focused verification: 110 rules/ROM/workspace/statistics checks and 79 player-process checks passed. Full suite and final same-revision sign-offs are recorded below when complete. An earlier local test attempt exhausted disk space; heavy video/end-to-end verification runs on mini.

Actual workspaces were refreshed as their respective users using only managed paths. Both revision comparisons printed REVISION MATCH. Under both identities, known other-workspace and operator rule paths were unreadable; screenshot root was readable and not writable.

The broad local default run completed 418 checks with two failures: a strict wall-clock assertion under concurrent testing (all eight cases passed on rerun) and a screen-only test's fictitious usernames, now explicitly mocked (passed). The independent full mini run began before the final fixture/assertion and mock corrections; its results remain under review. Shell syntax and git whitespace checks passed.

## Final review of 0026d06

Codex withheld sign-off on four remaining issues. The second fix pass carries failed-delivery status into the two-seat ruling, takes the earliest down observation including queued EOF and error signals, settles reader handoffs before ruling, describes the event-loop exit poll as nominal rather than a hard 50 ms guarantee, and counts a protected respawning commando's pit death without counting the subsequent drop-in twice. Regressions cover both seats and both callback orders.

The clean default suite on 0026d06 passed 420 tests (5 deselected). The full mini suite passed 420 tests including the 12,602-decision practice, bit-for-bit replay verification and video/audio smoke test. Its four failures were the old Stage 8 score assertion, two since-fixed permission/user mocks, and an operator-account integration check on mini where those accounts do not exist; that integration check now skips on hosts without the configured accounts. Targeted final-revision checks are recorded below.

Claude's final sign-off call returned: “You've hit your weekly limit · resets Dec 8 at 4am (America/New_York)”. Dual sign-off is pending; do not proceed to player builds. No replacement model was used.

Second-pass targeted verification: 49 decision-close, statistics and rulebook-contract checks passed. Both refreshed player workspaces again printed REVISION MATCH.

## Re-review of 2476f57

Codex reproduced two narrower pipe-reader races in both seats: EOF stamped before its inbox handoff could be missed, and an alive process closing stdout after its deadline could incorrectly void a completed decision. The third fix keeps EOF marked as an in-progress handoff until publication, settles both readers through the actual closing time, retains the deadline through answer settlement, and classifies post-deadline closure as late. Real-pipe regressions deliberately pause EOF publication and block the event loop across the deadline. The prior run-loop integration suite passed all 34 checks.

Mini's targeted second-pass recheck completed with 165 passed and one account-dependent check skipped. It includes player timing, decision close, stats, series, ROM facts, screen server and the corrected run-as mock.

Third-pass verification: all 95 player-process and decision-close tests passed, including all four real-pipe EOF scenarios. Both refreshed player workspace revision checks again passed.

## Re-review of 592be1c

Codex independently passed all four EOF regressions and accepted the late-answer correction, but found the alternative acceptance path after `_settle()` supplied the last answer. The final refactor routes every complete answer pair through the same reader settlement and down-time recomputation. A two-closure real-pipe regression forces the formerly separate path for both seat orders.

Final decision-close suite: 18 passed, including both two-closure seat orders. Both workspace revision comparisons passed after refresh.

## Final status

Codex (`gpt-6.2-astra`, high reasoning) signed off on `4dcbb425134e9c994d2610451e3314ecdb1c401c`. It independently reran all six focused real-pipe cases, including both two-closure seat orders, and all passed. Its approval and validation limits are recorded in `rules/SIGNOFF.md`. Claude approval is pending its quota reset; no player builds, practice, training or official series were started.

On final code revision `4dcbb42`, all 34 run-loop integration tests passed (114.61 s), all 18 decision-close tests passed, and Codex independently passed the six focused real-pipe cases. Final workspace comparisons both printed REVISION MATCH. All code fixes were committed and pushed to main; the sign-off record is a documentation-only follow-up.
