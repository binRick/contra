import hashlib
import zipfile

import pytest

from referee.rom import RomError, load_rom


def make_zip(path, *members):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in members:
            z.writestr(name, data)
    return path


def test_header_kept_and_hash_is_of_headerless_bytes(tmp_path):
    payload = bytes(range(256)) * 64
    data = b"NES\x1a" + bytes(12) + payload
    z = make_zip(tmp_path / "g.zip", ("Game (U).nes", data))
    rom = load_rom(z, hashlib.sha1(payload).hexdigest())
    assert rom.sha1 == hashlib.sha1(payload).hexdigest()
    assert rom.had_header is True and rom.data == data and rom.data.startswith(b"NES\x1a")
    assert rom.name == "Game (U).nes"


def test_bare_file_without_header(tmp_path):
    body = bytes(range(256)) * 64
    p = tmp_path / "g.nes"
    p.write_bytes(body)
    rom = load_rom(p, hashlib.sha1(body).hexdigest())
    assert rom.data == body and rom.had_header is False


def test_wrong_hash_names_both(tmp_path):
    z = make_zip(tmp_path / "g.zip", ("x.nes", b"abc" * 1000))
    with pytest.raises(RomError, match="expected 0000.*got [0-9a-f]{40}"):
        load_rom(z, "0" * 40)


def test_zip_without_rom_member_fails(tmp_path):
    z = make_zip(tmp_path / "g.zip", ("readme.txt", b"hi"))
    with pytest.raises(RomError, match="no .nes in zip"):
        load_rom(z, "0" * 40)


def test_zip_with_two_roms_fails(tmp_path):
    z = make_zip(tmp_path / "g.zip", ("a.nes", b"a"), ("b.nes", b"b"))
    with pytest.raises(RomError, match="several .nes in zip"):
        load_rom(z, "0" * 40)


@pytest.mark.rom
def test_real_rom_matches_spec(cfg):
    rom = load_rom(cfg.rom_path, cfg.rom_sha1)
    assert rom.had_header and rom.data[:4] == b"NES\x1a" and len(rom.data) == 131088
    assert rom.sha1 == "979494e7869ac7ab4815fdbd1dc99f893f713fbf"
