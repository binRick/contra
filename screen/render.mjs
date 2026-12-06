// Draws one ScreenState v2 into the page. The same state always gives the same DOM.
// Two layouts, chosen by root.dataset.layout: "landscape" (1920×1080, default) and "vertical" (1080×1920).
import { mergeSegments, holdingText, sparkHeights, formatClock, formatReal, pendingSeconds, formatLead } from "./model.mjs";
import { controllerSvg } from "./controller.mjs";
import { chatQueue } from "./chat.mjs";

const SPARK_SLOTS = 36;
const SPARK_CAP_S = 6;
const NEAR_LIMIT_S = 15; // a bar this slow is near the 20 s answer limit
const DEFAULT_FRAMES = 12;
const LONG_WHY = 110; // characters; a longer line is set smaller so 200 characters still fit the card
const CHAT_SHOWN = { landscape: 3, vertical: 4 };

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const secs = s => `${Number(s).toFixed(2)} s`;
const title = s => String(s).toLowerCase().replace(/(^|[-\s])(\w)/g, (m, sep, ch) => sep + ch.toUpperCase());

const SIDE_HTML = `
  <div class="who" data-k="who"></div>
  <div class="now" data-k="now"></div>
  <div class="hist" data-k="hist"></div>
  <div class="padbox"><div class="padwrap" data-k="pad"></div><div class="padcap"><span class="lbl">Holding</span><span class="hold" data-k="hold"></span></div></div>
  <div class="plan"><div class="lbl" data-k="planlbl"></div><div class="track" data-k="track"></div></div>
  <div class="sparkw"><div class="lbl" data-k="sparklbl"></div><div class="spark" data-k="spark"></div></div>
  <div class="stats" data-k="answers"></div>`;

const LANDSCAPE = `
  <div class="abs strip">
    <div class="sstats l" data-k="stats-left"></div>
    <div class="mid">
      <div class="t"><span class="lbl">Game time</span><span class="mono" data-k="fight"></span></div>
      <div class="ttl"><div class="lbl" data-k="label"></div><div class="cond big" data-k="title"></div><div class="tag" data-k="tagline"></div></div>
      <div class="t r"><span class="lbl">Real time</span><span class="mono" data-k="real"></span></div>
    </div>
    <div class="sstats r" data-k="stats-right"></div>
  </div>
  <div class="abs game"><img data-k="img" alt=""></div>
  <div class="abs chat"><div class="bubbles" data-k="chat"></div></div>
  <section class="abs side l" data-k="side-left">${SIDE_HTML}</section>
  <section class="abs side r" data-k="side-right">${SIDE_HTML}</section>`;

const VERTICAL = `
  <div class="abs vhead">
    <div class="names"><div class="who" data-k="vname-left"></div><div class="vmid"><div class="cond" data-k="title"></div><div class="lbl" data-k="label"></div></div><div class="who r" data-k="vname-right"></div></div>
    <div class="tag" data-k="tagline"></div>
  </div>
  <div class="abs game"><img data-k="img" alt=""></div>
  <div class="abs chat"><div class="bubbles" data-k="chat"></div></div>
  <div class="abs vstats"><div data-k="stats-left"></div><div data-k="stats-right"></div></div>`;

const views = new WeakMap();

function view(root) {
  const layout = root.dataset.layout === "vertical" ? "vertical" : "landscape";
  let v = views.get(root);
  if (v && v.layout === layout) return v;
  root.classList.add("mk-screen");
  root.classList.toggle("vertical", layout === "vertical");
  root.classList.toggle("landscape", layout === "landscape");
  root.innerHTML = layout === "vertical" ? VERTICAL : LANDSCAPE;
  const pick = (el, k) => el.querySelector(`[data-k="${k}"]`);
  const side = el => el && Object.fromEntries(["who", "now", "hist", "pad", "hold", "planlbl", "track", "sparklbl", "spark", "answers"].map(k => [k, pick(el, k)]));
  const sl = pick(root, "side-left"), sr = pick(root, "side-right");
  v = {
    layout, fight: pick(root, "fight"), real: pick(root, "real"), label: pick(root, "label"), title: pick(root, "title"),
    tagline: pick(root, "tagline"), chat: pick(root, "chat"), img: pick(root, "img"),
    stats: { left: pick(root, "stats-left"), right: pick(root, "stats-right") },
    vnames: { left: pick(root, "vname-left"), right: pick(root, "vname-right") },
    sideEls: { left: sl, right: sr }, sides: sl ? { left: side(sl), right: side(sr) } : null,
  };
  views.set(root, v);
  return v;
}

/** Set an element's markup only when it changed, so 60 fps redraws touch only what moved. */
function put(el, html) {
  if (el.__mk !== html) {
    el.innerHTML = html;
    el.__mk = html;
  }
}

function setColor(el, color) {
  if (el.style.getPropertyValue("--c") !== color) el.style.setProperty("--c", color);
}

const pending = p => p.pending_since_ms !== null && p.pending_since_ms !== undefined;

function subText(p) {
  return [p.character_label ? `plays ${title(p.character_label)}` : "", p.model, p.effort ? `${p.effort} effort` : ""]
    .filter(Boolean).map(esc).join(" · ");
}

function whoHtml(p) {
  return `<div class="cond name">${esc(p.ai)}</div><div class="sub">${subText(p)}</div>`;
}

function nowHtml(p, decision, now_ms) {
  if (pending(p)) {
    const t = pendingSeconds(p.pending_since_ms, now_ms).toFixed(1);
    return `<div class="meta"><span class="lbl hi">Decision ${esc(decision)} · thinking</span><span class="mono"></span></div>`
      + `<div class="q thinking">THINKING… <span class="mono">${t} s</span></div>`;
  }
  const c = p.current;
  if (!c) return `<div class="meta"><span class="lbl hi">Waiting</span><span class="mono"></span></div><div class="q quiet">No decision yet.</div>`;
  if (c.status !== "ok") {
    return `<div class="meta"><span class="lbl hi">Decision ${esc(c.decision)} · ${esc(c.status)}</span><span class="mono">${secs(c.seconds)}</span></div>`
      + `<div class="q quiet">Stood still: ${esc(c.status)}.</div>`;
  }
  return `<div class="meta"><span class="lbl hi">Decision ${esc(c.decision)} · why</span><span class="mono">${secs(c.seconds)}</span></div>`
    + `<div class="q${c.why.length > LONG_WHY ? " long" : ""}">${esc(c.why)}</div>`;
}

function histHtml(p) {
  // While thinking, the last answer moves down into the history so it stays on screen.
  const items = (pending(p) && p.current ? [p.current, ...p.previous] : p.previous).slice(0, 2);
  return items.map(h => {
    const text = h.status === "ok" ? esc(h.why) : `<em>stood still: ${esc(h.status)}</em>`;
    return `<div class="h"><b>#${esc(h.decision)} · ${secs(h.seconds)}</b>${text}</div>`;
  }).join("");
}

function sparkHtml(p) {
  const values = p.spark.slice(-SPARK_SLOTS);
  const heights = sparkHeights(values, SPARK_CAP_S);
  const bars = values.map((v, i) => {
    const cls = [v >= NEAR_LIMIT_S ? "near" : "", v > SPARK_CAP_S ? "over" : "", i === values.length - 1 ? "last" : ""]
      .filter(Boolean).join(" ");
    return `<i${cls ? ` class="${cls}"` : ""} style="height:${(heights[i] * 100).toFixed(1)}%"></i>`;
  });
  const empty = Array(SPARK_SLOTS - values.length).fill('<i class="empty"></i>');
  return bars.concat(empty).join("");
}

function sparkLabel(p) {
  const near = p.spark.slice(-SPARK_SLOTS).some(v => v >= NEAR_LIMIT_S);
  return `Thinking time · last ${SPARK_SLOTS} · top = ${SPARK_CAP_S} s${near ? ' · <span class="near">red ≥ 15 s</span>' : ""}`;
}

const cell = (v, k) => `<div><div class="v">${v}</div><div class="k">${k}</div></div>`;

function answersHtml(st) {
  const median = st.median_s === null || st.median_s === undefined ? "—" : `${Number(st.median_s).toFixed(2)}s`;
  return cell(`${st.answered}/${st.total}`, "answered") + cell(median, "median") + cell(`${st.late}·${st.broken}`, "late·broken");
}

function runStatsHtml(p, st, withName) {
  const s = st || { deaths: 0, score: 0, kills_est: 0, lead_share: null };
  const name = withName ? `<div class="who-chip cond">${esc(p.ai)}</div>` : `<div class="chip cond">${esc(p.character_label)}</div>`;
  return name + cell(esc(s.deaths), "deaths") + cell(esc(s.score), "score") + cell(esc(s.kills_est), "kills") + cell(formatLead(s.lead_share), "lead");
}

function rowHtml(p, n) {
  if (p.plan_status === "late" || p.plan_status === "broken") {
    return `<div class="row"><div class="seg idle" style="left:0;width:100%">stood still: ${esc(p.plan_status)}</div></div>`;
  }
  const segs = mergeSegments(p.plan).map(s => {
    const end = s.start + s.length;
    const width = end >= n ? `${(s.length / n) * 100}%` : `calc(${(s.length / n) * 100}% - .2cqw)`;
    return `<div class="seg${s.buttons.length ? "" : " idle"}" style="left:${(s.start / n) * 100}%;width:${width}">${esc(s.label)}</div>`;
  });
  return `<div class="row${p.plan_status === "pending" ? " pending" : ""}">${segs.join("")}</div>`;
}

function trackHtml(p, frameIndex, n) {
  const row = rowHtml(p, n);
  if (frameIndex === null || frameIndex === undefined) return row + (p.plan.length ? '<div class="played" style="width:100%"></div>' : "");
  const w = 100 / n;
  return row + `<div class="played" style="width:${frameIndex * w}%"></div>`
    + `<div class="nowcol" style="left:${frameIndex * w}%;width:${w}%"></div>`;
}

function planLabel(state, n) {
  const fi = state.tape.frame_index;
  return `Next ${n} frames${fi === null || fi === undefined ? "" : ` · frame ${fi + 1} of ${n}`}`;
}

function chatHtml(state, panels, now_ms, shown) {
  const color = { P1: panels.left.color, P2: panels.right.color };
  // now_ms is on the same clock as the messages' wall_ms: the wall clock live, the video clock in capture mode.
  const msgs = chatQueue(state.chat || [], now_ms, 2500, shown);
  if (!msgs.length) return '<div class="empty">No messages yet.</div>';
  return msgs.map(m => `<div class="bub ${m.side === "P2" ? "r" : "l"}" style="--c:${esc(color[m.side])}"><b class="cond">${esc(m.ai)}</b><span>${esc(m.text)}</span></div>`).join("");
}

function headTitle(header) {
  return `RUN ${esc(header.run ?? "")}${header.stage === null || header.stage === undefined ? "" : ` · STAGE ${esc(header.stage)}`}`;
}

function showFrame(img, src) {
  if (!src) {
    if (img.hasAttribute("src")) img.removeAttribute("src");
    return Promise.resolve();
  }
  if (img.getAttribute("src") === src) return img.complete ? Promise.resolve() : img.decode().catch(() => {});
  img.src = src;
  return img.decode().catch(() => {}); // a frame that fails to decode leaves the old picture; never throw at the caller
}

export function render(root, state, now_ms) {
  const v = view(root);
  const { header, panels } = state;
  const stats = state.stats || {};
  const n = Math.max(panels.left.plan.length, panels.right.plan.length) || DEFAULT_FRAMES;
  const vertical = v.layout === "vertical";

  for (const [side, seat] of [["left", "P1"], ["right", "P2"]]) {
    const p = panels[side];
    setColor(v.stats[side], p.color);
    put(v.stats[side], runStatsHtml(p, stats[seat], vertical));
    if (vertical) {
      setColor(v.vnames[side], p.color);
      put(v.vnames[side], whoHtml(p));
      continue;
    }
    const el = v.sides[side];
    setColor(v.sideEls[side], p.color);
    put(el.who, whoHtml(p));
    put(el.now, nowHtml(p, state.tape.decision, now_ms));
    put(el.hist, histHtml(p));
    put(el.pad, controllerSvg(p.color, p.holding));
    put(el.hold, esc(holdingText(p.holding)));
    put(el.planlbl, planLabel(state, n));
    put(el.track, trackHtml(p, state.tape.frame_index, n));
    put(el.sparklbl, sparkLabel(p));
    put(el.spark, sparkHtml(p));
    put(el.answers, answersHtml(p.stats));
  }
  if (v.fight) put(v.fight, formatClock(header.fight_time_s));
  if (v.real) put(v.real, formatReal(header.real_time_s));
  put(v.label, esc(header.label));
  put(v.title, headTitle(header));
  put(v.tagline, esc(state.tagline));
  put(v.chat, chatHtml(state, panels, now_ms, CHAT_SHOWN[v.layout]));
  return showFrame(v.img, state.frame.src);
}
