"use strict";
const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const store = {
  get token() { return localStorage.getItem("token"); }, set token(v) { v ? localStorage.setItem("token", v) : localStorage.removeItem("token"); },
  get sel() { try { return JSON.parse(localStorage.getItem("sel") || "[]"); } catch { return []; } },
  set sel(v) { localStorage.setItem("sel", JSON.stringify(v)); },
  get last() { return localStorage.getItem("lastJob") || ""; }, set last(v) { localStorage.setItem("lastJob", v); },
};
let closeLive = null;

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); setTimeout(() => t.classList.remove("show"), 2600); }

async function api(path, opts = {}) {
  const o = { ...opts, headers: { ...(opts.headers || {}), Authorization: "Bearer " + store.token } };
  if (opts.json !== undefined) { o.method = o.method || "POST"; o.body = JSON.stringify(opts.json); o.headers["Content-Type"] = "application/json"; }
  const r = await fetch(path, o);
  if (r.status === 401) { store.token = null; location.hash = "#/pair"; throw new Error("Session ended. Pair again."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(typeof data.detail === "string" ? data.detail : "Request failed (" + r.status + ")"); e.status = r.status; e.data = data; throw e; }
  return data;
}

// ---------- connection status ----------
async function ping() {
  const el = $("#conn");
  try { await fetch("/api/me", { headers: { Authorization: "Bearer " + store.token }, cache: "no-store" }).then(r => { if (!r.ok) throw 0; });
        el.textContent = "connected to PC"; el.className = "pill on"; return true; }
  catch { el.textContent = "PC unreachable"; el.className = "pill off"; return false; }
}
setInterval(() => store.token && ping(), 10000);
addEventListener("online", ping); addEventListener("offline", ping);

// ---------- router ----------
const routes = { "": home, create, media, upload, assistant, devices, job, pair };
async function route() {
  if (closeLive) { closeLive(); closeLive = null; }
  const [name, arg] = location.hash.replace(/^#\/?/, "").split("/");
  const pairing = (location.hash.match(/pair=(\d+)/) || [])[1];
  if (pairing) return doPair(pairing);
  if (!store.token && name !== "pair") { location.hash = "#/pair"; return; }
  document.body.classList.toggle("nonav", name === "pair");
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("on", a.dataset.r === (name || "home")));
  const v = $("#view"); v.innerHTML = "";
  try { await (routes[name] || home)(v, arg); } catch (e) { v.innerHTML = `<div class="card">⚠️ ${esc(e.message)}</div>`; }
}
addEventListener("hashchange", route);

// ---------- pairing ----------
async function doPair(code) {
  try {
    const r = await fetch("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code, name: deviceName() }) });
    const d = await r.json(); if (!r.ok) throw new Error(d.detail || "Pairing failed");
    store.token = d.token; history.replaceState(null, "", "#/"); toast("Paired with your PC ✔");
  } catch (e) { history.replaceState(null, "", "#/pair"); toast(e.message); }
  route();
}
const deviceName = () => (/iPhone|iPad/.test(navigator.userAgent) ? "iPhone" : /Android/.test(navigator.userAgent) ? "Android phone" : "Browser");
function pair(v) {
  v.innerHTML = `<h2>Pair with your PC</h2><div class="card"><p>Scan the QR code shown on the PC (dashboard or terminal) with your camera, or enter the 8-digit code.</p>
   <input id="code" inputmode="numeric" maxlength="8" placeholder="8-digit pairing code"><button class="full" id="go">Pair</button></div>`;
  $("#go").onclick = () => doPair($("#code").value.trim());
}

// ---------- home ----------
async function home(v) {
  const [jobs, up] = await Promise.all([api("/api/jobs"), api("/api/me")]);
  const running = jobs.filter(j => ["queued", "running"].includes(j.status));
  v.innerHTML = `<div class="card row"><div class="grow"><b>${esc(up.name)}</b><div class="mut">Remote for your PC · ${store.sel.length} media selected</div></div>
    <a class="btn" href="#/create">＋ New</a></div>
    ${running.length ? `<h3>In progress</h3>${running.map(jobCard).join("")}` : ""}
    <h3>Recent projects</h3>${jobs.filter(j => !running.includes(j)).map(jobCard).join("") || '<div class="card mut">No projects yet. Upload media and tap New.</div>'}
    <div class="row"><a class="btn sec grow" href="#/upload">📤 Upload from phone</a><a class="btn sec grow" href="#/media">🖼️ Library</a></div>`;
}
const jobCard = j => `<a class="job card" href="#/job/${j.id}"><div class="row"><div class="grow"><div>${esc((j.prompt || "Untitled").slice(0, 70))}</div>
  <div class="mut">${new Date(j.created * 1000).toLocaleString()}</div></div><span class="badge ${j.status}">${j.status}</span></div>
  ${["queued", "running"].includes(j.status) ? `<div class="bar" style="margin-top:8px"><i style="width:${Math.round(j.progress * 100)}%"></i></div>` : ""}</a>`;

// ---------- create ----------
function create(v) {
  v.innerHTML = `<h2>Create a Short</h2><div class="card">
   <label>Instruction</label><textarea id="prompt" placeholder="Create a 40-second cinematic Short using my selected Goa trip photos and videos. Start with a strong hook…"></textarea>
   <div class="row"><div class="grow"><label>Duration: <b id="dv">30</b>s</label><input id="dur" type="range" min="10" max="90" value="30"></div></div>
   <div class="row"><div class="grow"><label>Language</label><select id="lang"><option value="en">English</option><option value="hi">Hindi</option><option value="es">Spanish</option><option value="fr">French</option></select></div>
   <div class="grow"><label>Style</label><select id="style"><option>cinematic</option><option>vlog</option><option>emotional</option><option>funny</option><option>documentary</option><option>energetic</option></select></div></div>
   <div class="row"><div class="grow"><label>Voice</label><select id="voice"><option value="any">Any</option><option value="male">Male</option><option value="female">Female</option></select></div>
   <div class="grow"><label>Accent</label><select id="accent"><option value="">Default</option><option value="indian">Indian</option><option value="british">British</option><option value="american">American</option></select></div></div>
   <label>Randomness: <b id="rv">0.5</b></label><input id="rand" type="range" min="0" max="1" step="0.1" value="0.5">
   <label><input type="checkbox" id="blur" style="width:auto;min-height:0"> Avoid blurry footage</label>
   <div class="row" style="margin:10px 0"><div class="grow"><b id="sc">${store.sel.length}</b> media selected</div><a class="btn sec" href="#/media">Choose</a><a class="btn sec" href="#/upload">Upload</a></div>
   <button class="full" id="go">✨ Generate</button></div>`;
  $("#dur").oninput = e => $("#dv").textContent = e.target.value;
  $("#rand").oninput = e => $("#rv").textContent = e.target.value;
  const touched = new Set();
  v.querySelectorAll("select,input[type=range],input[type=checkbox]").forEach(el => el.addEventListener("input", () => touched.add(el.id)));
  $("#go").onclick = async () => {
    let text = $("#prompt").value.trim(); if (!text) return toast("Describe the video first");
    if (!/\b(create|make|generate|produce|build)\b/i.test(text)) text = "Create a Short: " + text;
    // Only controls the user actually touched override what the sentence says.
    const o = {};
    if (touched.has("dur")) o.duration_s = +$("#dur").value;
    if (touched.has("lang")) o.language = $("#lang").value;
    if (touched.has("style")) o.style = $("#style").value;
    if (touched.has("voice") || touched.has("accent")) o.voice = { gender: $("#voice").value, accent: $("#accent").value };
    if (touched.has("rand")) o.randomness = +$("#rand").value;
    if (touched.has("blur")) o.avoid_blurry = $("#blur").checked;
    const b = $("#go"); b.disabled = true;
    try {
      const r = await api("/api/commands", { json: { text, selected_media_ids: store.sel, overrides: o } });
      if (r.status === "executed" && r.job) { toast(r.message); store.last = r.job.id; location.hash = "#/job/" + r.job.id; }
      else toast(r.message || "Couldn't start");
    } catch (e) { toast(e.message); } b.disabled = false;
  };
}

// ---------- media browser ----------
async function media(v) {
  v.innerHTML = `<h2>Media library</h2><div class="row"><input id="q" placeholder="Search files…" class="grow"><select id="kind" style="width:110px"><option value="">All</option><option value="image">Photos</option><option value="video">Videos</option></select></div>
   <div class="row" style="margin-bottom:10px"><select id="folder" class="grow"><option value="">All folders</option></select><button class="sec" id="scan">Rescan PC</button></div>
   <div id="grid" class="grid"></div><div class="card row" style="position:sticky;bottom:70px"><div class="grow"><b id="n"></b> selected</div><button class="sec" id="clr">Clear</button><a class="btn" href="#/create">Use →</a></div>
   <a class="btn sec full" href="#/upload" style="margin-top:8px">📤 Add from phone</a>`;
  const upd = () => $("#n").textContent = store.sel.length;
  async function load() {
    const p = new URLSearchParams({ q: $("#q").value, kind: $("#kind").value, folder: $("#folder").value });
    const d = await api("/api/media?" + p);
    const cur = $("#folder").value;
    $("#folder").innerHTML = '<option value="">All folders</option>' + d.folders.map(f => `<option ${f.folder === cur ? "selected" : ""} value="${esc(f.folder)}">${esc(f.folder)} (${f.count})</option>`).join("");
    $("#grid").innerHTML = d.items.map(m => tile(m)).join("") || '<div class="mut" style="grid-column:1/-1">No media. Upload some or set SHORTS_LIBRARY_DIRS.</div>';
    upd();
  }
  const tile = m => `<div class="tile ${store.sel.includes(m.id) ? "sel" : ""}" data-id="${esc(m.id)}">${m.has_thumb ? `<img loading="lazy" src="/api/media/${esc(m.id)}/thumb" alt="">` : m.kind === "video" ? "🎞️" : "🖼️"}
     <span class="ck">${store.sel.includes(m.id) ? "✓" : ""}</span><span class="kd">${m.kind === "video" ? "▶ video" : "photo"}</span></div>`;
  $("#grid").onclick = e => { const t = e.target.closest(".tile"); if (!t) return; const id = t.dataset.id; let s = store.sel;
    s = s.includes(id) ? s.filter(x => x !== id) : [...s, id]; store.sel = s; t.classList.toggle("sel"); $(".ck", t).textContent = s.includes(id) ? "✓" : ""; upd(); };
  let tm; $("#q").oninput = () => { clearTimeout(tm); tm = setTimeout(load, 250); };
  $("#kind").onchange = $("#folder").onchange = load;
  $("#clr").onclick = () => { store.sel = []; load(); };
  $("#scan").onclick = async () => { const r = await api("/api/media/scan", { method: "POST" }); toast(`Indexed ${r.indexed} files`); load(); };
  load();
}

// ---------- phone upload (only files the user explicitly picks) ----------
function upload(v) {
  v.innerHTML = `<h2>Upload from phone</h2><div class="card"><p class="mut">Pick the photos and videos you want to use. Nothing else on your phone is read or uploaded.</p>
   <input id="files" type="file" multiple accept="image/*,video/*" hidden><button class="full" id="pick">Select photos &amp; videos</button></div>
   <div id="list"></div><div id="after" hidden><a class="btn full" href="#/create">Continue to Create →</a></div>`;
  $("#pick").onclick = () => $("#files").click();
  $("#files").onchange = async e => {
    const files = [...e.target.files]; if (!files.length) return;
    $("#list").innerHTML = files.map((f, i) => `<div class="card" id="f${i}"><div class="row"><div class="grow">${esc(f.name)}<div class="mut">${(f.size / 1048576).toFixed(1)} MB · <span class="s">waiting</span></div></div></div><div class="bar" style="margin-top:8px"><i style="width:0"></i></div></div>`).join("");
    let ok = 0;
    for (let i = 0; i < files.length; i++) {           // batch: sequential, each resumable
      const box = $("#f" + i), bar = $("i", box), s = $(".s", box);
      try { s.textContent = "uploading"; const id = await uploadFile(files[i], p => { bar.style.width = Math.round(p * 100) + "%"; s.textContent = Math.round(p * 100) + "%"; });
            store.sel = [...new Set([...store.sel, id])]; bar.parentElement.classList.add("ok"); s.textContent = "done ✔"; ok++; }
      catch (err) { bar.parentElement.classList.add("bad"); s.textContent = "failed: " + err.message + " (pick again to resume)"; }
    }
    toast(`${ok}/${files.length} uploaded and selected`); $("#after").hidden = !ok;
  };
}
async function uploadFile(file, onProgress) {
  const key = `up:${file.name}:${file.size}:${file.lastModified}`;
  let info = await api("/api/uploads", { json: { filename: file.name, size: file.size, resume_id: localStorage.getItem(key) } });
  localStorage.setItem(key, info.id);
  let off = info.received, fails = 0;
  while (off < file.size) {
    const end = Math.min(off + info.chunk_size, file.size);
    try {
      const r = await fetch(`/api/uploads/${info.id}/chunk?offset=${off}`, { method: "PUT", headers: { Authorization: "Bearer " + store.token }, body: file.slice(off, end) });
      if (r.status === 409) { off = (await api("/api/uploads/" + info.id)).received; continue; }   // server tells us where to resume
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "HTTP " + r.status);
      off = (await r.json()).received; fails = 0; onProgress(off / file.size);
    } catch (e) {
      if (++fails > 6) throw e;                       // network drop: back off, re-ask server offset, continue
      await new Promise(r => setTimeout(r, 1000 * fails));
      try { off = (await api("/api/uploads/" + info.id)).received; } catch {}
    }
  }
  const done = await api(`/api/uploads/${info.id}/complete`, { method: "POST" });
  localStorage.removeItem(key); return done.media_id;
}

// ---------- AI command center ----------
const EXAMPLES = ["Create a Short from my latest uploaded videos", "Make a 30-second travel video using mountain clips", "Use only the photos I selected", "Avoid videos containing blurry footage",
  "Change the voice to female", "Make the narration more emotional", "Regenerate the ending", "Make this video 45 seconds", "Show me the videos generated today", "Delete this generated draft", "Stop the current generation job"];
function assistant(v) {
  v.innerHTML = `<h2>AI Command Center</h2><div class="mut" style="margin-bottom:6px">Project: ${store.last ? "#" + esc(store.last) : "none"} · ${store.sel.length} media selected</div>
   <div id="chat"></div><div class="chips">${EXAMPLES.map(e => `<span class="chip">${esc(e)}</span>`).join("")}</div>
   <div class="row"><input id="t" class="grow" placeholder="Tell the PC what to do…"><button id="send">Send</button></div>`;
  const chat = $("#chat"), add = (cls, html) => { const d = document.createElement("div"); d.className = "bubble " + cls; d.innerHTML = html; chat.appendChild(d); d.scrollIntoView(); return d; };
  const send = async text => {
    if (!text) return; $("#t").value = ""; add("me", esc(text));
    try { handle(await api("/api/commands", { json: { text, job_id: store.last, selected_media_ids: store.sel } })); } catch (e) { add("ai", "⚠️ " + esc(e.message)); }
  };
  function handle(r) {
    if (r.status === "needs_confirmation") {
      const b = add("ai", `${esc(r.message)}<div class="row" style="margin-top:8px"><button class="bad" data-a="1">Yes, do it</button><button class="sec" data-a="0">Cancel</button></div>`);
      b.onclick = async e => { const a = e.target.dataset.a; if (a === undefined) return; b.onclick = null;
        try { handle(await api(`/api/commands/${r.id}/confirm`, { json: { approve: a === "1" } })); } catch (er) { add("ai", "⚠️ " + esc(er.message)); } };
    } else if (r.status === "executed") {
      let h = "✅ " + esc(r.message || "Done");
      if (r.job) { store.last = r.job.id; h += `<div><a href="#/job/${esc(r.job.id)}" style="color:#b3a9ff">Open job ${esc(r.job.id)} →</a></div>`; }
      if (r.jobs) h += r.jobs.map(j => `<div><a href="#/job/${esc(j.id)}" style="color:#b3a9ff">${esc((j.prompt || "Untitled").slice(0, 40))} · ${esc(j.status)}</a></div>`).join("") || "<div>None.</div>";
      add("ai", h);
    } else add("ai", (r.status === "failed" ? "⚠️ " : "🤔 ") + esc(r.message));
  }
  $("#send").onclick = () => send($("#t").value.trim()); $("#t").onkeydown = e => e.key === "Enter" && send($("#t").value.trim());
  $(".chips").onclick = e => e.target.classList.contains("chip") && ($("#t").value = e.target.textContent);
}

// ---------- generation monitor + preview ----------
const STAGES = [["planning", "Choosing media"], ["story", "Writing story"], ["voiceover", "Generating voice-over"], ["rendering", "Rendering with FFmpeg"]];
async function job(v, id) {
  id = id || store.last; if (!id) { v.innerHTML = '<div class="card">No project selected.</div>'; return; }
  store.last = id;
  v.innerHTML = `<div id="jv"></div>`;
  let es, timer, stopped = false, lastSig = "";
  const draw = async () => {
    let j; try { j = await api("/api/jobs/" + id); } catch (e) { $("#jv").innerHTML = `<div class="card">⚠️ ${esc(e.message)}</div>`; return; }
    const sig = [j.status, (j.story || "").length, (j.timeline || []).length, j.review, j.media.length].join("|");
    render(j, sig !== lastSig || !$("#live")); lastSig = sig;
    if (!["queued", "running"].includes(j.status)) { es && es.close(); clearInterval(timer); }
  };
  const render = (j, full) => {
    const active = ["queued", "running"].includes(j.status), idx = STAGES.findIndex(s => s[0] === j.stage);
    const eta = j.eta_s != null && active ? ` · about ${Math.max(1, Math.round(j.eta_s))}s left` : "";
    const live = `<div class="card"><div class="row"><div class="grow"><b>${esc(j.status === "done" ? "Finished" : j.message || j.stage)}</b><div class="mut">Job ${esc(j.id)}${eta}</div></div><span class="badge ${j.status}">${j.status}</span></div>
      <div class="bar ${j.status === "done" ? "ok" : j.status === "failed" ? "bad" : ""}" style="margin:10px 0"><i style="width:${Math.round(j.progress * 100)}%"></i></div>
      <div class="stages">${STAGES.map((s, i) => `<div class="st ${j.status === "done" || i < idx ? "done" : i === idx && active ? "cur" : ""}">${j.status === "done" || i < idx ? "✔" : i === idx && active ? "⏳" : "○"} ${s[1]}</div>`).join("")}</div>
      ${j.error ? `<p style="color:var(--bad)">${esc(j.error)}</p>` : ""}
      <div class="row" style="margin-top:10px">${active ? '<button class="bad grow" id="stop">Stop</button>' : ""}${["failed", "cancelled"].includes(j.status) ? '<button class="grow" id="retry">Retry</button>' : ""}</div></div>`;
    const el = $("#jv");
    if (!full) { $("#live").innerHTML = live; bind(j); return; }
    el.innerHTML = `<div id="live">${live}</div>` + (j.status === "done" && j.has_video ? `<video controls playsinline preload="metadata" src="/api/jobs/${esc(j.id)}/video"></video>
      <div class="row" style="margin:10px 0"><a class="btn grow" href="/api/jobs/${esc(j.id)}/video?download=true" download>⬇ Download MP4</a></div>` :
      j.status === "done" ? '<div class="card mut">Rendered, but this PC produced no video file (simulation mode without ffmpeg).</div>' : "") +
      (j.status === "done" ? `<div class="row"><button class="ok grow" id="ap">👍 Approve</button><button class="bad grow" id="rj">👎 Reject</button><button class="sec grow" id="rg">↻ Redo</button></div>
        ${j.review ? `<p class="mut">You ${esc(j.review)} this video.</p>` : ""}
        <div class="card" style="margin-top:12px"><label>Request a change</label><input id="chg" placeholder="e.g. make the narration more emotional"><button class="full sec" id="chgb">Send to PC</button></div>` : "") +
      `<h3>Selected media</h3><div class="grid">${j.media.map(m => `<div class="tile">${m.has_thumb ? `<img src="/api/media/${esc(m.id)}/thumb" alt="">` : "🎞️"}</div>`).join("")}</div>
       <h3>Story</h3><div class="card" id="story">${esc(j.story || "")}${j.story ? "" : '<span class="mut">Not written yet…</span>'}</div>
       ${j.timeline ? `<h3>Scene timeline</h3><div class="card">${j.timeline.map(t => `<div class="row"><b style="width:70px">${t.start}–${t.end}s</b><div class="grow">${esc(t.media)}<div class="mut">${esc(t.narration)}</div></div></div>`).join("")}</div>` : ""}`;
    bind(j);
  };
  const bind = j => {
    const on = (i, f) => { const e = $("#" + i); if (e) e.onclick = async () => { try { await f(); } catch (er) { toast(er.message); } }; };
    on("stop", async () => { await api(`/api/jobs/${j.id}/stop`, { method: "POST" }); draw(); });
    on("retry", async () => { await api(`/api/jobs/${j.id}/retry`, { method: "POST" }); location.reload(); });
    on("ap", async () => { await api(`/api/jobs/${j.id}/review`, { json: { decision: "approved" } }); toast("Approved"); draw(); });
    on("rj", async () => { await api(`/api/jobs/${j.id}/review`, { json: { decision: "rejected" } }); toast("Rejected"); draw(); });
    on("rg", async () => { const n = await api(`/api/jobs/${j.id}/regenerate`, { method: "POST" }); location.hash = "#/job/" + n.id; });
    on("chgb", async () => { const t = $("#chg").value.trim(); if (!t) return;
      const r = await api("/api/commands", { json: { text: t, job_id: j.id, selected_media_ids: store.sel } });
      if (r.job) location.hash = "#/job/" + r.job.id; else toast(r.message); });
  };
  await draw();
  // Live updates over SSE (auto-reconnects with Last-Event-ID); poll as fallback. State is on the PC, so closing the browser loses nothing.
  if (window.EventSource) { es = new EventSource(`/api/jobs/${id}/events`); es.addEventListener("progress", draw); es.addEventListener("status", draw); es.addEventListener("end", () => { draw(); es.close(); }); }
  timer = setInterval(draw, 4000);
  closeLive = () => { stopped = true; es && es.close(); clearInterval(timer); };
}

// ---------- device management ----------
async function devices(v) {
  const d = await api("/api/devices");
  v.innerHTML = `<h2>Paired devices</h2>${d.filter(x => !x.revoked).map(x => `<div class="card row"><div class="grow"><b>${esc(x.name)}</b> ${x.current ? '<span class="badge">this phone</span>' : ""}
    <div class="mut">${x.online ? "🟢 connected" : "⚪ last seen " + (x.last_seen ? new Date(x.last_seen * 1000).toLocaleString() : "never")}<br>${esc(x.last_ip)}</div></div>
    <button class="bad" data-id="${esc(x.id)}" data-cur="${x.current}">Revoke</button></div>`).join("")}
   <div class="card mut">To pair another phone, open the PC dashboard (http://localhost on the PC) and scan the new QR code. Pairing codes can only be created on the PC.</div>
   <button class="sec full" id="out">Forget this phone's session</button>`;
  v.onclick = async e => { const id = e.target.dataset.id; if (!id || !confirm("Revoke this device? It will lose access immediately.")) return;
    await api("/api/devices/" + id, { method: "DELETE" }); if (e.target.dataset.cur === "true") { store.token = null; } route(); };
  $("#out").onclick = () => { store.token = null; location.hash = "#/pair"; };
}

// ---------- boot ----------
if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) navigator.serviceWorker.register("/sw.js").catch(() => {});
(async () => {
  if (!store.token && ["localhost", "127.0.0.1"].includes(location.hostname)) {   // browser-only mode: no pairing needed on the PC itself
    try { const r = await fetch("/api/local-login", { method: "POST" }); if (r.ok) store.token = (await r.json()).token; } catch {}
  }
  if (store.token) { fetch("/api/session", { method: "POST", headers: { Authorization: "Bearer " + store.token } }).catch(() => {}); ping(); } route(); })();
