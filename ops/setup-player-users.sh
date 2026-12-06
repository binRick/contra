#!/usr/bin/env bash
# One-time setup of Contra for the two player users (runbook step 2). The users mkclaude and mkchatgpt, their group
# mkplayers, their logins (~/.mk-env, the Codex login) and the sudo rule that lets you start commands as them already
# exist from ../mk (its ops/setup-player-users.sh); this script reuses them and never creates or changes them.
#   mkclaude   -> /Users/mkclaude/workspace/contra   (Claude's Contra workspace, players/claude)
#   mkchatgpt  -> /Users/mkchatgpt/workspace/contra  (ChatGPT's Contra workspace, players/chatgpt)
# Both read only /Users/Shared/contra-assets (ROM, fceumm core, start state) and /Users/Shared/contra-shots (the
# screenshots the referee gives them, written by you).
#
# Run it yourself in a terminal (it asks for your password):
#   sudo bash ~/repos/contra/ops/setup-player-users.sh
# Running it again is safe: it refreshes shared assets and managed workspace files, preserving each player and its tapes.
set -euo pipefail

[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
OP="${SUDO_USER:?run with sudo from your own account}"
OP_HOME="$(dscl . -read /Users/"$OP" NFSHomeDirectory | awk '{print $2}')"
REPO="$OP_HOME/repos/contra"
ASSETS=/Users/Shared/contra-assets
ROM_SRC="$OP_HOME/Downloads/Contra.zip"
CORE_SRC="$REPO/cores/fceumm_libretro.dylib"
STATE_SRC="$REPO/states/start-coop.state"
SHOTS=/Users/Shared/contra-shots

echo "== 0. mk's users, group, logins and sudo rule must already exist"
for U in mkclaude mkchatgpt; do
  id "$U" >/dev/null 2>&1 || { echo "user $U missing: run ../mk/ops/setup-player-users.sh first" >&2; exit 1; }
  [ -f "/Users/$U/.mk-env" ] || { echo "/Users/$U/.mk-env missing: run ../mk/ops/setup-player-users.sh first" >&2; exit 1; }
done
dscl . -read /Groups/mkplayers >/dev/null 2>&1 || { echo "group mkplayers missing" >&2; exit 1; }
sudo -u "$OP" sudo -n -u mkclaude true && sudo -u "$OP" sudo -n -u mkchatgpt true \
  || { echo "$OP cannot start commands as the players without a password (mk's sudo rule)" >&2; exit 1; }

echo "== 1. shared read-only assets in $ASSETS"
mkdir -p "$ASSETS/states" "$ASSETS/system"  # system/: the core's folder, which it only reads
cp "$ROM_SRC" "$ASSETS/Contra.zip"
cp "$CORE_SRC" "$ASSETS/fceumm_libretro.dylib"
cp "$STATE_SRC" "$ASSETS/states/start-coop.state"
chown -R root:wheel "$ASSETS"
chmod -R a+rX,go-w "$ASSETS"

echo "== 1b. the players' screenshot root, yours, readable by them: $SHOTS"
mkdir -p "$SHOTS"
chown "$OP" "$SHOTS"
chmod 755 "$SHOTS"

echo "== 2. workspaces"
for SIDE in claude chatgpt; do
  U="mk$SIDE"; DEST="/Users/$U/workspace/contra"
  if [ -e "$DEST" ]; then
    PYTHONPATH="$REPO" "$REPO/.venv/bin/python" - "$REPO" "$SIDE" "$DEST" "$ASSETS" <<'PYREFRESH'
import sys
from pathlib import Path
from referee.workspaces import refresh_workspace
repo, side, dest, assets = sys.argv[1:]
refresh_workspace(Path(repo), side, Path(dest), Path(assets))
PYREFRESH
    chown -R "$U":mkplayers "$DEST"
    cmp "$REPO/rules/RULES.md" "$DEST/rules/RULES.md"
    echo "$DEST refreshed; player files preserved"; continue
  fi
  STAGE="$(mktemp -d /private/tmp/contra-stage.XXXXXX)/ws"; chown "$OP" "$(dirname "$STAGE")"
  sudo -u "$OP" -H bash -c "cd '$REPO' && /opt/homebrew/bin/uv run python -m referee workspace --side $SIDE --dest '$STAGE'"
  # point contra.toml at the shared assets instead of your home folder (boot writes to the workspace's own states/)
  sudo -u "$OP" /usr/bin/python3 - "$STAGE/contra.toml" "$ASSETS" <<'PY'
import re, sys
p, assets = sys.argv[1], sys.argv[2]
s = open(p).read()
s = re.sub(r'(\[rom\][^\[]*?path = )"[^"]*"', lambda m: m.group(1) + '"' + assets + '/Contra.zip"', s, flags=re.S)
s = re.sub(r'(\[core\][^\[]*?path = )"[^"]*"', lambda m: m.group(1) + '"' + assets + '/fceumm_libretro.dylib"', s, flags=re.S)
s = re.sub(r'(?m)^start_states = "[^"]*"', 'start_states = "' + assets + '/states"', s)
open(p, "w").write(s)
PY
  if grep -q "$OP_HOME" "$STAGE/contra.toml"; then echo "contra.toml still names $OP_HOME" >&2; exit 1; fi
  mkdir -p "/Users/$U/workspace"; chown "$U":mkplayers "/Users/$U/workspace"
  mv "$STAGE" "$DEST"
  chown -R "$U":mkplayers "$DEST"
  [ -d "$DEST/players/$SIDE" ] || { echo "$DEST/players/$SIDE missing" >&2; exit 1; }
done

echo "== 3. checks"
as() { (cd / && sudo -u "$1" -H env -i HOME="/Users/$1" bash -c ". ~/.mk-env && cd ~/workspace/contra && $2"); }
fail=0
for U in mkclaude mkchatgpt; do
  OTHER=$([ $U = mkclaude ] && echo mkchatgpt || echo mkclaude)
  if as $U "ls '$OP_HOME' >/dev/null 2>&1"; then echo "FAIL $U can read $OP_HOME"; fail=1; else echo "ok   $U cannot read $OP_HOME"; fi
  if as $U "test -r /Users/$OTHER/workspace/contra/rules/RULES.md || test -x /Users/$OTHER/workspace/contra/players/${OTHER#mk}"; then echo "FAIL $U can read /Users/$OTHER"; fail=1; else echo "ok   $U cannot read /Users/$OTHER"; fi
  if as $U "test -r $REPO/rules/RULES.md"; then echo "FAIL $U can read operator rules"; fail=1; fi
  if as $U "test -w $SHOTS"; then echo "FAIL $U can write screenshot root"; fail=1; fi
  cmp "$REPO/rules/RULES.md" "/Users/$U/workspace/contra/rules/RULES.md" || { echo "FAIL stale rules for $U"; fail=1; }
  as $U "/opt/homebrew/bin/uv run python -m referee doctor" || { echo "FAIL doctor as $U"; fail=1; }
  if as $U "touch $ASSETS/system/x" 2>/dev/null; then echo "FAIL $U can write the shared assets"; fail=1; else echo "ok   $U cannot write the shared assets"; fi
  as $U "ls $SHOTS >/dev/null" && echo "ok   $U can read $SHOTS" || { echo "FAIL $U cannot read $SHOTS"; fail=1; }
  as $U '/opt/homebrew/bin/uv run python scripts/check-workspace.py' \
    && echo "ok   $U can play a practice run" || { echo "FAIL practice run as $U"; fail=1; }
done
[ $fail = 0 ] && echo "ALL CHECKS PASSED" || { echo "SOME CHECKS FAILED"; exit 1; }
