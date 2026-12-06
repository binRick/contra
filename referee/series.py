"""The series runner: official series (Claude and ChatGPT swap seat P1 from run to run) and practice, each run recorded
under one folder and resumable at any point (spec §7)."""
import json
import os
import pwd
import subprocess
from pathlib import Path

from referee.config import Config
from referee.emulator import Emulator
from referee.menus import start_state_path
from referee.player import configured_player
from referee.run import RunResult, RunSpec, ScreenSink, Seat, run_run
from referee.tape import TapeReader

ENTRANTS = ("claude", "chatgpt")  # the series entrants: their contra.toml [players.*] keys
SIDES = ("P1", "P2")
CHARACTERS = ("bill", "lance")  # (P1's, P2's) in every run: P1 is always Bill
SERIES_FORMAT = 1  # series.json layout
SERIES_FILE = "series.json"
_PLAN_KEYS = ("run_id", "run_no", "p1", "p2", "p1_char", "p2_char")


class EntrantError(ValueError):
    """The series was given the wrong players."""


class SeriesFormatError(ValueError):
    """A series this referee cannot play: an odd number of runs, or a series.json it cannot continue."""


class ShotsRootError(ValueError):
    """The series' screenshot root is not a shared folder both players can read."""


def _user_can_read(user: str, root: Path) -> bool:
    """Whether a run_as player's user can list and read the shots root (sudo -n -u <user> /bin/test -r -x)."""
    try:
        p = subprocess.run(["sudo", "-n", "-u", user, "/bin/test", "-r", str(root), "-a", "-x", str(root)],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0


def verify_series_shots_root(cfg: Config, series_dir: Path) -> None:
    """The series (start and every resume) puts the players' screenshots under a shared root ([dirs] shots, or
    CONTRA_SHOTS_ROOT): set, an existing folder, outside the operator's home and the series folder (both private), and
    readable by each run_as player's user. Practice is not checked."""
    root = cfg.shots_root
    if root is None:
        raise ShotsRootError("the series needs a shared screenshot root ([dirs] shots in contra.toml, or CONTRA_SHOTS_ROOT); "
                             "it is empty, which would put the players' screenshots beside the tapes, in the "
                             "operator-only series folder")
    root = Path(root).resolve()
    if not root.is_dir():
        raise ShotsRootError(f"the screenshot root {root} is not a folder (rules/RUNBOOK.md step 2 creates it)")
    home = Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
    for private, what in ((home, "the operator's home folder"), (Path(series_dir).resolve(), "the series folder")):
        if root == private or root.is_relative_to(private):
            raise ShotsRootError(f"the screenshot root {root} is inside {what} ({private}), which the players "
                                 f"cannot read; use a shared folder such as /Users/Shared/contra-shots")
    for key in ENTRANTS:
        info = cfg.players.get(key)
        if info is not None and info.run_as and not _user_can_read(info.run_as, root):
            raise ShotsRootError(f"{info.run_as} ([players.{key}]) cannot read the screenshot root {root}")


def verify_series_entrants(cfg: Config, claude_spec: str, chatgpt_spec: str) -> None:
    """The series entrants are Claude's player and ChatGPT's, from the folders configured in contra.toml [players.*];
    the seats are derived per run. Dummies, other folders, the same player twice
    and swapped entrants are refused. Each series player must run as its own local user (run_as): set for both, two
    different users, neither of them the operator who runs the referee, so neither player can read the other's folder
    or the referee's tapes."""
    problems = []
    operator = _operator()
    users = {}
    for key in ENTRANTS:
        info = cfg.players.get(key)
        if info is None:
            continue
        if not info.run_as:
            problems.append(f"[players.{key}] has no run_as; the series needs each player on its own user "
                            f"(rules/RUNBOOK.md)")
        elif info.run_as == operator:
            problems.append(f"[players.{key}] run_as is {info.run_as!r}, the operator's own user; "
                            f"the series needs a separate user")
        else:
            users[key] = info.run_as
    if len(users) == 2 and len(set(users.values())) == 1:
        problems.append(f"both series players run as {next(iter(users.values()))!r}; they need two different users")
    specs = {"claude": claude_spec, "chatgpt": chatgpt_spec}
    for key in ENTRANTS:
        spec = specs[key]
        if key not in cfg.players:
            problems.append(f"contra.toml has no [players.{key}]")
            continue
        if spec.startswith("dummy:"):
            problems.append(f"{key} is a dummy ({spec}); the series needs {key}'s player")
            continue
        found = configured_player(spec, cfg)
        if found is None:
            problems.append(f"{key} {spec} is not a configured player folder; {key}'s is {cfg.players[key].dir}")
        elif found[0] != key:
            problems.append(f"{key} must be {key}'s player ({cfg.players[key].dir}), not {found[0]}'s ({spec})")
    if claude_spec == chatgpt_spec or (not claude_spec.startswith("dummy:") and configured_player(claude_spec, cfg)
                                       and configured_player(claude_spec, cfg) == configured_player(chatgpt_spec, cfg)):
        problems.append("the same player is given for both entrants")
    if problems:
        raise EntrantError("; ".join(dict.fromkeys(problems)))


def _operator() -> str:
    """The user running the referee."""
    return pwd.getpwuid(os.getuid()).pw_name


class SeriesState:
    """What has been played, persisted as series.json. Paused runs are listed (and played again under the same run
    id); only complete ones count.

    specs maps each entrant to its player spec. In a series the entrants are "claude" and "chatgpt": run k has Claude
    in P1 when k is odd, ChatGPT when it is even. In practice the entrants are the seats themselves ("P1", "P2")."""

    def __init__(self, cfg: Config, kind: str, specs: dict[str, str], total: int, runs: list[dict] | None = None):
        if kind not in ("series", "practice"):
            raise ValueError(f"unknown series kind {kind!r}")
        if kind == "series" and (total < 2 or total % 2):
            raise SeriesFormatError(f"a series is an even number of runs (2, 4, ...), not {total}: "
                                    f"each entrant is P1 (Bill) as often as the other")
        if kind == "practice" and total < 1:
            raise ValueError(f"practice needs at least 1 run, not {total}")
        self.cfg, self.kind, self.total = cfg, kind, total
        self.specs = dict(specs)
        if set(self.specs) != set(self.entrants):
            raise ValueError(f"{kind} entrants must be {', '.join(self.entrants)}, not {', '.join(self.specs)}")
        self.runs: list[dict] = runs or []

    @property
    def entrants(self) -> tuple[str, str]:
        return ENTRANTS if self.kind == "series" else SIDES

    # --- persistence ---------------------------------------------------------------------------------------------
    def to_json(self) -> dict:
        return {"format": SERIES_FORMAT, "kind": self.kind, "entrants": self.specs, "total": self.total,
                "runs": self.runs}

    def save(self, series_dir: Path) -> None:
        series_dir = Path(series_dir)
        series_dir.mkdir(parents=True, exist_ok=True)
        tmp = series_dir / f"{SERIES_FILE}.tmp"
        tmp.write_text(json.dumps(self.to_json(), indent=1))
        os.replace(tmp, series_dir / SERIES_FILE)

    @classmethod
    def load(cls, cfg: Config, series_dir: Path) -> "SeriesState":
        path = Path(series_dir) / SERIES_FILE
        d = json.loads(path.read_text())
        if d.get("format") != SERIES_FORMAT:
            raise SeriesFormatError(f"{path} is from another referee (format {d.get('format')!r}); it cannot be "
                                    f"continued: start a new series folder.")
        return cls(cfg, d["kind"], d["entrants"], d["total"], d["runs"])

    # --- the schedule --------------------------------------------------------------------------------------------
    def _plan_next(self) -> dict | None:
        """The next run: its id and number, the entrant in each seat and each seat's character."""
        n = sum(r["status"] == "complete" for r in self.runs) + 1
        if n > self.total:
            return None
        p1, p2 = (ENTRANTS if n % 2 else ENTRANTS[::-1]) if self.kind == "series" else SIDES
        return {"run_id": f"run{n}", "run_no": n, "p1": p1, "p2": p2,
                "p1_char": CHARACTERS[0], "p2_char": CHARACTERS[1]}

    def _seat(self, entrant: str, side: str, character: str) -> Seat:
        spec = self.specs[entrant]
        if self.kind == "series":
            return Seat(entrant, spec, character)
        found = configured_player(spec, self.cfg)
        name = found[0] if found else Path(spec).name  # practice: a copy of a player folder keeps its name
        return Seat(name if name in self.cfg.players else f"dummy-{side.lower()}", spec, character)

    def next_run(self) -> RunSpec | None:
        plan = self._plan_next()
        if plan is None:
            return None
        return RunSpec(run_id=plan["run_id"], run_no=plan["run_no"],
                       p1=self._seat(plan["p1"], "P1", plan["p1_char"]), p2=self._seat(plan["p2"], "P2", plan["p2_char"]),
                       start_state=start_state_path(self.cfg), header_label=self.header_label(plan["run_no"]))

    def header_label(self, run_no: int) -> str:
        if self.kind == "practice":
            return f"PRACTICE · RUN {run_no}"
        return f"SERIES · RUN {run_no} OF {self.total}"

    def record(self, result: RunResult) -> None:
        """Note a run's result. A paused run is listed as paused (and played again under its id); a complete one is
        final and never rewritten."""
        prior = next((r for r in self.runs if r["run_id"] == result.run_id), None)
        if prior and prior["status"] == "complete":
            return
        plan = self._plan_next()
        if plan is None or plan["run_id"] != result.run_id:
            raise ValueError(f"{result.run_id} is not the next run")
        entry = {k: plan[k] for k in _PLAN_KEYS}
        entry.update(status=result.status, outcome=result.outcome, stage=result.stage, decisions=result.decisions)
        if result.status == "paused":
            entry.update(paused_reason=result.paused_reason, paused_player=result.paused_player)
        self.runs = [r for r in self.runs if r["run_id"] != result.run_id] + [entry]

    def paused(self) -> dict | None:
        return next((r for r in self.runs if r["status"] == "paused"), None)


def _verify(cfg: Config, series_dir: Path, state: SeriesState) -> None:
    """Every series start and resume: the folders in series.json must still be the approved ones, and the shots
    root shared and readable by both player users. Practice is not checked."""
    if state.kind == "series":
        verify_series_entrants(cfg, state.specs["claude"], state.specs["chatgpt"])
        verify_series_shots_root(cfg, series_dir)


async def run_series(cfg: Config, series_dir: Path, state: SeriesState, screen: ScreenSink | None = None,
                     emu: Emulator | None = None) -> SeriesState:
    """Play the runs still to play, stopping at the first paused one. Run folders already on disk are used as they
    are: a finished one is read, an unfinished one is resumed, so this also continues an interrupted series. Pass emu
    to reuse an emulator (a process may hold only one); otherwise one is made and closed here. Players left running
    by an earlier attempt are cleared (or refused, StalePlayerError) by the run loop before each run starts."""
    series_dir = Path(series_dir)
    _verify(cfg, series_dir, state)
    state.save(series_dir)
    os.chmod(series_dir, 0o700)  # the series folder holds the tapes: the operator's only
    own = emu is None
    emu = emu or Emulator(cfg)
    try:
        while (spec := state.next_run()) is not None:
            run_dir = series_dir / spec.run_id
            reader = TapeReader(run_dir) if (run_dir / "meta.json").exists() else None
            if reader is not None and (done := reader.result()) is not None:
                result = RunResult(**done)
            else:
                result = await run_run(emu, spec, cfg, run_dir, screen, resume=reader is not None)
            state.record(result)
            state.save(series_dir)
            if result.status == "paused":
                break
    finally:
        if own:
            emu.close()
    return state


async def resume_series(cfg: Config, series_dir: Path, screen: ScreenSink | None = None,
                        emu: Emulator | None = None) -> SeriesState:
    """Continue a series folder from wherever it stopped (paused, killed or not yet started on the next run)."""
    state = SeriesState.load(cfg, Path(series_dir))
    return await run_series(cfg, Path(series_dir), state, screen, emu)


def series_state(cfg: Config, claude_spec: str, chatgpt_spec: str, runs: int = 2) -> SeriesState:
    """An official series between the configured entrants: run k odd has Claude as P1 (Bill), even has ChatGPT."""
    verify_series_entrants(cfg, claude_spec, chatgpt_spec)
    return SeriesState(cfg, "series", {"claude": claude_spec, "chatgpt": chatgpt_spec}, runs)


def practice_state(cfg: Config, p1_spec: str, p2_spec: str, runs: int) -> SeriesState:
    """Any players, any number of runs, in fixed seats (P1 Bill, P2 Lance)."""
    return SeriesState(cfg, "practice", {"P1": p1_spec, "P2": p2_spec}, runs)
