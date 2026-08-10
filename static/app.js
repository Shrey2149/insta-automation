const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const api = (u, opt) => fetch(u, opt).then(r => r.json());
const esc = s => (s || "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* ---------- tabs ---------- */
$$("#nav .nav-item").forEach(b => b.onclick = () => {
  $$("#nav .nav-item").forEach(x => x.classList.remove("active"));
  $$(".tab").forEach(x => x.classList.remove("active"));
  b.classList.add("active");
  $("#tab-" + b.dataset.tab).classList.add("active");
  loadTab(b.dataset.tab);
});

function loadTab(t) {
  if (t === "dashboard") loadReels();
  if (t === "lessons") loadLessons();
  if (t === "studio") loadStudio();
  if (t === "library") loadLibrary();
  if (t === "settings") loadSettings();
}

/* ---------- job console ---------- */
function runJob(startUrl, title, onDone) {
  const con = $("#console"), log = $("#consoleLog"), close = $("#consoleClose");
  con.hidden = false; close.hidden = true; $("#consoleTitle").textContent = title;
  log.textContent = "starting…\n";
  api(startUrl, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(startUrl._body || {}) }).then(({ job }) => {
    const poll = setInterval(async () => {
      const j = await api("/api/job/" + job);
      log.textContent = j.log.join("\n");
      log.scrollTop = log.scrollHeight;
      if (j.status === "done" || j.status === "error") {
        clearInterval(poll);
        close.hidden = false;
        $("#consoleTitle").textContent = j.status === "done" ? "Done ✓" : "Failed ✗";
        if (j.status === "done" && onDone) onDone(j.result);
      }
    }, 1400);
  });
}
$("#consoleClose").onclick = () => $("#console").hidden = true;
function jobWithBody(url, body, title, onDone) {
  const u = new String(url); u._body = body; runJob(u, title, onDone);
}

/* ---------- account (sidebar + status) ---------- */
let ACCOUNT = null;
async function loadAccount() {
  try {
    const a = await api("/api/account");
    if (a.error) throw new Error(a.error);
    ACCOUNT = a;
    $("#brandUser").textContent = "@" + a.username;
    $("#statusDot").className = "dot ok"; $("#statusText").textContent = "connected";
  } catch (e) {
    ACCOUNT = null;
    $("#statusDot").className = "dot err"; $("#statusText").textContent = "Instagram offline";
  }
  renderStats();
}

/* ---------- dashboard ---------- */
let REELS = [];
function renderStats() {
  const rows = REELS;
  const avg = rows.reduce((s, r) => s + (r.avg_watch_time_ms || 0), 0) / (rows.length || 1) / 1000;
  const best = rows[0];
  let cards = "";
  if (ACCOUNT) {
    cards += `<div class="stat"><div class="k">Followers</div><div class="v">${ACCOUNT.followers_count}</div></div>
      <div class="stat"><div class="k">Posts</div><div class="v">${ACCOUNT.media_count}</div></div>`;
  } else {
    cards += `<div class="stat"><div class="k">Instagram</div><div class="v" style="font-size:15px;color:var(--muted)">reconnect token</div></div>`;
  }
  cards += `<div class="stat"><div class="k">Reels tracked</div><div class="v">${rows.length}</div></div>
    <div class="stat"><div class="k">Avg watch</div><div class="v">${avg.toFixed(1)}<small>s</small></div></div>
    <div class="stat"><div class="k">Best watch</div><div class="v">${((best?.avg_watch_time_ms||0)/1000).toFixed(1)}<small>s</small></div></div>`;
  $("#stats").innerHTML = cards;
}

async function loadReels() {
  REELS = await api("/api/reels");
  const rows = REELS;
  renderStats();
  $("#reelsTable tbody").innerHTML = rows.map(r => {
    const w = ((r.avg_watch_time_ms || 0) / 1000).toFixed(1);
    const er = r.reach ? ((r.total_interactions || 0) / r.reach * 100).toFixed(1) : "0.0";
    const cap = esc((r.caption || "(no caption)").split("\n")[0]);
    return `<tr><td><span class="watch">${w}s</span></td><td>${r.views||0}</td><td>${r.reach||0}</td>
      <td>${r.saved||0}</td><td>${r.shares||0}</td><td>${er}</td><td class="cap" title="${cap}">${cap}</td></tr>`;
  }).join("") || `<tr><td colspan="7" class="empty">No reels yet.</td></tr>`;
}
$("#btnCollect").onclick = () => runJob("/api/collect", "Refreshing from Instagram…", loadReels);

/* ---------- lessons ---------- */
async function loadLessons() { $("#lessonsBox").value = (await api("/api/lessons")).content || ""; }
$("#btnSaveLessons").onclick = async () => {
  await api("/api/lessons", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ content: $("#lessonsBox").value }) });
  flash($("#btnSaveLessons"), "Saved ✓");
};
$("#btnAnalyze").onclick = () => runJob("/api/analyze", "Analyzing your account…", r => {
  if (r?.lessons) $("#lessonsBox").value = r.lessons;
});

/* ---------- studio ---------- */
async function loadStudio() {
  const pkgs = await api("/api/packages");
  const body = $("#studioBody");
  if (!pkgs.length) { body.innerHTML = `<div class="empty">No concepts yet. Hit “Generate new concept”.</div>`; return; }
  body.innerHTML = pkgs.map(p => `
    <div class="pkg" data-file="${p.file}">
      <div class="pkg-head">
        <div><div class="pkg-topic">${stageBadge(p.funnel_stage)}${esc(p.topic) || "Concept"}</div>
          <div class="pkg-hook">“${esc(p.hook)}”</div>
          <div class="pkg-file">${p.file}</div></div>
        <button class="btn small ghost">Open</button>
      </div>
      <div class="pkg-body"></div>
    </div>`).join("");
  $$(".pkg-head").forEach(h => h.onclick = () => togglePkg(h.closest(".pkg")));
}

const STAGE_LABELS = { awareness: "Awareness", interest: "Interest", desire: "Desire" };
const FUNNEL_GOALS = {
  awareness: "Reach cold strangers — optimised for reach, shares and “send to a friend”.",
  interest: "For the curious — optimised for watch time, saves and comments.",
  desire: "Push warm viewers to book — optimised for DMs, link clicks and bookings.",
};
function stageBadge(stage) {
  if (!STAGE_LABELS[stage]) return "";
  return `<span class="stage-badge ${stage}">${STAGE_LABELS[stage]}</span>`;
}

async function togglePkg(el) {
  if (el.classList.contains("open")) { el.classList.remove("open"); return; }
  const data = await api("/api/package/" + el.dataset.file);
  const p = data.package, b = data.brief || {};
  el.querySelector(".pkg-body").innerHTML = `
    ${b.funnel_stage ? `<h4>Funnel stage</h4><div class="script">${stageBadge(b.funnel_stage)} ${esc(FUNNEL_GOALS[b.funnel_stage] || "")}</div>` : ""}
    <h4>Experiment this reel</h4><div class="script">${esc(b.experiment || "—")}</div>
    <h4>Voiceover script</h4><div class="script">${esc(p.voiceover_script)}</div>
    <h4>Scenes</h4>
    ${p.scenes.map(s => `<div class="scene"><span class="n">${s.scene_number}</span>
      <div><div class="q">${esc(s.search_query)}</div><div class="ost">${esc(s.on_screen_text)} · ${s.duration_s}s</div></div></div>`).join("")}
    <h4>Caption</h4><div class="script">${esc(p.caption)}</div>
    <div class="tags">${p.hashtags.map(t => `<span class="tag">${esc(t)}</span>`).join("")}</div>
    <div class="pkg-actions"><button class="btn produce">Produce video</button></div>
    <div class="pkg-video"></div>`;
  el.classList.add("open");
  el.querySelector(".produce").onclick = () =>
    jobWithBody("/api/produce", { file: el.dataset.file }, "Producing video…", r => {
      if (r?.video) el.querySelector(".pkg-video").innerHTML =
        `<video controls src="/media/${r.video}"></video>`;
    });
}
$("#btnGenerate").onclick = () => {
  const reel_type = ($("#reelType") || {}).value || "auto";
  jobWithBody("/api/generate", { reel_type }, "Generating a concept…", () => loadStudio());
};

/* ---------- library ---------- */
async function loadLibrary() {
  const vids = await api("/api/videos");
  const g = $("#libraryGrid");
  if (!vids.length) { g.innerHTML = `<div class="empty">No reels produced yet — make one in Studio.</div>`; return; }
  g.innerHTML = vids.map(v => {
    const d = new Date(v.mtime * 1000).toLocaleString();
    return `<div class="vid-card"><video controls preload="metadata" src="/media/${v.name}"></video>
      <div class="vid-meta"><span>${d}</span><span>${v.size_mb} MB</span></div></div>`;
  }).join("");
}

/* ---------- settings ---------- */
function voiceRow(v, cur) {
  const sel = cur.engine === v.engine && cur.voice === v.voice;
  return `<label class="vrow ${sel ? "sel" : ""}">
    <input type="radio" name="voice" value="${v.engine}|${v.voice}" ${sel ? "checked" : ""}>
    <span class="vname">${esc(v.name)}</span>
    <button type="button" class="vplay" data-engine="${v.engine}" data-voice="${v.voice}">▶ Preview</button>
  </label>`;
}

async function loadSettings() {
  const s = await api("/api/settings");
  const cur = s.current || { engine: "edge", voice: s.VOICE };
  const sarvam = (s.sarvam_voices || []).map(v => voiceRow(v, cur)).join("");
  const indian = (s.indian_voices || []).map(v => voiceRow(v, cur)).join("");
  const eleven = (s.eleven_voices || []).map(v => voiceRow(v, cur)).join("");
  $("#settingsBody").innerHTML = `
    <div class="field"><label>Narrator voice</label>
      <div class="desc">Pick a voice and press ▶ to hear it. Your choice applies to the next video you produce.</div>
      ${sarvam ? `<div class="vgroup-label">🇮🇳 Sarvam — premium Indian voices <span class="badge on">connected</span></div>
        <div class="vlist">${sarvam}</div>` :
        `<div class="vgroup-label">🇮🇳 Sarvam — premium Indian voices <span class="badge off">add SARVAM_API_KEY</span></div>
        <div class="desc">Get a free key at sarvam.ai → add it to .env as SARVAM_API_KEY → restart, and 10 Indian voices appear here.</div>`}
      <div class="vgroup-label">Free Indian voices (Edge-TTS)</div>
      <div class="vlist">${indian}</div>
      ${eleven ? `<div class="vgroup-label">ElevenLabs — English, premium <span class="badge on">connected</span></div>
        <div class="vlist">${eleven}</div>` : ""}
    </div>
    <div class="field"><label>Gemini model (the brain)</label>
      <div class="desc">gemini-flash-latest is the safe default.</div>
      <input id="set_GEMINI_MODEL" value="${esc(s.GEMINI_MODEL)}"></div>`;

  // preview buttons
  const audio = new Audio();
  $$(".vplay").forEach(b => b.onclick = async (e) => {
    e.preventDefault();
    b.textContent = "⏳ loading";
    audio.pause();
    audio.src = `/api/voice_preview?engine=${b.dataset.engine}&voice=${encodeURIComponent(b.dataset.voice)}`;
    try { await audio.play(); b.textContent = "▶ Preview"; }
    catch { b.textContent = "✗ error"; }
  });
  // row highlight on select
  $$('input[name="voice"]').forEach(r => r.onchange = () => {
    $$(".vrow").forEach(x => x.classList.remove("sel"));
    r.closest(".vrow").classList.add("sel");
  });
}

$("#btnSaveSettings").onclick = async () => {
  const chosen = ($('input[name="voice"]:checked') || {}).value || "edge|en-IN-NeerjaExpressiveNeural";
  const [engine, voice] = chosen.split("|");
  const body = { GEMINI_MODEL: $("#set_GEMINI_MODEL").value.trim(), VOICE_ENGINE: engine };
  if (engine === "sarvam") body.SARVAM_SPEAKER = voice;
  else if (engine === "elevenlabs") body.ELEVENLABS_VOICE_ID = voice;
  else body.VOICE = voice;
  await api("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  flash($("#btnSaveSettings"), "Saved ✓");
};

/* ---------- util ---------- */
function flash(btn, txt) { const o = btn.textContent; btn.textContent = txt; setTimeout(() => btn.textContent = o, 1500); }

/* ---------- boot ---------- */
loadAccount();
loadReels();
