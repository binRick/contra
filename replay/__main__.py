"""python -m replay verify tapes/<match>/<game>
python -m replay stats tapes/<match>/<game>
python -m replay render RUN_DIR --out renders/<name>.mp4 [--from D] [--to D] [--layout vertical] [--no-cards]
python -m replay moments RUN_DIR
python -m replay short RUN_DIR MOMENT_ID --out renders/<name>.mp4"""
import argparse
import sys
from pathlib import Path

from referee.config import load_config


def _verify(game_dir: Path) -> int:
    from referee.emulator import Emulator
    from replay.rerun import verify

    cfg = load_config()
    emu = Emulator(cfg)
    try:
        rep = verify(game_dir, cfg, emu)
    finally:
        emu.close()
    if rep.ok:
        print(f"OK: {rep.frames} frames, {rep.decisions} decisions replay exactly")
        return 0
    print(f"MISMATCH after {rep.frames} frames: {rep.mismatch}", file=sys.stderr)
    return 1


def _render(game_dir: Path, out: Path, **kw) -> int:
    from referee.emulator import Emulator
    from replay.video import render_video

    cfg = load_config()
    emu = Emulator(cfg)
    try:
        print(render_video(game_dir, out, cfg, emu, **kw))
    finally:
        emu.close()
    return 0


def _short(game_dir: Path, moment_id: str, out: Path) -> int:
    """A Short: vertical, the moment's decisions only, no title or end card, a caption naming the moment first."""
    from replay.moments import find_moments

    m = next((m for m in find_moments(game_dir) if m["id"] == moment_id), None)
    if m is None:
        print(f"no moment {moment_id!r} in {game_dir} (python -m replay moments {game_dir} lists them)", file=sys.stderr)
        return 1
    return _render(game_dir, out, start_decision=m["decision_from"], end_decision=m["decision_to"], layout="vertical",
                   cards=False, caption=m["type"])


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="python -m replay")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify").add_argument("game_dir")
    sub.add_parser("stats").add_argument("game_dir")
    r = sub.add_parser("render")
    r.add_argument("game_dir")
    r.add_argument("--out", required=True)
    r.add_argument("--from", dest="start", type=int, default=None)
    r.add_argument("--to", dest="end", type=int, default=None)
    r.add_argument("--layout", choices=("landscape", "vertical"), default="landscape")
    r.add_argument("--no-cards", dest="cards", action="store_false")
    sub.add_parser("moments").add_argument("game_dir")
    s = sub.add_parser("short")
    s.add_argument("game_dir")
    s.add_argument("moment_id")
    s.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if args.cmd == "moments":
        from replay.moments import find_moments

        for m in find_moments(Path(args.game_dir)):
            print(f"{m['id']:28} score {m['score']:3}  decisions {m['decision_from']}-{m['decision_to']}  "
                  f"{', '.join(m['players'])}")
        return 0
    if args.cmd == "short":
        return _short(Path(args.game_dir), args.moment_id, Path(args.out))
    if args.cmd == "render":
        return _render(Path(args.game_dir), Path(args.out), start_decision=args.start, end_decision=args.end,
                       layout=args.layout, cards=args.cards)
    if args.cmd == "stats":
        from replay.stats import write_report

        print(write_report(Path(args.game_dir)))
        return 0
    return _verify(Path(args.game_dir))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
