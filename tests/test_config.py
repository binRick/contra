from pathlib import Path

from referee.config import load_config


def test_contra_rules():
    cfg = load_config()
    assert cfg.rom_sha1 == "979494e7869ac7ab4815fdbd1dc99f893f713fbf"
    assert cfg.why_max_chars == 120
    assert cfg.to_partner_max_chars == 200
    assert cfg.partner_said_max == 5
    assert cfg.frames_per_decision == 12
    assert cfg.rom_path.name == "Contra.zip"


def test_config_resolves_relative_paths():
    cfg = load_config()
    assert cfg.core_path.is_absolute()
    assert cfg.answer_timeout_s == 20
    assert cfg.rom_path.is_absolute() and "~" not in str(cfg.rom_path)
    assert cfg.players["claude"].dir == Path("/Users/mkclaude/workspace/contra/players/claude")
    assert cfg.players["claude"].run_as == "mkclaude" and cfg.players["chatgpt"].run_as == "mkchatgpt"
    assert cfg.players["chatgpt"].ai == "CHATGPT"
    assert cfg.start_states == cfg.states_dir == cfg.root / "states"
    assert (cfg.video_width, cfg.video_height) == (1920, 1080)
    assert cfg.shots_root is None  # tests set CONTRA_SHOTS_ROOT=""; contra.toml's value is checked below


def test_shots_root_from_contra_toml(monkeypatch):
    monkeypatch.delenv("CONTRA_SHOTS_ROOT")
    assert load_config().shots_root == Path("/Users/Shared/contra-shots")
