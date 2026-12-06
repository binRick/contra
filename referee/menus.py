"""Scripted menu path from power-on to 2-player Stage 1, and its start state."""
from pathlib import Path

from referee.config import Config
from referee.devtools import parse_script, run_script
from referee.emulator import Emulator

# Power-on to Stage 1 (frame numbers counted from power-on):
#   ~300   title screen, "PLAY SELECT" with the cursor on "1 PLAYER"
#   300    SELECT moves the cursor to "2 PLAYERS"
#   334    START begins the game; the screen goes dark
#   ~780   intro card: "1P 0 / REST 3   2P 0 / REST 3", "STAGE 1 JUNGLE" (2-player default: REST 3 each)
#   ~900   Stage 1 jungle scrolls in, two lives medals per player at the top
#   ~990   both commandos have dropped in and stand on the left ledge
#   1040   start state: both commandos standing, the game takes input
# The Konami code is never part of this script: both players play on the 2-player default lives.
BOOT_SCRIPT = "300:-|-;4:SELECT|-;30:-|-;4:START|-;702:-|-"


def boot_to_stage1(emu: Emulator) -> bytes:
    """Power on, play the menu script and return the savestate with both commandos standing in Stage 1."""
    emu.power_on()
    run_script(emu, parse_script(BOOT_SCRIPT))
    return emu.save_state()


def start_state_path(cfg: Config) -> Path:
    """The official start state, read only (contra.toml [dirs] start_states)."""
    return cfg.start_states / "start-coop.state"


def boot_state_path(cfg: Config) -> Path:
    """Where `referee boot` writes the start state: this setup's own states folder ([dirs] states)."""
    return cfg.states_dir / "start-coop.state"
