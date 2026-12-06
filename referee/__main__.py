"""Referee command line: doctor, boot, shot, ramsearch, practice, series, resume, strip-why, workspace."""
import hashlib
import shutil
import sys
from pathlib import Path

from referee.config import load_config
from referee.rom import RomError, load_rom

CHROME = Path("/Applications/Google Chrome.app")


def doctor() -> int:
    cfg = load_config()
    checks: list[tuple[str, bool, str]] = []
    v = sys.version_info
    checks.append(("python", v >= (3, 12), f"{v.major}.{v.minor}.{v.micro}"))
    try:
        rom = load_rom(cfg.rom_path, cfg.rom_sha1)
        checks.append(("rom", True, f"{rom.sha1} {rom.name}"))
    except (RomError, OSError) as e:
        checks.append(("rom", False, str(e)))
    if not cfg.core_path.exists():
        checks.append(("core", False, f"missing {cfg.core_path}"))
    else:
        got = hashlib.sha1(cfg.core_path.read_bytes()).hexdigest()
        checks.append(("core", got == cfg.core_sha1, f"expected {cfg.core_sha1 or '(unset)'}, got {got}"))
    ff = shutil.which("ffmpeg")
    checks.append(("ffmpeg", bool(ff), ff or "not on PATH"))
    checks.append(("chrome", CHROME.exists(), str(CHROME)))
    for name, ok, msg in checks:
        print(f"{'OK  ' if ok else 'FAIL'} {name}: {msg}")
    return 0 if all(ok for _, ok, _ in checks) else 1


def boot() -> int:
    """Write the 2-player Stage 1 start state and print its SHA-1."""
    from referee.emulator import Emulator
    from referee.menus import boot_state_path, boot_to_stage1

    cfg = load_config()
    emu = Emulator(cfg)
    try:
        state = boot_to_stage1(emu)
        path = boot_state_path(cfg)  # this setup's own states folder, never the official start states
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(state)
        print(f"{hashlib.sha1(state).hexdigest()}  {path}")
    finally:
        emu.close()
    return 0


def _screen(enabled: bool, port: int | None = None, fallback: bool = False):
    """The live screen sink, when asked for. It binds 127.0.0.1 only; stop it when the command ends. port overrides
    contra.toml (0: any free port). With fallback, a busy port gives way to a free one. The printed URL carries the
    run's access token: the page and its events answer 403 without it."""
    if not enabled:
        return None
    from referee.screen_server import start_screen

    cfg = load_config()
    try:
        try:
            screen = start_screen(cfg, port)
        except OSError:
            if not fallback or port == 0:
                raise
            screen = start_screen(cfg, 0)
    except OSError as e:
        raise SystemExit(f"--screen: cannot start the screen server: {e}")
    print(f"screen: {screen.server.page_url()}", flush=True)
    return screen


def _report(state, series_dir: Path, screen_flag: bool) -> int:
    """Print how a series ended; exit 2 with the way to resume when a run is paused."""
    paused = state.paused()
    if paused:
        who = paused.get("paused_player") or "no player"
        print(f"PAUSED {paused['run_id']}: {paused.get('paused_reason')} (player: {who})")
        print(f"resume with: uv run python -m referee resume {series_dir}" + (" --screen" if screen_flag else ""))
        return 2
    seat = (lambda r: f" ({r['p1']} as P1)") if state.kind == "series" else (lambda r: "")
    runs = "; ".join(f"{r['run_id']}{seat(r)} {r['outcome']} on stage {r['stage']}" for r in state.runs)
    print(f"{state.kind} over: {runs}")
    return 0


def _run(coro_fn, cfg, series_dir: Path, screen, *args) -> int:
    import asyncio

    from referee.player import StalePlayerError

    try:
        state = asyncio.run(coro_fn(cfg, series_dir, *args, screen))
    except (StalePlayerError, ValueError) as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    finally:
        if screen is not None:
            screen.close()
    return _report(state, series_dir, screen is not None)


def _stamp() -> str:
    import time

    return time.strftime("%Y%m%d-%H%M%S")


def series_cli(kind: str, argv: list[str]) -> int:
    import argparse

    from referee.menus import start_state_path
    from referee.series import SERIES_FILE, practice_state, run_series, series_state, verify_series_shots_root

    ap = argparse.ArgumentParser(prog=f"python -m referee {kind}")
    if kind == "practice":
        ap.add_argument("--p1", required=True)
        ap.add_argument("--p2", required=True)
    else:  # the series names the entrants; each run's seats follow from its number
        ap.add_argument("--claude", required=True, help="Claude's player folder ([players.claude] in contra.toml)")
        ap.add_argument("--chatgpt", required=True, help="ChatGPT's player folder ([players.chatgpt] in contra.toml)")
    ap.add_argument("--runs", type=int, default=1 if kind == "practice" else 2)
    ap.add_argument("--screen", action="store_true")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--port", type=int, help="screen port (default: contra.toml's, or a free one if that is busy; 0: free)")
    a = ap.parse_args(argv)
    cfg = load_config()
    out = (a.out.expanduser() if a.out else cfg.tapes_dir / f"{kind}-{_stamp()}").resolve()
    if out.exists() and any(out.iterdir()):
        print(f"{out} is not empty; use a fresh folder or resume its series", file=sys.stderr)
        return 1
    try:
        if not start_state_path(cfg).exists():
            raise ValueError(f"no start state {start_state_path(cfg)} (make it with: uv run python -m referee boot)")
        if kind == "practice":
            state = practice_state(cfg, a.p1, a.p2, a.runs)
        else:
            state = series_state(cfg, a.claude, a.chatgpt, a.runs)
            verify_series_shots_root(cfg, out)
    except ValueError as e:  # wrong entrants, an odd series, a bad screenshot root or no start state
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return _run(run_series, cfg, out, _screen(a.screen, a.port, fallback=kind == "practice"), state)


def resume_cli(argv: list[str]) -> int:
    import argparse

    from referee.series import SeriesState, resume_series, verify_series_entrants, verify_series_shots_root

    ap = argparse.ArgumentParser(prog="python -m referee resume")
    ap.add_argument("series_dir", type=Path)
    ap.add_argument("--screen", action="store_true")
    ap.add_argument("--port", type=int, help="screen port (default: contra.toml's; 0: a free one)")
    a = ap.parse_args(argv)
    cfg, series_dir = load_config(), a.series_dir.expanduser().resolve()
    try:
        state = SeriesState.load(cfg, series_dir)
        if state.kind == "series":
            verify_series_entrants(cfg, state.specs["claude"], state.specs["chatgpt"])
            verify_series_shots_root(cfg, series_dir)
    except (ValueError, OSError) as e:  # wrong entrants or screenshot root, or no series.json this referee reads
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return _run(resume_series, cfg, series_dir, _screen(a.screen, a.port, fallback=state.kind == "practice"))


def workspace_cli(argv: list[str]) -> int:
    import argparse

    from referee.workspaces import SIDES, add_training_tapes, make_workspace

    ap = argparse.ArgumentParser(prog="python -m referee workspace")
    ap.add_argument("--side", required=True, choices=SIDES)
    ap.add_argument("--dest", required=True, type=Path)
    ap.add_argument("--tapes", nargs="*", type=Path, default=[], help="run tapes to copy in through strip-why")
    a = ap.parse_args(argv)
    dest = a.dest.expanduser().resolve()
    if (dest / "BRIEF.md").exists():  # an existing workspace: only add tapes, never touch the player's work
        if not (dest / "players" / a.side).is_dir():
            print(f"{dest} is not the {a.side} workspace", file=sys.stderr)
            return 1
        if not a.tapes:
            print(f"{dest} already exists; pass --tapes to add training tapes to it", file=sys.stderr)
            return 1
        try:
            add_training_tapes(dest, a.tapes)
        except FileExistsError as e:
            print(f"cannot add tapes: {e}", file=sys.stderr)
            return 1
    else:
        make_workspace(Path(__file__).resolve().parent.parent, a.side, dest, a.tapes)
    print(dest)
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["workspace"]:
        return workspace_cli(argv[1:])
    if argv[:1] == ["doctor"]:
        return doctor()
    if argv[:1] == ["boot"]:
        return boot()
    if argv[:1] == ["shot"]:
        from referee.devtools import shot

        return shot(argv[1:])
    if argv[:1] == ["ramsearch"]:
        from referee.devtools import ramsearch

        return ramsearch(argv[1:])
    if argv[:1] in (["practice"], ["series"]):
        return series_cli(argv[0], argv[1:])
    if argv[:1] == ["resume"]:
        return resume_cli(argv[1:])
    if argv[:1] == ["strip-why"] and len(argv) == 3:
        from referee.tape import strip_why

        strip_why(Path(argv[1]), Path(argv[2]))
        return 0
    print("usage: python -m referee doctor | boot | shot ... | ramsearch ... | practice ... | series ... | resume DIR "
          "| strip-why SRC DST | workspace ...", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
