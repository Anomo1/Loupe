/* Loupe window. Plain JS, no build step. All text from websites goes in with textContent, never as HTML. */
"use strict";

const T = new URLSearchParams(location.search).get("t") || "";
const $ = (id) => document.getElementById(id);
const u = (p) => p + (p.includes("?") ? "&" : "?") + "t=" + encodeURIComponent(T);

// ---------------------------------------------------------------- languages (lang.js): the code only writes English, texts are looked up when shown
const LANG = document.documentElement.lang || "en";
const COL = ["en", "es", "fr", "de", "nl", "pt", "zh", "ja", "ru"].indexOf(LANG);
const TEXTS = {}, PATTERNS = [];
if (COL > 0) for (const row of window.LOUPE_ROWS.split("\n")) {
  const c = row.split("\u00a6");
  if (c.length !== 9) continue;
  if (!/\{[#*]?\}/.test(c[0])) { TEXTS[c[0]] = c[COL]; continue; }
  const kinds = [...c[0].matchAll(/\{([#*]?)\}/g)].map((m) => m[1]);
  const re = c[0].split(/\{[#*]?\}/).map((p) => p.replace(/[.*+?^$()|[\]\\{}]/g, "\\$&"));
  PATTERNS.push([new RegExp("^" + re.reduce((s, p, i) => s + (kinds[i - 1] === "#" ? "(\\d[\\d.,\\s\\u00a0\\u202f\\u2019]*)" : "(.+?)") + p) + "$", "s"), c[COL], kinds, c[0].length]);
}
PATTERNS.sort((x, y) => y[3] - x[3]);  // the text that says the most comes first
const seenText = new Map();
function tr(s) {
  if (LANG === "en" || typeof s !== "string" || !/[a-z]{2}/i.test(s)) return s;
  const key = s.trim().replace(/\s+/g, " ");
  if (TEXTS[key]) return s.replace(s.trim(), () => TEXTS[key]);
  if (seenText.has(s)) return seenText.get(s);
  let out = s;
  for (const [re, to, kinds] of PATTERNS) {
    const m = re.exec(key);
    if (!m) continue;
    let i = 0;
    out = to.replace(/\{([#*\d]?)\}/g, (_, k) => { const n = /\d/.test(k) ? +k : i++; return kinds[n] === "*" ? tr(m[n + 1]) : m[n + 1].trim(); });
    break;
  }
  if (out === s && /[.)] (?=[A-Z\d])/.test(key)) {  // several sentences in one message
    const parts = key.split(/(?<=[.)]) (?=[A-Z\d])/);
    if (parts.length > 1 && parts.length < 8) out = parts.map(tr).join(" ");
  }
  if (out === s && window.LOUPE_MISSING && !/[.)] (?=[A-Z\d])/.test(key)) window.LOUPE_MISSING.add(key);
  if (seenText.size > 3000) seenText.clear();
  seenText.set(s, out);
  return out;
}
const raw = (s) => document.createTextNode(s ?? "");  // words of the user or of a website: never translated
function trPage(root = document.body) {
  if (LANG === "en") return;
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) if (w.currentNode.data.trim()) w.currentNode.data = tr(w.currentNode.data);
  root.querySelectorAll("[title],[aria-label],[placeholder],[alt]").forEach((e) => { for (const a of ["title", "aria-label", "placeholder", "alt"]) if (e.getAttribute(a)) e.setAttribute(a, tr(e.getAttribute(a))); });
}

// ---------------------------------------------------------------- icons (1.5 px, drawn slightly by hand)
const ICONS = {
  search: '<path d="M10.6 17.1a6.4 6.4 0 1 0-.2 0Z"/><path d="m15.4 15.6 4.9 4.8"/>',
  plus: '<path d="M12 5.2v13.5M5.3 12.1h13.4"/>',
  gear: '<path d="M12 15.1a3.1 3.1 0 1 0 0-6.2 3.1 3.1 0 0 0 0 6.2Z"/><path d="M19.3 13.6a7.6 7.6 0 0 0 0-3.2l1.9-1.5-1.9-3.3-2.3.9a7.4 7.4 0 0 0-2.7-1.6L13.9 2.5h-3.8l-.4 2.4A7.4 7.4 0 0 0 7 6.5l-2.3-.9-1.9 3.3 1.9 1.5a7.6 7.6 0 0 0 0 3.2l-1.9 1.5 1.9 3.3 2.3-.9a7.4 7.4 0 0 0 2.7 1.6l.4 2.4h3.8l.4-2.4a7.4 7.4 0 0 0 2.7-1.6l2.3.9 1.9-3.3Z"/>',
  layers: '<path d="m12 3.6 8.6 4.5-8.6 4.6-8.7-4.6Z"/><path d="m3.4 12.2 8.6 4.5 8.6-4.6"/><path d="m3.4 16.1 8.6 4.4 8.6-4.5"/>',
  sliders: '<path d="M4 7h9.2M17.3 7H20M4 17h3M11 17h9"/><circle cx="15.2" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  eye: '<path d="M2.6 12.1C4.5 8.3 8 6 12 6s7.5 2.3 9.4 6c-1.9 3.8-5.4 6-9.4 6s-7.5-2.2-9.4-5.9Z"/><circle cx="12" cy="12" r="2.6"/>',
  ban: '<circle cx="12" cy="12" r="8.4"/><path d="m6.2 6.1 11.7 11.8"/>',
  upload: '<path d="M12 15.6V4.4M7.6 8.6 12 4.2l4.4 4.4"/><path d="M4.4 14.8v3.6c0 .9.7 1.6 1.6 1.6h12c.9 0 1.6-.7 1.6-1.6v-3.6"/>',
  pause: '<path d="M8.4 5.3v13.4M15.6 5.3v13.4"/>',
  play: '<path d="M7.6 5.2v13.6l10.6-6.8Z"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="1.6"/>',
  folder: '<path d="M3.5 7.2c0-1 .8-1.7 1.7-1.7h4l2 2.2h7.6c.9 0 1.7.8 1.7 1.7v8.3c0 1-.8 1.7-1.7 1.7H5.2c-.9 0-1.7-.8-1.7-1.7Z"/>',
  zip: '<path d="M6 3.5h8.4l3.6 3.6v13.4H6Z"/><path d="M11 3.6v2M12.5 5.6v2M11 7.6v2M12.5 9.6v2M11 11.6v2"/><rect x="10.3" y="13.8" width="2.9" height="3.2" rx=".8"/>',
  trash: '<path d="M4.6 6.6h14.8M9.6 6.4V4.5h4.8v1.9"/><path d="m6.3 6.7.9 12.6c.1.7.7 1.2 1.4 1.2h6.8c.7 0 1.3-.5 1.4-1.2l.9-12.6"/>',
  copy: '<rect x="8.5" y="8.4" width="11" height="11" rx="1.6"/><path d="M15.4 8.2V5.9c0-.9-.7-1.6-1.6-1.6H6c-.9 0-1.6.7-1.6 1.6v7.8c0 .9.7 1.6 1.6 1.6h2.3"/>',
  link: '<path d="M10.2 13.8a3.6 3.6 0 0 0 5.2.2l3-3a3.7 3.7 0 0 0-5.2-5.2l-1.2 1.1"/><path d="M13.8 10.2a3.6 3.6 0 0 0-5.2-.2l-3 3a3.7 3.7 0 0 0 5.2 5.2l1.1-1.1"/>',
  x: '<path d="m6.2 6.1 11.6 11.8M17.9 6.2 6.1 17.8"/>',
  left: '<path d="m14.8 5.6-6.4 6.5 6.4 6.3"/>',
  right: '<path d="m9.2 5.6 6.4 6.5-6.4 6.3"/>',
  menu: '<path d="M4.2 7h15.6M4.2 12.1h15.6M4.2 17.1h15.6"/>',
  check: '<path d="m5.4 12.6 4.2 4.1 9-9.4"/>',
  images: '<rect x="3.6" y="4.4" width="7.2" height="7.2" rx="1.2"/><rect x="13.3" y="4.4" width="7.1" height="7.2" rx="1.2"/><rect x="3.6" y="13.9" width="7.2" height="6" rx="1.2"/><rect x="13.3" y="13.9" width="7.1" height="6" rx="1.2"/>',
  bell: '<path d="M6.2 16.6V11a5.8 5.8 0 0 1 11.6 0v5.6l1.6 1.7H4.6Z"/><path d="M10 20.4a2.2 2.2 0 0 0 4 0"/>',
  redo: '<path d="M19.4 12a7.4 7.4 0 1 1-2.2-5.3"/><path d="M19.6 4.6v4.6H15"/>',
  ext: '<path d="M13.6 4.5h5.9v5.9M19.3 4.7l-8 8"/><path d="M17.5 13.8v4.4c0 .9-.7 1.6-1.6 1.6H5.8c-.9 0-1.6-.7-1.6-1.6V8.1c0-.9.7-1.6 1.6-1.6h4.4"/>',
};
const svg = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[n] || ""}</svg>`;
function paintIcons(root = document) {
  root.querySelectorAll(".i[data-i]").forEach((e) => { if (!e.firstChild) e.innerHTML = svg(e.dataset.i); });
}

// element helper: children are nodes or text (text is always set as text)
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (k === "icon") e.innerHTML = svg(v);
    else e.setAttribute(k, v === true ? "" : /^(title|aria-label|placeholder)$/.test(k) ? tr(v) : v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) e.append(c instanceof Node ? c : tr(String(c)));
  return e;
}
const ib = (icon, label, onclick, extra = {}) => h("button", { type: "button", class: "icon-btn", "aria-label": label, title: label, icon, onclick, ...extra });
const btn = (icon, label, onclick, cls = "btn ghost small", extra = {}) => {
  const b = h("button", { type: "button", class: cls, onclick, ...extra }, icon ? h("span", { class: "i", "data-i": icon }) : null, label);
  paintIcons(b);
  return b;
};

// ---------------------------------------------------------------- server
async function api(path, opts = {}) {
  const init = { method: opts.method || (opts.body !== undefined || opts.raw ? "POST" : "GET"), headers: { "X-Loupe-Token": T } };
  if (opts.raw) { init.body = opts.raw; init.headers["Content-Type"] = opts.type || "application/octet-stream"; }
  else if (opts.body !== undefined) { init.body = JSON.stringify(opts.body); init.headers["Content-Type"] = "application/json"; }
  let r;
  try { r = await fetch(path, init); } catch (e) { throw new Error("Loupe is not answering. Is it still running?"); }
  let data = null;
  try { data = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) throw new Error((data && data.error) || `Something went wrong (HTTP ${r.status}).`);
  return data;
}

// ---------------------------------------------------------------- state
const S = {
  st: null, runs: [], cur: null, images: [], byId: new Map(), sel: new Set(), anchor: null,
  view: "home", refs: [], preview: [], viewer: -1,
};
const STATE_WORD = { running: "Running", starting: "Starting", paused: "Paused", done: "Done", exhausted: "Ran out", stopped: "Stopped",
  interrupted: "Interrupted", failed: "Failed", queued: "In line" };
const SRC_WORD = { waiting: "waiting", searching: "searching", active: "working", done: "finished", empty: "no results", error: "problem", paused: "paused" };
const COMP_KEY = "loupe.composer.v1";
const comp = Object.assign({
  target: 50, sources: null, sites: [], pages: [], mode: "fast", strictness: "normal",
  min_w: 500, min_h: 500, orientation: "any", types: ["jpg", "png", "webp", "gif", "avif", "bmp", "tif"], animated: true, skip_ai: true,
  subs: [], boards: [], free_only: false, similar: true, skip_wm: true,
}, safeJSON(localStorage.getItem(COMP_KEY)));
if (!Array.isArray(comp.boards)) comp.boards = [];
const multiLines = () => $("qMulti").value.split(/\r?\n/).map((x) => x.replace(/\s+/g, " ").trim()).filter(Boolean);
const isMulti = () => !$("qMulti").hidden;
function safeJSON(s) { try { return JSON.parse(s) || {}; } catch (e) { return {}; } }
function saveComp() { localStorage.setItem(COMP_KEY, JSON.stringify(comp)); }
const sizeText = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(b >= 10485760 ? 0 : 1)} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
const fmt = (n) => Number(n || 0).toLocaleString(LANG === "en" ? "en-US" : LANG);
const isPage = (s) => { const w = (s || "").trim().split(/\s+/); return w[0] !== "" && w.every((x) => /^(https?:\/\/|www\.)[^\s/]+\.[^\s/]+/i.test(x)); };
const thumbOf = (im) => u(im.id < 0 ? `/api/pcthumb/${-im.id}` : `/api/thumb/${im.id}`);
const mb = (b) => fmt(Math.round(b / 1048576));
function ago(t) {
  const d = (Date.now() / 1000 - t);
  if (d < 60) return "just now";
  if (d < 3600) return `${Math.floor(d / 60)} min ago`;
  if (d < 86400) return `${Math.floor(d / 3600)} h ago`;
  return new Date(t * 1000).toLocaleDateString(LANG === "en" ? "en-GB" : LANG, { day: "numeric", month: "short" });
}

// ---------------------------------------------------------------- toasts
function toast(msg, { action = null, bad = false, ms = 6000 } = {}) {
  const t = h("div", { class: "toast" + (bad ? " bad" : ""), role: bad ? "alert" : "status" }, h("p", {}, msg));
  let timer;
  const close = () => { clearTimeout(timer); t.remove(); };
  if (action) t.append(btn(null, action.label, () => { close(); action.fn(); }));
  t.append(h("button", { type: "button", class: "icon-btn", "aria-label": "Dismiss", title: "Dismiss", icon: "x", onclick: close }));
  $("toasts").append(t);
  while ($("toasts").children.length > 3) $("toasts").firstChild.remove();
  timer = setTimeout(close, ms);
  return close;
}
const fail = (e) => toast(e.message || String(e), { bad: true, ms: 9000 });

// ---------------------------------------------------------------- views
function show(view) {
  S.view = view;
  $("homeView").hidden = view !== "home";
  $("runView").hidden = view !== "run";
  $("setView").hidden = view !== "settings";
  $("composer").hidden = view === "settings";
  closeRail();
}

// ---------------------------------------------------------------- rail
function renderRail() {
  const ul = $("runs");
  ul.replaceChildren(...S.runs.map((r) => {
    const cover = r.cover ? h("img", { class: "run-cover", src: u(`/api/thumb/${r.cover}`), alt: "", loading: "lazy" }) : h("span", { class: "run-cover" });
    return h("li", {}, h("button", { type: "button", class: "run-item", "aria-current": S.cur && S.cur.id === r.id ? "true" : "false", onclick: () => openRun(r.id) },
      cover,
      h("span", { class: "run-txt" },
        h("span", { class: "run-q" }, raw(r.query || "(pasted page)")),
        h("span", { class: "run-sub" }, h("span", {}, h("span", { class: "dot " + r.state }), STATE_WORD[r.state] || r.state),
          h("span", {}, r.all && r.saved < r.target ? fmt(r.saved) : `${fmt(r.saved)}/${fmt(r.target)}`), h("span", {}, ago(r.created))))));
  }));
  $("runsEmpty").hidden = S.runs.length > 0;
}
async function loadRuns() { S.runs = await api("/api/runs"); renderRail(); setTitle(); }

function renderStatus() {
  const st = S.st;
  if (!st) return;
  const c = st.clip || {};
  const ix = st.index || {};
  const sx = st.searxng;
  const line = (cls, txt) => h("li", {}, h("span", { class: "dot " + cls }), txt);
  const items = [];
  const more = (txt, label, fn) => h("li", {}, h("span", { class: "dot " + (label === "Get it" ? "done" : "error") }), txt, h("button", { type: "button", class: "link small", onclick: fn }, label));
  if (st.update && st.update.version) items.push(more(`Loupe ${st.update.version} is out`, "Get it", () => api("/api/update/open", { body: {} }).catch(fail)));
  if (c.status === "ready") items.push(line("done", c.detail === "CPU" ? "Matching works on the processor" : "Matching works on the graphics card"));
  else if (c.status === "loading") items.push(line("running", c.total ? `Getting the matching model: ${Math.floor(100 * c.done / c.total)}%` : "Matching model is loading"));
  else if (c.status === "failed") items.push(more("No matching model", "Try again", retryModel));
  const pw = st.pcwords || {};
  if (pw.status === "reading" && pw.done < pw.total) items.push(line("running", `Looking at your pictures: ${fmt(pw.done)} of ${fmt(pw.total)}`));
  renderFirst(c);
  if (ix.status === "indexing" || ix.status === "scanning") items.push(line("running", ix.total ? `Checking your PC: ${fmt(ix.done)} of ${fmt(ix.total)}` : "Looking through your PC folders"));
  else if (ix.status === "ready" || ix.files) items.push(line("done", `${fmt(ix.files)} pictures on your PC checked`));
  if (sx === "up") items.push(line("done", "SearXNG running"));
  else if (sx === "starting") items.push(line("running", "Starting SearXNG"));
  $("status").replaceChildren(...items);
}

async function retryModel() { try { await api("/api/model/start", { body: {} }); } catch (e) { fail(e); } }
// The first start needs one download. It is said plainly, it shows how far it is, and searching works meanwhile.
function renderFirst(c) {
  const busy = c.status === "loading" && c.total > 0, bad = c.status === "failed";
  $("first").hidden = !busy && !bad;
  if (S.cur && S.cur.relevance === "waiting" && S.view === "run") renderRun();
  if ($("first").hidden) return;
  $("firstProg").hidden = $("firstNums").hidden = !busy;
  $("firstRetry").hidden = !bad;
  $("firstTxt").textContent = busy ? tr("One download, only this time: the part that looks at images and compares them with your words. It stays on this PC. You can already type a search, it starts by itself.")
    : tr("The part that looks at images could not be loaded. Loupe goes on where it stopped when you try again. Searching works, but nothing checks whether an image fits your words.") + (c.detail ? ` (${c.detail})` : "");
  if (!busy) return;
  const k = c.done / c.total;
  S.dl ||= { t: Date.now(), b: c.done };
  const per = (c.done - S.dl.b) / Math.max(1, (Date.now() - S.dl.t) / 1000);
  const left = per > 0 && Date.now() - S.dl.t > 3000 ? Math.ceil((c.total - c.done) / per / 60) : 0;
  $("firstBar").style.transform = `scaleX(${k})`;
  $("firstProg").setAttribute("aria-valuenow", String(Math.floor(k * 100)));
  $("firstNums").textContent = tr(left ? `${mb(c.done)} of ${mb(c.total)} MB, about ${fmt(left)} min left` : `${mb(c.done)} of ${mb(c.total)} MB`);
}

// mobile drawer
function openRail() { $("rail").classList.add("open"); $("scrim").hidden = false; $("menuBtn").setAttribute("aria-expanded", "true"); $("rail").querySelector(".run-item, button")?.focus(); }
function closeRail() { if (!$("rail").classList.contains("open")) return; $("rail").classList.remove("open"); $("scrim").hidden = true; $("menuBtn").setAttribute("aria-expanded", "false"); }

// ---------------------------------------------------------------- composer
function sourcesOn() { return comp.sources || S.st.sources.filter((s) => s.default || (s.key === "searxng" && S.st.searxng === "up")).map((s) => s.key); }
const pageTyped = () => (isMulti() ? multiLines().length > 0 && multiLines().every(isPage) : isPage($("q").value));
function updateFindLabel() {
  const n = parseInt($("count").value, 10);
  const k = isMulti() ? multiLines().length : 1;
  const page = pageTyped(), all = page && S.all !== false;
  $("allBtn").hidden = !page;
  $("allBtn").setAttribute("aria-pressed", String(all));
  document.querySelector("[data-count='250']").hidden = page;
  $("count").closest(".count-field").classList.toggle("all", all);
  $("findLabel").textContent = tr(all ? (k > 1 ? `Get all images of ${k} pages` : "Get all images") : !(Number.isFinite(n) && n > 0) ? "Find images"
    : k > 1 ? `Find ${fmt(n)} for each of ${k} searches` : n === 1 ? "Find 1 image" : `Find ${fmt(n)} images`);
  document.querySelectorAll("[data-count]").forEach((c) => c.setAttribute("aria-pressed", String(!all && c.dataset.count === String(n))));
}
function updateToolLabels() {
  const n = comp.free_only ? "free only" : sourcesOn().length + comp.sites.length + comp.pages.length + comp.subs.length + comp.boards.length;
  $("sourcesLabel").textContent = tr(`Sources (${n})`);
  const f = [];
  if (comp.min_w || comp.min_h) f.push(`${comp.min_w}x${comp.min_h}+`);
  if (comp.orientation !== "any") f.push(tr({ landscape: "Wide", portrait: "Tall", square: "Square" }[comp.orientation]));
  if (comp.strictness !== "normal") f.push(tr(comp.strictness === "strict" ? "Strict" : "Loose"));
  $("filtersLabel").textContent = f.length ? `${tr("Filters")}: ${f.join(", ")}` : tr("Filters");
  document.querySelectorAll(".seg-b").forEach((b) => b.setAttribute("aria-checked", String(b.dataset.mode === comp.mode)));
}
function setErr(msg) {
  const e = $("qErr");
  e.textContent = tr(msg || "");
  e.hidden = !msg;
}

async function startRun(ev) {
  ev?.preventDefault();
  const lines = isMulti() ? multiLines() : [];
  const q = isMulti() ? (lines[0] || "") : $("q").value.trim();
  const cnt = $("count");
  setErr("");
  $("q").removeAttribute("aria-invalid");
  cnt.removeAttribute("aria-invalid");
  if (pageTyped() && S.all !== false) cnt.value = comp.target;
  else if (cnt.validity.badInput || cnt.value === "" || !(+cnt.value >= 1 && +cnt.value <= 10000) || !Number.isInteger(+cnt.value)) {
    cnt.setAttribute("aria-invalid", "true");
    setErr("Type how many images you want: a whole number from 1 to 10,000.");
    cnt.focus();
    return;
  }
  const pos = S.refs.filter((r) => r.kind === "pos").map((r) => r.id);
  const neg = S.refs.filter((r) => r.kind === "neg").map((r) => r.id);
  if (!q && !comp.pages.length && !pos.length) {
    const box = isMulti() ? $("qMulti") : $("q");
    box.setAttribute("aria-invalid", "true");
    setErr(isMulti() ? "Type one search per line, for example: misty pine forest." : "Type what you are looking for, for example: misty pine forest.");
    box.focus();
    return;
  }
  if (lines.length > 50) { setErr("At most 50 searches at once."); $("qMulti").focus(); return; }
  comp.target = +cnt.value;
  saveComp();
  const without = $("without").value.split(",").map((s) => s.trim()).filter(Boolean);
  const b = $("findBtn");
  b.disabled = true;
  try {
    const r = await api("/api/runs", { body: { all: pageTyped() && S.all !== false, query: q, queries: lines.length > 1 ? lines : undefined, without, target: comp.target, sources: sourcesOn(),
      sites: comp.sites, pages: comp.pages, subs: comp.subs, boards: comp.boards, free_only: comp.free_only, similar: comp.similar, skip_wm: comp.skip_wm,
      mode: comp.mode, strictness: comp.strictness, min_w: comp.min_w, min_h: comp.min_h, orientation: comp.orientation,
      types: comp.types, animated: comp.animated, skip_ai: comp.skip_ai, pos, neg } });
    closeTray();
    await loadRuns();
    await openRun(r.id);
    if (r.ids && r.ids.length > 1) toast(`${r.ids.length} searches lined up. They run one after another; each is in the list on the left.`);
  } catch (e) {
    setErr(e.message);
  } finally {
    b.disabled = false;
  }
}

// ---------------------------------------------------------------- popovers
let openPop = null;
function togglePop(btnId, popId, render) {
  const p = $(popId), b = $(btnId);
  if (!p.hidden) { closePops(); return; }
  closePops();
  render(p);
  // On narrow windows the menu is a sheet over its own button: give it a way out.
  p.append(h("div", { class: "pop-done" }, h("button", { type: "button", class: "btn primary small", onclick: () => closePops(true) }, "Done")));
  p.hidden = false;
  b.setAttribute("aria-expanded", "true");
  openPop = { p, b };
  p.querySelector("input, button")?.focus();
}
function closePops(refocus) {
  if (!openPop) return;
  openPop.p.hidden = true;
  openPop.b.setAttribute("aria-expanded", "false");
  if (refocus) openPop.b.focus();
  openPop = null;
  updateToolLabels();
}
document.addEventListener("pointerdown", (e) => { if (openPop && !openPop.p.contains(e.target) && !openPop.b.contains(e.target)) closePops(); });

function renderSources(p) {
  const on = new Set(sourcesOn());
  const groups = {};
  for (const s of S.st.sources) (groups[s.group] ||= []).push(s);
  const kids = [];
  for (const [g, list] of Object.entries(groups)) {
    kids.push(h("h3", {}, g));
    for (const s of list) {
      let note = "";
      if (s.key === "searxng") note = S.st.searxng === "up" ? "running" : S.st.searxng === "starting" ? "starting" : "not running";
      if (s.key === "safebooru") note = "anime art";
      if (s.key === "pixiv") note = "illustration, needs Japanese words for best results";
      const cb = h("input", { type: "checkbox", checked: on.has(s.key), onchange: (e) => {
        const cur = new Set(sourcesOn());
        e.target.checked ? cur.add(s.key) : cur.delete(s.key);
        comp.sources = [...cur];
        saveComp(); updateToolLabels();
      } });
      kids.push(h("label", { class: "check" }, cb, s.label, note ? h("span", { class: "note" }, note) : null));
    }
  }
  const tagList = (arr, render) => h("div", { class: "tags" }, arr.map((v, i) => h("span", { class: "tag" }, h("span", {}, raw(v)),
    ib("x", `Remove ${v}`, () => { arr.splice(i, 1); saveComp(); render(p); updateToolLabels(); }))));
  const siteIn = h("input", { type: "text", placeholder: "artstation.com", "aria-label": "Website to search", spellcheck: "false" });
  const addSite = () => {
    const d = siteIn.value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
    if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(d)) { siteIn.setAttribute("aria-invalid", "true"); siteIn.focus(); return; }
    if (!comp.sites.includes(d)) comp.sites.push(d);
    saveComp(); renderSources(p); updateToolLabels(); p.querySelector("input[aria-label='Website to search']")?.focus();
  };
  siteIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addSite(); } });
  const pageIn = h("input", { type: "url", placeholder: "https://www.pinterest.com/name/board/", "aria-label": "Page or board address", spellcheck: "false" });
  const addPage = () => {
    const v = pageIn.value.trim();
    if (!/^https?:\/\/[^\s/]+\.[^\s/]+/.test(v)) { pageIn.setAttribute("aria-invalid", "true"); pageIn.focus(); return; }
    if (!comp.pages.includes(v)) comp.pages.push(v);
    saveComp(); renderSources(p); updateToolLabels();
  };
  pageIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addPage(); } });
  kids.push(h("h3", {}, "Search one website"),
    h("div", { class: "pop-row" }, siteIn, btn(null, "Add site", addSite)),
    h("p", { class: "hint" }, "Finds images from that site through web search. Works for Behance, Reddit and most others."),
    tagList(comp.sites, renderSources),
    h("h3", {}, "Reddit communities"),
    (() => {
      const subIn = h("input", { type: "text", placeholder: "r/wallpapers", "aria-label": "Reddit community", spellcheck: "false" });
      const addSub = () => {
        const v = subIn.value.trim().replace(/^(https?:\/\/)?(www\.|old\.)?(reddit\.com\/)?\/?r\//i, "").split("/")[0];
        if (!/^\w{2,30}$/.test(v)) { subIn.setAttribute("aria-invalid", "true"); subIn.focus(); return; }
        if (!comp.subs.some((x) => x.toLowerCase() === v.toLowerCase())) comp.subs.push(v);
        saveComp(); renderSources(p); updateToolLabels();
      };
      subIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addSub(); } });
      return h("div", { class: "pop-row" }, subIn, btn(null, "Add community", addSub));
    })(),
    h("p", { class: "hint" }, "Posts from these communities, through a public archive. Your words are matched against post titles."),
    tagList(comp.subs, renderSources),
    h("h3", {}, "Image boards"),
    (() => {
      const bIn = h("input", { type: "text", placeholder: "tbib.org", "aria-label": "Image board address", spellcheck: "false" });
      const addBoard = () => {
        const v = bIn.value.trim().toLowerCase().replace(/^https?:\/\//, "").split("/")[0].replace(/^www\./, "");
        if (!/^[a-z0-9-]+(\.[a-z0-9-]+)+$/.test(v) || /^[0-9.]+$/.test(v)) { bIn.setAttribute("aria-invalid", "true"); bIn.focus(); return; }
        if (!comp.boards.includes(v)) comp.boards.push(v);
        saveComp(); renderSources(p); updateToolLabels();
      };
      bIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addBoard(); } });
      return h("div", { class: "pop-row" }, bIn, btn(null, "Add board", addBoard));
    })(),
    h("p", { class: "hint" }, "Any art or anime board that runs Danbooru, Gelbooru or Moebooru. Loupe finds out which by itself."),
    tagList(comp.boards, renderSources),
    h("h3", {}, "Take images from a page"),
    h("div", { class: "pop-row" }, pageIn, btn(null, "Add page", addPage)),
    h("p", { class: "hint" }, "A board, a profile, a gallery or any page with images. You can also type its address in the search box."),
    tagList(comp.pages, renderSources),
    h("div", { class: "pop-row" }, btn(null, "Use the default sources", () => { comp.sources = null; saveComp(); renderSources(p); updateToolLabels(); })));
  p.replaceChildren(...kids);
}

function renderFilters(p) {
  const num = (label, key) => {
    const i = h("input", { type: "number", min: "0", max: "20000", step: "1", value: comp[key], inputmode: "numeric" });
    i.addEventListener("input", () => { if (!i.validity.badInput && i.value !== "") { comp[key] = Math.max(0, Math.min(20000, parseInt(i.value, 10) || 0)); saveComp(); } });
    return h("label", { class: "field" }, h("span", { class: "label" }, label), i);
  };
  const seg = (label, key, opts) => h("div", { class: "field" },
    h("div", { class: "seg", role: "radiogroup", "aria-label": label }, opts.map(([v, txt, tip]) => h("button", { type: "button", role: "radio", class: "seg-b",
      "aria-checked": String(comp[key] === v), title: tip || txt, onclick: (e) => {
        comp[key] = v; saveComp();
        e.target.parentNode.querySelectorAll(".seg-b").forEach((b) => b.setAttribute("aria-checked", String(b === e.target)));
      } }, txt))));
  const presets = h("div", { class: "chips" }, [[0, "Any"], [500, "500+"], [1000, "1000+"], [1920, "1920+"]].map(([v, t]) => h("button", { type: "button", class: "chip",
    "aria-pressed": String(comp.min_w === v && comp.min_h === v),
    onclick: () => { comp.min_w = v; comp.min_h = v; saveComp(); renderFilters(p); } }, t)));
  const typeBox = (t, label) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: comp.types.includes(t), onchange: (e) => {
    comp.types = e.target.checked ? [...new Set([...comp.types, t])] : comp.types.filter((x) => x !== t);
    if (!comp.types.length) { comp.types = [t]; e.target.checked = true; }
    saveComp();
  } }), label);
  const toggle = (key, label, note) => h("label", { class: "check" }, h("input", { type: "checkbox", checked: !!comp[key], onchange: (e) => { comp[key] = e.target.checked; saveComp(); } }),
    label, note ? h("span", { class: "note" }, note) : null);
  p.replaceChildren(
    h("h3", {}, "Smallest size (pixels)"), presets,
    h("div", { class: "two" }, num("Width at least", "min_w"), num("Height at least", "min_h")),
    h("h3", {}, "Shape"), seg("Shape", "orientation", [["any", "Any"], ["landscape", "Wide"], ["portrait", "Tall"], ["square", "Square"]]),
    h("h3", {}, "How closely images must match"), seg("Match", "strictness", [["loose", "Loose", "More images, a few may be off topic"], ["normal", "Normal"], ["strict", "Strict", "Fewer images, all clearly on topic"]]),
    h("h3", {}, "File types"),
    h("div", { class: "two" }, typeBox("jpg", "JPEG"), typeBox("png", "PNG"), typeBox("webp", "WebP"), typeBox("gif", "GIF"), typeBox("avif", "AVIF"), typeBox("bmp", "BMP and TIFF (saved as PNG)")),
    h("h3", {}, "Other"),
    toggle("animated", "Allow animated GIFs"),
    toggle("skip_ai", "Skip images the site labels as AI-made"),
    toggle("skip_wm", "Skip images that look watermarked", "catches about 4 in 10 stock previews"),
    toggle("free_only", "Free to use only", "licensed sources, licence on every image"),
    toggle("similar", "Also find look-alikes of my liked examples", "through Yandex"),
  );
}

// ---------------------------------------------------------------- examples tray
function openTray() { $("tray").hidden = false; $("exBtn").setAttribute("aria-expanded", "true"); }
function closeTray() { $("tray").hidden = true; $("exBtn").setAttribute("aria-expanded", "false"); }
async function loadPreview() {
  const q = $("q").value.trim();
  openTray();
  if (!q) { $("trayNote").textContent = tr("Type a few words first, then press 'Show me examples first' again. You can also add your own files or image addresses."); renderPreview(); return; }
  if (S.previewFor === q && S.preview.length) return;
  S.previewFor = q;
  S.preview = [];
  const g = $("pgrid");
  g.replaceChildren(...Array.from({ length: 18 }, () => h("div", { class: "ptile skel", "aria-hidden": "true" })));
  $("trayNote").textContent = tr("Looking at a few fast sources...");
  try {
    const r = await api("/api/preview", { body: { query: q, sources: sourcesOn() } });
    if (S.previewFor !== q) return;
    S.preview = r.items;
    $("trayNote").textContent = r.items.length ? tr(`${r.items.length} quick picks. Mark the ones that show what you mean, or skip this and press Find.`)
      : tr("No quick picks for these words. Add your own examples, or just press Find.");
  } catch (e) {
    $("trayNote").textContent = tr(e.message);
    S.previewFor = null;
  }
  renderPreview();
}
function renderPreview() {
  const marks = new Map(S.refs.filter((r) => r.url).map((r) => [r.url, r]));
  $("pgrid").replaceChildren(...S.preview.map((it) => {
    const img = h("img", { alt: it.title || `Image from ${it.source}`, loading: "lazy", src: u(`/api/proxy?u=${encodeURIComponent(it.thumb)}&r=${encodeURIComponent(it.referer || "")}`) });
    const tile = h("div", { class: "ptile" + (marks.has(it.url) ? " " + marks.get(it.url).kind : "") }, img);
    img.addEventListener("load", () => img.classList.add("loaded"));
    img.addEventListener("error", () => tile.remove());
    const mark = async (kind) => {
      const ex = S.refs.find((r) => r.url === it.url);
      if (ex) {
        if (ex.kind === kind) { S.refs = S.refs.filter((r) => r !== ex); }
        else ex.kind = kind;
        renderChosen(); renderPreview(); return;
      }
      tile.classList.add("busy");
      try {
        const r = await api("/api/refs", { body: { url: it.url, referer: it.referer || "" } });
        S.refs.push({ id: r.id, kind, url: it.url });
        renderChosen(); renderPreview();
      } catch (e) { tile.classList.remove("busy"); fail(e); }
    };
    tile.append(h("div", { class: "pacts" },
      h("button", { type: "button", class: "like", "aria-pressed": String(tile.classList.contains("pos")), onclick: () => mark("pos") }, "Like this"),
      h("button", { type: "button", class: "nope", "aria-pressed": String(tile.classList.contains("neg")), onclick: () => mark("neg") }, "Not this")));
    return tile;
  }));
}
function renderChosen() {
  $("chosen").replaceChildren(...S.refs.map((r) => h("div", { class: "ref " + r.kind, title: r.kind === "pos" ? "Like this (click to switch)" : "Not this (click to switch)" },
    h("img", { src: u(`/api/refs/${r.id}/img`), alt: r.kind === "pos" ? "Example you like" : "Example you do not want", onclick: () => { r.kind = r.kind === "pos" ? "neg" : "pos"; renderChosen(); renderPreview(); } }),
    h("span", { class: "badge" }, r.kind === "pos" ? "Like" : "Not"),
    ib("x", "Remove this example", () => { S.refs = S.refs.filter((x) => x !== r); renderChosen(); renderPreview(); }))));
  const n = S.refs.length;
  $("exBtn").lastChild.textContent = tr(n ? `Examples (${n})` : "Show me examples first");
}
async function addRefFiles(files) {
  const list = [...files].filter((f) => f.type.startsWith("image/") || /\.(jpe?g|png|webp|gif|bmp|tiff?|avif)$/i.test(f.name));
  if (!list.length) { toast("Those files are not images.", { bad: true }); return; }
  openTray();
  for (const f of list.slice(0, 30)) {
    try {
      const r = await api("/api/refs/upload", { raw: f, type: f.type || "application/octet-stream" });
      S.refs.push({ id: r.id, kind: "pos" });
      renderChosen();
    } catch (e) { fail(new Error(`${f.name}: ${e.message}`)); }
  }
}
async function addRefUrl(url) {
  url = (url || "").trim();
  if (!/^https?:\/\//i.test(url)) { $("refUrl").setAttribute("aria-invalid", "true"); toast("Paste an image address that starts with http.", { bad: true }); return; }
  $("refUrl").removeAttribute("aria-invalid");
  openTray();
  try {
    const r = await api("/api/refs", { body: { url } });
    S.refs.push({ id: r.id, kind: "pos", url });
    $("refUrl").value = "";
    renderChosen();
  } catch (e) { fail(e); }
}

// ---------------------------------------------------------------- run view
function setLibraryMode(on) {
  $("libHead").hidden = !on;
  $("runHead").hidden = on;
  $("progress").hidden = on;
  $("runMeta").hidden = false;
  $("runNums").hidden = on;
  $("detailsBtn").hidden = on;
  $("details").hidden = true;
}
async function openRun(id) {
  try {
    const d = await api(`/api/runs/${id}`);
    setLibraryMode(false);
    S.cur = d;
    S.images = sortImages(d.images);
    S.byId = new Map(S.images.map((i) => [i.id, i]));
    S.anchor = null;
    vSync();
    S.sel.clear();
    tiles.clear();
    $("grid").replaceChildren();
    show("run");
    renderRun();
    layoutGrid(true);
    renderRail();
    $("main").scrollTop = 0;
  } catch (e) { fail(e); }
}
function activeState(s) { return s === "running" || s === "starting" || s === "paused"; }
function sortImages(list) {
  const k = S.sort || "found";
  const by = { found: (a, b) => a.id - b.id, match: (a, b) => (b.score || 0) - (a.score || 0), look: (a, b) => (b.look ?? -9) - (a.look ?? -9),
    size: (a, b) => b.w * b.h - a.w * a.h };
  return list.slice().sort(by[k] || by.found);
}
function setTitle() {
  const live = S.runs.filter((r) => activeState(r.state));
  document.title = live.length ? `${fmt(live.reduce((n, r) => n + r.saved, 0))}/${fmt(live.reduce((n, r) => n + r.target, 0))} · Loupe` : "Loupe";
}
function renderRun() {
  const r = S.cur;
  if (!r) return;
  if (r.library) { renderGridEmpty(); return; }
  $("runQ").textContent = r.query || r.label || "";
  const msg = $("runMsg");
  let m = r.message || "";
  if (!m) {
    if (r.state === "running" && r.all) m = "Taking every image of this page.";
    else if (r.state === "running") m = r.mode === "best" ? `Gathering ${fmt(r.staged)} good candidates, then keeping the best ${fmt(r.target)}.` : "Searching and checking images.";
    else if (r.state === "interrupted") m = `Loupe was closed during this search. ${fmt(r.saved)} of ${fmt(r.target)} saved. Continue to finish it.`;
    else if (r.state === "done") m = `Saved all ${fmt(r.saved)} images.`;
  }
  const c = S.st.clip || {}, waits = r.relevance === "waiting" && activeState(r.state) && /^Waiting for the matching/.test(m);
  if (waits && c.total) m = `Waiting for the matching model: ${Math.floor(100 * c.done / c.total)}% downloaded, only this time.`;
  $("uncheckedBtn").hidden = !(waits && c.total);
  msg.textContent = tr(m);
  msg.className = "run-msg" + (r.state === "failed" ? " bad" : "");
  const pct = r.target ? Math.min(1, r.saved / r.target) : 0;
  const prog = $("progress");
  const gathering = r.mode === "best" && r.state === "running";
  prog.classList.toggle("indet", r.state === "running" && ((r.saved === 0 && !r.staged) || !!r.all));
  const shown = gathering ? Math.min(1, (r.staged + r.saved) / Math.max(1, Math.ceil(r.target * 2.5))) : pct;
  $("bar").style.transform = `scaleX(${shown})`;
  prog.setAttribute("aria-valuemax", String(r.target));
  prog.setAttribute("aria-valuenow", String(r.saved));
  const secs = r.seconds && r.state !== "queued" ? (r.seconds < 90 ? `${r.seconds} s` : `${Math.round(r.seconds / 60)} min`) : "";
  $("runNums").textContent = [STATE_WORD[r.state] || r.state, (r.all && r.saved < r.target ? `${fmt(r.saved)} saved` : `${fmt(r.saved)} of ${fmt(r.target)} saved`),
    activeState(r.state) ? "" : secs, r.mode === "best" ? "Best mode" : ""].filter(Boolean).map((x) => tr(x)).join(" · ");
  renderActions();
  renderDetails();
  renderGridEmpty();
}
let actionsKey = "";
function renderActions() {
  const r = S.cur;
  // Live updates come several times a second: redraw the buttons only when what they offer changes (an open menu stays open).
  const key = [r.id, r.state, r.saved > 0, r.saved < r.target, r.target, !!(r.opts && r.opts.watch)].join("|");
  if (key === actionsKey && $("runActions").childElementCount) return;
  actionsKey = key;
  const a = [];
  if (r.state === "queued") {
    $("runActions").replaceChildren(btn("x", "Take out of the line", () => act("unqueue")));
    return;
  }
  if (r.state === "running" || r.state === "starting") a.push(btn("pause", "Pause", () => act("pause")));
  if (r.state === "paused") a.push(btn("play", "Resume", () => act("resume")));
  if (activeState(r.state)) a.push(btn("stop", "Stop", () => act("stop")));
  if ((r.state === "interrupted" || r.state === "stopped" || r.state === "failed") && r.saved < r.target) a.push(btn("play", "Continue", () => act("continue")));
  else if ((r.state === "done" || r.state === "exhausted") && r.saved < r.target) a.push(btn("plus", `Refill to ${fmt(r.target)}`, () => act("continue"), "btn ghost small", { title: "Find new images for the ones you removed" }));
  if (!activeState(r.state) && !r.all) {
    const n = h("input", { type: "number", class: "more-in", min: "1", max: "10000", value: "25", "aria-label": "How many more" });
    a.push(h("span", { class: "set-inline" }, n, btn("plus", "Get more", async () => {
      const k = parseInt(n.value, 10);
      if (!(k >= 1 && k <= 10000)) { n.setAttribute("aria-invalid", "true"); n.focus(); return; }
      try { const v = await api(`/api/runs/${r.id}/more`, { body: { n: k } }); Object.assign(S.cur, v); renderRun(); loadRuns(); } catch (e) { fail(e); }
    })));
  }
  if (r.saved > 0) {
    a.push(btn("folder", "Open folder", () => api(`/api/runs/${r.id}/open`, { body: {} }).catch(fail)));
    a.push(btn("zip", "Zip", () => zipRun(r)));
    a.push(exportMenu(r));
  }
  const w = h("input", { type: "checkbox", checked: !!(r.opts && r.opts.watch) });
  w.addEventListener("change", async () => {
    try {
      const o = await api(`/api/runs/${r.id}/watch`, { body: { on: w.checked } });
      r.opts = Object.assign(r.opts || {}, o);
      toast(o.watch ? `Loupe will look for ${fmt(o.watch_n)} new images for this search once a day while it is open.` : "Daily check is off for this search.");
    } catch (e) { w.checked = !w.checked; fail(e); }
  });
  a.push(h("label", { class: "watch", title: "Once a day, while Loupe is open, add new images for these words" }, w, "Check daily"));
  a.push(btn("redo", "Search again", () => reuse(r), "btn ghost small", { title: "Put these words and settings back in the search box" }));
  if (!activeState(r.state)) a.push(btn("x", "Forget", () => forget(r), "btn ghost small", { title: "Remove from this list. Files stay, and they still count as already found." }));
  $("runActions").replaceChildren(...a);
}
function exportMenu(r) {
  const pop = h("div", { class: "pop", hidden: true, role: "dialog", "aria-label": "Export" });
  const b = btn("upload", "Export", () => togglePop(b.id, pop.id, draw), "btn ghost small", { "aria-expanded": "false", id: `exp${r.id}` });
  pop.id = `expPop${r.id}`;
  b.setAttribute("aria-controls", pop.id);
  const draw = (p) => {
    const size = h("select", { "aria-label": "Size" }, [512, 768, 1024, 1536].map((v) => h("option", { value: v, selected: v === 1024 }, `${v} x ${v}`)));
    const crop = h("input", { type: "checkbox", checked: true });
    const trig = h("input", { type: "text", maxlength: "40", placeholder: "trigger word, e.g. myst_forest", spellcheck: "false", "aria-label": "Trigger word" });
    const rep = h("input", { type: "number", min: "1", max: "100", value: "10", "aria-label": "Repeats" });
    p.replaceChildren(
      h("h3", {}, "Training set (LoRA)"),
      h("p", { class: "hint" }, "Square crops around the busiest part of each picture, a caption .txt per image, in a kohya folder. Zipped to Downloads."),
      h("div", { class: "two" }, h("label", { class: "field" }, h("span", { class: "label" }, "Size"), size), h("label", { class: "field" }, h("span", { class: "label" }, "Repeats"), rep)),
      h("label", { class: "field" }, h("span", { class: "label" }, "Trigger word (optional)"), trig),
      h("label", { class: "check" }, crop, "Crop to square"),
      h("div", { class: "pop-row" }, btn("zip", "Make training set", async (e) => {
        const bt = e.currentTarget; bt.disabled = true;
        const c = toast("Making the training set...", { ms: 600000 });
        try {
          const z = await api(`/api/runs/${r.id}/export`, { body: { size: +size.value, crop: crop.checked, trigger: trig.value.trim(), repeats: +rep.value || 10 } });
          c(); closePops();
          toast(`Training set with ${fmt(z.count)} images is in Downloads.`, { action: { label: "Show", fn: () => api("/api/reveal-file", { body: { path: z.path } }).catch(fail) } });
        } catch (err) { c(); fail(err); } finally { bt.disabled = false; }
      }, "btn primary small")),
      h("h3", {}, "List of links"),
      h("p", { class: "hint" }, "A spreadsheet (CSV) of every image: address, page, author, licence, size."),
      h("div", { class: "pop-row" }, btn("link", "Save link list", async () => {
        try {
          const z = await api(`/api/runs/${r.id}/links`, { body: {} });
          closePops();
          toast(`Saved a list of ${fmt(z.count)} links to Downloads.`, { action: { label: "Show", fn: () => api("/api/reveal-file", { body: { path: z.path } }).catch(fail) } });
        } catch (err) { fail(err); }
      })));
  };
  return h("span", { class: "pop-wrap" }, b, pop);
}
async function act(what) {
  try { const v = await api(`/api/runs/${S.cur.id}/${what}`, { body: {} }); Object.assign(S.cur, v); renderRun(); loadRuns(); } catch (e) { fail(e); }
}
async function zipRun(r) {
  const c = toast("Zipping...", { ms: 60000 });
  try {
    const z = await api(`/api/runs/${r.id}/zip`, { body: {} });
    c();
    toast(`Zipped ${fmt(z.count)} images to Downloads.`, { action: { label: "Show", fn: () => api("/api/reveal-file", { body: { path: z.path } }).catch(fail) } });
  } catch (e) { c(); fail(e); }
}
function reuse(r) {
  const o = r.opts || {};
  $("q").value = o.query || r.query || "";
  $("without").value = (o.without || []).join(", ");
  $("count").value = o.all ? 50 : o.target || r.target;
  Object.assign(comp, { sources: o.sources || null, sites: o.sites || [], pages: o.pages || [], mode: o.mode || "fast", strictness: o.strictness || "normal",
    min_w: o.min_w ?? 500, min_h: o.min_h ?? 500, orientation: o.orientation || "any", types: o.types || comp.types, animated: o.animated ?? true, skip_ai: o.skip_ai ?? true,
    subs: o.subs || [], boards: o.boards || [], free_only: !!o.free_only, similar: o.similar ?? true, skip_wm: o.skip_wm ?? true });
  if (!o.query && comp.pages.length) { $("q").value = comp.pages.join(" "); comp.pages = []; comp.sources = null; S.all = !!o.all; $("count").value = o.all ? 50 : comp.target; }
  saveComp(); updateFindLabel(); updateToolLabels();
  $("q").focus();
  toast("The words and settings are back in the search box. Press Find to search again: images you already have are skipped.");
}
async function forget(r) {
  try {
    await api(`/api/runs/${r.id}/forget`, { body: {} });
    S.cur = null;
    await loadRuns();
    show("home");
    toast(`Removed "${r.query || "page"}" from the list. The files are still in the folder.`);
  } catch (e) { fail(e); }
}
function renderDetails() {
  const r = S.cur;
  $("english").hidden = !r.english;
  if (r.english) $("english").textContent = tr("Matched in English as: {}".replace("{}", r.english));
  const L = S.st.buckets;
  const rows = Object.entries(r.ledger || {}).filter(([, n]) => n > 0).sort((a, b) => (a[0] === "saved" ? -1 : b[0] === "saved" ? 1 : b[1] - a[1]));
  $("ledger").tBodies[0].replaceChildren(...(rows.length ? rows.map(([k, n]) => h("tr", { class: k === "saved" ? "saved" : "" }, h("td", {}, L[k] || k), h("td", {}, fmt(n))))
    : [h("tr", {}, h("td", {}, "Nothing checked yet."), h("td", {}, ""))]));
  const over = !["running", "starting", "paused", "queued"].includes(r.state);
  const srcs = (r.sources || []).slice().sort((a, b) => b.saved - a.saved);
  $("srcs").replaceChildren(...srcs.map((s) => h("li", {},
    h("span", { class: "nm" }, h("span", { class: "dot " + (s.status === "error" ? "error" : s.status === "active" || s.status === "searching" ? "running" : s.status === "empty" ? "paused" : "done") }),
      s.label, h("span", { class: "st" }, over && ["paused", "waiting", "searching", "active"].includes(s.status) ? "finished" : SRC_WORD[s.status] || s.status)),
    h("span", { class: "ct" }, `${fmt(s.saved)} saved of ${fmt(s.tried)} tried`),
    s.error ? h("span", { class: "err" }, s.error) : null)));
}
function renderGridEmpty() {
  const r = S.cur;
  const e = $("gridEmpty");
  if (S.images.length) { e.hidden = true; return; }
  e.hidden = false;
  if (r.library) {
    e.replaceChildren(h("p", {}, r.searched ? "Nothing you saved matches these words. Try other words, or start a new search." : "You have not saved any images yet. Start a search, and every image it keeps can be found here later."));
    return;
  }
  if (r.state === "queued") { e.replaceChildren(h("p", {}, "This search is waiting in line. It starts when the one before it finishes.")); return; }
  if (activeState(r.state)) {
    e.replaceChildren(...Array.from({ length: 2 }, () => h("div", { class: "skel-row", "aria-hidden": "true" }, h("span", { class: "skel" }), h("span", { class: "skel" }), h("span", { class: "skel" }))),
      h("p", {}, r.mode === "best" ? "Best mode shows the images when it has picked the best ones." : "The first images appear here in a few seconds."));
  } else {
    e.replaceChildren(h("p", {}, "No images in this search. Open 'What happened' to see why, then try other words, looser filters or more sources."));
  }
}

// ---------------------------------------------------------------- justified grid
const tiles = new Map();
let layoutQueued = false;
function queueLayout() { if (!layoutQueued) { layoutQueued = true; requestAnimationFrame(() => { layoutQueued = false; layoutGrid(); }); } }
function tileFor(im, fresh) {
  let t = tiles.get(im.id);
  if (t) return t;
  t = h("button", { type: "button", class: "tile" + (fresh ? " new" : ""), "aria-pressed": "false", "data-id": im.id,
    "aria-label": `${im.title || "Image"} from ${im.source}, ${im.w} by ${im.h}` },
  h("img", { src: thumbOf(im), alt: "", loading: "lazy", decoding: "async", draggable: "false" }),
  h("span", { class: "tick", "aria-hidden": "true" }));
  t.querySelector(".tick").innerHTML = svg("check");
  tiles.set(im.id, t);
  return t;
}
let ROWS = [];
function layoutGrid() {
  const grid = $("grid");
  const W = grid.clientWidth;
  if (!W) return;
  const H = W < 560 ? 120 : W < 1100 ? 170 : 210;
  const gap = 4;
  const rows = [];
  let row = [], sum = 0;
  const minAr = 48 / H;  // every tile stays at least 48 px wide, a comfortable tap target
  for (const im of S.images) {
    const ar = Math.max(minAr, 0.3, Math.min(3.5, im.w && im.h ? im.w / im.h : 1));
    row.push([im, ar]); sum += ar;
    if (sum * H + gap * (row.length - 1) >= W) { rows.push([row, sum, true]); row = []; sum = 0; }
  }
  if (row.length) rows.push([row, sum, false]);
  ROWS = [];
  let top = 0;
  for (const [items, s, full] of rows) {
    const rh = Math.round(full ? (W - gap * (items.length - 1)) / s : H);
    let used = 0;
    const cells = items.map(([im, ar], i) => {
      let w = Math.floor(ar * rh);
      if (full && i === items.length - 1) w = Math.max(20, Math.floor(W - used - gap * (items.length - 1)));
      used += w;
      return [im, w];
    });
    ROWS.push({ top, h: rh, cells });
    top += rh + gap;
  }
  grid.style.height = Math.max(0, top - gap) + "px";
  grid.dataset.count = String(S.images.length);
  grid.classList.toggle("selecting", S.sel.size > 0);
  drawRows(true);
}
let drawnKey = "";
function drawRows(force) {
  const grid = $("grid");
  const main = $("main");
  if (!ROWS.length) { grid.replaceChildren(); drawnKey = ""; return; }
  const gTop = grid.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
  const view0 = main.scrollTop - gTop - main.clientHeight, view1 = main.scrollTop - gTop + main.clientHeight * 2;
  let i0 = ROWS.findIndex((r) => r.top + r.h >= view0);
  if (i0 < 0) i0 = ROWS.length - 1;
  let i1 = i0;
  while (i1 < ROWS.length - 1 && ROWS[i1 + 1].top <= view1) i1++;
  const key = `${i0}:${i1}:${ROWS.length}`;
  if (!force && key === drawnKey) return;
  drawnKey = key;
  const keep = grid.contains(document.activeElement) ? document.activeElement : null;
  const out = [];
  for (let k = i0; k <= i1; k++) {
    const r = ROWS[k];
    const el = h("div", { class: "grow-row" });
    el.style.top = r.top + "px";
    for (const [im, w] of r.cells) {
      const t = tileFor(im, im._fresh);
      im._fresh = false;
      t.style.width = w + "px";
      t.style.height = r.h + "px";
      t.setAttribute("aria-pressed", String(S.sel.has(im.id)));
      el.append(t);
    }
    out.push(el);
  }
  grid.replaceChildren(...out);
  if (keep && grid.contains(keep)) keep.focus({ preventScroll: true });
}
function showIndex(k) {
  const im = S.images[k];
  if (!im) return null;
  const r = ROWS.find((row) => row.cells.some(([x]) => x.id === im.id));
  if (r) {
    const main = $("main"), grid = $("grid");
    const gTop = grid.getBoundingClientRect().top - main.getBoundingClientRect().top + main.scrollTop;
    const y = gTop + r.top;
    if (y < main.scrollTop + 60 || y + r.h > main.scrollTop + main.clientHeight) main.scrollTop = Math.max(0, y - main.clientHeight / 3);
    drawRows(true);
  }
  return tiles.get(im.id);
}
let scrollQueued = false;
$("main").addEventListener("scroll", () => {
  if (scrollQueued) return;
  scrollQueued = true;
  requestAnimationFrame(() => { scrollQueued = false; if (S.view === "run") drawRows(false); });
}, { passive: true });
new ResizeObserver(() => queueLayout()).observe($("grid"));

function tileIndex(id) { return S.images.findIndex((i) => i.id === id); }
$("grid").addEventListener("click", (e) => {
  const t = e.target.closest(".tile");
  if (!t) return;
  const id = +t.dataset.id;
  const onTick = e.target.closest(".tick");
  if (e.shiftKey && S.anchor !== null && tileIndex(S.anchor) >= 0) {
    const a = tileIndex(S.anchor), b = tileIndex(id);
    const [lo, hi] = a < b ? [a, b] : [b, a];
    for (let k = lo; k <= hi; k++) S.sel.add(S.images[k].id);
    renderSel();
  } else if (e.ctrlKey || e.metaKey || onTick || S.sel.size) {
    S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id);
    S.anchor = id;
    renderSel();
  } else {
    S.anchor = id;
    openViewer(tileIndex(id));
  }
});
$("grid").addEventListener("keydown", (e) => {
  const t = e.target.closest(".tile");
  if (!t) return;
  const idx = tileIndex(+t.dataset.id);
  const go = (k) => { showIndex(Math.max(0, Math.min(S.images.length - 1, k)))?.focus(); };
  if (e.key === "ArrowRight") { e.preventDefault(); go(idx + 1); }
  else if (e.key === "ArrowLeft") { e.preventDefault(); go(idx - 1); }
  else if (e.key === "Home") { e.preventDefault(); go(0); }
  else if (e.key === "End") { e.preventDefault(); go(S.images.length - 1); }
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {  // the picture above or below, by place
    e.preventDefault();
    const k = ROWS.findIndex((r) => r.cells.some(([x]) => x.id === +t.dataset.id)), to = ROWS[k + (e.key === "ArrowDown" ? 1 : -1)];
    if (!to) return;
    const mid = t.offsetLeft + t.offsetWidth / 2;
    let x = 0, pick = to.cells[0][0];
    for (const [im, w] of to.cells) { pick = im; x += w + 4; if (x >= mid) break; }
    go(tileIndex(pick.id));
  } else if (e.key === "Delete") { e.preventDefault(); removeImages(S.sel.size ? [...S.sel] : [+t.dataset.id]); }
  else if (e.key === " " ) { e.preventDefault(); const id = +t.dataset.id; S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id); S.anchor = id; renderSel(); }
});
function renderSel() {
  for (const [id, t] of tiles) t.setAttribute("aria-pressed", String(S.sel.has(id)));
  $("grid").classList.toggle("selecting", S.sel.size > 0);
  $("selbar").hidden = S.sel.size === 0;
  $("selCount").textContent = tr(`${fmt(S.sel.size)} selected`);
  $("selRemove").hidden = ![...S.sel].some((i) => i > 0);
}
$("selClear").addEventListener("click", () => { S.sel.clear(); renderSel(); });
$("selRemove").addEventListener("click", () => removeImages([...S.sel]));
$("selZip").addEventListener("click", async () => {
  const c = toast("Zipping...", { ms: 60000 });
  try {
    const z = await api("/api/images/zip", { body: { ids: [...S.sel], name: (S.cur?.query || "images") + " selection" } });
    c();
    toast(`Zipped ${fmt(z.count)} images to Downloads.`, { action: { label: "Show", fn: () => api("/api/reveal-file", { body: { path: z.path } }).catch(fail) } });
  } catch (e) { c(); fail(e); }
});

async function copyFiles(ids) {
  if (!ids.length) return;
  try { const r = await api("/api/images/copy-files", { body: { ids } }); toast(r.count === 1 ? "The file is copied. Paste it in a folder or a chat." : `${fmt(r.count)} files are copied. Paste them in a folder or a chat.`); } catch (e) { fail(e); }
}
$("selCopy").addEventListener("click", () => copyFiles([...S.sel]));

async function removeImages(ids) {
  ids = ids.filter((i) => i > 0);
  if (!ids.length) return;
  try {
    const r = await api("/api/images/remove", { body: { ids } });
    const gone = new Set(r.removed);
    const was = S.images.slice();
    S.images = S.images.filter((i) => !gone.has(i.id));
    if (gone.has(S.anchor)) S.anchor = null;
    vSync();
    for (const id of gone) { tiles.delete(id); S.sel.delete(id); }
    if (S.cur && !S.cur.library) { S.cur.saved = Math.max(0, S.cur.saved - gone.size); renderRun(); }
    layoutGrid(); renderSel(); loadRuns();
    toast(gone.size === 1 ? "Removed 1 image. It will not be found again." : `Removed ${fmt(gone.size)} images. They will not be found again.`, { ms: 9000, action: { label: "Undo", fn: async () => {
      try {
        await api("/api/images/restore", { body: { ids: [...gone] } });
        if (S.cur && S.cur.library) await searchLibrary($("libQ").value);
        else if (S.cur) await openRun(S.cur.id);
        loadRuns();
      } catch (e) { fail(e); }
      void was;
    } } });
  } catch (e) { fail(e); }
}

// ---------------------------------------------------------------- your images (library)
async function openLibrary() {
  setLibraryMode(true);
  S.cur = { library: true, id: null, query: "Your images", state: "done", saved: 0, target: 0, searched: false };
  S.images = []; S.sel.clear(); tiles.clear(); S.byId = new Map(); S.anchor = null;
  show("run");
  renderRail();
  layoutGrid();
  $("libQ").focus();
  await searchLibrary($("libQ").value);
}
function renderPcWords() {
  const p = S.st.pcwords || {}, on = !!S.st.settings.pc_words, folders = S.st.settings.pc_folders || [];
  $("libPc").checked = on;
  $("libPcTxt").textContent = !on ? "" : !folders.length ? tr("Add a folder in Settings, under Duplicates, to search the pictures on this PC.")
    : p.status === "reading" && p.done < p.total ? tr(`Looking at your pictures: ${fmt(p.done)} of ${fmt(p.total)}`) : p.status === "waiting" ? tr("Getting ready to look at your pictures") : p.status === "failed" ? tr("Loupe could not look at your pictures.") : "";
}
async function searchLibrary(q) {
  q = (q || "").trim();
  renderPcWords();
  try {
    const r = await api(`/api/library?q=${encodeURIComponent(q)}&limit=600`);
    if (!S.cur || !S.cur.library) return;
    S.cur.searched = r.searched;
    S.cur.query = q || "Your images";
    S.images = r.searched ? r.items : sortImages(r.items);
    S.anchor = null;
    vSync();
    S.byId = new Map(S.images.map((i) => [i.id, i]));
    S.sel.clear(); renderSel();
    $("libCount").textContent = tr(!r.searched ? `${fmt(S.images.length)} most recent images` : S.images.length === 1 ? "1 match" : `${fmt(S.images.length)} matches, closest first`);
    $("main").scrollTop = 0;
    layoutGrid();
    renderGridEmpty();
  } catch (e) { $("libCount").textContent = tr(e.message); }
}

// ---------------------------------------------------------------- viewer
const V = { z: 1, x: 0, y: 0, drag: null, opener: null };
function openViewer(i) {
  if (i < 0 || i >= S.images.length) return;
  S.viewer = i;
  V.opener = V.opener || document.activeElement;
  $("viewer").hidden = false;
  drawViewer();
  $("vClose").focus();
}
// The list can re-sort or shrink under an open viewer: it follows the image by id, not by place.
function vSync() {
  if (S.viewer < 0 || $("viewer").hidden || S.viewerId == null) return;
  const k = tileIndex(S.viewerId);
  if (k >= 0) {
    S.viewer = k;
    $("vPos").textContent = tr(`${fmt(k + 1)} of ${fmt(S.images.length)}`);
    $("vPrev").disabled = k === 0;
    $("vNext").disabled = k === S.images.length - 1;
  } else if (!S.images.length) closeViewer();
  else { S.viewer = Math.min(S.viewer, S.images.length - 1); drawViewer(); }
}
function closeViewer() {
  $("viewer").hidden = true;
  const im = S.images[S.viewer];
  S.viewer = -1;
  S.viewerId = null;
  (im && tiles.get(im.id)) ? tiles.get(im.id).focus() : V.opener?.focus?.();
  V.opener = null;
}
function setZoom(z, cx = 0, cy = 0) {
  const nz = Math.max(1, Math.min(8, z));
  V.x = (V.x - cx) * (nz / V.z) + cx; V.y = (V.y - cy) * (nz / V.z) + cy;
  V.z = nz;
  if (V.z === 1) { V.x = 0; V.y = 0; }
  $("vImg").style.transform = `translate(${V.x}px, ${V.y}px) scale(${V.z})`;
  $("vZoom").textContent = V.z > 1 ? `${Math.round(V.z * 100)}%` : "";
}
function drawViewer() {
  const im = S.images[S.viewer];
  if (im) S.viewerId = im.id;
  if (!im) { closeViewer(); return; }
  V.z = 1; V.x = 0; V.y = 0;
  setZoom(1);
  const img = $("vImg");
  img.src = u(`/api/img/${im.id}`);
  img.alt = im.title || `Image ${S.viewer + 1}`;
  $("vPos").textContent = tr(`${fmt(S.viewer + 1)} of ${fmt(S.images.length)}`);
  document.querySelector("[data-va=remove]").hidden = im.id < 0;
  $("vTitle").textContent = im.title || (im.path || "").split(/[\\/]/).pop();
  const rows = [["Size", `${fmt(im.w)} x ${fmt(im.h)}`], ["File", `${(im.path || "").split(/[\\/]/).pop()} (${sizeText(im.bytes)})`],
    ["Source", im.source], ["Licence", im.license], ["Author", im.author], ["Match score", im.score ? im.score.toFixed(2) : ""]];
  const kids = [];
  for (const [k, v] of rows) if (v) kids.push(h("dt", {}, k), h("dd", {}, raw(v)));
  const link = (label, href) => {
    if (!/^https?:\/\//i.test(href || "")) return null;
    return [h("dt", {}, label), h("dd", {}, h("a", { href, target: "_blank", rel: "noopener noreferrer" }, raw(href.replace(/^https?:\/\/(www\.)?/, "").slice(0, 60)), " ", h("span", { class: "i", "data-i": "ext" })))];
  };
  kids.push(...(link("Page", im.page) || []), ...(link("Image", im.url) || []));
  $("vInfo").replaceChildren(...kids);
  paintIcons($("vInfo"));
  $("vPrev").disabled = S.viewer === 0;
  $("vNext").disabled = S.viewer === S.images.length - 1;
  // fetch the next one early so the arrows feel instant
  const nx = S.images[S.viewer + 1];
  if (nx) { const pre = new Image(); pre.src = u(`/api/img/${nx.id}`); }
}
$("vPrev").addEventListener("click", () => { if (S.viewer > 0) { S.viewer--; drawViewer(); } });
$("vNext").addEventListener("click", () => { if (S.viewer < S.images.length - 1) { S.viewer++; drawViewer(); } });
$("vClose").addEventListener("click", closeViewer);
const stage = $("vStage");
stage.addEventListener("wheel", (e) => {
  e.preventDefault();
  const r = stage.getBoundingClientRect();
  setZoom(V.z * (e.deltaY < 0 ? 1.2 : 1 / 1.2), e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
}, { passive: false });
stage.addEventListener("dblclick", (e) => {
  if (e.target.closest("button")) return;
  const r = stage.getBoundingClientRect();
  setZoom(V.z > 1 ? 1 : 2.5, e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
});
stage.addEventListener("pointerdown", (e) => {
  if (V.z <= 1 || e.target.closest("button")) return;
  V.drag = { x: e.clientX - V.x, y: e.clientY - V.y };
  stage.setPointerCapture(e.pointerId);
  stage.classList.add("dragging");
});
stage.addEventListener("pointermove", (e) => {
  if (!V.drag) return;
  V.x = e.clientX - V.drag.x; V.y = e.clientY - V.drag.y;
  $("vImg").style.transform = `translate(${V.x}px, ${V.y}px) scale(${V.z})`;
});
const endDrag = () => { V.drag = null; stage.classList.remove("dragging"); };
stage.addEventListener("pointerup", endDrag);
stage.addEventListener("pointercancel", endDrag);
document.querySelector(".v-actions").addEventListener("click", (e) => {
  const b = e.target.closest("[data-va]");
  if (b) viewerAction(b.dataset.va, b);
});
async function viewerAction(a, b) {
  const im = S.images[S.viewer];
  if (!im) return;
  try {
    if (a === "reveal") await api(`/api/images/${im.id}/reveal`, { body: {} });
    else if (a === "copy") { await api(`/api/images/${im.id}/copy`, { body: {} }); flash(b, "Copied"); }
    else if (a === "path") { await copyText(im.path); flash(b, "Copied"); }
    else if (a === "example" || a === "more") {
      const r = await api("/api/refs", { body: { image_id: im.id } });
      S.refs.push({ id: r.id, kind: "pos" });
      renderChosen();
      if (a === "more") {
        closeViewer();
        $("q").value = S.cur?.library ? ($("libQ").value.trim()) : (S.cur?.opts?.query || S.cur?.query || "");
        openTray();
        $("trayNote").textContent = tr("This image is now an example. Change the words if you like, then press Find.");
        $("findBtn").focus();
      } else flash(b, "Added");
    } else if (a === "remove") {
      await removeImages([im.id]);  // removeImages moves the viewer on through vSync
    }
  } catch (e) { fail(e); }
}
function flash(b, txt) {
  const old = b.lastChild.textContent;
  b.lastChild.textContent = tr(txt);
  setTimeout(() => { b.lastChild.textContent = old; }, 1200);
}
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); }
  catch (e) {
    const ta = h("textarea", { class: "sr" }); ta.value = t; document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
  }
}

// ---------------------------------------------------------------- settings
function renderSettings() {
  const s = S.st.settings;
  const f = $("setForm");
  const pc = [...(s.pc_folders || [])];
  const text = (id, label, value, help, extra = {}) => h("div", { class: "set-row" }, h("label", { class: "label", for: id }, label),
    h("input", { type: "text", id, value: value ?? "", spellcheck: "false", ...extra }), help ? h("p", { class: "help" }, help) : null);
  const outRow = text("s_out", "Save images in", s.out_dir, "Each search gets its own folder inside this one, named after the words.");
  if (S.st.can_pick_folder) outRow.insertBefore(h("div", { class: "set-inline" }, outRow.querySelector("input"), btn("folder", "Browse", async () => {
    try { const r = await api("/api/pick-folder", { body: {} }); if (r.path) $("s_out").value = r.path; } catch (e) { fail(e); }
  })), outRow.querySelector(".help"));
  const folderList = h("ul", { class: "folder-list" });
  const drawFolders = () => folderList.replaceChildren(...(pc.length ? pc.map((p, i) => h("li", {}, h("span", { title: p }, p), ib("x", `Stop checking ${p}`, () => { pc.splice(i, 1); drawFolders(); })))
    : [h("li", {}, h("span", {}, "No folders. Images on your PC are not checked."))]));
  drawFolders();
  const addIn = h("input", { type: "text", placeholder: "C:\\Users\\you\\Pictures", "aria-label": "Folder to check", spellcheck: "false" });
  const addF = () => { const v = addIn.value.trim(); if (/^[a-zA-Z]:[\\/]|^\\\\/.test(v)) { if (!pc.includes(v)) pc.push(v); addIn.value = ""; drawFolders(); } else { addIn.setAttribute("aria-invalid", "true"); addIn.focus(); } };
  addIn.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addF(); } });
  const ix = S.st.index || {};
  const sel = (id, label, value, opts, help) => h("div", { class: "set-row" }, h("label", { class: "label", for: id }, label),
    h("select", { id }, opts.map(([v, t]) => h("option", { value: v, selected: String(v) === String(value) }, t))), help ? h("p", { class: "help" }, help) : null);
  const chk = (id, label, value, help) => h("div", { class: "set-row" }, h("label", { class: "check" }, h("input", { type: "checkbox", id, checked: !!value }), label), help ? h("p", { class: "help" }, help) : null);
  const signFile = s.signin && s.signin !== "firefox" ? s.signin : "";
  const signRow = h("div", { class: "set-row" }, h("label", { class: "label", for: "s_sign" }, "Sign-in for pages you add"),
    h("select", { id: "s_sign", onchange: () => { $("s_signFile").parentNode.hidden = $("s_sign").value !== "file"; } },
      [["", "None"], ["firefox", "Use my sign-ins from Firefox"], ["file", "Use a cookies.txt file"]].map(([v, t]) => h("option", { value: v, selected: v === (signFile ? "file" : s.signin || "") }, t))),
    h("div", { class: "set-inline", hidden: !signFile }, h("input", { type: "text", id: "s_signFile", value: signFile, placeholder: "C:\\Users\\you\\Downloads\\cookies.txt", "aria-label": "The cookies.txt file", spellcheck: "false" }),
      S.st.can_pick_folder ? btn("folder", "Browse", async () => { try { const r = await api("/api/pick-file", { body: {} }); if (r.path) $("s_signFile").value = r.path; } catch (e) { fail(e); } }) : null),
    h("p", { class: "help" }, "Some pages only show their images after you sign in: Instagram, Facebook, X, private Pinterest boards. Sign in there with Firefox and choose it here, or save a cookies.txt with a browser extension. Only used for pages you add, never sent anywhere else."));
  const defSrc = new Set(s.sources || S.st.sources.filter((x) => x.default).map((x) => x.key));
  const clearBtn = btn("trash", "Forget removed images and forgotten searches", async (e) => {
    const b = e.currentTarget;
    if (!b.dataset.armed) { b.dataset.armed = "1"; b.lastChild.textContent = tr("Click again to forget them"); setTimeout(() => { delete b.dataset.armed; b.lastChild.textContent = tr("Forget removed images and forgotten searches"); }, 4000); return; }
    try { await api("/api/history/clear", { body: {} }); toast("Done. Those images may be found again."); } catch (err) { fail(err); }
  }, "btn ghost small danger");
  f.replaceChildren(
    h("fieldset", { class: "set-group" }, h("legend", {}, "Loupe"),
      h("div", { class: "set-row" }, h("label", { class: "label", for: "s_lang" }, "Language"),
        h("select", { id: "s_lang" }, h("option", { value: "", selected: !s.lang }, "The language of Windows"),
          [["en", "English"], ["es", "Español"], ["fr", "Français"], ["de", "Deutsch"], ["nl", "Nederlands"], ["pt", "Português"], ["zh", "简体中文"], ["ja", "日本語"], ["ru", "Русский"]].map(([v, t]) => h("option", { value: v, selected: v === s.lang }, raw(t))))),
      chk("s_upd", "Tell me when there is a new version", s.updates, "Asks GitHub once a day. Nothing is installed by itself.")),
    h("fieldset", { class: "set-group" }, h("legend", {}, "Saving"),
      outRow,
      text("s_tpl", "File names", s.name_template, "{query} is your words, {n} the number (001, 002...). You can also use {source}, {date}, {w} and {h}."),
      sel("s_fmt", "Save as", s.save_format || "original", [["original", "The file as the site has it (recommended)"], ["jpg", "JPEG"], ["png", "PNG"], ["webp", "WebP"]],
        "Converted files lose nothing you can see with PNG; JPEG and WebP are smaller. Animated GIFs always stay GIF."),
      chk("s_info", "Write a loupe.json list in each folder", s.write_info, "Where every image came from: page, author, licence and size.")),
    h("fieldset", { class: "set-group" }, h("legend", {}, "Duplicates"),
      sel("s_near", "How alike counts as the same image", s.near_dup, [["loose", "Only near-identical copies"], ["normal", "Copies, resized or recompressed (recommended)"], ["strict", "Also heavily edited copies"]]),
      h("div", { class: "set-row" }, h("span", { class: "label" }, "Folders on this PC to check against"),
        folderList, h("div", { class: "set-inline" }, addIn, btn("plus", "Add folder", addF),
          S.st.can_pick_folder ? btn("folder", "Browse", async () => { try { const r = await api("/api/pick-folder", { body: {} }); if (r.path && !pc.includes(r.path)) { pc.push(r.path); drawFolders(); } } catch (e) { fail(e); } }) : null),
        h("p", { class: "help" }, `Images already in these folders are never downloaded again. ${ix.files ? fmt(ix.files) + " pictures checked so far." : ""}`),
        h("div", {}, btn("redo", "Check the folders again now", async () => { try { await api("/api/index/rescan", { body: {} }); toast("Checking your folders in the background."); } catch (e) { fail(e); } }))),
      h("div", { class: "set-row" }, clearBtn, h("p", { class: "help" }, "Removed images are never found again, and forgotten searches still count. This lets them come back. Your files are not touched."))),
    h("fieldset", { class: "set-group" }, h("legend", {}, "Searching"),
      h("div", { class: "set-row" }, h("span", { class: "label" }, "Sources that are on for a new search"),
        h("div", { class: "src-cols" }, S.st.sources.map((x) => h("label", { class: "check" }, h("input", { type: "checkbox", "data-src": x.key, checked: defSrc.has(x.key) }), x.label)))),
      chk("s_safe", "Safe search", s.safe, "Asks every source to leave out adult images."),
      text("s_workers", "Downloads at once", s.workers, "32 is a good number. More is faster on a fast line; a site that asks Loupe to slow down gets fewer at once.", { inputmode: "numeric" }),
      h("div", { class: "set-row" }, h("label", { class: "label", for: "s_blocked" }, "Never download from these sites"),
        h("textarea", { id: "s_blocked", spellcheck: "false" }, (s.blocked || []).join("\n")), h("p", { class: "help" }, "One site per line. Stock photo sites with watermarks are here by default.")),
      chk("s_tr", "Understand words in every language", s.translate, "The matching model only knows English. Loupe asks the free service MyMemory for the English words, once per search. Only the words are sent."),
      signRow,
      S.st.searxng === "absent" ? null : chk("s_searx", "Start SearXNG with Loupe when it is installed", s.start_searxng, "Adds about 100 more search engines.")),
    h("div", { class: "set-actions" }, h("button", { type: "submit", class: "btn primary" }, "Save settings"), h("span", { class: "muted small", id: "setMsg", role: "status" })));
  paintIcons(f);
  f.onsubmit = async (e) => {
    e.preventDefault();
    const patch = {
      out_dir: $("s_out").value.trim(), name_template: $("s_tpl").value.trim(), write_info: $("s_info").checked, near_dup: $("s_near").value,
      pc_folders: pc, safe: $("s_safe").checked, workers: parseInt($("s_workers").value, 10), blocked: $("s_blocked").value.split(/\s+/).filter(Boolean),
      lang: $("s_lang").value, updates: $("s_upd").checked, translate: $("s_tr").checked, signin: $("s_sign").value === "file" ? $("s_signFile").value.trim() : $("s_sign").value,
      start_searxng: $("s_searx") ? $("s_searx").checked : s.start_searxng, save_format: $("s_fmt").value, sources: [...f.querySelectorAll("[data-src]")].filter((c) => c.checked).map((c) => c.dataset.src),
    };
    if (!patch.name_template.includes("{n}")) { $("setMsg").textContent = tr("The file name must contain {n} so every file gets its own number."); $("s_tpl").setAttribute("aria-invalid", "true"); $("s_tpl").focus(); return; }
    if (!/^[a-zA-Z]:[\\/]|^\\\\/.test(patch.out_dir)) { $("setMsg").textContent = tr("Choose a full folder path, like C:\\Users\\you\\Pictures\\Loupe."); $("s_out").setAttribute("aria-invalid", "true"); $("s_out").focus(); return; }
    if (!(patch.workers >= 1 && patch.workers <= 64)) { $("setMsg").textContent = tr("Downloads at once must be a number from 1 to 64."); $("s_workers").focus(); return; }
    f.querySelectorAll("[aria-invalid]").forEach((x) => x.removeAttribute("aria-invalid"));
    try {
      const was = S.st.settings.lang || "";
      S.st.settings = await api("/api/settings", { body: patch });
      if (was !== S.st.settings.lang) { location.reload(); return; }
      comp.sources = null; saveComp(); updateToolLabels();
      $("setMsg").textContent = tr("Saved.");
    } catch (err) { $("setMsg").textContent = tr(err.message); }
  };
}

// ---------------------------------------------------------------- live events
function connect() {
  const es = new EventSource(u("/api/events"));
  es.addEventListener("run", (e) => {
    const d = JSON.parse(e.data);
    const rr = S.runs.find((x) => x.id === d.id);
    if (rr) { const changed = rr.state !== d.state || rr.saved !== d.saved; Object.assign(rr, { state: d.state, saved: d.saved, target: d.target }); if (changed) renderRail(); setTitle(); }
    else loadRuns();
    if (S.cur && S.cur.id === d.id) {
      const wasActive = activeState(S.cur.state);
      Object.assign(S.cur, d);
      renderRun();
      if (wasActive && !activeState(d.state)) {
        loadRuns();
        if (d.mode === "best" || S.images.length < d.saved) openRun(d.id);
      }
    }
  });
  es.addEventListener("image", (e) => {
    const d = JSON.parse(e.data);
    if (S.cur && S.cur.id === d.run_id && !S.byId.has(d.id)) {
      d._fresh = true;
      d.bytes = d.bytes || 0;
      S.images.push(d);
      if ((S.sort || "found") !== "found") S.images = sortImages(S.images);
      vSync();  // also when appended: the counter and Next must see the new image
      S.byId.set(d.id, d);
      $("gridEmpty").hidden = true;
      queueLayout();
    }
    const rr = S.runs.find((x) => x.id === d.run_id);
    if (rr && !rr.cover) { rr.cover = d.id; renderRail(); }
  });
  es.addEventListener("clip", (e) => { S.st.clip = JSON.parse(e.data); renderStatus(); });
  es.addEventListener("update", (e) => { S.st.update = JSON.parse(e.data); renderStatus(); });
  es.addEventListener("pcwords", (e) => {
    const was = S.st.pcwords?.status; S.st.pcwords = JSON.parse(e.data); renderStatus(); renderPcWords();
    if (was === "reading" && S.st.pcwords.status === "ready" && S.cur?.library && $("libQ").value.trim() && !S.sel.size && $("viewer").hidden) searchLibrary($("libQ").value);
  });
  es.addEventListener("index", (e) => { S.st.index = JSON.parse(e.data); renderStatus(); });
  es.addEventListener("searxng", (e) => { S.st.searxng = JSON.parse(e.data).status; if (S.st.searxng === "absent") S.st.sources = S.st.sources.filter((s) => s.key !== "searxng"); renderStatus(); updateToolLabels(); });
  es.onopen = () => { if (S.lostConn) { S.lostConn(); S.lostConn = null; loadRuns(); if (S.cur) openRun(S.cur.id); } };
  es.onerror = () => { if (!S.lostConn) S.lostConn = toast("Lost the connection to Loupe. Trying again...", { bad: true, ms: 600000 }); };
}

// ---------------------------------------------------------------- keyboard and paste
document.addEventListener("keydown", (e) => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName);
  if (!$("viewer").hidden) {
    if (e.key === "Escape") { e.preventDefault(); closeViewer(); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); $("vPrev").click(); }
    else if (e.key === "ArrowRight") { e.preventDefault(); $("vNext").click(); }
    else if (e.key === "Delete") { e.preventDefault(); viewerAction("remove"); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "c" && !String(getSelection())) { e.preventDefault(); viewerAction("copy", document.querySelector("[data-va=copy]")); }
    else if (e.key.toLowerCase() === "e" && !e.ctrlKey) viewerAction("example", document.querySelector("[data-va=example]"));
    else if (e.key.toLowerCase() === "o" && !e.ctrlKey) viewerAction("reveal");
    else if (e.key === "Tab") { // keep focus in the viewer
      const f = [...$("viewer").querySelectorAll("button:not([disabled]), a[href]")];
      const i = f.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
    }
    return;
  }
  if (e.key === "Escape") {
    if (openPop) { closePops(true); return; }
    if ($("rail").classList.contains("open")) { closeRail(); $("menuBtn").focus(); return; }
    if (S.sel.size) { S.sel.clear(); renderSel(); return; }
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "c" && !typing && S.sel.size && S.view === "run" && !String(getSelection())) { e.preventDefault(); copyFiles([...S.sel]); }
  if (e.key === "/" && !typing) { e.preventDefault(); $("q").focus(); $("q").select(); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && !typing && S.view === "run") { e.preventDefault(); S.images.forEach((i) => S.sel.add(i.id)); renderSel(); }
});
document.addEventListener("paste", (e) => {
  const items = [...(e.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (items.length) { e.preventDefault(); addRefFiles(items); return; }
  const tx = e.clipboardData?.getData("text") || "";
  const typing = /^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName);
  if (!typing && isPage(tx)) { e.preventDefault(); if (!$("tray").hidden) addRefUrl(tx.trim()); else pageDropped(tx); }
});
// An address that is pasted or dropped anywhere goes into the search box.
function pageDropped(tx) {
  if (S.view === "settings") return;
  if (isMulti()) $("multiBtn").click();
  $("q").value = tx.trim().replace(/\s+/g, " ");
  S.all = undefined;
  setErr(""); updateFindLabel(); $("findBtn").focus();
}
["dragover", "drop"].forEach((ev) => document.addEventListener(ev, (e) => {
  const types = e.dataTransfer ? [...e.dataTransfer.types] : [];
  if (types.includes("Files") || !types.includes("text/uri-list") || /^(INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
  e.preventDefault();
  if (ev === "drop") { const l = e.dataTransfer.getData("text/uri-list").split(/\r?\n/).find((x) => isPage(x)); if (l && !l.startsWith(location.origin)) pageDropped(l); }
}));
["dragover", "drop"].forEach((ev) => document.addEventListener(ev, (e) => {
  if (!e.dataTransfer || ![...e.dataTransfer.types].includes("Files")) return;
  e.preventDefault();
  if (ev === "drop") addRefFiles(e.dataTransfer.files);
}));

// ---------------------------------------------------------------- wire up
async function init() {
  trPage();
  paintIcons();
  $("menuBtn").innerHTML = svg("menu");
  $("vPrev").innerHTML = svg("left");
  $("vNext").innerHTML = svg("right");
  $("vClose").innerHTML = svg("x");
  try { S.st = await api("/api/state"); }
  catch (e) { document.body.replaceChildren(h("p", { class: "field-error" }, `Loupe could not load: ${e.message}`)); return; }
  S.runs = S.st.runs;
  renderRail(); renderStatus();
  $("count").value = comp.target;
  updateFindLabel(); updateToolLabels();
  $("tryChips").replaceChildren(...["brutalist concrete architecture", "film photography portraits", "cozy reading nook", "cyberpunk city night", "watercolor botanical"].map((t) =>
    h("button", { type: "button", class: "chip", onclick: () => { $("q").value = tr(t); updateFindLabel(); $("q").focus(); } }, t)));
  $("composer").addEventListener("submit", startRun);
  $("allBtn").addEventListener("click", () => { S.all = S.all === false ? undefined : false; updateFindLabel(); });
  $("firstRetry").addEventListener("click", retryModel);
  $("uncheckedBtn").addEventListener("click", () => act("unchecked"));
  $("libPc").addEventListener("change", async () => {
    try {
      S.st.settings = await api("/api/settings", { body: { pc_words: $("libPc").checked } });
      renderPcWords(); searchLibrary($("libQ").value);
    } catch (e) { $("libPc").checked = !$("libPc").checked; fail(e); }
  });
  $("count").addEventListener("input", () => { S.all = false; $("count").removeAttribute("aria-invalid"); setErr(""); updateFindLabel(); });
  document.querySelectorAll("[data-count]").forEach((c) => c.addEventListener("click", () => { S.all = false; $("count").value = c.dataset.count; $("count").removeAttribute("aria-invalid"); setErr(""); updateFindLabel(); }));
  document.querySelectorAll(".seg-b[data-mode]").forEach((b) => b.addEventListener("click", () => { comp.mode = b.dataset.mode; saveComp(); updateToolLabels(); }));
  $("sourcesBtn").addEventListener("click", () => togglePop("sourcesBtn", "sourcesPop", renderSources));
  $("filtersBtn").addEventListener("click", () => togglePop("filtersBtn", "filtersPop", renderFilters));
  $("exBtn").addEventListener("click", () => { if (!$("tray").hidden && S.previewFor === $("q").value.trim()) closeTray(); else loadPreview(); });
  $("refFiles").addEventListener("change", (e) => { addRefFiles(e.target.files); e.target.value = ""; });
  $("refUrlBtn").addEventListener("click", () => addRefUrl($("refUrl").value));
  $("refUrl").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); addRefUrl($("refUrl").value); } });
  $("q").addEventListener("input", () => { setErr(""); if (!isPage($("q").value)) S.all = undefined; updateFindLabel(); $("q").removeAttribute("aria-invalid"); });
  $("libBtn").addEventListener("click", () => openLibrary());
  let libTimer;
  $("libQ").addEventListener("input", () => { clearTimeout(libTimer); libTimer = setTimeout(() => searchLibrary($("libQ").value), 350); });
  $("libQ").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); clearTimeout(libTimer); searchLibrary($("libQ").value); } });
  $("sortSel").value = S.sort = localStorage.getItem("loupe.sort") || "found";
  $("sortSel").addEventListener("change", () => {
    S.sort = $("sortSel").value;
    localStorage.setItem("loupe.sort", S.sort);
    S.images = sortImages(S.images);
    vSync();
    layoutGrid();
  });
  $("multiBtn").addEventListener("click", () => {
    const on = $("qMulti").hidden;
    $("qMulti").hidden = !on;
    $("qWrap").hidden = on;
    $("multiBtn").setAttribute("aria-expanded", String(on));
    $("multiBtn").textContent = tr(on ? "One search" : "Several searches");
    $("qLabel").setAttribute("for", on ? "qMulti" : "q");
    if (on && !$("qMulti").value && $("q").value.trim()) $("qMulti").value = $("q").value.trim() + "\n";
    if (!on && multiLines().length) $("q").value = multiLines()[0];
    (on ? $("qMulti") : $("q")).focus();
    updateFindLabel();
  });
  $("qMulti").addEventListener("input", () => { setErr(""); $("qMulti").removeAttribute("aria-invalid"); updateFindLabel(); });
  $("qMulti").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); startRun(); } });
  $("newBtn").addEventListener("click", () => { S.cur = null; renderRail(); show("home"); $("q").value = ""; $("without").value = ""; S.refs = []; S.all = undefined; updateFindLabel(); renderChosen(); closeTray(); $("q").focus(); });
  $("settingsBtn").addEventListener("click", () => { renderSettings(); show("settings"); $("setH").focus?.(); });
  $("setClose").addEventListener("click", () => show(S.cur ? "run" : "home"));
  $("detailsBtn").addEventListener("click", () => { const d = $("details"); d.hidden = !d.hidden; $("detailsBtn").setAttribute("aria-expanded", String(!d.hidden)); });
  $("menuBtn").addEventListener("click", openRail);
  $("scrim").addEventListener("click", closeRail);
  renderChosen();
  connect();
  const live = S.runs.find((r) => activeState(r.state));
  if (live) openRun(live.id);
  else { show("home"); $("q").focus(); }
}
init();
