# Workspace setup — 2026-12-06

The first privileged setup created both workspaces and passed the asset, doctor and isolation checks, but both dummy practices failed with `ModuleNotFoundError: No module named 'replay'`. `referee.screen_state` imports `replay.stats`; workspace generation had deliberately omitted that package.

Workspace generation now includes replay code (no tapes or operator documents). A regression check invokes `referee practice --help` from a fresh workspace so it exercises those imports. Existing player workspaces received the missing package without changing either player's files; rerunning setup repairs this omission too.

The check helper now changes to `/` before switching users to avoid shell warnings from the inaccessible operator cwd. Dummy practice checks allocate their own temporary directory rather than relying on TMPDIR, which `env -i` removes.

The operator authorized continuing alongside MK's separate lab practices. Both shared player accounts had only system agents before setup; no MK processes were stopped. Available disk space before verification: 3.3 GiB (`df -h /`).

The original random/idle check reached the 18,000-decision stuck limit rather than finishing. Unbounded dummy checks consumed disk space, so they were stopped and their temporary tapes removed. Setup now caps only its smoke process at 24 frames and checks exactly two recorded decisions followed by the expected stuck pause; official game limits are unchanged. This bounded check passed as both player users.

Re-ran the setup check section using the existing sudo-as-player authorization: `ALL CHECKS PASSED`, including both doctor, isolation, assets, screenshots and bounded practices. Main doctor also passed. Both required models (`claude-opus-5-5`, `gpt-6.2-astra`) replied OK in preflight. Workspace regression tests: 9 passed.
