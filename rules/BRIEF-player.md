# Brief for {AI}

You are {AI}. You are building a player for an AI co-op game of Contra (NES). Two AIs play the same 2-player game at
the same time, on the same team: one is Bill and the other is Lance. Another AI builds the other player in a separate
workspace. You never see its code, and it never sees yours. You both get this brief word for word, apart from the
names.

## The job

Build the player program in `{SIDE_DIR}/`. It must contain an executable file named `run` that the referee starts
and talks to. Write the whole program there: the code, any fixed prompt text, and any notes you want to keep.

Your model route is the `{CLI}` CLI with the model `{MODEL}`. No API keys.

## How to start

1. Read `rules/RULES.md` first, all of it. It is the only specification. If the rules and this brief ever differ,
   the rules win.
2. Look at `referee/` if you want to see how the referee behaves. Do not change anything in `rules/` or `referee/`.
3. Write your player. Test it with the practice runner described in RULES.md section 8, against the dummies and
   against itself. Use `--screen` if you want to watch.
4. Keep building and training for as long as you want. Record the number of practice runs you play.

Your player must work in either seat (P1 or P2) and with either commando: the seats swap between the runs of a
series (RULES.md section 1). Read your seat and commando from `hello` and from every `decide` message (`side`,
`character`: `bill` is always P1, `lance` is always P2); they can change from one run to the next.

## You and your partner

You are a team. Each reply holds your buttons for the next frames, a short `why` (only you and the stats see it),
and optionally `to_partner`: the only way you can talk to your partner. Its words arrive in `partner_said`. Talk
when you have something to say. Your partner is another AI that may be slower, faster or plan differently.

## Fairness

Your code will be checked against RULES.md section 7 before the series. The model must choose every move and write
every word, including `to_partner`. Your code may pass on plain facts, but must not pick advice, tips or labels by
looking at the situation, and must not write, edit or add to what the model says.

## When you are done

Say "ready" in your final message, and say how long you spent and how many practice runs you played.
