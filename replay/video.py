"""Render a recorded game to a finished video: replay frame by frame, draw each through the broadcast page in capture
mode, encode with ffmpeg and mux the game audio (spec §10).

Timing: video is written at the emulator's own frame rate and the audio is the exact samples the core produced for
those same frames. Cards (replay/cards.py) are stills held for their duration with silence padding the audio to the
video's length at that point, so the two stay in step over a whole game. ffmpeg resamples the audio to 48 kHz.

The page runs on the video clock: mkRender gets the video time in ms, and each chat message's wall_ms is replaced by
the video time of the first frame of its decision, so the chat feed is a pure function of the tape.
"""
import json
import subprocess
import tempfile
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

from referee.config import Config
from referee.emulator import Emulator
from referee.screen_server import ScreenServer
from referee.tape import TapeReader
from replay import cards as C
from replay.rerun import rerun

SCREEN = Path(__file__).resolve().parents[1] / "screen"
OUTPUT_AUDIO_HZ = 48000
VIEWPORTS = {"landscape": {"width": 1920, "height": 1080}, "vertical": {"width": 1080, "height": 1920}}


def _frames(game_dir: Path, cfg: Config, emu: Emulator, start: int | None, end: int | None):
    """The replay frames to draw. With a decision range, only frames played under decisions start..end."""
    for f in rerun(game_dir, cfg, emu):
        if start is None and end is None:
            yield f
            continue
        d, i = f.state["tape"]["decision"], f.state["tape"]["frame_index"]
        if end is not None and d > end:
            return
        if i is not None and d >= (start or 0):
            yield f


def _run(cmd: list[str]) -> None:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{cmd[0]} failed ({p.returncode}): {p.stderr[-2000:]}")


def stage_clears(game_dir: Path) -> dict[int, int]:
    """{decision: stage} for the last decision of each stretch of STAGE_CLEAR: the stage-clear card follows it."""
    ds = [r for r in TapeReader(game_dir).effective_records() if r["type"] == "decision"]
    out = {}
    for i, r in enumerate(ds):
        nxt = ds[i + 1]["facts"]["phase"] if i + 1 < len(ds) else None
        if r["facts"]["phase"] == "stage_clear" and nxt != "stage_clear":
            out[r["decision"]] = r["stage"]
    return out


def video_chat(chat: list[dict], decision_ms: dict[int, float]) -> list[dict]:
    """The chat as drawn in a video: messages of rendered decisions only, wall_ms moved to the video clock."""
    return [{**m, "wall_ms": decision_ms[m["decision"]]} for m in chat if m["decision"] in decision_ms]


def _report(game_dir: Path) -> dict:
    path = Path(game_dir) / "report.json"
    if not path.exists():
        from replay.stats import write_report

        write_report(game_dir)
    return json.loads(path.read_text())


def render_video(game_dir: Path, out: Path, cfg: Config, emu: Emulator, start_decision: int | None = None,
                 end_decision: int | None = None, layout: str = "landscape", cards: bool = True,
                 caption: str | None = None) -> Path:
    """cards: title card first, a stage-clear card after each STAGE_CLEAR, end card last. caption: a moment type
    (e.g. "life_stolen") shown as an opening caption card (Shorts)."""
    if layout not in VIEWPORTS:
        raise ValueError(f"layout must be one of {sorted(VIEWPORTS)}")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = TapeReader(game_dir).meta
    report = _report(game_dir) if cards else None
    clears = stage_clears(game_dir) if cards else {}
    rate = int(round(emu.sample_rate))
    server = ScreenServer(port=0, static_dir=SCREEN)
    with tempfile.TemporaryDirectory() as tmp:
        silent, wav_path = Path(tmp) / "video.mp4", Path(tmp) / "audio.wav"
        enc = None
        try:
            with sync_playwright() as pw, wave.open(str(wav_path), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                browser = pw.chromium.launch(channel="chrome")
                page = browser.new_page(viewport=VIEWPORTS[layout])
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(server.page_url(f"mode=capture&layout={layout}"))
                page.wait_for_function("typeof window.mkRender === 'function'")
                enc = subprocess.Popen(
                    ["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", repr(emu.fps), "-i", "-",
                     "-fps_mode", "passthrough", "-video_track_timescale", "60000",
                     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", str(silent)],
                    stdin=subprocess.PIPE, stderr=subprocess.PIPE)
                n = samples = 0  # video frames and audio sample frames written so far

                def card(c: dict, seconds: float) -> None:
                    nonlocal n, samples
                    page.evaluate("c => mkCard(c)", c)
                    png = page.screenshot(type="png")
                    for _ in range(round(seconds * emu.fps)):
                        enc.stdin.write(png)
                        n += 1
                    pad = max(0, round(n * rate / emu.fps) - samples)  # silence up to the video's length now
                    wav.writeframes(b"\0" * 4 * pad)
                    samples += pad

                if cards:
                    card(C.title_card(meta), C.TITLE_S)
                if caption:
                    card(C.caption_card(meta, caption), C.CAPTION_S)
                decision_ms: dict[int, float] = {}
                last = None
                for f in _frames(game_dir, cfg, emu, start_decision, end_decision):
                    d = f.state["tape"]["decision"]
                    if d != last and last in clears:
                        card(C.stage_clear_card(meta, clears[last], report), C.STAGE_S)
                    last = d
                    ms = n * 1000 / emu.fps
                    if f.state["tape"]["frame_index"] is not None:
                        decision_ms.setdefault(d, ms)
                    state = {**f.state, "chat": video_chat(f.state["chat"], decision_ms)}
                    page.evaluate("([s, t]) => mkRender(s, t)", [state, ms])
                    enc.stdin.write(page.screenshot(type="png"))
                    wav.writeframes(f.audio)
                    n += 1
                    samples += len(f.audio) // 4
                if cards and last in clears:
                    card(C.stage_clear_card(meta, clears[last], report), C.STAGE_S)
                if cards:
                    card(C.end_card(meta, report), C.END_S)
                browser.close()
                if errors:
                    raise RuntimeError(f"screen page errors: {errors}")
            enc.stdin.close()
            err = enc.stderr.read().decode()
            if enc.wait() or n == 0:
                raise RuntimeError(f"no video produced ({n} frames): {err[-2000:]}")
        finally:
            server.stop()
            if enc is not None and enc.poll() is None:
                enc.kill()
        _run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav_path), "-c:v", "copy",
              "-c:a", "aac", "-b:a", "192k", "-ar", str(OUTPUT_AUDIO_HZ), str(out)])
    return out
