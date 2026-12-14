"use strict";
// eq_datamine's page. Plain JS, no build step. State lives in the URL hash so
// a recording setup can be reloaded exactly: #game=...&view=...&old=...&new=...

const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Number(n).toLocaleString();

const state = { games: [], game: null, view: "reveal", old: null, new: null, label: null,
                diff: null, slides: [], slide: 0 };

const SECTIONS = [
  ["spells", "Spells"], ["aa", "AAs"], ["achievements", "Achievements"], ["factions", "Factions"],
  ["zones", "Zones"], ["strings", "Game strings"], ["eqstr", "Client messages"], ["files", "Files"],
];
const NOUN = { spells: "spell", aa: "AA", achievements: "achievement", factions: "faction" };
const KIND = { spells: "spell", aa: "aa", achievements: "achievement", factions: "faction" };
const WHAT = { added: ["+", "added", "New"], changed: ["~", "changed", "Changed"], removed: ["−", "removed", "Removed"] };

// ------------------------------------------------------------------ util

async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json().catch(() => ({ error: r.statusText }));
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

function readHash() {
  const h = new URLSearchParams(location.hash.slice(1));
  for (const k of ["game", "view", "old", "new", "label"]) if (h.get(k)) state[k] = h.get(k);
  if (h.get("slide")) state.pendingSlide = Math.max(0, parseInt(h.get("slide"), 10) - 1);
  if (h.get("green")) document.body.classList.add("green");
}
function writeHash() {
  const h = new URLSearchParams();
  for (const k of ["game", "view", "old", "new", "label"]) if (state[k]) h.set(k, state[k]);
  if (state.slides.length) h.set("slide", state.slide + 1);
  if (document.body.classList.contains("green")) h.set("green", 1);
  history.replaceState(null, "", "#" + h.toString());
}

function game() { return state.games.find((g) => g.id === state.game); }
function labels() { return game().labels.map((l) => l.label); }

function labelText(label) {
  const m = /^(\d{4})-(\d\d)-(\d\d)-?(.*)$/.exec(label || "");
  if (!m) return label;
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  const day = d.toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric", timeZone: "UTC" });
  // "post-patch" is the usual case and says nothing; a hotfix or second patch does.
  const rest = m[4].replace(/^post-patch$/, "").replace(/-/g, " ").trim();
  return rest ? `${day} · ${rest}` : day;
}

function mark(what, n) {
  const [g, w] = WHAT[what];
  return `<span class="mark ${what}"><i>${g}</i>${n === undefined ? w : `${fmt(n)} ${w}`}</span>`;
}

function spellIcon(icon, big) {
  const g = game();
  if (icon == null || icon < 0 || !g.icons.spells) return `<div class="icon none${big ? " big" : ""}"></div>`;
  const sheet = Math.floor(icon / 36) + 1, slot = icon % 36;
  const x = -(slot % 6) * 40, y = -Math.floor(slot / 6) * 40;
  const url = `/icons/${g.id}/spells/spells/${String(sheet).padStart(2, "0")}.png`;
  return `<div class="icon${big ? " big" : ""}" style="background-image:url('${url}');background-position:${x}px ${y}px"></div>`;
}

function itemIcon(icon) {
  const g = game();
  if (icon == null || icon < 500 || !g.icons.items) return `<div class="icon none"></div>`;
  const idx = icon - 500, sheet = Math.floor(idx / 36) + 1, slot = idx % 36;
  // Item sheets fill top to bottom (Vertical=true in the client's own XML).
  const x = -Math.floor(slot / 6) * 40, y = -(slot % 6) * 40;
  const url = `/icons/${g.id}/items/${String(sheet).padStart(3, "0")}.png`;
  return `<div class="icon" style="background-image:url('${url}');background-position:${x}px ${y}px"></div>`;
}

// ----------------------------------------------------------------- cards

function valueText(v) {
  if (v === null || v === undefined) return "—";
  if (Array.isArray(v)) return v.length ? v.map(valueText).join(", ") : "none";
  if (typeof v === "object") return Object.entries(v).map(([k, x]) => `${k} ${valueText(x)}`).join(", ");
  return String(v);
}

function changesHtml(changes) {
  if (!changes || !changes.length) return "";
  return `<div class="changes">${changes.map((c) => {
    if (c.said && c.said.length) {
      return `<div class="chg"><div class="f">${esc(c.field)}</div><ul>${c.said.map((s) => `<li>${esc(s)}</li>`).join("")}</ul></div>`;
    }
    if (c.field === "description" || (typeof c.old === "string" && String(c.old).length > 40)) {
      return `<div class="chg"><div class="f">${esc(c.field)}</div><div class="old">${esc(c.old)}</div><div class="new">${esc(c.new)}</div></div>`;
    }
    return `<div class="chg"><div class="f">${esc(c.field)}</div><span class="old">${esc(valueText(c.old))}</span><span class="arrow">→</span><span class="new">${esc(valueText(c.new))}</span></div>`;
  }).join("")}</div>`;
}

function classChips(classes) {
  const e = Object.entries(classes || {});
  if (!e.length) return "";
  return `<div class="classes">${e.map(([c, l]) => `<span class="chip">${esc(c)} ${l}</span>`).join("")}</div>`;
}

function card(kind, x, what, label) {
  const cls = what ? ` ${what}` : "";
  const data = `data-kind="${kind}" data-id="${x.id}" data-label="${esc(label || "")}"`;
  const tag = what ? `<span class="tag">${mark(what)}</span>` : "";
  if (kind === "spell") {
    return `<div class="card${cls}" ${data}>${tag}
      <div class="head">${spellIcon(x.icon)}<div><div class="name">${esc(x.name)}</div>
      <div class="meta">${esc(x.summary || "")}</div></div></div>
      ${classChips(x.classes)}
      ${x.text ? `<p class="text">${esc(x.text)}</p>` : x.effects?.length ? `<ul class="eff">${x.effects.slice(0, 6).map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""}
      ${changesHtml(x.changes)}
      <div class="id">#${x.id}${x.expansion ? ` · ${esc(x.expansion)}` : ""}</div></div>`;
  }
  if (kind === "achievement") {
    return `<div class="card${cls}" ${data}>${tag}
      <div class="name">${esc(x.name)}</div>
      <div class="meta">${esc(x.category || "")}${x.points ? ` · ${x.points} points` : ""}</div>
      ${x.text ? `<p class="text">${esc(x.text)}</p>` : ""}
      ${changesHtml(x.changes)}<div class="id">#${x.id}</div></div>`;
  }
  if (kind === "aa") {
    return `<div class="card${cls}" ${data}>${tag}
      <div class="name">${esc(x.name)}</div>
      <div class="meta">${x.ranks} rank${x.ranks === 1 ? "" : "s"}</div>
      ${x.text ? `<p class="text">${esc(x.text)}</p>` : ""}
      ${changesHtml(x.changes)}<div class="id">#${x.id}</div></div>`;
  }
  if (kind === "faction") {
    return `<div class="card${cls}" ${data}>${tag}
      <div class="name">${esc(x.name)}</div>
      <div class="meta">${esc(x.category || "")} · standing ${esc(x.text || "")}</div>
      ${changesHtml(x.changes)}<div class="id">#${x.id}</div></div>`;
  }
  return `<div class="card${cls}" ${data}>${tag}<div class="name">${esc(x.name)}</div><div class="id">#${x.id}</div></div>`;
}

// ---------------------------------------------------------------- reveal

function counts(d, key) { return d.counts[key]; }

async function showReveal() {
  const main = $("#main");
  const ls = labels();
  if (ls.length < 2) { main.innerHTML = `<div class="panel">This game needs two snapshots to compare. Run <code>./datamine snapshot ${esc(game().short.toLowerCase())}</code>.</div>`; return; }
  if (!ls.includes(state.new)) state.new = ls[ls.length - 1];
  if (!ls.includes(state.old) || ls.indexOf(state.old) >= ls.indexOf(state.new)) state.old = ls[ls.indexOf(state.new) - 1];
  writeHash();
  const built = Object.fromEntries(game().labels.map((l) => [l.label, l.built]));
  const slow = !(built[state.old] && built[state.new]);
  main.innerHTML = `<div class="loading">${slow ? "Reading the snapshots — the first time takes about a minute" : "Comparing"}</div>`;
  let d;
  try {
    d = await api(`/api/diff?game=${state.game}&old=${encodeURIComponent(state.old)}&new=${encodeURIComponent(state.new)}`);
  } catch (e) { main.innerHTML = `<div class="error">${esc(e.message)}</div>`; return; }
  if (slow) { game().labels.forEach((l) => { if (l.label === state.old || l.label === state.new) l.built = true; }); }
  state.diff = d;
  const opts = (sel) => ls.map((l) => `<option ${l === sel ? "selected" : ""}>${esc(l)}</option>`).join("");
  let html = `<h1 class="title">${esc(game().name)} · ${esc(labelText(state.new))}
      <small>${d.notes?.name ? esc(d.notes.name) : "What the client files say changed"}</small></h1>
    <div class="compare"><span>Compare</span><select id="old">${opts(state.old)}</select><span>→</span>
      <select id="new">${opts(state.new)}</select>
      <button class="btn" id="prev">◀ Earlier patch</button><button class="btn" id="next">Later patch ▶</button>
      <button class="btn primary" id="present" title="One card at a time, arrow keys to step (P)">Present ▶</button></div>`;
  html += `<div class="tiles">${SECTIONS.map(([k, name]) => {
    const c = counts(d, k);
    if (c === null) return `<div class="tile dim" data-go="${k}"><div class="label">${name}</div><div class="value">not compared</div></div>`;
    const [a, ch, r] = c;
    const parts = [["added", a], ["changed", ch], ["removed", r]].filter(([, n]) => n).map(([w, n]) => mark(w, n));
    return `<div class="tile${a + ch + r ? "" : " zero"}" data-go="${k}"><div class="label">${name}</div><div class="value">${fmt(a + ch + r)}</div>
      <div class="split">${parts.join("") || "no change"}</div></div>`;
  }).join("")}</div>`;
  if (d.notes?.notes) {
    html += `<details class="panel notes"><summary>Patch notes${d.notes.name ? ` — ${esc(d.notes.name)}` : ""}</summary><pre>${esc(d.notes.notes)}</pre></details>`;
  }
  html += mediaHtml(d.media, state.new, true);
  for (const [k, name] of SECTIONS) html += sectionHtml(d, k, name);
  main.innerHTML = html;
  $("#old").onchange = (e) => { state.old = e.target.value; showReveal(); };
  $("#new").onchange = (e) => { state.new = e.target.value; state.old = null; showReveal(); };
  $("#prev").onclick = () => step(-1);
  $("#next").onclick = () => step(1);
  $("#present").onclick = startPresent;
  main.querySelectorAll("[data-go]").forEach((t) => t.onclick = () => document.getElementById("sec-" + t.dataset.go)?.scrollIntoView({ behavior: "smooth" }));
  main.querySelectorAll("[data-more]").forEach((b) => b.onclick = () => {
    const [k, what] = b.dataset.more.split(":");
    const list = d.sections[k][what];
    const label = what === "removed" ? state.old : state.new;
    b.previousElementSibling.innerHTML = list.map((x) => card(KIND[k], x, what, label)).join("");
    b.remove();
  });
  bindCards(main);
  if (state.pendingSlide != null) { const n = state.pendingSlide; state.pendingSlide = null; startPresent(n); }
}

function step(dir) {
  const ls = labels();
  const i = ls.indexOf(state.new) + dir;
  if (i < 1 || i >= ls.length) return;
  state.new = ls[i]; state.old = ls[i - 1];
  showReveal();
}

const SHOW = 60;

function sectionHtml(d, k, name) {
  const s = d.sections[k];
  let h = `<section class="sec" id="sec-${k}"><h2>${name}`;
  if (s.status !== "compared") return h + ` <span class="hint">not compared — ${esc(s.note)}</span></h2></section>`;
  const c = counts(d, k);
  if (c[0] + c[1] + c[2] === 0 && !(s.moved || []).length) return h + ` <span class="hint">no change</span></h2></section>`;
  h += `</h2>`;
  if (KIND[k]) {
    for (const m of s.moved || []) {
      h += `<p class="panel">${mark("changed")} ${esc(m.what || "Category")} renamed: <span class="chg"><span class="old">${esc(m.old)}</span><span class="arrow">→</span><span class="new">${esc(m.new)}</span></span> <span class="hint">· ${fmt(m.count)} ${k === "spells" ? "spells" : "achievements"} moved with it</span></p>`;
    }
    for (const what of ["added", "changed", "removed"]) {
      const list = s[what];
      if (!list.length) continue;
      const label = what === "removed" ? state.old : state.new;
      h += `<h3 class="sub">${mark(what, list.length)}</h3><div class="grid">${list.slice(0, SHOW).map((x) => card(KIND[k], x, what, label)).join("")}</div>`;
      if (list.length > SHOW) h += `<button class="btn more" data-more="${k}:${what}">Show all ${fmt(list.length)}</button>`;
    }
  } else if (k === "zones") {
    h += `<table class="rows"><tr><th></th><th>Zone</th><th>Id</th><th>Was</th></tr>${["added", "changed", "removed"].flatMap((w) =>
      s[w].map((z) => `<tr><td>${mark(w)}</td><td>${esc(z.name)}</td><td class="num">${z.id}</td><td>${esc(z.changes?.[0]?.old || "")}</td></tr>`)).join("")}</table>`;
  } else if (k === "strings") {
    h += `<div class="kinds">${s.kinds.map((kd) => `<div class="panel kind"><h4>${esc(kd.kind.replace(/_/g, " "))} <span class="hint">type ${kd.type}</span></h4>
      <div class="split hint">${mark("added", kd.added)} ${mark("changed", kd.changed)} ${mark("removed", kd.removed)}</div>
      <table class="rows">${kd.examples.map((x) => `<tr><td>${mark(x.change)}</td><td class="num">${x.id}</td><td>${x.change === "changed" ? `<div class="chg"><span class="old">${esc(x.old)}</span><br><span class="new">${esc(x.new)}</span></div>` : esc(x.new ?? x.old)}</td></tr>`).join("")}</table></div>`).join("")}</div>`;
  } else if (k === "eqstr") {
    h += `<table class="rows">${s.added.map((x) => `<tr><td>${mark("added")}</td><td class="num">${x.id}</td><td>${esc(x.text)}</td></tr>`).join("")}
      ${s.changed.map((x) => `<tr><td>${mark("changed")}</td><td class="num">${x.id}</td><td><div class="chg"><span class="old">${esc(x.old)}</span><br><span class="new">${esc(x.new)}</span></div></td></tr>`).join("")}
      ${s.removed.map((x) => `<tr><td>${mark("removed")}</td><td class="num">${x.id}</td><td>${esc(x.text)}</td></tr>`).join("")}</table>`;
  } else if (k === "files") {
    const rows = ["added", "changed", "removed"].flatMap((w) => s[w].map((f) => `<tr><td>${mark(w)}</td><td>${esc(f.path)}</td>
      <td class="num">${f.old_size != null && f.old_size !== f.size ? `${fmt(f.old_size)} → ` : ""}${f.size != null ? fmt(f.size) + " bytes" : ""}</td></tr>`));
    h += `<table class="rows"><tr><th></th><th>File</th><th>Size</th></tr>${rows.join("")}</table>`;
    const extra = [];
    if (s.local.length) extra.push(`${s.local.length} file${s.local.length === 1 ? "" : "s"} the client or player wrote (settings, logs, UI layouts) left out`);
    if (s.client_mirror_folded) extra.push(`${fmt(s.client_mirror_folded)} identical copies under client/ folded in`);
    if (extra.length) h += `<p class="hint">${extra.join(" · ")}</p>`;
  }
  return h + `</section>`;
}

function mediaHtml(m, label, inReveal) {
  if (!m) return "";
  let h = "";
  const base = `/media/${state.game}/${encodeURIComponent(label)}/`;
  for (const g of m.groups || []) {
    h += `<h3 class="sub">${esc(g.title)}</h3><div class="gallery${g.wide ? " wide" : ""}">${g.items.map((it) =>
      `<div class="shot"><img loading="lazy" src="${base}${encodeURIComponent(it.file)}" alt=""><div class="cap"><b>${esc(it.title)}</b><span class="hint">${esc(it.note || "")}</span></div></div>`).join("")}</div>`;
  }
  const imgs = m.images;
  if (imgs) {
    const icons = [], pics = [];
    for (const x of [...(imgs.loose || []), ...(imgs.textures || [])]) {
      if (x.icons) x.icons.cells.forEach((c) => icons.push({ ...c, family: x.icons.family }));
      else pics.push(x);
    }
    if (icons.length) {
      h += `<h3 class="sub">Icons</h3><div class="iconwall">${icons.map((c) => `<div class="cell">
        <img src="${base}${encodeURIComponent(c.after || c.before)}" width="48" height="48" alt="">${c.what === "changed" && c.before ? `<img src="${base}${encodeURIComponent(c.before)}" width="24" height="24" alt="" title="before">` : ""}
        <span>${mark(c.what)}</span><span>${esc(c.family)} ${c.icon}</span></div>`).join("")}</div>`;
    }
    if (pics.length) {
      h += `<h3 class="sub">Images and textures</h3><div class="gallery">${pics.slice(0, inReveal ? 48 : 400).map((x) => `<div class="shot"><div class="ba">
        <figure>${x.before ? `<img loading="lazy" src="${base}${encodeURIComponent(x.before)}" alt=""><figcaption>before</figcaption>` : ""}</figure>
        <figure>${x.after ? `<img loading="lazy" src="${base}${encodeURIComponent(x.after)}" alt=""><figcaption>after</figcaption>` : ""}</figure></div>
        <div class="cap">${mark(x.what)} <b>${esc(x.name || (x.paths || [])[0] || "")}</b><span class="hint">${esc(x.archive || (x.paths || []).slice(1).join(", "))}</span></div></div>`).join("")}</div>`;
    }
  }
  if (m.zones?.zones?.length) {
    h += `<h3 class="sub">Zone objects</h3><table class="rows"><tr><th></th><th>Zone</th><th>Objects placed</th></tr>${m.zones.zones.map((z) =>
      `<tr><td>${mark(z.what === "added" ? "added" : z.what === "removed" ? "removed" : "changed")}</td><td>${esc(z.zone)}</td><td class="num">${z.before ?? "—"} → ${z.after ?? "—"}</td></tr>`).join("")}</table>`;
  }
  if (!h) return "";
  return inReveal ? `<section class="sec" id="sec-art"><h2>Art</h2>${h}</section>` : h;
}

// ---------------------------------------------------------- presentation

function startPresent(at = 0) {
  const d = state.diff;
  const slides = [];
  for (const [k] of SECTIONS) {
    const s = d.sections[k];
    if (!KIND[k] || s.status !== "compared") continue;
    for (const what of ["added", "changed", "removed"]) {
      for (const x of s[what]) slides.push({ kind: KIND[k], x, what, kicker: `${WHAT[what][2]} ${NOUN[k]}` });
    }
  }
  if (!slides.length) return;
  state.slides = slides; state.slide = Math.min(at, slides.length - 1);
  renderSlide();
}

function renderSlide() {
  const s = state.slides[state.slide];
  $("#overlay").innerHTML = `<div class="present"><div class="stage"><div class="kicker">${esc(s.kicker)}</div>${card(s.kind, s.x, s.what)}</div>
    <div class="count">${state.slide + 1} / ${state.slides.length}</div>
    <div class="help" id="phelp">← → step · G green screen · Esc close</div></div>`;
  setTimeout(() => $("#phelp")?.classList.add("gone"), 2500);
  writeHash();
}

function closeOverlay() { const was = state.slides.length; $("#overlay").innerHTML = ""; state.slides = []; if (was) writeHash(); }

// ---------------------------------------------------------------- detail

async function openDetail(kind, id, label) {
  if (!["spell", "aa", "achievement", "faction"].includes(kind)) return;
  label = label || state.label || state.new || labels().at(-1);
  $("#overlay").innerHTML = `<div class="modal"><div class="box"><div class="loading">Loading</div></div></div>`;
  let x;
  try { x = await api(`/api/detail?game=${state.game}&label=${encodeURIComponent(label)}&kind=${kind}&id=${id}`); }
  catch (e) { $(".modal .box").innerHTML = `<div class="error">${esc(e.message)}</div>`; return; }
  let h = `<button class="btn close">✕</button>`;
  if (kind === "spell") {
    h += `<div class="card" style="cursor:default;border:0;padding:0"><div class="head">${spellIcon(x.icon, true)}<div><div class="name" style="font-size:1.6rem">${esc(x.name)}</div><div class="meta">#${x.id} · ${esc(x.expansion || "")} · ${esc(labelText(label))}</div></div></div>${classChips(x.classes)}</div>`;
    if (x.text) h += `<p class="text" style="font-size:1.1rem">${esc(x.text)}</p>`;
    h += `<div class="facts">${Object.entries(x.fields).map(([k, v]) => `<div><b>${esc(k)}</b>${esc(v)}</div>`).join("")}</div>`;
    if (x.effects.length) h += `<h3 class="sub">Effects</h3><ul class="eff">${x.effects.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>`;
    const msgs = Object.entries(x.messages || {});
    if (msgs.length) h += `<h3 class="sub">Messages</h3><table class="rows">${msgs.map(([k, v]) => `<tr><td class="num">${esc(k.replace(/_/g, " "))}</td><td>${esc(v)}</td></tr>`).join("")}</table>`;
    if (x.reagents?.length) h += `<h3 class="sub">Reagents</h3><p>${x.reagents.map((r) => `item ${r.item_id} × ${r.count}${r.consumed === false ? " (not consumed)" : ""}`).join(", ")}</p>`;
  } else if (kind === "aa") {
    h += `<div class="name" style="font-size:1.6rem;font-weight:700">${esc(x.name)}</div><div class="meta hint">#${x.id} · ${x.ranks} ranks</div>
      <table class="rows">${x.all_ranks.map((r, i) => `<tr><td class="num">Rank ${i + 1}</td><td>${esc(r)}</td></tr>`).join("")}</table>`;
  } else if (kind === "achievement") {
    h += `<div class="name" style="font-size:1.6rem;font-weight:700">${esc(x.name)}</div><div class="meta hint">${esc(x.category)} · ${x.points ?? 0} points · #${x.id}</div>
      <p>${esc(x.text)}</p>${x.components.length ? `<ul class="eff">${x.components.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ""}`;
  } else {
    h += `<div class="name" style="font-size:1.6rem;font-weight:700">${esc(x.name)}</div><div class="meta hint">${esc(x.category)} · #${x.id}</div>
      <p>Standing ${esc(x.text)}</p>${(x.raw.starting || []).length ? `<h3 class="sub">Starting standing</h3><table class="rows">${x.raw.starting.map((s) =>
        `<tr><td>${esc(s.who)}</td><td class="hint">${esc(s.kind)}</td><td class="num">${s.adjust > 0 ? "+" : ""}${s.adjust}</td></tr>`).join("")}</table>` : ""}`;
  }
  h += `<details style="margin-top:1rem"><summary class="hint">Raw record</summary><pre class="raw">${esc(JSON.stringify(x.raw, null, 1))}</pre></details>`;
  $(".modal .box").innerHTML = h;
  $(".modal .close").onclick = closeOverlay;
  $(".modal").onclick = (e) => { if (e.target.classList.contains("modal")) closeOverlay(); };
}

function bindCards(root) {
  root.querySelectorAll(".card[data-kind]").forEach((c) => c.onclick = () => openDetail(c.dataset.kind, c.dataset.id, c.dataset.label));
}

// ---------------------------------------------------------------- browse

let searchTimer = null;
async function showBrowse() {
  const ls = labels();
  if (!ls.length) { $("#main").innerHTML = `<div class="panel">No snapshots yet.</div>`; return; }
  if (!ls.includes(state.label)) state.label = ls[ls.length - 1];
  writeHash();
  const kinds = [["", "Everything"], ["spell", "Spells"], ["aa", "AAs"], ["achievement", "Achievements"], ["faction", "Factions"], ["zone", "Zones"]];
  $("#main").innerHTML = `<h1 class="title">${esc(game().name)} <small>Client data as of ${esc(labelText(state.label))}</small></h1>
    <div class="searchbar"><input type="search" id="q" placeholder="Search names, or an id" autofocus>
      <select id="kind">${kinds.map(([k, n]) => `<option value="${k}">${n}</option>`).join("")}</select>
      <label class="hint"><input type="checkbox" id="body"> also descriptions</label>
      <select id="label">${ls.map((l) => `<option ${l === state.label ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div>
    <div id="results" class="grid"></div>`;
  const run = async () => {
    const q = $("#q").value.trim();
    if (!q) { $("#results").innerHTML = ""; return; }
    $("#results").innerHTML = `<div class="loading">Searching</div>`;
    try {
      const rows = await api(`/api/search?game=${state.game}&label=${encodeURIComponent(state.label)}&q=${encodeURIComponent(q)}&kind=${$("#kind").value}${$("#body").checked ? "&body=1" : ""}`);
      $("#results").innerHTML = rows.length ? rows.map((x) => card(x.kind, x, null, state.label)).join("") : `<p class="hint">Nothing matches.</p>`;
      bindCards($("#results"));
    } catch (e) { $("#results").innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  };
  $("#q").oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(run, 220); };
  $("#kind").onchange = run; $("#body").onchange = run;
  $("#label").onchange = (e) => { state.label = e.target.value; writeHash(); run(); };
}

// ------------------------------------------------------------------- art

let artTab = "media";
async function showArt() {
  const g = game();
  const withMedia = g.labels.filter((l) => l.media).map((l) => l.label);
  $("#main").innerHTML = `<h1 class="title">${esc(g.name)} <small>Art and models from the client</small></h1>
    <div class="compare"><div class="seg" id="arttabs">
      <button data-t="media">Patch art</button><button data-t="icons">Icons</button><button data-t="render">Render a model</button></div></div>
    <div id="art"></div>`;
  document.querySelectorAll("#arttabs button").forEach((b) => {
    b.classList.toggle("on", b.dataset.t === artTab);
    b.onclick = () => { artTab = b.dataset.t; showArt(); };
  });
  const el = $("#art");
  if (artTab === "media") {
    if (!withMedia.length) { el.innerHTML = `<p class="hint">No patch art yet. After a patch: <code>./datamine art ${esc(g.short.toLowerCase())}</code></p>`; return; }
    const label = withMedia.includes(state.label) ? state.label : withMedia.at(-1);
    el.innerHTML = `<div class="sheetnav"><select id="ml">${withMedia.map((l) => `<option ${l === label ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></div><div id="mbody"><div class="loading">Loading</div></div>`;
    $("#ml").onchange = (e) => { state.label = e.target.value; writeHash(); showArt(); };
    const d = await api(`/api/diff?game=${g.id}&old=${encodeURIComponent(labels()[labels().indexOf(label) - 1] || label)}&new=${encodeURIComponent(label)}`).catch(() => null);
    $("#mbody").innerHTML = d ? (mediaHtml(d.media, label, false) || `<p class="hint">Nothing drawn for this patch.</p>`) : `<p class="hint">Could not load.</p>`;
  } else if (artTab === "icons") {
    iconsTab(el);
  } else {
    renderTab(el);
  }
}

let iconFamily = "spells", iconSheet = 1;
function iconsTab(el) {
  const g = game();
  const info = g.icons;
  if (!info.spells && !info.items) { el.innerHTML = `<p class="hint">No icons yet: <code>./datamine icons ${esc(g.short.toLowerCase())}</code></p>`; return; }
  const sheets = iconFamily === "items" ? info.items?.sheets || 0 : info.spells?.families?.[iconFamily]?.sheets || 0;
  iconSheet = Math.min(Math.max(1, iconSheet), Math.max(1, sheets));
  const cells = [];
  for (let s = 0; s < 36; s++) {
    let n, html;
    if (iconFamily === "items") { n = 500 + (iconSheet - 1) * 36 + s; html = itemIcon(n); }
    else if (iconFamily === "spells") { n = (iconSheet - 1) * 36 + s; html = spellIcon(n); }
    else {
      n = (iconSheet - 1) * 36 + s;
      const url = `/icons/${g.id}/spells/gems/${String(iconSheet).padStart(2, "0")}.png`;
      html = `<div class="icon" style="background-image:url('${url}');background-position:${-(s % 6) * 40}px ${-Math.floor(s / 6) * 40}px"></div>`;
    }
    cells.push(`<div class="cell">${html.replace('class="icon', 'style="transform:scale(1.25)" class="icon')}<span>${n}</span></div>`);
  }
  el.innerHTML = `<div class="sheetnav"><div class="seg" id="fam">${["spells", "gems", "items"].map((f) => `<button data-f="${f}" class="${f === iconFamily ? "on" : ""}">${f}</button>`).join("")}</div>
    <button class="btn" id="sp">◀</button><span>Sheet ${iconSheet} of ${sheets}</span><button class="btn" id="sn">▶</button></div>
    <div class="iconwall" style="gap:14px">${cells.join("")}</div>`;
  el.querySelectorAll("#fam button").forEach((b) => b.onclick = () => { iconFamily = b.dataset.f; iconSheet = 1; iconsTab(el); });
  $("#sp").onclick = () => { iconSheet--; iconsTab(el); };
  $("#sn").onclick = () => { iconSheet++; iconsTab(el); };
}

function renderTab(el) {
  const g = game();
  if (!g.install) { el.innerHTML = `<p class="hint">No install configured for ${esc(g.name)} in datamine.json.</p>`; return; }
  el.innerHTML = `<div class="searchbar"><input type="search" id="aq" placeholder="Archive name, e.g. gol_chr or nektropos">
    <label class="hint"><input type="checkbox" id="tt"> turntable</label><label class="hint"><input type="checkbox" id="zn"> zone view</label></div>
    <div class="grid" id="alist" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr))"></div><div id="rout" style="margin-top:1.4rem"></div>`;
  const list = async () => {
    const names = await api(`/api/archives?game=${g.id}&q=${encodeURIComponent($("#aq").value)}`);
    $("#alist").innerHTML = names.slice(0, 120).map((n) => `<button class="btn" data-a="${esc(n)}">${esc(n)}</button>`).join("");
    $("#alist").querySelectorAll("[data-a]").forEach((b) => b.onclick = () => draw(b.dataset.a));
  };
  const draw = async (a) => {
    $("#rout").innerHTML = `<div class="loading">Drawing ${esc(a)}</div>`;
    try {
      const r = await api("/api/render", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ game: g.id, archive: a, turntable: $("#tt").checked, zone: $("#zn").checked }) });
      $("#rout").innerHTML = r.files.length ? `<h3 class="sub">${esc(a)}</h3><div class="gallery">${r.files.map((f) => f.endsWith(".mp4")
        ? `<div class="shot"><video src="${f}" controls loop autoplay muted style="width:100%"></video></div>`
        : `<div class="shot"><img src="${f}?t=${Date.now()}" alt=""><div class="cap hint">${esc(f.split("/").pop())}</div></div>`).join("")}</div>`
        : `<p class="hint">Nothing drawable in ${esc(a)}.</p>`;
    } catch (e) { $("#rout").innerHTML = `<div class="error">${esc(e.message)}</div>`; }
  };
  $("#aq").oninput = () => { clearTimeout(searchTimer); searchTimer = setTimeout(list, 200); };
  list();
}

// ------------------------------------------------------------------ shell

function render() {
  document.querySelectorAll("#games button").forEach((b) => b.classList.toggle("on", b.dataset.game === state.game));
  document.querySelectorAll("#views button").forEach((b) => b.classList.toggle("on", b.dataset.view === state.view));
  writeHash();
  closeOverlay();
  if (state.view === "browse") showBrowse();
  else if (state.view === "art") showArt();
  else showReveal();
}

function setScale(v) {
  document.documentElement.style.setProperty("--scale", v);
  localStorage.setItem("dm-scale", v);
  $("#scale").value = v;
}

async function init() {
  readHash();
  try { state.games = await api("/api/games"); }
  catch (e) { $("#main").innerHTML = `<div class="error">${esc(e.message)}</div>`; return; }
  if (!state.games.some((g) => g.id === state.game)) state.game = state.games[0].id;
  $("#games").innerHTML = state.games.map((g) => `<button data-game="${g.id}">${esc(g.short)}</button>`).join("");
  $("#games").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; state.game = b.dataset.game; state.old = state.new = state.label = null; render(); };
  $("#views").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; state.view = b.dataset.view; render(); };
  setScale(localStorage.getItem("dm-scale") || "1");
  $("#scale").onchange = (e) => setScale(e.target.value);
  $("#green").onclick = () => { document.body.classList.toggle("green"); writeHash(); };
  $("#hidebar").onclick = () => $("#bar").classList.add("hidden");
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, textarea")) return;
    if (state.slides.length) {
      if (["ArrowRight", " ", "PageDown"].includes(e.key)) { e.preventDefault(); state.slide = Math.min(state.slide + 1, state.slides.length - 1); renderSlide(); }
      else if (["ArrowLeft", "PageUp"].includes(e.key)) { e.preventDefault(); state.slide = Math.max(state.slide - 1, 0); renderSlide(); }
      else if (e.key === "Home") { state.slide = 0; renderSlide(); }
      else if (e.key === "End") { state.slide = state.slides.length - 1; renderSlide(); }
    }
    if (e.key === "Escape") { if ($("#bar").classList.contains("hidden") && !$("#overlay").innerHTML) $("#bar").classList.remove("hidden"); closeOverlay(); }
    else if (e.key === "g" || e.key === "G") { document.body.classList.toggle("green"); writeHash(); }
    else if (e.key === "h" || e.key === "H") $("#bar").classList.toggle("hidden");
    else if ((e.key === "p" || e.key === "P") && state.view === "reveal" && state.diff && !state.slides.length) startPresent();
  });
  render();
}

init();
