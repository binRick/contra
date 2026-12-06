"""What the referee knows about the run, as plain types, and read_facts, which reads them from NES work RAM."""
import tomllib
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path


class Phase(str, Enum):
    TITLE = "title"
    STAGE_INTRO = "stage_intro"
    PLAYING = "playing"
    STAGE_CLEAR = "stage_clear"
    GAME_OVER = "game_over"
    ENDING = "ending"


@dataclass(frozen=True)
class Commando:
    """One player."""

    lives: int  # lives left after the current one, as the game counts (0 + alive = last life)
    score: int  # points, as the screen shows them
    x: int | None  # screen pixels, None while not on screen
    y: int | None
    state: str  # "alive" | "dying" | "respawning" | "out"
    invincible: bool
    weapon: str  # "normal" | "M" | "F" | "S" | "L"
    rapid: bool  # R power-up held


@dataclass(frozen=True)
class Facts:
    stage: int  # 1..8
    phase: Phase
    scroll: int  # stage progress in pixels
    p1: Commando
    p2: Commando

    def to_json(self) -> dict:
        return {"stage": self.stage, "phase": self.phase.value, "scroll": self.scroll,
                "p1": asdict(self.p1), "p2": asdict(self.p2)}  # fmt: skip


def accepts_input(phase: Phase) -> bool:
    return phase == Phase.PLAYING


RUN_ENDED = frozenset({Phase.GAME_OVER, Phase.ENDING})

RAM_MAP_PATH = Path(__file__).parent / "contra_ram.toml"
REQUIRED_ENTRIES = (
    "game_routine", "level_routine", "stage", "scroll", "scroll_screen",
    *(f"{p}_{f}" for p in ("p1", "p2")
      for f in ("lives", "score", "x", "y", "state", "game_over", "invincible", "barrier", "weapon")),
)  # fmt: skip
ENCODINGS = ("bin", "bcd", "digits")
SCORE_UNIT = 100  # the score bytes count hundreds
WEAPONS = {0: "normal", 1: "M", 2: "F", 3: "S", 4: "L"}
RAPID_BIT = 0x10
LAST_STAGE = 8
CLEAR_ROUTINES = frozenset({"boss_destroyed", "walk_off", "next"})  # level_routine names: the stage is won


@dataclass(frozen=True)
class RamEntry:
    offset: int
    width: int
    encoding: str = "bin"
    signed: bool = False
    digits: int = 1
    map: dict[int, str] = field(default_factory=dict)

    def value(self, ram: bytes) -> int:
        if self.encoding == "digits":
            n = 0
            for i in range(self.digits):
                n = n * 10 + self._cell(ram, self.offset + i * self.width)
            return n
        raw = self._cell(ram, self.offset)
        if self.encoding == "bcd":
            n, scale = 0, 1
            while raw:
                n += (raw & 0xF) * scale
                raw >>= 4
                scale *= 10
            return n
        if self.signed and raw >= 1 << (8 * self.width - 1):
            raw -= 1 << (8 * self.width)
        return raw

    def name(self, ram: bytes) -> str:
        """The mapped name of the value, or "unknown:<value>"."""
        v = self.value(ram)
        return self.map.get(v, f"unknown:{v}")

    def _cell(self, ram: bytes, offset: int) -> int:
        return int.from_bytes(ram[offset : offset + self.width], "little")


@dataclass(frozen=True)
class RamMap:
    entries: dict[str, RamEntry]

    def __getitem__(self, name: str) -> RamEntry:
        return self.entries[name]

    def get(self, name: str) -> RamEntry | None:
        return self.entries.get(name)


def load_ram_map(path: Path = RAM_MAP_PATH) -> RamMap:
    d = tomllib.loads(Path(path).read_text())
    entries = {}
    for name, e in d.items():
        if e.get("width") not in (1, 2):
            raise ValueError(f"{name}: width must be 1 or 2")
        if e.get("encoding", "bin") not in ENCODINGS:
            raise ValueError(f"{name}: encoding must be one of {', '.join(ENCODINGS)}")
        entries[name] = RamEntry(
            offset=e["offset"],
            width=e["width"],
            encoding=e.get("encoding", "bin"),
            signed=e.get("signed", False),
            digits=e.get("digits", 1),
            map={int(k): v for k, v in e.get("map", {}).items()},
        )
    missing = [n for n in REQUIRED_ENTRIES if n not in entries]
    if missing:
        raise ValueError(f"RAM map {path} lacks {', '.join(missing)}")
    return RamMap(entries)


DEFAULT_RAM_MAP = load_ram_map()


def _phase(game: str, level: str, stage: int, both_out: bool) -> Phase:
    """Contra has no single phase byte. The rule, over game_routine, level_routine and the game-over flags:
    - game_routine other than "game" (title, menus, the fade after START): TITLE
    - both players out (both game-over flags set; level_routine "game_over", then the continue screen): GAME_OVER
    - level_routine "play": PLAYING
    - level_routine "boss_destroyed", "walk_off" or "next": STAGE_CLEAR, or ENDING on the last stage
    - anything else (loading, the REST/STAGE card, the drop-in, unknown values): STAGE_INTRO"""
    if game != "game":
        return Phase.TITLE
    if both_out:
        return Phase.GAME_OVER
    if level == "play":
        return Phase.PLAYING
    if level in CLEAR_ROUTINES:
        return Phase.ENDING if stage == LAST_STAGE else Phase.STAGE_CLEAR
    return Phase.STAGE_INTRO


def _commando(ram: bytes, m: RamMap, p: str) -> Commando:
    raw_state = m[f"{p}_state"].name(ram)
    respawn_protection = m[f"{p}_invincible"].value(ram) > 0
    invincible = respawn_protection or m[f"{p}_barrier"].value(ram) > 0
    if m[f"{p}_game_over"].value(ram):
        state = "out"
    elif raw_state == "dead":
        state = "dying"
    elif raw_state == "dropping" or respawn_protection:
        state = "respawning"  # a new life drops in and blinks for 128 frames
    else:
        state = "alive"
    x, y = m[f"{p}_x"].value(ram), m[f"{p}_y"].value(ram)
    on_screen = state != "out" and (x, y) != (0, 0)
    weapon = m[f"{p}_weapon"].value(ram)
    return Commando(
        lives=m[f"{p}_lives"].value(ram),
        score=m[f"{p}_score"].value(ram) * SCORE_UNIT,
        x=x if on_screen else None,
        y=y if on_screen else None,
        state=state,
        invincible=invincible,
        weapon=WEAPONS.get(weapon & 0x0F, f"unknown:{weapon & 0x0F}"),
        rapid=bool(weapon & RAPID_BIT),
    )


def read_facts(ram: bytes, ram_map: RamMap | None = None) -> Facts:
    m = ram_map or DEFAULT_RAM_MAP
    stage = m["stage"].value(ram) + 1
    p1, p2 = _commando(ram, m, "p1"), _commando(ram, m, "p2")
    return Facts(
        stage=stage,
        phase=_phase(m["game_routine"].name(ram), m["level_routine"].name(ram), stage,
                     p1.state == "out" and p2.state == "out"),  # fmt: skip
        scroll=m["scroll_screen"].value(ram) * (240 if stage == 3 else 256) + m["scroll"].value(ram),
        p1=p1,
        p2=p2,
    )
