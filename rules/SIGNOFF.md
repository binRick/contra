# Rules and referee sign-off

Reviewed code revision: `4dcbb425134e9c994d2610451e3314ecdb1c401c`.
Date: 2026-12-06. This document records review status; it does not authorize the next stage.

## Codex — approved

Model: `gpt-6.2-astra`, high reasoning, read-only review.

Codex signs off on `4dcbb425134e9c994d2610451e3314ecdb1c401c`. The rules and referee are fair and consistent for the intended isolated cooperative series. The decision-close blocker is fixed: even when `_settle()` supplies the final answer, the referee checks both readers through the closing time and voids the decision if either seat went down at or before that time. I independently reran all six focused real-pipe cases, including the two-closure reproduction in both seat orders. All passed. This review covered source inspection and bounded pipe tests. The full suite and ROM tests were outside its scope, and Claude’s final approval remains pending due to its weekly quota.

## Claude — pending

Required model: `claude-opus-5-5`. The final review call was blocked by its weekly usage limit:

> You've hit your weekly limit · resets Dec 8 at 4am (America/New_York)

The earlier Claude review was conditional and predates the final fixes. It is not final approval of this revision.
After quota resets, request its read-only review of the code revision above and record the result here. If code
changes, both reviewers must approve the same new revision.

The original Claude/ChatGPT player builds, practice, training and official series remain unstarted. The next stage requires completed dual
sign-off and the user's next go, per RUNBOOK.md.

Audit evidence and test results: [audit journal](../docs/journal/2026-12-06-rules-audit.md).

## Separate local-model pilot authorization

On 2026-12-06 Richard directed use of available open-source models on this host or mini, prioritizing interesting
YouTube experiments and findings. The separate facts-only local pilots described in `docs/LOCAL-PILOT.md` may proceed
under that authorization. This does not substitute a truncated small-model review for Claude approval of the original
series, or change the Codex-reviewed referee.
