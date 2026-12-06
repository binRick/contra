# Brief for the rules audit

You are auditing the rules and the referee of an AI co-op game of Contra (NES) before it is played. Two AI players
(Claude and ChatGPT, one as Bill in seat P1 and one as Lance in seat P2, swapping between runs) will each build a
player program that plays by `rules/RULES.md`. A referee in `referee/` runs the game. They are a team: there is no
winner between them. Each reply holds buttons, a `why` line (never sent to the partner) and an optional `to_partner`
message, which is the only channel between the two and appears in the partner's next `decide` messages.

## The job

1. Read `rules/RULES.md` and the code in `referee/`.
2. Look for fairness problems and rule bugs. Anything that gives one side information, time, or a way to act
   that the other side does not get is a fairness problem. Anything where the code does something different from
   what RULES.md says is a rule bug. Check in particular: the two sides get the same messages, the timing and
   the late/broken/down handling, reply validation (`why` and `to_partner`), what the facts show, that `to_partner`
   reaches the partner only from completed decisions and only at a later decision, the seat swap between runs,
   how a run ends (first game over, no continues), life stealing, isolation between the two workspaces, and whether
   RULES.md is clear and complete enough for a player to build against.
3. Do not change any files. Write a list of the problems you found, each with the file and line, why it matters
   and a suggested fix. If you found none, say so.
4. Propose sign-off text for `rules/SIGNOFF.md`: one short paragraph that says the rules and the referee are fair
   and match each other, or states exactly what must be fixed first.
