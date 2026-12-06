// An NES pad as an SVG string: d-pad, SELECT and START (never pressed by a player), B (fire) and A (jump).
// Each button element carries data-btn (its NES name or pad direction); a held button has class "on" and
// fill = the seat colour on that same element.

const IDLE = "#262d37", IDLE_EDGE = "#343c48", INK = "#0b0e12", GLYPH = "#56606d", TEXT = "#8c96a3";
const FONT = 'font-family="Avenir Next,Helvetica,sans-serif" font-weight="800"';

const FACE = [
  { btn: "B", game: "fire", cx: 172, cy: 66 },
  { btn: "A", game: "jump", cx: 210, cy: 66 },
];
const DPAD = [
  { btn: "up", x: 45, y: 34, arrow: "M54 38 l5 7 h-10z" },
  { btn: "down", x: 45, y: 70, arrow: "M54 84 l5 -7 h-10z" },
  { btn: "left", x: 27, y: 52, arrow: "M31 61 l7 -5 v10z" },
  { btn: "right", x: 63, y: 52, arrow: "M77 61 l-7 -5 v10z" },
];

function look(on, color) {
  return on
    ? `class="btn on" fill="${color}" stroke="${color}" style="filter:drop-shadow(0 0 5px ${color})"`
    : `class="btn" fill="${IDLE}" stroke="${IDLE_EDGE}"`;
}

export function controllerSvg(color, held) {
  const h = new Set(held);
  const parts = ['<svg class="pad" viewBox="0 0 240 120" xmlns="http://www.w3.org/2000/svg">',
    '<rect x="3" y="12" width="234" height="100" rx="10" fill="#141920" stroke="#2c3440" stroke-width="2"/>',
    `<rect x="45" y="52" width="18" height="18" fill="${IDLE}"/>`];
  for (const d of DPAD) {
    const on = h.has(d.btn);
    parts.push(`<rect data-btn="${d.btn}" ${look(on, color)} x="${d.x}" y="${d.y}" width="18" height="18" rx="3" stroke-width="0"/>`,
      `<path d="${d.arrow}" fill="${on ? INK : GLYPH}"/>`);
  }
  for (const [x, label] of [[86, "SELECT"], [120, "START"]]) {
    parts.push(`<rect x="${x}" y="66" width="20" height="7" rx="3.5" fill="${IDLE}"/>`,
      `<text x="${x + 10}" y="90" text-anchor="middle" font-size="8" letter-spacing=".5" ${FONT} fill="#7b8594">${label}</text>`);
  }
  for (const f of FACE) {
    const on = h.has(f.game);
    parts.push(`<circle data-btn="${f.btn}" ${look(on, color)} cx="${f.cx}" cy="${f.cy}" r="15" stroke-width="1.5"/>`,
      `<text x="${f.cx}" y="${f.cy + 3.5}" text-anchor="middle" font-size="10" ${FONT} fill="${on ? INK : TEXT}">${f.btn}</text>`,
      `<text x="${f.cx}" y="${f.cy + 32}" text-anchor="middle" font-size="11" letter-spacing="1" ${FONT} fill="${on ? color : TEXT}">${f.game.toUpperCase()}</text>`);
  }
  parts.push("</svg>");
  return parts.join("");
}
