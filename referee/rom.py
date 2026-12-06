"""ROM loading: zip or bare .nes file, SHA-1 of the headerless bytes enforced, iNES header kept for the core."""
import hashlib
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROM_EXTS = (".nes",)
INES_MAGIC = b"NES\x1a"
INES_HEADER_SIZE = 16


class RomError(Exception):
    pass


@dataclass(frozen=True)
class RomImage:
    name: str
    data: bytes  # the whole file, iNES header included (libretro NES cores need it)
    sha1: str  # of the bytes after the header
    had_header: bool


def load_rom(path: Path, expected_sha1: str) -> RomImage:
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            members = [n for n in z.namelist() if n.lower().endswith(ROM_EXTS)]
            if len(members) != 1:
                raise RomError(f"no .nes in zip {path}" if not members else f"several .nes in zip {path}")
            name, data = members[0], z.read(members[0])
    else:
        name, data = path.name, path.read_bytes()
    header = data[:4] == INES_MAGIC
    sha1 = hashlib.sha1(data[INES_HEADER_SIZE:] if header else data).hexdigest()
    if sha1 != expected_sha1.lower():
        raise RomError(f"ROM SHA-1 mismatch: expected {expected_sha1}, got {sha1}")
    return RomImage(Path(name).name, data, sha1, header)
