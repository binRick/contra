"""Visual QA: screenshot the co-op screen with the decision-6 fixture, the same moment while both AIs think, the same
moment with 200-character lines, and the vertical layout. Fails if the page throws, if the lower half of a side panel
(controller, holding line, plan track, spark, stats) moves between the landscape shots, if a why card runs into the
controller, or if anything on the screen runs past its box.

    uv run python tests/visual/shoot_fixture.py

Writes renders/qa/decision6.png (landscape, fixture mode), renders/qa/decision6-vertical.png (vertical, fixture mode),
renders/qa/decision6-thinking.png and renders/qa/decision6-long.png (landscape, capture mode, via mkRender).
"""
import copy
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # run as a script, too
from referee.screen_server import ScreenServer  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCREEN = ROOT / "screen"
OUT = ROOT / "renders" / "qa"
FIXED = ["pad", "hold", "track", "spark", "answers"]  # data-k regions that must not move as the card and history change
LONG_WHY = ("Two runners are coming from the right and a sniper sits on the ledge, so I drop prone under his shots, "
            "fire right until the runners are down, then jump the gap and take the spread gun from the falcon.")
assert len(LONG_WHY) == 200, len(LONG_WHY)
# Every text box on the page: none may be cut off sideways (scrollWidth past clientWidth) except those that clamp on purpose.
OVERFLOW_JS = """() => {
  const clamps = el => el.closest('.bub span, .q, .hist, .seg');
  return [...document.querySelectorAll('#screen *')].filter(el => !clamps(el) && el.children.length === 0
    && el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0)
    .map(el => el.className + ': ' + el.textContent.slice(0, 40));
}"""
# Boxes that must not overlap one another (landscape and vertical).
REGIONS_JS = """() => [...document.querySelectorAll('#screen > .abs')].map(el => {
  const r = el.getBoundingClientRect(); return [el.className, r.left, r.top, r.right, r.bottom]; })"""


def overlaps(regions: list) -> list[str]:
    bad = []
    for i, (a, *ra) in enumerate(regions):
        for b, *rb in regions[i + 1:]:
            if min(ra[2], rb[2]) - max(ra[0], rb[0]) > 0.5 and min(ra[3], rb[3]) - max(ra[1], rb[1]) > 0.5:
                bad.append(f"{a} / {b}")
    return bad

BOXES_JS = """(keys) => Object.fromEntries(['left', 'right'].flatMap(side => {
  const el = document.querySelector(`[data-k=side-${side}]`);
  const box = k => { const r = el.querySelector(`[data-k=${k}]`).getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; };
  return [[side, Object.fromEntries(keys.map(k => [k, box(k)]))],
          [side + '_now_bottom', el.querySelector('[data-k=now]').getBoundingClientRect().bottom],
          [side + '_hist_bottom', el.querySelector('[data-k=hist]').getBoundingClientRect().bottom]];
}))"""


def thinking(state: dict, asked_ms: int) -> dict:
    s = copy.deepcopy(state)
    s["tape"].update(decision=7, frame_index=11)
    for p in s["panels"].values():
        p.update(plan_status="pending", pending_since_ms=asked_ms, holding=[])
    return s


def long_sentences(state: dict) -> dict:
    s = copy.deepcopy(state)
    for p in s["panels"].values():
        p["current"]["why"] = LONG_WHY
        for h in p["previous"]:
            h["why"] = LONG_WHY
    return s


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    state = json.loads((SCREEN / "fixtures" / "decision6.json").read_text())
    server = ScreenServer(port=0, static_dir=SCREEN)
    boxes = {}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            problems = []
            for name, layout, size in [("decision6", "landscape", (1920, 1080)), ("decision6-vertical", "vertical", (1080, 1920))]:
                page.set_viewport_size({"width": size[0], "height": size[1]})
                page.goto(server.page_url(f"mode=fixture&layout={layout}&f=fixtures/decision6.json"))
                page.wait_for_selector("body[data-ready='1']")
                page.screenshot(path=str(OUT / f"{name}.png"))
                problems += [f"{name}: overflows {o}" for o in page.evaluate(OVERFLOW_JS)]
                problems += [f"{name}: overlap {o}" for o in overlaps(page.evaluate(REGIONS_JS))]
                if layout == "landscape":
                    boxes[name] = page.evaluate(BOXES_JS, FIXED)
            if problems:
                raise SystemExit("\n".join(problems))

            page.set_viewport_size({"width": 1920, "height": 1080})

            page.goto(server.page_url("mode=capture"))
            page.wait_for_function("typeof window.mkRender === 'function'")
            asked = state["chat"][-1]["wall_ms"] + 1000
            for name, s, now in [("decision6-thinking", thinking(state, asked), asked + 3200),
                                 ("decision6-long", long_sentences(state), 0)]:
                page.evaluate("([s, now]) => window.mkRender(s, now)", [s, now])
                page.screenshot(path=str(OUT / f"{name}.png"))
                boxes[name] = page.evaluate(BOXES_JS, FIXED)
            browser.close()
            if errors:
                raise SystemExit(f"page errors: {errors}")
    finally:
        server.stop()

    def placed(b: dict, side: str) -> dict:
        # The holding text is centred, so its x and width follow its words; only its height and y must hold still.
        return {k: v[1::2] if k == "hold" else v for k, v in b[side].items()}

    ref = boxes["decision6"]
    for name, b in boxes.items():
        for side in ("left", "right"):
            if placed(b, side) != placed(ref, side):
                raise SystemExit(f"{name}: {side} panel's lower half moved: {b[side]} != {ref[side]}")
            pad_top = b[side]["pad"][1]
            if b[f"{side}_now_bottom"] > pad_top or b[f"{side}_hist_bottom"] > pad_top:
                raise SystemExit(f"{name}: {side} card or history runs into the controller")
    print("lower panel boxes identical in all shots:", json.dumps(ref))
    for name in [*boxes, "decision6-vertical"]:
        print(OUT / f"{name}.png")


if __name__ == "__main__":
    main()
