"""Player workspaces: an isolated copy of the repo for one AI, with RULES.md, a rendered brief and a git repo."""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

from referee.config import load_config
from referee.tape import strip_why

Side = Literal["claude", "chatgpt"]
SIDES = ("claude", "chatgpt")
AI_NAMES = {"claude": "Claude", "chatgpt": "ChatGPT"}
CLIS = {"claude": "claude", "chatgpt": "codex"}
COPY_DIRS = ("referee", "replay", "screen", "scripts")  # runtime code only; other players, tapes and docs stay out
RULES_FILE = Path("rules") / "RULES.md"  # the only file of rules/ a player gets; the operator's files stay in the repo
COPY_FILES = ("pyproject.toml", "uv.lock", ".python-version", ".gitignore")
_JUNK = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store", "node_modules", ".pytest_cache")


def render_brief(side: Side, repo: Path | None = None) -> str:
    """rules/BRIEF-player.md with this side's {AI}, {CLI}, {SIDE_DIR} and {MODEL} filled in."""
    repo = Path(repo) if repo else Path(__file__).resolve().parent.parent
    cfg = load_config(repo / "contra.toml")
    values = {"{AI}": AI_NAMES[side], "{CLI}": CLIS[side], "{SIDE_DIR}": f"players/{side}",
              "{MODEL}": cfg.players[side].model}
    text = (repo / "rules" / "BRIEF-player.md").read_text()
    for key, value in values.items():
        text = text.replace(key, value)
    return text


def _workspace_toml(repo: Path, assets: Path | None = None) -> str:
    """The repo's contra.toml for a workspace: the ROM, core and official start states as absolute paths (read only;
    the workspace has none of them), the workspace's own states/ for `referee boot`, screenshots beside each
    practice tape, and each player folder inside the workspace with no run_as."""
    cfg = load_config(repo / "contra.toml")
    absolute = {"rom": cfg.rom_path, "core": cfg.core_path}
    dirs = {"states": "states", "start_states": str(cfg.start_states), "shots": ""}
    if assets is not None:
        absolute = {"rom": assets / "Contra.zip", "core": assets / "fceumm_libretro.dylib"}
        dirs["start_states"] = str(assets / "states")
    out, section = [], ""
    for line in (repo / "contra.toml").read_text().splitlines():
        m = re.match(r"\s*\[([^\]]+)\]", line)
        if m:
            section = m.group(1)
        key = re.match(r"\s*(\w+)\s*=", line)
        key = key.group(1) if key else None
        if section in absolute and key == "path":
            line = f'path = "{absolute[section]}"'
        elif section == "dirs" and key in dirs:
            line = f'{key} = "{dirs[key]}"'
        elif section.startswith("players.") and key == "dir":
            line = f'dir = "players/{section.removeprefix("players.")}"'
        elif section.startswith("players.") and key == "run_as":
            continue
        out.append(line)
    return "\n".join(out) + "\n"


def add_training_tapes(dest: Path, training_tapes: list[Path]) -> None:
    """Copy run tapes into dest/tapes/training/ through strip_why: no why or raw answer, the partner chat kept."""
    for tape in training_tapes:
        target = Path(dest) / "tapes" / "training" / Path(tape).name
        if target.exists():
            raise FileExistsError(f"{target} already exists")
        strip_why(Path(tape), target)


def make_workspace(repo: Path, side: Side, dest: Path, training_tapes: list[Path] = []) -> Path:
    """Build dest as the workspace of one side. Refuses a dest that already holds files."""
    repo, dest = Path(repo).resolve(), Path(dest).expanduser().resolve()
    if side not in SIDES:
        raise ValueError(f"side must be one of {SIDES}, not {side!r}")
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"{dest} is not empty; remove it first, or add tapes with --tapes only")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "rules").mkdir()
    shutil.copy2(repo / RULES_FILE, dest / RULES_FILE)
    for name in COPY_DIRS:
        shutil.copytree(repo / name, dest / name, ignore=_JUNK)
    for name in COPY_FILES:
        if (repo / name).exists():
            shutil.copy2(repo / name, dest / name)
    shutil.copytree(repo / "players" / side, dest / "players" / side, ignore=_JUNK)
    (dest / "contra.toml").write_text(_workspace_toml(repo))
    (dest / "BRIEF.md").write_text(render_brief(side, repo))
    add_training_tapes(dest, training_tapes)
    subprocess.run(["git", "init", "-q"], cwd=dest, check=True)
    return dest


def refresh_workspace(repo: Path, side: Side, dest: Path, assets: Path | None = None) -> None:
    """Refresh only operator-managed files, preserving players/, tapes/, states/, .git and the environment."""
    repo, dest = Path(repo), Path(dest)
    if dest.is_symlink() or not (dest / "players" / side).is_dir():
        raise ValueError(f"{dest} is not a real {side} workspace")
    managed = (*COPY_DIRS, "rules", *COPY_FILES, "BRIEF.md", "contra.toml")
    if any((dest / name).is_symlink() for name in managed):
        raise ValueError("refusing symlinks in managed workspace files")
    with tempfile.TemporaryDirectory(prefix="contra-refresh-") as tmp:
        template = make_workspace(repo, side, Path(tmp) / "ws")
        (template / "contra.toml").write_text(_workspace_toml(repo, assets))
        for name in managed:
            source, target = template / name, dest / name
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            if source.is_dir():
                shutil.copytree(source, target, ignore=_JUNK)
            elif source.is_file():
                shutil.copy2(source, target)
