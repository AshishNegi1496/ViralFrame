"use strict";
/* ViralFrame web app. Sections: core · components · pages · boot. All data comes from the existing /api/* endpoints. */
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const store = {
  get token() { return localStorage.getItem("token"); }, set token(v) { v ? localStorage.setItem("token", v) : localStorage.removeItem("token"); },
  get sel() { try { return JSON.parse(localStorage.getItem("sel") || "[]"); } catch { return []; } }, set sel(v) { localStorage.setItem("sel", JSON.stringify(v)); },
  get last() { return localStorage.getItem("lastJob") || ""; }, set last(v) { localStorage.setItem("lastJob", v); },
};
let cleanup = null;

/* ---------- icons (Lucide, inlined: no dependency, works offline) ---------- */
const ICONS = {
  dashboard: '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  image: '<rect width="18" height="18" x="3" y="3" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21"/>',
  sparkles: '<path d="M9.937 15.5A2 2 0 0 0 8.5 14.063l-6.135-1.582a.5.5 0 0 1 0-.962L8.5 9.936A2 2 0 0 0 9.937 8.5l1.582-6.135a.5.5 0 0 1 .963 0L14.063 8.5A2 2 0 0 0 15.5 9.937l6.135 1.581a.5.5 0 0 1 0 .964L15.5 14.063a2 2 0 0 0-1.437 1.437l-1.582 6.135a.5.5 0 0 1-.963 0z"/>',
  folder: '<path d="M20 20a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-7.9a2 2 0 0 1-1.69-.9L9.6 3.9A2 2 0 0 0 7.93 3H4a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2Z"/>',
  activity: '<path d="M22 12h-2.48a2 2 0 0 0-1.93 1.46l-2.35 8.36a.25.25 0 0 1-.48 0L9.24 2.18a.25.25 0 0 0-.48 0l-2.35 8.36A2 2 0 0 1 4.49 12H2"/>',
  settings: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" x2="12" y1="3" y2="15"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" x2="12" y1="15" y2="3"/>',
  refresh: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/><path d="M21 3v5h-5"/><path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/><path d="M8 16H3v5"/>',
  play: '<polygon points="6 3 20 12 6 21 6 3"/>', check: '<path d="M20 6 9 17l-5-5"/>', x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>', chat: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  wifi: '<path d="M12 20h.01"/><path d="M2 8.82a15 15 0 0 1 20 0"/><path d="M5 12.859a10 10 0 0 1 14 0"/><path d="M8.5 16.429a5 5 0 0 1 7 0"/>',
  film: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M7 3v18"/><path d="M3 7.5h4"/><path d="M3 12h18"/><path d="M3 16.5h4"/><path d="M17 3v18"/><path d="M17 7.5h4"/><path d="M17 16.5h4"/>',
  alert: '<circle cx="12" cy="12" r="10"/><line x1="12" x2="12" y1="8" y2="12"/><line x1="12" x2="12.01" y1="16" y2="16"/>',
  stop: '<rect width="14" height="14" x="5" y="5" rx="2"/>', phone: '<rect width="14" height="20" x="5" y="2" rx="2"/><path d="M12 18h.01"/>',
  inbox: '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/><line x1="10" x2="10" y1="11" y2="17"/><line x1="14" x2="14" y1="11" y2="17"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
  moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
  monitor: '<rect width="20" height="14" x="2" y="3" rx="2"/><line x1="8" x2="16" y1="21" y2="21"/><line x1="12" x2="12" y1="17" y2="21"/>',
  send: '<path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/>', plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
};
const icon = (n, size) => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"${size ? ` style="width:${size}px;height:${size}px"` : ""}>${ICONS[n] || ""}</svg>`;

/* ---------- components ---------- */
const badge = s => `<span class="badge ${esc(s)}">${["running", "queued"].includes(s) ? '<span class="dot"></span>' : ""}${esc(s)}</span>`;
const bar = (p, cls = "") => `<div class="bar ${cls}" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${Math.round(p * 100)}"><i style="width:${Math.round(p * 100)}%"></i></div>`;
const stat = (label, value, sub = "", ic = "") => `<div class="card stat"><div class="bd"><div><div class="muted sm">${esc(label)}</div><div class="v num">${esc(value)}</div><div class="muted sm">${esc(sub)}</div></div>${ic ? `<span class="ico">${icon(ic)}</span>` : ""}</div></div>`;
const empty = (ic, title, text, cta = "") => `<div class="empty">${icon(ic)}<h2>${esc(title)}</h2><p>${esc(text)}</p>${cta}</div>`;
const skeleton = (n = 3) => Array.from({ length: n }, () => '<div class="skel"></div>').join("");
const errorBox = (msg, retry) => `<div class="alert" role="alert">${icon("alert")}<div class="grow">${esc(msg)}</div>${retry ? '<button class="btn sm" data-retry>Retry</button>' : ""}</div>`;
const card = (title, body, right = "") => `<section class="card">${title ? `<div class="hd"><h2>${esc(title)}</h2>${right}</div>` : ""}<div class="bd">${body}</div></section>`;
const pageHead = (title, sub, actions = "") => `<div class="page-h"><div><h1>${esc(title)}</h1>${sub ? `<p class="muted" id="sub">${esc(sub)}</p>` : ""}</div><div class="row wrap">${actions}</div></div>`;
const when = t => new Date(t * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
const thumb = m => m.has_thumb ? `<img loading="lazy" decoding="async" src="/api/media/${esc(m.id)}/thumb" alt="${esc(m.name)}">` : icon(m.kind === "video" ? "film" : "image", 22);
const isActive = j => ["queued", "running"].includes(j.status);
const projectRow = (j, del) => `<div class="prow"><a class="plink" href="#/job/${esc(j.id)}"><span class="pthumb">${j.media && j.media[0] ? thumb(j.media[0]) : icon("film")}</span>
  <div class="grow"><div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc((j.prompt || "Untitled").slice(0, 90))}</div>
  <div class="muted sm">${when(j.created)} · ${esc(j.params?.duration_s || "")}s${isActive(j) ? ` · ${esc(j.message || j.stage)}` : ""}</div></div>
  ${isActive(j) ? `<div style="width:80px">${bar(j.progress)}</div>` : ""}${badge(j.status)}</a>
  ${del ? `<button class="btn sm icon dng" data-del="${esc(j.id)}" ${isActive(j) ? "disabled title=\"Stop the job first\"" : 'title="Delete project"'} aria-label="Delete project">${icon("trash")}</button>` : ""}</div>`;
function confirmDialog(title, text, ok = "Delete") {
  return new Promise(res => {
    const d = document.createElement("dialog"); d.className = "dlg";
    d.innerHTML = `<h2>${esc(title)}</h2><p class="muted" style="margin-top:6px">${esc(text)}</p><div class="row" style="justify-content:flex-end;margin-top:18px"><button class="btn" value="no">Cancel</button><button class="btn danger" value="yes">${esc(ok)}</button></div>`;
    d.onclick = e => { const v = e.target.closest("button")?.value; if (v) d.close(v); };
    d.onclose = () => { res(d.returnValue === "yes"); d.remove(); };
    document.body.appendChild(d); d.showModal(); d.querySelector("button").focus();
  });
}
async function deleteProject(id) {
  if (!await confirmDialog("Delete this project?", "The generated video and its history are permanently removed. Your uploaded media is kept.")) return false;
  await api("/api/jobs/" + id, { method: "DELETE" }); toast("Project deleted", true); return true;
}
const THEMES = ["system", "light", "dark"], THEME_ICON = { system: "monitor", light: "sun", dark: "moon" };
const themeMode = () => localStorage.getItem("theme") || "system";
function paintTheme() { const b = $("#theme"), m = themeMode(); b.innerHTML = icon(THEME_ICON[m]); b.setAttribute("aria-label", `Theme: ${m}. Click to change`); b.title = `Theme: ${m}`; }
function cycleTheme() { const m = THEMES[(THEMES.indexOf(themeMode()) + 1) % 3]; m === "system" ? localStorage.removeItem("theme") : localStorage.setItem("theme", m); window.applyTheme(); paintTheme(); toast("Theme: " + m); }
function toast(msg, ok) { const t = $("#toast"); t.innerHTML = (ok ? icon("check") : "") + esc(msg); t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 2800); }

/* ---------- api ---------- */
async function api(path, opts = {}) {
  const o = { ...opts, headers: { ...(opts.headers || {}), Authorization: "Bearer " + store.token } };
  if (opts.json !== undefined) { o.method = o.method || "POST"; o.body = JSON.stringify(opts.json); o.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, o);
  if (r.status === 401) { store.token = null; location.hash = "#/pair"; throw new Error("Session ended. Pair again."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(typeof data.detail === "string" ? data.detail : "Request failed (" + r.status + ")"); e.status = r.status; throw e; }
  return data;
}

/* ---------- shell ---------- */
const NAV = [["", "Dashboard", "dashboard"], ["media", "Media Library", "image"], ["create", "Create Reel", "sparkles"], ["projects", "Projects", "folder"], ["monitoring", "Monitoring", "activity"], ["settings", "Settings", "settings"]];
function buildShell() {
  const links = short => NAV.map(([r, l, ic]) => `<a href="#/${r}" data-r="${r}">${icon(ic)}<span>${short ? l.split(" ")[0] : l}</span></a>`).join("");
  $("#side").innerHTML = `<div class="brand"><b>${icon("play", 12)}</b>ViralFrame</div><nav class="nav" aria-label="Main" style="display:flex;flex-direction:column;gap:2px">${links(false)}</nav>`;
  $("#tabs").innerHTML = links(true);
  $("#top").innerHTML = `<div class="grow" id="crumb"></div><a id="chip" class="badge" href="#/projects" hidden></a>
    <button class="btn sm icon" id="theme" type="button"></button><a class="btn sm icon" href="#/assistant" aria-label="Command center" title="Command center">${icon("chat")}</a><span id="conn" class="badge off" role="status">${icon("wifi", 12)}<span class="hide-m">offline</span></span>`;
}
function mark(route, title) {
  document.querySelectorAll("#side a,#tabs a").forEach(a => a.dataset.r === route ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  $("#crumb").textContent = title; document.title = title + " · ViralFrame";
}
async function ping() {
  const el = $("#conn"), chip = $("#chip");
  try {
    const jobs = await api("/api/jobs");
    el.className = "badge on"; el.innerHTML = `${icon("wifi", 12)}<span class="hide-m">connected</span>`;
    const a = jobs.find(isActive);
    chip.hidden = !a; if (a) { chip.className = "badge running"; chip.href = "#/job/" + a.id; chip.innerHTML = `<span class="dot"></span>${esc(a.stage)} ${Math.round(a.progress * 100)}%`; }
  } catch { el.className = "badge off"; el.innerHTML = `${icon("wifi", 12)}<span class="hide-m">offline</span>`; chip.hidden = true; }
}

/* ---------- router ---------- */
const PAGES = { "": [dashboard, "Dashboard"], media: [media, "Media Library"], upload: [upload, "Upload"], create: [create, "Create Reel"], projects: [projects, "Projects"],
  monitoring: [monitoring, "Monitoring"], settings: [settings, "Settings"], assistant: [assistant, "Command center"], job: [job, "Project"], pair: [pair, "Pair"] };
async function route() {
  if (cleanup) { cleanup(); cleanup = null; }
  const m = location.hash.match(/pair=(\d+)/); if (m) return doPair(m[1]);
  const [name, arg] = location.hash.replace(/^#\/?/, "").split("/");
  if (!store.token && name !== "pair") { location.hash = "#/pair"; return; }
  const [fn, title] = PAGES[name] || PAGES[""];
  document.body.classList.toggle("auth", name === "pair");
  if (name !== "pair") mark(PAGES[name] ? name : "", title);
  const v = $("#view"); v.innerHTML = skeleton(); v.focus({ preventScroll: true });
  const run = async () => { try { v.innerHTML = ""; await fn(v, arg); } catch (e) { v.innerHTML = errorBox(e.message, true); $("[data-retry]", v).onclick = () => { v.innerHTML = skeleton(); run(); }; } };
  run();
}
addEventListener("hashchange", route);

/* ---------- pages ---------- */
async function doPair(code) {
  try {
    const r = await fetch("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code, name: /Android/.test(navigator.userAgent) ? "Android phone" : /iPhone|iPad/.test(navigator.userAgent) ? "iPhone" : "Browser" }) });
    const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Pairing failed");
    store.token = d.token; history.replaceState(null, "", "#/"); toast("Paired", true); ping();
  } catch (e) { history.replaceState(null, "", "#/pair"); toast(e.message); }
  route();
}
function pair(v) {
  v.innerHTML = `<div class="authbox"><div class="brand" style="padding-left:0"><b>${icon("play", 12)}</b>ViralFrame</div><h1>Connect to your PC</h1>
   <p class="muted" style="margin:6px 0 16px">Scan the QR code from the PC dashboard, or enter the 8-digit pairing code.</p>
   <form class="stack" id="pf"><div><label class="f" for="code">Pairing code</label><input id="code" inputmode="numeric" autocomplete="one-time-code" maxlength="8" required></div><button class="btn pri lg">Connect</button></form></div>`;
  $("#pf").onsubmit = e => { e.preventDefault(); doPair($("#code").value.trim()); };
}

async function dashboard(v) {
  const [jobs, sys] = await Promise.all([api("/api/jobs"), api("/api/system")]);
  const done = jobs.filter(j => j.status === "done").length, fin = jobs.filter(j => ["done", "failed"].includes(j.status)).length;
  const max = Math.max(1, ...sys.activity.map(a => a.count)), by = sys.jobs.by_status;
  const hr = new Date().getHours(), greet = hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening", act = (by.running || 0) + (by.queued || 0);
  v.innerHTML = `<div class="hero"><div><h1>${greet}</h1><p class="muted">${act ? `${act} reel${act > 1 ? "s" : ""} rendering right now.` : "Ready when you are. Describe a reel and your PC will make it."}</p></div>
    <div class="row wrap"><a class="btn" href="#/upload">${icon("upload")}Upload media</a><a class="btn pri" href="#/create">${icon("sparkles")}Create Reel</a></div></div>
   <div class="grid4" style="margin-bottom:16px">${stat("Projects", jobs.length, `${done} completed`, "folder")}${stat("Media files", sys.media.image + sys.media.video, `${sys.media.image} photos · ${sys.media.video} videos`, "image")}
     ${stat("Active jobs", act, `${by.failed || 0} failed`, "activity")}${stat("Avg render time", sys.jobs.avg_total_s ? sys.jobs.avg_total_s + "s" : "n/a", fin ? Math.round(done / fin * 100) + "% success rate" : "no finished jobs", "film")}</div>
   <div class="split"><div>${card("Recent projects", jobs.length ? `<div class="list" style="margin:-16px">${jobs.slice(0, 6).map(j => projectRow(j)).join("")}</div>` : empty("film", "No projects yet", "Upload media, then describe the Reel you want.", `<a class="btn pri" href="#/create">Create Reel</a>`), `<a class="btn sm" href="#/projects">View all</a>`)}</div>
   ${card("Generation activity", `<div class="act" role="img" aria-label="Projects created in the last 7 days">${sys.activity.map(a => `<div><span class="sm muted num">${a.count}</span><i style="height:${a.count / max * 80}%"></i><span class="sm muted">${esc(a.day)}</span></div>`).join("")}</div>`, '<span class="muted sm">7 days</span>')}</div>`;
}

async function projects(v) {
  const jobs = await api("/api/jobs");
  let f = "all";
  const draw = () => {
    const l = jobs.filter(j => f === "all" || (f === "active" ? isActive(j) : j.status === f));
    $("#pl").innerHTML = l.length ? `<div class="list">${l.map(j => projectRow(j, true)).join("")}</div>` : empty("inbox", "Nothing here", f === "all" ? "Your generated Reels appear here." : "No projects match this filter.");
  };
  v.innerHTML = pageHead("Projects", `${jobs.length} total`, `<a class="btn pri" href="#/create">${icon("plus")}Create Reel</a>`) +
    `<div class="seg" style="margin-bottom:12px" role="group" aria-label="Filter">${["all", "active", "done", "failed"].map(x => `<button class="chip" data-f="${x}" aria-pressed="${x === f}">${x}</button>`).join("")}</div><div class="card" id="pl"></div>`;
  $("#pl").onclick = async e => { const b = e.target.closest("[data-del]"); if (!b || b.disabled) return;
    try { if (await deleteProject(b.dataset.del)) { jobs.splice(jobs.findIndex(j => j.id === b.dataset.del), 1); $("#sub").textContent = jobs.length + " total"; draw(); } } catch (er) { toast(er.message); } };
  v.querySelector(".seg").onclick = e => { const b = e.target.closest("[data-f]"); if (!b) return; f = b.dataset.f; v.querySelectorAll(".chip").forEach(c => c.setAttribute("aria-pressed", c === b)); draw(); };
  draw();
}

async function media(v) {
  v.innerHTML = pageHead("Media Library", "Select the photos and videos for your next Reel", `<button class="btn" id="scan">${icon("refresh")}Rescan PC</button><a class="btn pri" href="#/upload">${icon("upload")}Upload</a>`) + `
   <div class="row wrap" style="margin-bottom:14px"><div class="grow" style="min-width:180px"><input type="search" id="q" placeholder="Search by name" aria-label="Search media"></div>
   <div class="seg" id="kinds" role="group" aria-label="Type">${[["", "All"], ["image", "Photos"], ["video", "Videos"]].map(([k, l], i) => `<button class="chip" data-k="${k}" aria-pressed="${i === 0}">${l}</button>`).join("")}</div>
   <select id="folder" aria-label="Folder" style="width:auto;min-width:140px"><option value="">All folders</option></select></div>
   <div id="grid" class="mgrid" aria-live="polite"></div>
   <div class="card selbar"><div class="grow"><b id="n" class="num"></b> <span class="muted">selected</span></div><button class="btn" id="clr">Clear</button><a class="btn pri" href="#/create">Use in Reel</a></div>`;
  let kind = "";
  const upd = () => { $("#n").textContent = store.sel.length; };
  async function load() {
    const d = await api("/api/media?" + new URLSearchParams({ q: $("#q").value, kind, folder: $("#folder").value }));
    const cur = $("#folder").value;
    $("#folder").innerHTML = '<option value="">All folders</option>' + d.folders.map(f => `<option value="${esc(f.folder)}"${f.folder === cur ? " selected" : ""}>${esc(f.folder)} (${f.count})</option>`).join("");
    $("#grid").innerHTML = d.items.length ? d.items.map(m => `<button class="tile" data-id="${esc(m.id)}" aria-pressed="${store.sel.includes(m.id)}" aria-label="${esc(m.name)}">${thumb(m)}
      <span class="ck">${icon("check")}</span><span class="k">${icon(m.kind === "video" ? "play" : "image")}${m.kind === "video" ? "Video" : "Photo"}</span></button>`).join("")
      : `<div style="grid-column:1/-1">${empty("image", "No media found", "Upload from your device or index a PC folder (SHORTS_LIBRARY_DIRS).", `<a class="btn pri" href="#/upload">Upload media</a>`)}</div>`;
    upd();
  }
  $("#grid").onclick = e => { const t = e.target.closest(".tile"); if (!t) return; const id = t.dataset.id, on = !store.sel.includes(id);
    store.sel = on ? [...store.sel, id] : store.sel.filter(x => x !== id); t.setAttribute("aria-pressed", on); upd(); };
  let tm; $("#q").oninput = () => { clearTimeout(tm); tm = setTimeout(load, 250); };
  $("#folder").onchange = load;
  $("#kinds").onclick = e => { const b = e.target.closest("[data-k]"); if (!b) return; kind = b.dataset.k; v.querySelectorAll("#kinds .chip").forEach(c => c.setAttribute("aria-pressed", c === b)); load(); };
  $("#clr").onclick = () => { store.sel = []; load(); };
  $("#scan").onclick = async () => { try { const r = await api("/api/media/scan", { method: "POST" }); toast(`Indexed ${r.indexed} files`, true); load(); } catch (e) { toast(e.message); } };
  await load();
}

function upload(v) {
  v.innerHTML = pageHead("Upload media", "Only the files you choose are read and uploaded.", `<a class="btn" href="#/media">Back to library</a>`) +
   `<div class="drop" id="drop">${icon("upload", 24)}<p style="margin:8px 0 14px">Drag files here, or choose from your device</p><input id="files" type="file" multiple accept="image/*,video/*" hidden>
   <button class="btn pri lg" id="pick">Choose photos &amp; videos</button></div><div class="stack" id="list" style="margin-top:16px"></div>
   <div id="after" hidden style="margin-top:16px"><a class="btn pri lg full" href="#/create">Continue to Create Reel</a></div>`;
  const go = async files => {
    if (!files.length) return;
    $("#list").innerHTML = files.map((f, i) => `<div class="card"><div class="bd"><div class="row between"><div class="grow" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(f.name)}</div><span class="muted sm num" id="s${i}">waiting · ${(f.size / 1048576).toFixed(1)} MB</span></div><div id="b${i}" style="margin-top:8px">${bar(0)}</div></div></div>`).join("");
    let ok = 0;
    for (let i = 0; i < files.length; i++) {
      try { const id = await uploadFile(files[i], p => { $("#b" + i).innerHTML = bar(p); $("#s" + i).textContent = Math.round(p * 100) + "%"; });
        store.sel = [...new Set([...store.sel, id])]; $("#b" + i).innerHTML = bar(1, "ok"); $("#s" + i).innerHTML = `<span class="badge done">${icon("check", 12)}Uploaded</span>`; ok++; }
      catch (e) { $("#b" + i).innerHTML = bar(0, "bad"); $("#s" + i).innerHTML = `<span class="badge failed">${esc(e.message)}</span>`; }
    }
    toast(`${ok} of ${files.length} uploaded and selected`, ok > 0); $("#after").hidden = !ok;
  };
  $("#pick").onclick = () => $("#files").click(); $("#files").onchange = e => go([...e.target.files]);
  const d = $("#drop");
  d.ondragover = e => { e.preventDefault(); d.classList.add("over"); }; d.ondragleave = () => d.classList.remove("over");
  d.ondrop = e => { e.preventDefault(); d.classList.remove("over"); go([...e.dataTransfer.files].filter(f => /^(image|video)\//.test(f.type))); };
}
async function uploadFile(file, onProgress) {
  const key = `up:${file.name}:${file.size}:${file.lastModified}`;
  const info = await api("/api/uploads", { json: { filename: file.name, size: file.size, resume_id: localStorage.getItem(key) } });
  localStorage.setItem(key, info.id);
  let off = info.received, fails = 0;
  while (off < file.size) {
    const end = Math.min(off + info.chunk_size, file.size);
    try {
      const r = await fetch(`/api/uploads/${info.id}/chunk?offset=${off}`, { method: "PUT", headers: { Authorization: "Bearer " + store.token }, body: file.slice(off, end) });
      if (r.status === 409) { off = (await api("/api/uploads/" + info.id)).received; continue; }
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "HTTP " + r.status);
      off = (await r.json()).received; fails = 0; onProgress(off / file.size);
    } catch (e) { if (++fails > 6) throw e; await new Promise(r => setTimeout(r, 1000 * fails)); try { off = (await api("/api/uploads/" + info.id)).received; } catch {} }
  }
  const done = await api(`/api/uploads/${info.id}/complete`, { method: "POST" });
  localStorage.removeItem(key); return done.media_id;
}

async function create(v) {
  const sel = store.sel.length ? (await api("/api/media?limit=500")).items.filter(m => store.sel.includes(m.id)) : [];
  const select = (id, label, opts) => `<div class="field"><label class="f" for="${id}">${label}</label><select id="${id}">${opts.map(([val, t]) => `<option value="${esc(val)}">${esc(t)}</option>`).join("")}</select></div>`;
  v.innerHTML = pageHead("Create Reel", "Describe the video and the PC will generate it with your local models.") + `<div class="split">
   <div class="stack">${card("", `<label class="f" for="prompt">Instruction</label><textarea id="prompt" placeholder="Create a 40-second cinematic Short from my Goa trip. Start with a strong hook, use an Indian male English voice-over, cinematic transitions and subtitles."></textarea>
     <div class="row wrap" style="margin-top:10px"><a class="btn sm" href="#/assistant">${icon("chat")}Command center</a></div>`)}
    ${card("Media", sel.length ? `<div class="mgrid" style="grid-template-columns:repeat(auto-fill,minmax(64px,1fr))">${sel.slice(0, 12).map(m => `<div class="tile" style="cursor:default">${thumb(m)}</div>`).join("")}</div><p class="muted sm" style="margin-top:8px">${sel.length} selected</p>`
       : `<p class="muted">No media selected. The latest library items are used if you don't choose any.</p>`, `<div class="row"><a class="btn sm" href="#/media">Choose</a><a class="btn sm" href="#/upload">${icon("upload")}Upload</a></div>`)}</div>
   ${card("Settings", `<div class="field"><label class="f" for="dur">Duration: <b id="dv" class="num">30</b>s</label><input id="dur" type="range" min="10" max="90" value="30"></div>
     ${select("lang", "Language", [["en", "English"], ["hi", "Hindi"], ["es", "Spanish"], ["fr", "French"]])}
     ${select("voice", "Voice", [["any", "Any"], ["male", "Male"], ["female", "Female"]])}${select("accent", "Accent", [["", "Default"], ["indian", "Indian"], ["british", "British"], ["american", "American"]])}
     ${select("style", "Style", ["cinematic", "vlog", "emotional", "funny", "documentary", "energetic"].map(s => [s, s[0].toUpperCase() + s.slice(1)]))}
     <div class="field"><label class="f" for="rand">Randomness: <b id="rv" class="num">0.5</b></label><input id="rand" type="range" min="0" max="1" step="0.1" value="0.5"></div>
     <label class="row field"><input type="checkbox" id="blur"> Avoid blurry footage</label><button class="btn pri lg full" id="go">${icon("sparkles")}Generate</button>`)}</div>`;
  $("#dur").oninput = e => $("#dv").textContent = e.target.value; $("#rand").oninput = e => $("#rv").textContent = e.target.value;
  const touched = new Set();
  v.querySelectorAll("select,input[type=range],input[type=checkbox]").forEach(el => el.addEventListener("input", () => touched.add(el.id)));
  $("#go").onclick = async () => {
    let text = $("#prompt").value.trim(); if (!text) { $("#prompt").focus(); return toast("Describe the video first"); }
    if (!/\b(create|make|generate|produce|build)\b/i.test(text)) text = "Create a Short: " + text;
    const o = {};   // only controls the user actually touched override the sentence
    if (touched.has("dur")) o.duration_s = +$("#dur").value; if (touched.has("lang")) o.language = $("#lang").value; if (touched.has("style")) o.style = $("#style").value;
    if (touched.has("voice") || touched.has("accent")) o.voice = { gender: $("#voice").value, accent: $("#accent").value };
    if (touched.has("rand")) o.randomness = +$("#rand").value; if (touched.has("blur")) o.avoid_blurry = $("#blur").checked;
    const b = $("#go"); b.disabled = true;
    try { const r = await api("/api/commands", { json: { text, selected_media_ids: store.sel, overrides: o } });
      if (r.status === "executed" && r.job) { store.last = r.job.id; toast(r.message, true); location.hash = "#/job/" + r.job.id; } else toast(r.message || "Couldn't start"); }
    catch (e) { toast(e.message); } b.disabled = false;
  };
}

const EXAMPLES = ["Create a Short from my latest uploaded videos", "Make a 30-second travel video using mountain clips", "Use only the photos I selected", "Avoid videos containing blurry footage", "Change the voice to female",
  "Make the narration more emotional", "Regenerate the ending", "Make this video 45 seconds", "Show me the videos generated today", "Delete this generated draft", "Stop the current generation job"];
function assistant(v) {
  v.innerHTML = pageHead("Command center", store.last ? `Acting on project ${store.last} · ${store.sel.length} media selected` : `${store.sel.length} media selected`) +
   `<div class="card"><div class="bd" id="chat" style="min-height:240px;max-height:55dvh;overflow:auto" aria-live="polite">${empty("chat", "Tell the PC what to do", "Commands map to a fixed set of safe actions. Deleting and publishing ask first.")}</div>
    <div class="bd" style="border-top:1px solid var(--border)"><div class="seg" style="margin-bottom:10px;max-height:64px;overflow:auto">${EXAMPLES.map(e => `<button class="chip" type="button" aria-pressed="false">${esc(e)}</button>`).join("")}</div>
    <form class="row" id="cf"><input id="t" class="grow" aria-label="Command" placeholder="Type a command" autocomplete="off"><button class="btn pri">${icon("send")}Send</button></form></div></div>`;
  const chat = $("#chat");
  const add = (cls, html) => { if (!chat.dataset.s) { chat.innerHTML = ""; chat.dataset.s = 1; } const d = document.createElement("div"); d.className = "bubble " + cls; d.innerHTML = html; chat.appendChild(d); d.scrollIntoView({ block: "nearest" }); return d; };
  const handle = r => {
    if (r.status === "needs_confirmation") {
      const b = add("ai", `${esc(r.message)}<div class="row" style="margin-top:8px"><button class="btn sm dng" data-a="1">Confirm</button><button class="btn sm" data-a="0">Cancel</button></div>`);
      b.onclick = async e => { const a = e.target.closest("[data-a]")?.dataset.a; if (a === undefined) return; b.onclick = null; b.querySelector(".row").remove();
        try { handle(await api(`/api/commands/${r.id}/confirm`, { json: { approve: a === "1" } })); } catch (er) { add("ai", esc(er.message)); } };
    } else if (r.status === "executed") {
      let h = esc(r.message || "Done");
      if (r.job) { store.last = r.job.id; h += `<div><a href="#/job/${esc(r.job.id)}">Open project ${esc(r.job.id)}</a></div>`; }
      if (r.jobs) h += r.jobs.map(j => `<div><a href="#/job/${esc(j.id)}">${esc((j.prompt || "Untitled").slice(0, 40))}</a> · ${esc(j.status)}</div>`).join("") || "<div>None.</div>";
      add("ai", h);
    } else add("ai", esc(r.message));
  };
  const send = async text => { if (!text) return; $("#t").value = ""; add("me", esc(text));
    try { handle(await api("/api/commands", { json: { text, job_id: store.last, selected_media_ids: store.sel } })); } catch (e) { add("ai", esc(e.message)); } };
  $("#cf").onsubmit = e => { e.preventDefault(); send($("#t").value.trim()); };
  v.querySelector(".seg").onclick = e => { const c = e.target.closest(".chip"); if (c) { $("#t").value = c.textContent; $("#t").focus(); } };
}

const STAGES = [["planning", "Select media"], ["story", "Write story"], ["voiceover", "Generate voice-over"], ["rendering", "Render video"]];
async function job(v, id) {
  id = id || store.last; if (!id) { v.innerHTML = empty("film", "No project selected", "Open a project from the list.", `<a class="btn" href="#/projects">Projects</a>`); return; }
  store.last = id;
  v.innerHTML = '<div id="jv"></div>';
  let es, timer, sig = "";
  const draw = async () => {
    let j; try { j = await api("/api/jobs/" + id); } catch (e) { $("#jv").innerHTML = errorBox(e.message); clearInterval(timer); return; }
    const s = [j.status, (j.story || "").length, (j.timeline || []).length, j.review, j.media.length].join("|");
    render(j, s !== sig || !$("#live")); sig = s;
    if (!isActive(j)) { es && es.close(); clearInterval(timer); }
  };
  const render = (j, full) => {
    const active = isActive(j), idx = STAGES.findIndex(s => s[0] === j.stage);
    const eta = j.eta_s != null && active ? ` · ~${Math.max(1, Math.round(j.eta_s))}s left` : "";
    const live = `<div class="row between"><div><b>${esc(j.status === "done" ? "Finished" : j.message || j.stage)}</b><div class="muted sm">Job ${esc(j.id)}${eta}</div></div>${badge(j.status)}</div>
      <div style="margin:12px 0 16px">${bar(j.progress, j.status === "done" ? "ok" : j.status === "failed" ? "bad" : "")}</div>
      <div class="steps">${STAGES.map((s, i) => { const d = j.status === "done" || i < idx, c = i === idx && active;
        return `<div class="step ${d ? "done" : c ? "cur" : ""}"><span class="m">${d ? icon("check") : c ? "<i></i>" : ""}</span><div>${s[1]}</div></div>`; }).join("")}</div>
      ${j.error ? `<div class="alert" role="alert">${icon("alert")}<div>${esc(j.error)}</div></div>` : ""}
      <div class="row" style="margin-top:12px">${active ? `<button class="btn dng grow" id="stop">${icon("stop")}Stop</button>` : ""}${["failed", "cancelled"].includes(j.status) ? `<button class="btn pri grow" id="retry">${icon("refresh")}Retry</button>` : ""}</div>`;
    if (!full) { $("#live").innerHTML = live; bind(j); return; }
    const player = j.status === "done" && j.has_video ? `<div class="player"><video controls playsinline preload="metadata" src="/api/jobs/${esc(j.id)}/video"></video></div>`
      : `<div class="player novid">${j.status === "done" ? "No video file produced" : icon("film", 28)}</div>`;
    $("#jv").innerHTML = pageHead((j.prompt || "Untitled").slice(0, 80), `Created ${when(j.created)}`, `${active ? "" : `<button class="btn dng" id="del">${icon("trash")}Delete</button>`}<a class="btn" href="#/projects">Projects</a>`) + `<div class="split rev"><div class="stack">
      ${card("Progress", `<div id="live">${live}</div>`)}
      ${j.status === "done" ? card("Review", `<div class="row wrap"><button class="btn" id="ap">${icon("check")}Approve</button><button class="btn" id="rj">${icon("x")}Reject</button><button class="btn" id="rg">${icon("refresh")}Regenerate</button></div>
        ${j.review ? `<p class="muted sm" style="margin-top:8px">You ${esc(j.review)} this video.</p>` : ""}
        <div class="row" style="margin-top:12px"><input id="chg" class="grow" aria-label="Request a change" placeholder="Request a change, e.g. make the narration more emotional"><button class="btn" id="chgb">Send</button></div>`) : ""}
      ${card("Story", j.story ? `<p>${esc(j.story)}</p>` : '<p class="muted">Not written yet.</p>')}
      ${j.timeline ? card("Scene timeline", j.timeline.map(t => `<div class="kv"><span class="num muted" style="width:72px">${t.start}–${t.end}s</span><span class="grow">${esc(t.media)}<div class="muted sm">${esc(t.narration)}</div></span></div>`).join("")) : ""}
      ${j.media.length ? card("Media", `<div class="mgrid" style="grid-template-columns:repeat(auto-fill,minmax(64px,1fr))">${j.media.map(m => `<div class="tile" style="cursor:default">${thumb(m)}</div>`).join("")}</div>`) : ""}</div>
      <div class="stack">${player}${j.status === "done" && j.has_video ? `<a class="btn pri lg" href="/api/jobs/${esc(j.id)}/video?download=true" download>${icon("download")}Download MP4</a>` : ""}</div></div>`;
    bind(j);
  };
  const bind = j => {
    const on = (i, f) => { const e = $("#" + i); if (e) e.onclick = async () => { try { await f(); } catch (er) { toast(er.message); } }; };
    on("del", async () => { if (await deleteProject(j.id)) { clearInterval(timer); es && es.close(); location.hash = "#/projects"; } });
    on("stop", async () => { await api(`/api/jobs/${j.id}/stop`, { method: "POST" }); draw(); });
    on("retry", async () => { await api(`/api/jobs/${j.id}/retry`, { method: "POST" }); sig = ""; es = listen(); timer = setInterval(draw, 4000); draw(); });
    on("ap", async () => { await api(`/api/jobs/${j.id}/review`, { json: { decision: "approved" } }); toast("Approved", true); draw(); });
    on("rj", async () => { await api(`/api/jobs/${j.id}/review`, { json: { decision: "rejected" } }); toast("Rejected", true); draw(); });
    on("rg", async () => { const n = await api(`/api/jobs/${j.id}/regenerate`, { method: "POST" }); location.hash = "#/job/" + n.id; });
    on("chgb", async () => { const t = $("#chg").value.trim(); if (!t) return; const r = await api("/api/commands", { json: { text: t, job_id: j.id, selected_media_ids: store.sel } }); if (r.job) location.hash = "#/job/" + r.job.id; else toast(r.message); });
  };
  const listen = () => { if (!window.EventSource) return; const e = new EventSource(`/api/jobs/${id}/events`); ["progress", "status"].forEach(t => e.addEventListener(t, draw)); e.addEventListener("end", () => { draw(); e.close(); }); return e; };
  await draw();   // state lives on the PC: SSE gives live updates, polling is the fallback, reopening the page restores everything
  es = listen(); timer = setInterval(draw, 4000);
  cleanup = () => { es && es.close(); clearInterval(timer); };
}

async function monitoring(v) {
  const meter = (label, pct, text) => `<div style="margin-bottom:14px"><div class="row between"><span>${esc(label)}</span><span class="muted sm num">${esc(text)}</span></div>${bar((pct || 0) / 100, pct > 90 ? "bad" : "")}</div>`;
  const draw = async () => {
    const d = await api("/api/system"), s = d.system, L = d.stage_latency_s, b = d.jobs.by_status;
    const lat = [["story", "Story (LLM)"], ["voiceover", "Voice-over (TTS)"], ["rendering", "Render (FFmpeg)"], ["planning", "Media planning"]];
    $("#mon").innerHTML = `<div class="grid2">
      ${card("System", s.cpu == null ? '<p class="muted">Install psutil on the PC to see CPU and memory (pip install psutil).</p>' : meter(`CPU · ${s.cores} cores`, s.cpu, s.cpu + "%") + meter("Memory", s.ram.pct, `${s.ram.used_gb} / ${s.ram.total_gb} GB`) + meter("Disk (data folder drive)", s.disk.pct, `${s.disk.used_gb} / ${s.disk.total_gb} GB`))}
      ${card("GPU", d.gpus.length ? d.gpus.map(g => `<div class="muted sm" style="margin-bottom:6px">${esc(g.name)} · ${g.temp_c}°C</div>${meter("Utilization", g.util, g.util + "%")}${meter("VRAM", g.mem_used_mb / g.mem_total_mb * 100, `${(g.mem_used_mb / 1024).toFixed(1)} / ${(g.mem_total_mb / 1024).toFixed(1)} GB`)}`).join("") : '<p class="muted">No NVIDIA GPU detected (nvidia-smi not available).</p>')}
      ${card("Model latency", Object.keys(L).length ? `<p class="muted sm" style="margin-bottom:8px">Average seconds per stage, last finished jobs</p>` + lat.filter(([k]) => k in L).map(([k, n]) => `<div class="kv"><span>${n}</span><b class="num">${L[k]}s</b></div>`).join("") : '<p class="muted">Appears after the first completed job.</p>')}
      ${card("Jobs", ["queued", "running", "done", "failed", "cancelled"].map(k => `<div class="kv"><span>${k[0].toUpperCase() + k.slice(1)}</span><b class="num">${b[k] || 0}</b></div>`).join("") + `<div class="kv"><span>Avg total time</span><b class="num">${d.jobs.avg_total_s ? d.jobs.avg_total_s + "s" : "n/a"}</b></div>`)}</div>`;
  };
  v.innerHTML = pageHead("Monitoring", "Live metrics from the PC running your models", `<span class="badge on"><span class="dot"></span>Live · 3s</span>`) + '<div id="mon"></div>';
  await draw(); const t = setInterval(() => draw().catch(() => {}), 3000); cleanup = () => clearInterval(t);
}

async function settings(v) {
  const [devs, audit] = await Promise.all([api("/api/devices"), api("/api/audit")]);
  const live = devs.filter(x => !x.revoked);
  v.innerHTML = pageHead("Settings", "Devices with access to this PC and your command history") + `<div class="stack">
   ${card("Paired devices", `<div class="list" style="margin:-16px">${live.map(x => `<div><span class="muted">${icon("phone")}</span><div class="grow"><b>${esc(x.name)}</b> ${x.current ? '<span class="badge">This device</span>' : ""}
     <div class="muted sm">${x.online ? "Connected now" : "Last seen " + (x.last_seen ? when(x.last_seen) : "never")} · ${esc(x.last_ip)}</div></div><button class="btn sm dng" data-id="${esc(x.id)}" data-cur="${x.current}">Revoke</button></div>`).join("")}</div>`)}
   ${card("Add a device", '<p class="muted">Pairing codes can only be created on the PC. Open <b>/dashboard</b> on the PC to show a QR code.</p>')}
   ${card("Command history", audit.length ? `<div class="list" style="margin:-16px">${audit.slice(0, 15).map(a => `<div><div class="grow"><div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(a.text)}</div><div class="muted sm">${when(a.ts)}</div></div>${badge(a.status === "executed" ? "done" : ["rejected", "failed"].includes(a.status) ? "failed" : "queued")}</div>`).join("")}</div>` : empty("inbox", "No commands yet", "Commands you send appear here."))}
   <div><button class="btn dng" id="out">Sign out of this device</button></div></div>`;
  v.onclick = async e => { const b = e.target.closest("[data-id]"); if (!b || !await confirmDialog("Revoke this device?", "It loses access immediately and must pair again.", "Revoke")) return;
    try { await api("/api/devices/" + b.dataset.id, { method: "DELETE" }); if (b.dataset.cur === "true") store.token = null; toast("Device revoked", true); route(); } catch (er) { toast(er.message); } };
  $("#out").onclick = () => { store.token = null; location.hash = "#/pair"; };
}

/* ---------- boot ---------- */
buildShell(); paintTheme(); $("#theme").onclick = cycleTheme;
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) navigator.serviceWorker.register("/sw.js").catch(() => {});
(async () => {
  if (!store.token && ["localhost", "127.0.0.1"].includes(location.hostname)) {   // browser-only mode on the PC needs no pairing
    try { const r = await fetch("/api/local-login", { method: "POST" }); if (r.ok) store.token = (await r.json()).token; } catch {}
  }
  if (store.token) { fetch("/api/session", { method: "POST", headers: { Authorization: "Bearer " + store.token } }).catch(() => {}); ping(); }
  setInterval(() => store.token && ping(), 8000); addEventListener("online", ping); addEventListener("offline", ping);
  route();
})();
