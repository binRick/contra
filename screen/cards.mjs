// Full-screen cards for rendered videos (title, stage clear, end, caption), drawn over the screen in its own style.
// A card is a plain object from replay/cards.py; the same card always gives the same DOM.

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function who(p) {
  const sub = [`plays ${p.character_label}`, p.model, p.effort ? `${p.effort} effort` : ""].filter(Boolean).map(esc).join(" · ");
  return `<div class="who"><div class="cond name">${esc(p.ai)}</div><div class="sub">${sub}</div></div>`;
}

function statsCol(p) {
  const rows = p.rows.map(([k, v]) => `<div class="crow"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></div>`).join("");
  return `<div class="ccol" style="--c:${esc(p.color)}">${who(p)}<div class="crows">${rows}</div></div>`;
}

function body(card) {
  const [a, b] = card.players;
  if (card.kind === "title") {
    return `<div class="lbl">${esc(card.label)}</div><div class="cond ctitle">CONTRA</div>`
      + `<div class="cpair"><div class="ccol" style="--c:${esc(a.color)}">${who(a)}</div><div class="amp cond">&amp;</div>`
      + `<div class="ccol" style="--c:${esc(b.color)}">${who(b)}</div></div>`;
  }
  if (card.kind === "caption") {
    return `<div class="cond ctitle ccap" style="--a:${esc(a.color)};--b:${esc(b.color)}">${esc(card.text)}</div>`;
  }
  const head = card.kind === "stage_clear" ? `STAGE ${esc(card.stage)} CLEAR`
    : `${esc(String(card.outcome || "run over").replace(/_/g, " ").toUpperCase())}${card.stage_reached ? ` · STAGE ${esc(card.stage_reached)}` : ""}`;
  return `<div class="lbl">${card.kind === "end" ? "Final stats" : "Stage stats"}</div><div class="cond ctitle">${head}</div>`
    + `<div class="cpair cstats">${statsCol(a)}${statsCol(b)}</div>`;
}

/** Show card over the screen in root (replacing any card shown). */
export function showCard(root, card) {
  let el = root.querySelector(":scope > .card");
  if (!el) {
    el = document.createElement("div");
    root.appendChild(el);
  }
  el.className = `card ${card.kind}`;
  el.innerHTML = body(card) + `<div class="tag ctag">${esc(card.tagline)}</div>`;
}

export function hideCard(root) {
  root.querySelector(":scope > .card")?.remove();
}
