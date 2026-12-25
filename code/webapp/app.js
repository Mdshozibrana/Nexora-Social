// Nexora Mini App — feed, posting, likes, comments, profiles, follow,
const tg = (window.Telegram && window.Telegram.WebApp) || {
  ready() {}, expand() {}, initData: "", initDataUnsafe: {},
  BackButton: null, LocationManager: null,
};
tg.ready();
tg.expand();
// Phase 341: fullscreen desktop/wide only; phone as before.
try { if (tg.requestFullscreen && !tg.isFullscreen &&
  (innerWidth >= 1024 || /desktop|macos|web/.test(tg.platform || "")))
  tg.requestFullscreen(); } catch (e) {}
// Phase 23: stop Telegram's sheet gestures from fighting the page's
if (tg.disableVerticalSwipes) tg.disableVerticalSwipes();
const initData = tg.initData || "";
// Phase 210: app PIN lock — the unlock token from POST
let pinToken = "";
try { pinToken = sessionStorage.getItem("nx_pin_token") || ""; } catch (e) { pinToken = ""; }
let me = null;
// Phase 28/164/229/249/293: /media token rides the nx_mt cookie
// only (user-bound, 1 hour, refreshed while open); never in a URL.
// Phase 229: unique cache-buster per media rebuild.
let mediaBust = 0;
function mediaUrl(id, opts) {
  let u = "/media/" + encodeURIComponent(id || "");
  // Phase 202: the gallery grid fetches a 480px thumbnail instead
  if (opts && opts.thumb) u += "?w=480";
  // Phase 340: feed copy 1080px HQ; tap opens original.
  if (opts && opts.feed) u += "?w=1080";
  if (opts && opts.bust) u += (u.includes("?") ? "&" : "?") + "b=" + (++mediaBust);
  return u;
}
// Phase 214: heavy map libraries load on demand, once; a loader
// never rejects — it resolves false so callers keep their fallback.
const _vendorPromises = {};
function loadVendor(src) {
  if (_vendorPromises[src]) return _vendorPromises[src];
  const p = new Promise((resolve) => {
    if (!document.head) return resolve(false);
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => resolve(true);
    // Phase 313 (audit): a failed load must not poison the cache
    s.onerror = () => { delete _vendorPromises[src];
      s.remove(); resolve(false); };
    document.head.appendChild(s);
  });
  // Phase 313: never cache a no-head failure either.
  if (document.head) _vendorPromises[src] = p;
  return p;
}
function loadVendorCSS(href) {
  if (_vendorPromises[href]) return _vendorPromises[href];
  const p = new Promise((resolve) => {
    const l = document.createElement("link");
    l.rel = "stylesheet";
    l.href = href;
    l.onload = () => resolve(true);
    // Phase 313 (audit): evict failed CSS loads too (see above).
    l.onerror = () => { delete _vendorPromises[href];
      l.remove(); resolve(false); };
    document.head.appendChild(l);
  });
  _vendorPromises[href] = p;
  return p;
}
// Phase 308: Three.js + games.js load lazily, not at boot.
let _gamesAssetsP = null;
// Phase 309: Three.js loads promptly for the mascot alone.
let _threeP = null;
function ensureThree() {
  if (_threeP) return _threeP;
  _threeP = (async () => {
    const ok = await loadVendor("vendor/three/three.min.js?v=357");
    if (ok && !mascotTickFn
        && typeof mascotInit3D === "function") mascotInit3D();
    if (!ok) _threeP = null;  // allow a retry
    return ok;
  })();
  return _threeP;
}
function ensureGamesAssets() {
  if (_gamesAssetsP) return _gamesAssetsP;
  _gamesAssetsP = (async () => {
    await ensureThree();
    const okGames = await loadVendor("games.js?v=357");
    if (!okGames) _gamesAssetsP = null;  // allow a retry tap
    return okGames;
  })();
  return _gamesAssetsP;
}
async function openGamesLazy() {
  const grid = $("game-grid");
  // Phase 313 (audit): the loading hint used to make the grid
  const built = grid && grid.querySelector(".game-card");
  if (grid && !built)
    grid.innerHTML = '<p class="hint">Loading games…</p>';
  const ok = await ensureGamesAssets();
  if (!grid) return;
  if (ok) {
    // buildGrid appends cards after the hint — clear the hint.
    const hint = grid.querySelector(".hint");
    if (hint && grid.querySelector(".game-card")) hint.remove();
  } else if (!grid.querySelector(".game-card")) {
    grid.innerHTML = '<p class="hint">Games could not load. '
      + '<button type="button" class="stats-link">Retry</button></p>';
    const rb = grid.querySelector("button"); if (rb) rb.onclick = openGamesLazy;
  }
}
let tab = "explore";
let feedCursor = null;
let profileId = null;
let profileCursor = null;
// Phase 199: Portfolio — the profile view has two tabs (Profile
let profileUser = null;
const $ = id => document.getElementById(id);
// Phase 20: while the admin acts as a managed user, every request
// carries the act-as header and the server resolves the caller to
// that managed member (admins only, managed targets only).
function actAsId() { return sessionStorage.getItem("nx_actas") || ""; }
// Phase 328: admin calls act as the real admin.
const actAsHdr = p => actAsId() && !String(p).startsWith("/admin/")
  ? { "X-Act-As": actAsId() } : {};
async function apiOnce(path, options = {}) {
  // Phase 183 (audit M17): opt-in client timeout — pass
  // timeoutMs and the request aborts instead of hanging.
  // Only the assistant call uses it today; other calls keep
  // no timeout (uploads go through XHR).
  const { timeoutMs, ...rest } = options;
  const ctrl = timeoutMs ? new AbortController() : null;
  const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
  let res;
  try {
    res = await fetch(path, {
      ...rest,
      ...(ctrl ? { signal: ctrl.signal } : {}),
      headers: { "X-Init-Data": initData, "Content-Type": "application/json",
                 ...(pinToken ? { "X-Pin-Token": pinToken } : {}),
                 ...actAsHdr(path),
                 ...(options.headers || {}) },
    });
  } finally {
    if (timer) clearTimeout(timer);
  }
  if (!res.ok) {
    // Phase 164: surface the server's message (the admin step-up
    // 401 tells the admin to reopen the app — "API 401" would not).
    let msg = "API " + res.status;
    try { const j = await res.json(); if (j.detail) msg = j.detail; }
    catch (e) { /* keep the generic message */ }
    // Phase 190: keep the status on the error — bootFailed tells
    // a dead server (5xx) from a refused login (401) by it, since
    // the message itself may be the server's detail text.
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  return res.json();
}
// Phase 319: inline TOTP — wherever the server asks for admin
// verification, ask in place and retry the original action.
// Phase 328: Verify progress, no double-submit, wrong/
// expired + no-response messages, time-bounded call.
let totpWait = null;
const isTotpErr = e => e && e.status === 403 &&
/Admin verification/.test(e.message || "");
function totpInline() {
if (totpWait) return totpWait;
totpWait = new Promise(done => {
const d = document.createElement("div");
d.className = "totp-inline"; d.id = "totp-inline";
d.innerHTML = '<b>🔐 Admin verification</b>' +
'<p class="hint">Verification needed or expired — enter ' +
'the 6-digit code from your authenticator app. ' +
'Your work stays here.</p>' +
'<div class="totp-inline-row">' +
'<input inputmode="numeric" autocomplete="one-time-code" ' +
'maxlength="6" aria-label="Authenticator code" ' +
'placeholder="6-digit code">' +
'<button type="button" class="btn">Verify</button>' +
'<button type="button">Cancel</button></div>' +
'<p class="hint" role="status"></p>';
document.body.appendChild(d);
const inp = d.querySelector("input");
const msg = d.querySelector('[role="status"]');
const btns = d.querySelectorAll("button");
let busy = false;
const end = v => { d.remove(); totpWait = null; done(v); };
apiOnce("/admin/totp/status")
.then(s => { if (s && s.fresh) end(true); })
.catch(() => {});
btns[1].onclick = () => { if (!busy) end(false); };
btns[0].onclick = async () => {
if (busy) return;
const code = inp.value.replace(/\D/g, "");
if (code.length !== 6) {
msg.textContent = "Enter the 6-digit code."; return;
}
busy = true;
btns[0].disabled = true; btns[1].disabled = true;
inp.disabled = true; btns[0].textContent = "Checking…";
msg.textContent = "Checking…";
try {
await apiOnce("/admin/totp/verify", { method: "POST",
timeoutMs: 15000, body: JSON.stringify({ code }) });
msg.textContent = "Verified"; end(true);
} catch (e) {
busy = false;
btns[0].disabled = false; btns[1].disabled = false;
inp.disabled = false; btns[0].textContent = "Verify";
msg.textContent = /Wrong code/.test(e.message || "")
? "Wrong code — may be expired; enter the current code."
: (e.name === "AbortError" || !e.status)
? "No response — check connection, tap Verify again."
: (e.message || "Could not verify — try again.");
inp.select();
}
};
inp.onkeydown = e => { if (e.key === "Enter") btns[0].click(); };
inp.focus();
});
return totpWait;
}
async function withTotp(fn) {
for (let attempt = 0; ; attempt++) {
try { return await fn(); }
catch (e) {
if (!isTotpErr(e) || attempt >= 1 || !(await totpInline()))
throw e;
}
}
}
async function api(p, o) { return withTotp(() => apiOnce(p, o)); }
function apiFormProgress(p, f, cb, id) {
const mk = typeof f === "function" ? f : () => f;
return withTotp(() => apiFormProgressOnce(p, mk(), cb || (() => {}), id));
}
// Phase 19: uploads of real phone videos can take a while on mobile
function uploadErr(msg, kind, status) {
  const e = new Error(msg);
  e.kind = kind;
  if (status) e.status = status;
  return e;
}
function initDataAgeSec() {
  try {
    const a = new URLSearchParams(initData).get("auth_date");
    return a ? Math.max(0, Math.floor(Date.now() / 1000) - parseInt(a, 10)) : null;
  } catch (e) { return null; }
}
function appVersionTag() {
  try {
    const s = document.querySelector('script[src*="app.js"]');
    const m = s && /[?&]v=(\d+)/.exec(s.getAttribute("src") || "");
    return m ? parseInt(m[1], 10) : 0;
  } catch (e) { return 0; }
}
function uploadDiagEntry(path, err, file) {
  return { path, kind: (err && err.kind) || "server",
    status: (err && err.status) || 0,
    file_name: (file && file.name) || "",
    file_size: (file && file.size) || 0,
    file_type: (file && file.type) || "",
    init_data_age: initDataAgeSec() };
}
// Phase 236: upload-failure diagnostics — the server never sees a
function queueUploadFailure(entry) {
  try {
    const q = JSON.parse(localStorage.getItem("nx_upload_failures") || "[]");
    q.push(entry);
    localStorage.setItem("nx_upload_failures", JSON.stringify(q.slice(-5)));
  } catch (e) { /* diagnostics must never break the app */ }
}
async function flushUploadFailures() {
  let q = [];
  try { q = JSON.parse(localStorage.getItem("nx_upload_failures") || "[]"); }
  catch (e) { return; }
  if (!q.length) return;
  try {
    await api("/me/upload-failure", { method: "POST",
      body: JSON.stringify({ entries: q }) });
    try { localStorage.removeItem("nx_upload_failures"); } catch (e) {}
  } catch (e) { /* stays queued for the next flush */ }
}
function logUploadFailure(entry) {
  api("/me/upload-failure", { method: "POST",
    body: JSON.stringify(entry) }).catch(() => queueUploadFailure(entry));
}
function apiFormProgressOnce(path, form, onProgress, uploadId) {
  return new Promise((resolve, reject) => {
    // Phase 27/342: network cut retries over fetch (twice),
    // same upload id — server dedupe, never a duplicate post.
    // Phase 345: stage/tries/elapsed tracked for diagnostics;
    // a 202 fast-ack (slow server->Telegram send) polls the
    // status endpoint with short requests until done/failed
    // instead of holding one request open until it dies.
    let tries = 0, stage = "uploading", lastPct = 0;
    const started = Date.now();
    let file = null;
    try { file = form.get("file"); } catch (e) {}
    const prog = (pct, st) => {
      if (st) stage = st;
      else if (pct === null) stage = "posting";
      else { stage = "uploading"; lastPct = pct; }
      onProgress(pct, st);
    };
    const fail = async (err) => {
      err.diagText = " (" + stage + ", " + (tries + 1) +
        " tries, " +
        Math.round(((file && file.size) || 0) / 1024) + " KB)";
      let health = "?";
      try {
        const c = new AbortController();
        const t = setTimeout(() => c.abort(), 5000);
        const r = await fetch("/health", { signal: c.signal });
        clearTimeout(t);
        health = r.ok ? "ok" : "http" + r.status;
      } catch (e) { health = "fail"; }
      const entry = uploadDiagEntry(path, err, file);
      entry.stage = stage; entry.tries = tries + 1;
      entry.elapsed_ms = Date.now() - started;
      entry.last_pct = lastPct; entry.health = health;
      entry.app_v = appVersionTag();
      logUploadFailure(entry);
      reject(err);
    };
    // Phase 343: fresh FormData per attempt (a reused one dies
    // in some WebViews) + recovery poll: if the connection
    // dropped during the server->Telegram send, the shielded
    // job still lands — poll its status and take the result
    // instead of re-uploading into the same drop.
    const fresh = () => { const f = new FormData();
      for (const [k, v] of form.entries()) f.append(k, v);
      return f; };
    const pollStatus = async () => {
      if (!uploadId || !/^\/posts\//.test(path)) return false;
      for (let i = 0; i < 240; i++) {  // 347: transcode+screen
        prog(null, "posting");
        try {
          const r = await apiOnce(
            "/posts/upload-status/" + uploadId,
            { timeoutMs: 15000 });
          if (r.state === "done") {
            flushUploadFailures(); resolve(r.body || {});
            return true;
          }
          if (r.state === "failed") {
            fail(uploadErr(r.detail ||
              "Upload failed — please try again", "server", 502));
            return true;
          }
          if (r.state !== "pending") return false;
        } catch (e) { if (e.status === 404) return false; }
        await new Promise(r => setTimeout(r, 2000));
      }
      return false;
    };
    const recover = pollStatus;
    const acked = async (j) => {
      if (j && j.status === "processing" && uploadId &&
          /^\/posts\//.test(path)) {
        if (await pollStatus()) return true;
        fail(uploadErr("Couldn't reach the server — tap to retry",
                       "network", 0));
        return true;
      }
      return false;
    };
    const onNet = async () => {
      if (await recover()) return;
      fetchRetry();
    };
    const fetchRetry = async () => {
      if (tries >= 2) return;
      tries++;
      prog(null, "retry");
      await new Promise(r => setTimeout(r, 800 * tries));
      // Phase 236: fetch retry bounded at 180 s, never hung.
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 180000);
      try {
        const res = await fetch(path, { method: "POST",
          headers: { "X-Init-Data": initData,
                     ...(pinToken ? { "X-Pin-Token": pinToken } : {}),
                     ...actAsHdr(path),
                     ...(uploadId ? { "X-Upload-Id": uploadId } : {}) },
          body: fresh(), signal: ctrl.signal });
        let j = null;
        try { j = await res.json(); } catch (e) {}
        if (res.status >= 200 && res.status < 300) {
          if (!(await acked(j))) {
            flushUploadFailures(); resolve(j || {});
          }
        } else if (res.status === 401) {
          sessionExpired();
          fail(uploadErr("Your session expired — sign in again to post.", "session", 401));
        } else fail(uploadErr((j && j.detail) || ("API " + res.status), "server", res.status));
      } catch (e) {
        if (e && e.name === "AbortError")
          fail(uploadErr("Upload stalled — try again", "network", 0));
        else if (await recover()) return;
        else if (tries < 2) fetchRetry();
        else fail(uploadErr("Couldn't reach the server — tap to retry", "network", 0));
      } finally { clearTimeout(timer); }
    };
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    xhr.setRequestHeader("X-Init-Data", initData);
    if (pinToken) xhr.setRequestHeader("X-Pin-Token", pinToken);
    if (actAsHdr(path)["X-Act-As"])
      xhr.setRequestHeader("X-Act-As", actAsId());
    if (uploadId) xhr.setRequestHeader("X-Upload-Id", uploadId);
    xhr.upload.onprogress = e => {
      if (e.lengthComputable)
        prog(Math.round(e.loaded / e.total * 100));
    };
    xhr.upload.onload = () => prog(null);
    xhr.onload = async () => {
      let j = null;
      try { j = JSON.parse(xhr.responseText); } catch (e) {}
      if (xhr.status >= 200 && xhr.status < 300) {
        if (!(await acked(j))) {
          flushUploadFailures(); resolve(j || {});
        }
      } else if (xhr.status === 401) {
        sessionExpired();
        fail(uploadErr("Your session expired — sign in again to post.", "session", 401));
      } else fail(uploadErr((j && j.detail) || ("API " + xhr.status), "server", xhr.status));
    };
    xhr.onerror = () => onNet();
    xhr.timeout = 180000;
    xhr.ontimeout = () => onNet();
    xhr.send(fresh());
  });
}
// Phase 236: one shared failure surface for every upload site.
function showUploadError(el, err, retry, fallbackMsg) {
  if (!el) return;
  if (err && err.status === 401) {
    sessionExpired();
    el.textContent = "Your session expired — sign in again to post.";
    return;
  }
  if (err && err.kind === "network" && retry) {
    el.innerHTML = "";
    const t = document.createElement("span");
    t.textContent = err.message + (err.diagText || "") + " ";
    const b = document.createElement("button");
    b.type = "button";
    b.className = "upload-retry-btn";
    b.textContent = "↻ Retry";
    b.onclick = () => { el.textContent = ""; retry(); };
    el.append(t, b);
    return;
  }
  el.textContent = (err && err.message) || fallbackMsg;
}
function newUploadId() {
  return "u" + Date.now().toString(36) +
    Math.random().toString(36).slice(2, 10);
}
// Phase 33: shrink photos in-browser before upload;
// any failure falls back to the original file.
async function shrinkForUpload(file) {
  try {
    const isImg = /^image\//.test(file.type || "")
      || /\.(jpe?g|png|webp|gif|bmp)$/i.test(file.name || "");
    if (!file || !isImg) return file;
    if (/heic|heif/i.test(file.type)
        || /\.(heic|heif)$/i.test(file.name || "")) return file;
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((res, rej) => {
        const i = new Image();
        i.onload = () => res(i);
        i.onerror = rej;
        i.src = url;
      });
      const MAX = 1920;
      const scale = Math.min(
        1, MAX / Math.max(img.naturalWidth, img.naturalHeight));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.naturalWidth * scale);
      canvas.height = Math.round(img.naturalHeight * scale);
      const cx = canvas.getContext("2d");
      cx.drawImage(img, 0, 0, canvas.width, canvas.height);
      // Phase 342: a big PNG screenshot re-encodes as clear
      // JPEG q88 (PNG stays only when it has transparency) —
      // the multi-MB PNG was what the upload kept dying on.
      let alpha = false;
      try {
        const d = cx.getImageData(0, 0, canvas.width,
                                  canvas.height).data;
        for (let i = 3; i < d.length; i += 1604)
          if (d[i] < 250) { alpha = true; break; }
      } catch (e) {}
      const isPng = /png/i.test(file.type) && alpha;
      const blob = await new Promise(
        res => canvas.toBlob(res, isPng ? "image/png" : "image/jpeg",
                             0.88));
      if (!blob || blob.size >= file.size) {
        // Phase 343: in-memory copy, never the picker File.
        const buf = await file.arrayBuffer();
        return new File([buf], file.name || "photo.jpg",
          { type: file.type || "image/jpeg" });
      }
      const base = (file.name || "photo").replace(/\.\w+$/, "");
      return new File([blob], base + (isPng ? ".png" : ".jpg"),
                      { type: blob.type });
    } finally { URL.revokeObjectURL(url); }
  } catch (e) {
    try {
      const buf = await file.arrayBuffer();
      return new File([buf], file.name || "photo.jpg",
        { type: file.type || "image/jpeg" });
    } catch (e2) { return file; }
  }
}
function setStatus(msg) { $("status").textContent = msg || ""; }
// Phase 215 (owner): micro-interactions — one shared
function setBtnState(btn, state) {
  if (!btn) return;
  btn.classList.remove("is-loading", "is-success", "is-error");
  if (state === "loading") btn.classList.add("is-loading");
  else if (state === "success") {
    btn.classList.add("is-success");
    setTimeout(() => btn.classList.remove("is-success"), 1500);
  } else if (state === "error") {
    btn.classList.add("is-error");
    setTimeout(() => btn.classList.remove("is-error"), 400);
  }
}
function popOnce(el) {
  if (!el) return;
  el.classList.remove("just-on");
  void el.offsetWidth;
  el.classList.add("just-on");
  setTimeout(() => el.classList.remove("just-on"), 350);
}
// Phase 338 smooth: heart burst, keyboard lift (--kb),
// feed skeleton + retry, per-view scroll memory.
const reducedMotion = () => !!(window.matchMedia &&
  matchMedia("(prefers-reduced-motion: reduce)").matches);
// Phase 340: gentle Telegram haptics (like/win).
function haptic(kind) {
  try {
    const h = tg.HapticFeedback; if (!h) return;
    if (kind === "win") h.notificationOccurred("success");
    else h.impactOccurred("light");
  } catch (e) {}
}
window.nxHaptic = haptic;
function heartBurst(btn) {
  haptic("light");
  if (!btn || reducedMotion()) return;
  btn.classList.add("burst-host");
  for (let i = 0; i < 6; i++) {
    const s = document.createElement("span");
    s.className = "heart-bit"; s.textContent = "\u2665";
    s.style.setProperty("--dx", (i * 14 - 35) + "px");
    s.style.animationDelay = (i * 30) + "ms";
    btn.appendChild(s); setTimeout(() => s.remove(), 900);
  }
}
if (window.visualViewport) {
  const kbSync = () => document.documentElement.style
    .setProperty("--kb", Math.max(0, innerHeight -
      visualViewport.height - visualViewport.offsetTop) + "px");
  visualViewport.addEventListener("resize", kbSync);
  visualViewport.addEventListener("scroll", kbSync); kbSync();
}
const viewScroll = {};
function feedSkeleton() {
  const list = $("feed-list");
  if (!list || list.children.length) return;
  list.innerHTML = Array(3).fill('<div class="skel-card" ' +
    'aria-hidden="true"><div class="skel-line skel-w40"></div>' +
    '<div class="skel-media"></div><div class="skel-line"></div>' +
    '<div class="skel-line skel-w60"></div></div>').join("");
}
function feedRetry() {
  const list = $("feed-list");
  if (!list || !list.querySelector(".skel-card")) return;
  list.innerHTML = '<div class="feed-retry"><p>Could not load ' +
    'the feed. Check your connection.</p>' +
    '<button class="btn" id="feed-retry-btn">Retry</button></div>';
  $("feed-retry-btn").onclick = () => loadFeed(true);
}
// ---
// Phase 30 (owner report): a video kept playing after being
function pauseAllVideos(except) {
  document.querySelectorAll("video").forEach(v => {
    if (v !== except && !v.paused) v.pause();
  });
}
document.addEventListener("play", e => {
  if (e.target && e.target.tagName === "VIDEO") pauseAllVideos(e.target);
}, true);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) pauseAllVideos();
});
const feedVidObserver = new IntersectionObserver(entries => {
  entries.forEach(en => { if (!en.isIntersecting) en.target.pause(); });
}, { root: document.getElementById("app-scroll"), threshold: 0.2 });
// Phase 31 (owner request): UNIQUE view counting. The client fires
const viewedItems = new Set();
function markViewed(kind, id, onViews) {
  const key = kind + ":" + id;
  if (viewedItems.has(key)) return;
  viewedItems.add(key);
  api("/" + kind + "/" + id + "/view", { method: "POST" })
    .then(r => { if (onViews) onViews(r.views); })
    .catch(() => {});
}
// Phase 271: #view-admin leaves the DOM when it is not current — a node
let detachedAdmin = null;
function adminDetach() {
  const v = $("view-admin");
  if (!v) return;
  v.hidden = true;
  v.classList.add("admin-ghost-guard");
  v.setAttribute("inert", "");
  v.setAttribute("aria-hidden", "true");
  detachedAdmin = v;
  v.remove();
}
function adminAttach() {
  if (!detachedAdmin) return;
  const sc = $("app-scroll");
  if (!sc) return;
  sc.appendChild(detachedAdmin);
  detachedAdmin.classList.remove("admin-ghost-guard");
  detachedAdmin.removeAttribute("inert");
  detachedAdmin.removeAttribute("aria-hidden");
  detachedAdmin = null;
}
function showView(name, viaBack) {
  // Phase 146: leaving the profile view forgets the remembered
  // profile — only a reload while still on a profile restores it.
  if (name !== "profile") forgetProfile();
  // Phase 20: admin view refuses non-admins.
  if (name === "admin" && !(me && me.is_admin)) name = "feed";
  // Phase 77: back-button view stack.
  if (!viaBack && name !== currentView) {
    if (viewStack[viewStack.length - 1] !== currentView)
      viewStack.push(currentView);
    if (viewStack.length > 30) viewStack.shift();
  }
  const _sc338 = $("app-scroll");
  if (_sc338) viewScroll[currentView] = _sc338.scrollTop;
  currentView = name;
  // Phase 197: immersive game view.
  const _vg197 = $("view-game");
  if (_vg197) _vg197.classList.toggle("immersive", name === "game");
  if (document.body) document.body.classList.toggle("game-open", name === "game");
  // Phase 290: chat-open lets CSS pin the composer above the
  // bottom nav and lift the mascot clear of Send.
  if (document.body) document.body.classList.toggle("chat-open", name === "chat");
  mascotSync();  // Phase 246: a game hides the mascot button — stop the loop
  // Phase 156: the mascot tips follow the page — reset on switch.
  if (typeof mascotOnView === "function") mascotOnView(name);
  // Phase 30: no video may follow the member to another page.
  pauseAllVideos();
  // Phase 23/338: main views restore scroll, others top.
  const sc = $("app-scroll");
  if (sc && ["feed", "designs", "games", "tasks",
      "leaderboard", "profile"].includes(name))
    sc.scrollTop = viewScroll[name] || 0;
  else if (sc) sc.scrollTop = 0;
  // Phase 271: re-attach admin before the loop.
  adminAttach();
  const navFor = { feed: "nav-feed", videos: "nav-videos",
                   designs: "nav-design",
                   games: "nav-games",
                   game: "nav-games", tasks: "nav-tasks",
                   leaderboard: "nav-ranks", profile: "nav-me",
                   qr: "nav-me", saved: "nav-me" };
  ["feed", "videos", "designs", "search", "tasks", "leaderboard", "profile", "saved", "shared", "games", "game", "admin", "notifications", "messages", "chat", "assistant", "nearby", "qr", "trending", "settings", "blood", "skills", "habits", "services", "challenge90"].forEach(v => {
    $("view-" + v).hidden = v !== name;
  });
  if (name !== "admin") adminDetach(); // Phase 271: detach after hiding
  const _v338 = $("view-" + name);
  if (_v338 && !reducedMotion() &&
      !["game", "videos", "chat"].includes(name)) {
    _v338.classList.remove("view-in"); void _v338.offsetWidth;
    _v338.classList.add("view-in");
  }
  // Phase 281: highlight follows the view.
  const activeBtn = navFor[name];
  NAV_IDS.forEach(id =>
    $(id).classList.toggle("active", id === activeBtn));
  // Phase 281: hide the collapsed sidebar pill on sub-pages.
  $("glassbar").classList.toggle("gb-subpage", !["feed", "videos",
    "designs", "games", "tasks", "leaderboard",
    "profile"].includes(name));
  if (name !== "game" && typeof stopGame === "function") stopGame();
  if (name === "games" || name === "game") openGamesLazy();
  if (name === "feed" && !$("feed-list").children.length) loadFeed(true);
  if (name === "tasks") loadTasks();
  if (name === "qr") loadMyQr();
  if (name === "saved") loadSaved();
  if (name === "shared") loadShared();
  if (name === "admin") loadAdmin();
  if (name === "notifications") loadNotifications(true);
  if (name === "settings") loadSettings();
  if (name === "messages") loadMessages();
  if (name !== "chat") stopChatPoll();
  if (name === "videos") loadVideos(true);
  // Phase 282: cinema chrome — hidden while watching, back elsewhere.
  if (name === "videos") videosChromeHide();
  else videosChromeShow();
  if (name === "leaderboard") loadRanks();
  if (name === "designs") loadDesigns(true);
  if (name === "trending") loadTrending();
  if (name === "blood") loadBlood();
  if (name === "skills") loadSkills();
  if (name === "habits") loadHabits();
  if (name === "services") loadServices();
  if (name === "challenge90") loadChallenge90();
  if (name === "assistant") openAssistant();
  if (name !== "assistant") nexaStop();
  if (name === "nearby") openNearby();
  if (name !== "nearby") stopNearby();
  syncRainFx();
  moveNavPill();
  updateBackButton();
  // Phase 271: stale-tile guard — a sync reflow now + one layout
  // read on the next frame, so the compositor re-issues the paint
  // with the detached admin gone instead of reusing an old tile.
  if (sc) { void sc.offsetHeight; requestAnimationFrame(() => { void sc.offsetHeight; }); }
}
// ---------- Phase 77: the back button stays inside the app ----
// Telegram routes the Android back button to the app ONLY while
let viewStack = [];
let cmtSheetEl = null;  // Phase 334 comment sheet
let currentView = "feed";
function anyOverlayOpen() {
  const pop = $("design-pop");
  return !!cmtSheetEl
    || !$("reel-sheet-wrap").hidden
    || !$("design-sheet-wrap").hidden
    || !$("photo-viewer").hidden
    || (pop && !pop.hidden)
    || $("glassbar").classList.contains("open");
}
function updateBackButton() {
  if (!tg.BackButton) return;
  if (anyOverlayOpen() || viewStack.length || currentView !== "feed")
    tg.BackButton.show();
  else tg.BackButton.hide();
}
function onAppBack() {
  const pop = $("design-pop");
  if (!$("photo-viewer").hidden) closePhotoViewer();
  else if (pop && !pop.hidden) hideDesignPop();
  else if (cmtSheetEl) closeComments();
  else if (!$("reel-sheet-wrap").hidden) closeReelMenu();
  else if (!$("design-sheet-wrap").hidden) closeDesignSheet();
  else if ($("glassbar").classList.contains("open")) closeSidebar();
  else if (settingsDetailKey) renderSettingsHub();
  else if (viewStack.length) showView(viewStack.pop(), true);
  else if (currentView !== "feed") showView("feed", true);
  updateBackButton();
}
if (tg.BackButton) tg.BackButton.onClick(onAppBack);
// ---------- Phase 78: Nearby — live map of members around you --
// Opt-in only: nothing is sent or shown until the member turns
let nbMap = null, nbMeMarker = null, nbMarkers = {}, nbRouteLine = null;
let nbTimer = null, nbPos = null, nbSharing = false, nbTarget = null;
let nbGen = 0;  // Phase 313: Nearby open/leave generation guard
let nbLastSent = 0, nbLastLat = null, nbLastLon = null;
// Phase 246 (owner: phone heats up): the Nearby map is flat 2D
let nbInitPromise = null; // in-flight map initialisation
function nbClosePopups() {
  if (nbMap) nbMap.closePopup();
}
function nbWirePopupEl(el) {
  if (!el) return;
  const pb = el.querySelector("[data-nb-profile]");
  if (pb) pb.onclick = () => { nbClosePopups();
    openProfile(+pb.dataset.nbProfile); };
  const rb = el.querySelector("[data-nb-route]");
  if (rb) rb.onclick = () => {
    const m = nbMarkers[rb.dataset.nbRoute];
    if (m && m._nb) { nbClosePopups(); nbRoute(m._nb); }
  };
  // Phase 149: Street View — the popup's marker (or "me")
  // carries the point; the map popup closes first, then the
  // full-screen viewer opens over the map.
  const sv = el.querySelector("[data-nb-streetview]");
  if (sv) sv.onclick = () => {
    const id = sv.dataset.nbStreetview;
    let q = null;
    if (id === "me") {
      if (nbPos) q = { lat: nbPos.lat, lon: nbPos.lon, name: "You are here" };
    } else {
      const m = nbMarkers[id];
      if (m && m._nb) q = m._nb;
    }
    if (q) { nbClosePopups(); nbSVOpen(q.lat, q.lon, q.name || ""); }
  };
}
function nbGoTo(lat, lon, zoom) {
  if (nbMap) nbMap.setView([lat, lon], zoom);
}
function nbOpenPersonPopup(id) {
  const m = nbMarkers[id];
  if (m) m.openPopup();
}
function nbInit2D() {
  nbMap = L.map("nearby-map", { zoomControl: false });
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png",
    { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(nbMap);
  nbMap.setView([23.8103, 90.4125], 13);
  nbMap.on("popupopen", e => nbWirePopupEl(e.popup.getElement()));
}
function nbEnsureMap() {
  if (nbMap) {
    nbMap.invalidateSize();
    return Promise.resolve(true);
  }
  if (nbInitPromise) return nbInitPromise;
  nbInitPromise = (async () => {
    try {
      // Phase 214: fetch Leaflet on demand — the flat map is the
      // only map (Phase 246 removed the 3D attempt entirely).
      // A failed load falls through to the typeof L check below.
      await Promise.all([
        loadVendor("vendor/leaflet/leaflet.js?v=357"),
        loadVendorCSS("vendor/leaflet/leaflet.css?v=357")]);
      if (typeof L === "undefined") {
        nbSetStatus("The map is still loading — reopen Nearby in a moment.");
        return false;
      }
      nbInit2D();
      return true;
    } finally { nbInitPromise = null; }
  })();
  return nbInitPromise;
}
// Phase 149 (owner): Nearby Street View via Mapillary (free).
// Tapping Street View in a member popup opens a full-screen viewer
// "Mapillary contributors" + creator/date + "View on Mapillary".
const NB_SV_GRAPH = "https://graph.mapillary.com/images";
const NB_SV_FIELDS = "id,computed_geometry,thumb_1024_url,thumb_512_url,captured_at,creator,is_pano";
let nbSVViewer = null;
function nbSVToken() {
  return (me && me.mapillary_client_token) || "";
}
function nbSVWebGL() {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch (e) { return false; }
}
function nbSVCanInteractive() {
  try {
    return typeof mapillary !== "undefined" && !!mapillary.Viewer && nbSVWebGL();
  } catch (e) { return false; }
}
function nbSVPickNearest(lat, lon, imgs) {
  let best = null, bestD = Infinity;
  (imgs || []).forEach(im => {
    const g = im.computed_geometry || im.geometry;
    if (!g || !g.coordinates) return;
    const dLat = (g.coordinates[1] - lat) * 111320;
    const dLon = (g.coordinates[0] - lon) * 111320 * Math.cos(lat * Math.PI / 180);
    const d = dLat * dLat + dLon * dLon;
    if (d < bestD) { bestD = d; best = im; }
  });
  return best;
}
// Phase 182 (audit L18): the timeout ABORTS the fetch — the
// old Promise.race only stopped waiting while the request
// kept running in the background.
function nbFetchTimeout(url, ms) {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), ms);
  return fetch(url, { signal: ctl.signal })
    .finally(() => clearTimeout(timer));
}
// Phase 182 (audit M21/L18): the lookup has ONE overall
async function nbSVLookup(lat, lon) {
  // Lookup budget lives HERE (not at module scope) so the
  // Phase 149 node harness, which extracts this function
  // alone, still runs it.
  const NB_SV_LOOKUP_BUDGET_MS = 9000;
  const NB_SV_ATTEMPT_MS = 5000;
  const tok = nbSVToken();
  if (!tok) return null;
  const base = NB_SV_GRAPH + "?access_token=" + encodeURIComponent(tok) +
    "&fields=" + NB_SV_FIELDS;
  const deadline = Date.now() + NB_SV_LOOKUP_BUDGET_MS;
  const left = () => Math.max(0, deadline - Date.now());
  const get = async (url) => {
    const r = await nbFetchTimeout(
      url, Math.min(NB_SV_ATTEMPT_MS, left()));
    if (r.status === 401 || r.status === 403) return { auth: true };
    // Explicit `ok === false` only: a Response-like without ok
    // (the Phase 149 harness mock) must not read as an error;
    // real fetch always sets ok.
    if (r.ok === false) return { error: true };
    return r.json();
  };
  try {
    let j = await get(base + "&lat=" + lat + "&lng=" + lon +
      "&radius=50&limit=5");
    if (j && (j.auth || j.error)) return j;
    let imgs = (j && j.data) || [];
    if (!imgs.length && left() > 0) {
      // Radius search is capped at 50 m; widen to a small
      // bbox (0.003 deg square — far under the 0.01 deg API
      // limit) and take the nearest of those.
      const d = 0.0015;
      const bbox = [lon - d, lat - d, lon + d, lat + d].join(",");
      j = await get(base + "&bbox=" + bbox + "&limit=10");
      if (j && (j.auth || j.error)) return j;
      imgs = (j && j.data) || [];
    }
    return nbSVPickNearest(lat, lon, imgs);
  } catch (e) {
    // Timeout / network failure: not "no photo here" — the
    // lookup itself failed, so the caller shows the honest
    // line instead.
    return { error: true };
  }
}
function nbSVAttribution(img) {
  let by = "";
  const c = img && img.creator;
  if (typeof c === "string" && c) by = c;
  else if (c && typeof c === "object" && c.username) by = c.username;
  let date = "";
  if (img && img.captured_at) {
    try { date = new Date(img.captured_at).toISOString().slice(0, 10); } catch (e) {}
  }
  return {
    text: "© Mapillary contributors" + (by ? " · photo by " + by : "") +
      (date ? " · " + date : ""),
    link: "https://www.mapillary.com/app/?pKey=" + (img && img.id ? img.id : "")
  };
}
function nbSVShowNote(t) {
  const n = $("sv-note");
  if (!n) return;
  n.hidden = !t;
  n.textContent = t || "";
}
function nbSVHideNote() { nbSVShowNote(""); }
function nbSVShowStatic(img, why) {
  const box = $("sv-viewer");
  if (box) { box.hidden = true; box.innerHTML = ""; }
  const ph = $("sv-photo");
  if (ph) {
    ph.src = img.thumb_1024_url || img.thumb_512_url || "";
    ph.hidden = false;
  }
  nbSVShowNote(why || "");
}
async function nbSVOpen(lat, lon, label) {
  const ov = $("streetview");
  if (!ov) return;
  nbSVClose();
  ov.hidden = false;
  const t = $("sv-title");
  if (t) t.textContent = "Street View" + (label ? " — " + label : "");
  if (!nbSVToken()) {
    nbSVShowNote("Street View isn't set up yet — the Mapillary token is missing.");
    return;
  }
  nbSVShowNote("Looking for a street-level photo…");
  // Phase 214: MapillaryJS loads on demand, in parallel with
  // the photo lookup — a failed load falls back to the static
  // photo via nbSVCanInteractive() below, exactly as before.
  const svLib = Promise.all([
    loadVendor("vendor/mapillary/mapillary.js?v=357"),
    loadVendorCSS("vendor/mapillary/mapillary.css?v=357")]);
  const img = await nbSVLookup(lat, lon);
  if (img && img.auth) {
    nbSVShowNote("Couldn't load Street View — access was refused. "
      + "The Mapillary token may be invalid or revoked.");
    return;
  }
  if (img && img.error) {
    nbSVShowNote("Couldn't load Street View right now — "
      + "check your connection and try again.");
    return;
  }
  if (!img) {
    nbSVShowNote("No street-level photo here yet.");
    return;
  }
  const att = nbSVAttribution(img);
  const cr = $("sv-credit");
  if (cr) cr.textContent = att.text;
  const lk = $("sv-mapillary-link");
  if (lk) lk.href = att.link;
  await svLib;
  if (nbSVCanInteractive()) {
    let ok = false;
    try {
      const box = $("sv-viewer");
      box.hidden = false;
      const viewer = new mapillary.Viewer({
        accessToken: nbSVToken(), container: box,
        imageId: String(img.id), component: { cover: false }
      });
      nbSVViewer = viewer;
      ok = await Promise.race([
        viewer.moveTo(String(img.id)).then(() => true, () => false),
        new Promise(res => setTimeout(() => res(false), 10000))
      ]);
      if (!ok) { try { viewer.remove(); } catch (e) {} nbSVViewer = null; }
    } catch (e) {
      try { if (nbSVViewer) nbSVViewer.remove(); } catch (e2) {}
      nbSVViewer = null;
    }
    if (ok) { nbSVHideNote(); return; }
  }
  nbSVShowStatic(img, "Interactive view needs WebGL on this phone — showing the photo instead.");
}
function nbSVClose() {
  if (nbSVViewer) { try { nbSVViewer.remove(); } catch (e) {} nbSVViewer = null; }
  const box = $("sv-viewer");
  if (box) { box.hidden = true; box.innerHTML = ""; }
  const ph = $("sv-photo");
  if (ph) { ph.hidden = true; ph.src = ""; }
  nbSVHideNote();
  const ov = $("streetview");
  if (ov) ov.hidden = true;
}
const NB_DIRS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
function nbDir(b) { return NB_DIRS[Math.round(b / 45) % 8]; }
function nbEsc(t) { const d = document.createElement("div");
  d.textContent = t == null ? "" : String(t); return d.innerHTML; }
// Phase 80 (owner's pick: Sample F — Story Circles): markers
// are bubble pins carrying the member's photo; the stories row
// up top mirrors the same people.
const NB_PALS = [["#81C7FF", "#1E88E5"], ["#FFCC80", "#FB8C00"],
                 ["#B39DFF", "#673AB7"], ["#8CE8C3", "#00A86B"],
                 ["#FFABBC", "#E84393"]];
function nbPal(id) { return NB_PALS[Math.abs(id) % NB_PALS.length]; }
function nbAvaHTML(q, cls) {
  if (q.photo_file_id)
    return '<img class="' + cls + '" src="' +
      mediaUrl(q.photo_file_id, {thumb: true}) + '" alt="">';
  const pal = nbPal(q.id);
  return '<span class="' + cls + ' nb-ini" style="background:linear-gradient(160deg,' +
    pal[0] + "," + pal[1] + ')">' +
    nbEsc((q.name || "?").trim().charAt(0).toUpperCase()) + "</span>";
}
function nbBubbleIcon(q) {
  return L.divIcon({ className: "nb-wrap",
    html: '<div class="nb-pin">' + nbAvaHTML(q, "nb-pin-img") + "</div>",
    iconSize: [46, 56], iconAnchor: [23, 52], popupAnchor: [0, -50] });
}
function nbMePinHTML() {
  return '<div class="nb-me-pin"><svg viewBox="0 0 24 24" width="24" height="24" fill="#fff"><circle cx="12" cy="8" r="4.2"/><path d="M3.5 20.5c.8-4 4.2-6 8.5-6s7.7 2 8.5 6"/></svg></div>';
}
function nbMeIcon() {
  return L.divIcon({ className: "nb-wrap",
    html: nbMePinHTML(),
    iconSize: [46, 46], iconAnchor: [23, 23] });
}
function nbGeo(res) {
  if (!navigator.geolocation) return res(null);
  navigator.geolocation.getCurrentPosition(
    q => res({ lat: q.coords.latitude, lon: q.coords.longitude }),
    () => res(null),
    { enableHighAccuracy: true, timeout: 12000, maximumAge: 30000 });
}
function nbLocate() {
  // Telegram's LocationManager (Bot API 8.0+) where offered,
  // the browser geolocation API everywhere else.
  return new Promise(res => {
    const lm = tg.LocationManager;
    if (!lm) return nbGeo(res);
    const go = () => {
      if (lm.isLocationAvailable)
        lm.getLocation(d => d
          ? res({ lat: d.latitude, lon: d.longitude }) : nbGeo(res));
      else nbGeo(res);
    };
    if (lm.isInited) go(); else lm.init(go);
  });
}
function nbSetStatus(t) { const el = $("nearby-status"); if (el) el.textContent = t; }
function nbPaintToggle() { $("nearby-toggle").classList.toggle("on", nbSharing); }
async function nbSendLocation() {
  if (!nbSharing || !nbPos) return;
  const now = Date.now();
  const moved = nbLastLat === null ? 9999 :
    (Math.abs(nbPos.lat - nbLastLat) + Math.abs(nbPos.lon - nbLastLon)) * 111320;
  if (now - nbLastSent < 25000 && moved < 15) return;
  nbLastSent = now; nbLastLat = nbPos.lat; nbLastLon = nbPos.lon;
  try { await api("/me/location", { method: "POST", body: JSON.stringify(
    { lat: nbPos.lat, lon: nbPos.lon, share: true }) }); } catch (e) {}
}
function nbPaintPeople(people) {
  const seen = {};
  people.forEach(q => {
    seen[q.id] = 1;
    const popup = '<div class="nb-pop"><b>' + nbEsc(q.name) + "</b>" +
      (q.username ? '<div class="muted">@' + nbEsc(q.username) + "</div>" : "") +
      '<div class="nb-pop-meta">' + nbDir(q.bearing) + " · " +
      q.distance_m + " m away</div>" +
      '<button class="nb-pop-btn" data-nb-profile="' + q.id +
      '">' + icon("user") + ' View profile</button>' +
      '<button class="nb-pop-btn alt" data-nb-route="' + q.id +
      '">Show route</button>' +
      '<button class="nb-pop-btn" data-nb-streetview="' + q.id +
      '">' + icon("camera") + ' Street View</button></div>';
    // Phase 246: markers live on the flat Leaflet map.
    if (nbMarkers[q.id]) {
      nbMarkers[q.id].setLatLng([q.lat, q.lon]);
      nbMarkers[q.id].setPopupContent(popup);
      nbMarkers[q.id]._nb = q;
    } else {
      const m = L.marker([q.lat, q.lon],
        { icon: nbBubbleIcon(q) }).addTo(nbMap);
      m.bindPopup(popup); m._nb = q; nbMarkers[q.id] = m;
    }
  });
  // Phase 246: drop stale markers from the flat map.
  Object.keys(nbMarkers).forEach(id => {
    if (!seen[id]) { if (nbMap) nbMap.removeLayer(nbMarkers[id]); delete nbMarkers[id]; }
  });
  nbPaintStories(people);
  const list = $("nearby-list");
  list.innerHTML = "";
  if (!people.length) {
    list.innerHTML = '<p class="muted nb-empty">No one nearby right now. ' +
      "When other members open Nexora within 500 metres of you with " +
      "sharing on, they appear here.</p>";
    nbSetStatus("Sharing is on — nobody within 500 m right now.");
    return;
  }
  people.forEach(q => {
    const row = document.createElement("div");
    row.className = "nb-card";
    row.innerHTML = nbAvaHTML(q, "nb-card-ava") +
      '<span class="nb-row-main"><b class="vname"><span class="vname-text">' + nbEsc(q.name) +
      '</span>' + (q.verified ? '<span class="verified">✔</span>' : "") +
      '</b><span class="muted">' +
      (q.username ? "@" + nbEsc(q.username) + "  ·  " : "") +
      nbDir(q.bearing) + "  ·  " + q.distance_m + " m</span></span>" +
      '<button class="nb-route-btn">Route</button>';
    // Phase 147: list rows pan the live engine.
    row.onclick = () => { nbGoTo(q.lat, q.lon, 17);
      nbOpenPersonPopup(q.id); };
    row.querySelector(".nb-route-btn").onclick = e => {
      e.stopPropagation();
      if (nbMarkers[q.id]) nbRoute(nbMarkers[q.id]._nb);
    };
    list.append(row);
  });
  fitVerifiedNames(list);
  nbSetStatus("Sharing is on — " + people.length +
    " member(s) within 500 m.");
}
function nbPaintStories(people) {
  const head = $("nearby-stories-head");
  const wrap = $("nearby-stories");
  wrap.innerHTML = "";
  if (!people.length) { head.hidden = true; return; }
  head.hidden = false;
  $("nearby-count").textContent = people.length + " online";
  people.forEach((q, i) => {
    const b = document.createElement("button");
    b.className = "nb-story";
    b.innerHTML = '<span class="nb-ring r' + (i % 4) + '">' +
      '<span class="nb-ring-in">' + nbAvaHTML(q, "nb-story-img") +
      "</span></span>" +
      '<span class="nb-story-name">' +
      nbEsc((q.name || "").split(" ")[0]) + "</span>" +
      '<span class="nb-story-dist">' + q.distance_m + " m</span>";
    // Phase 147: story circles pan the live engine.
    b.onclick = () => { nbGoTo(q.lat, q.lon, 17);
      nbOpenPersonPopup(q.id); };
    wrap.append(b);
  });
  const inv = document.createElement("button");
  inv.className = "nb-story";
  inv.innerHTML = '<span class="nb-ring invite"><span class="nb-ring-in">' +
    '<span class="nb-story-img nb-plus">+</span></span></span>' +
    '<span class="nb-story-name">Invite</span>' +
    '<span class="nb-story-dist">&nbsp;</span>';
  inv.onclick = () => {
    const url = "https://t.me/share/url?url=" +
      encodeURIComponent("https://t.me/NexoraSocial_bot") +
      "&text=" + encodeURIComponent("Join me on Nexora Social!");
    if (tg.openLink) tg.openLink(url); else window.open(url);
  };
  wrap.append(inv);
}
async function nbRefresh() {
  if (!nbSharing || currentView !== "nearby") return;
  const pos = await nbLocate();
  // Phase 313 (audit): left Nearby while locating — send nothing.
  if (!nbSharing || currentView !== "nearby") return;
  if (pos) {
    nbPos = pos;
    nbSendLocation();
    // Phase 246: the 'You are here' pin lives on the flat map.
    if (nbMap) {
      if (!nbMeMarker) {
        nbMeMarker = L.marker([pos.lat, pos.lon],
          { icon: nbMeIcon() }).addTo(nbMap);
        nbMeMarker.bindPopup("<b>You are here</b><br><button class=\"nb-pop-btn\" data-nb-streetview=\"me\">" + icon("camera") + " Street View</button>");
        nbMap.setView([pos.lat, pos.lon], 16);
      } else nbMeMarker.setLatLng([pos.lat, pos.lon]);
    }
  }
  let r;
  try { r = await api("/me/nearby"); } catch (e) { return; }
  if (!r.sharing) {
    nbSharing = false; nbPaintToggle();
    nbSetStatus("Off — nobody can see you on the map.");
    return;
  }
  nbPaintPeople(r.people || []);
  if (nbTarget) {
    const t = (r.people || []).find(q => q.id === nbTarget);
    if (t) nbRoute(t, true); else nbClearRoute();
  }
}
async function nbRoute(q, silent) {
  if (!nbPos || !nbMap) return;
  nbTarget = q.id;
  // Phase 182 (audit L17): the FOOT profile — the URL used
  // to say driving on the routed-foot service while the label
  // says "Walking route" and the PRD says foot routing.
  const url = "https://routing.openstreetmap.de/routed-foot/route/v1/" +
    "foot/" + nbPos.lon + "," + nbPos.lat + ";" + q.lon + "," +
    q.lat + "?overview=full&geometries=geojson";
  let pts = null, dist = q.distance_m, dur = null;
  try {
    const resp = await fetch(url);
    const j = await resp.json();
    if (j.routes && j.routes[0]) {
      pts = j.routes[0].geometry.coordinates.map(c => [c[1], c[0]]);
      dist = Math.round(j.routes[0].distance);
      dur = Math.max(1, Math.round(j.routes[0].duration / 60));
    }
  } catch (e) {}
  if (!pts) pts = [[nbPos.lat, nbPos.lon], [q.lat, q.lon]];
  // Phase 246: the route is a blue line on the flat map.
  if (nbRouteLine) nbMap.removeLayer(nbRouteLine);
  nbRouteLine = L.polyline(pts, { color: "#3E8FD0", weight: 5,
    opacity: .9, dashArray: dur === null ? "2 8" : null }).addTo(nbMap);
  if (!silent) nbMap.fitBounds(nbRouteLine.getBounds(),
    { padding: [30, 30] });
  const bar = $("nearby-route");
  bar.hidden = false;
  bar.innerHTML = "Walking route to <b>" + nbEsc(q.name) + "</b>: " +
    dist + " m" + (dur ? " · about " + dur + " min" : "") +
    ' <button class="nb-route-x" id="nb-route-x">✕ Clear</button>';
  $("nb-route-x").onclick = nbClearRoute;
}
function nbClearRoute() {
  nbTarget = null;
  if (nbRouteLine && nbMap) nbMap.removeLayer(nbRouteLine);
  nbRouteLine = null;
  $("nearby-route").hidden = true;
}
async function openNearby() {
  // Phase 313 (audit): generation guard — leaving during the
  // Leaflet load must not resume here, start the timer, or keep
  // sending location from other pages.
  const gen = ++nbGen;
  const live = () => gen === nbGen && currentView === "nearby";
  // Phase 246: the flat map is ready before any people or route
  // is painted, so a slow Leaflet load can never paint markers
  // onto a missing map.
  const ok = await nbEnsureMap();
  if (!ok || !live()) return;
  setTimeout(() => {
    if (nbMap && live()) nbMap.invalidateSize();
  }, 60);
  api("/me/nearby").then(r => {
    if (!live()) return;
    nbSharing = !!r.sharing;
    nbPaintToggle();
    nbSetStatus(nbSharing ? "Sharing is on."
      : "Off — nobody can see you on the map.");
    if (nbSharing) nbRefresh();
  }).catch(() => {});
  if (nbTimer) clearInterval(nbTimer);
  nbTimer = setInterval(() => {
    if (nbSharing && live()) nbRefresh();
  }, 20000);
}
function stopNearby() {
  nbGen++;  // Phase 313: invalidate any in-flight openNearby
  if (nbTimer) { clearInterval(nbTimer); nbTimer = null; }
}
$("nearby-toggle").onclick = async () => {
  if (nbSharing) {
    nbSharing = false;
    nbPaintToggle();
    nbClearRoute();
    // Phase 246: turning sharing off clears the map markers.
    Object.keys(nbMarkers).forEach(id => {
      if (nbMap) nbMap.removeLayer(nbMarkers[id]);
      delete nbMarkers[id];
    });
    $("nearby-list").innerHTML = "";
    $("nearby-stories").innerHTML = "";
    $("nearby-stories-head").hidden = true;
    nbSetStatus("Off — nobody can see you on the map.");
    try { await api("/me/location", { method: "POST", body: JSON.stringify(
      { lat: 0, lon: 0, share: false }) }); } catch (e) {}
    return;
  }
  nbSetStatus("Getting your location… allow the permission if asked.");
  const pos = await nbLocate();
  if (!pos) {
    nbSetStatus("Location is not available. Turn on your phone's " +
      "location and allow it for Telegram, then try again.");
    return;
  }
  nbPos = pos;
  try {
    const r = await api("/me/location", { method: "POST",
      body: JSON.stringify({ lat: pos.lat, lon: pos.lon, share: true }) });
    if (r && r.sharing) {
      nbSharing = true;
      nbPaintToggle();
      nbLastSent = Date.now(); nbLastLat = pos.lat; nbLastLon = pos.lon;
      nbRefresh();
    }
  } catch (e) { nbSetStatus("Could not turn sharing on — try again."); }
};
// Phase 149: Street View close button (the overlay is a plain
// fixed div — closing it returns to the map exactly as it was).
const svCloseBtn = $("sv-close");
if (svCloseBtn) svCloseBtn.onclick = nbSVClose;
const NAV_IDS = ["nav-feed", "nav-videos", "nav-design", "nav-games", "nav-tasks",
                 "nav-ranks", "nav-me"];
function moveNavPill() {
  const pill = $("nav-pill");
  if (!pill) return;
  const idx = NAV_IDS.findIndex(id => $(id) && $(id).classList.contains("active"));
  if (idx < 0) { pill.style.opacity = "0"; return; }
  pill.style.opacity = "1";
  pill.style.transform = "translateX(" + idx * 100 + "%)";
}
function verifiedBadge() {
  const b = document.createElement("span");
  b.className = "verified";
  b.textContent = "✓";
  b.title = "Verified";
  return b;
}
// Phase 221: ONE inline-SVG line-icon set for the Feed (unslop
// icon pass) — the sprite lives in index.html; icon() returns
// the <svg> markup for a symbol. 18px, 1.5 stroke,
// currentColor; a liked heart is filled by CSS
// (fill: currentColor on the svg). User content is NEVER
// passed through here — names/captions ride text nodes.
function icon(n) {
  return '<svg class="ic" aria-hidden="true"><use href="#ic-' + n +
    '"></use></svg>';
}
// Phase 160: ONE shared verified-name fit for the whole app
const VNAME_FLOOR = 12;
function fitVerifiedNames(root) {
  const scope = root || document;
  scope.querySelectorAll(".vname-text").forEach(text => {
    text.style.fontSize = "";
    const base = parseFloat(getComputedStyle(text).fontSize) || 16;
    let size = base;
    while (size > VNAME_FLOOR &&
           text.scrollWidth > text.clientWidth) {
      size -= 0.5;
      text.style.fontSize = size + "px";
    }
    if (size >= base) text.style.fontSize = "";
  });
}
// Card/row builders schedule their fit for the next frame,
// when the element is attached and laid out.
function fitVerifiedNamesSoon(el) {
  requestAnimationFrame(() => fitVerifiedNames(el || document));
}
let vnameFitTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(vnameFitTimer);
  vnameFitTimer = setTimeout(() => fitVerifiedNames(), 150);
});
if (document.fonts && document.fonts.ready) {
  document.fonts.ready.then(() => fitVerifiedNames());
}
function avatarEl(name, id, big, photoId) {
  if (photoId) {
    const img = document.createElement("img");
    img.className = "avatar" + (big ? " big" : "");
    img.src = mediaUrl(photoId, {thumb: true});
    img.alt = name || "";
    img.loading = "lazy";
    img.draggable = false;
    // Phase 112 (owner): tap a profile picture to see it big.
    // stopPropagation so a tap opens the viewer instead of the
    // parent's action (open profile / open chat); pointerdown/up
    // stopPropagation (Phase 99 pattern) so a hold on the avatar
    // never arms a parent card's long-press menu.
    img.onclick = e => { e.stopPropagation();
      openPhotoViewer(photoId, name); };
    img.addEventListener("pointerdown", e => e.stopPropagation());
    img.addEventListener("pointerup", e => e.stopPropagation());
    img.onerror = () => img.replaceWith(avatarEl(name, id, big));
    return img;
  }
  const el = document.createElement("div");
  el.className = "avatar" + (big ? " big" : "");
  const parts = (name || "?").trim().split(/\s+/);
  el.textContent = (parts[0][0] || "?") + (parts.length > 1 ? parts[parts.length - 1][0] : "");
  // Phase 221 (unslop): initials are one solid theme tile,
  // never a random-hue gradient.
  el.classList.add("avatar-initials");
  return el;
}
// ---------- Phase 112: full-screen profile photo viewer ---
let pvList = null, pvIdx = 0;
function openPhotoViewer(photoId, name, list, index) {
  $("pv-img").src = mediaUrl(photoId);
  $("pv-img").alt = name || "Profile photo";
  $("pv-name").textContent = name || "";
  pvList = (list && list.length > 1) ? list : null;
  pvIdx = index || 0;
  $("pv-count").textContent = pvList ? (pvIdx + 1) + "/" + pvList.length : "";
  $("pv-prev").hidden = !pvList;
  $("pv-next").hidden = !pvList;
  $("photo-viewer").hidden = false;
  updateBackButton();
}
function paintPhotoViewer(name) {
  const it = pvList ? pvList[pvIdx] : null;
  if (!it) return;
  $("pv-img").src = mediaUrl(it.file_id);
  $("pv-img").alt = name || "Photo";
  $("pv-name").textContent = name || "";
  $("pv-count").textContent = (pvIdx + 1) + "/" + pvList.length;
}
function stepPhotoViewer(d) {
  if (!pvList) return;
  pvIdx = (pvIdx + d + pvList.length) % pvList.length;
  paintPhotoViewer();
}
function closePhotoViewer() {
  const v = $("photo-viewer");
  if (v.hidden) return;
  v.hidden = true;
  $("pv-img").src = "";
  pvList = null;
  updateBackButton();
}
$("photo-viewer").onclick = () => closePhotoViewer();
$("pv-close").onclick = e => { e.stopPropagation(); closePhotoViewer(); };
$("pv-prev").onclick = e => { e.stopPropagation(); stepPhotoViewer(-1); };
$("pv-next").onclick = e => { e.stopPropagation(); stepPhotoViewer(1); };
// ---------------------------------------------------------------- posts ---
// --- phase 123 --
// A poll rides under the caption — tappable options with live
// percentage bars. Before voting the options are buttons; after
// voting the results stay, the member's own choice is marked,
// and the rows stop being clickable (a vote is final).
function pollBlock(p) {
  const box = document.createElement("div");
  box.className = "poll-block";
  const q = document.createElement("div");
  q.className = "poll-q";
  q.innerHTML = icon("chart-bar") + " ";
  q.appendChild(document.createTextNode(p.poll.question));
  const paint = () => {
    box.innerHTML = "";
    box.appendChild(q);
    const total = p.poll.total_votes || 0;
    p.poll.options.forEach(o => {
      const pct = total ? Math.round(o.votes * 100 / total) : 0;
      const rowEl = document.createElement("button");
      rowEl.className = "poll-opt" +
        (p.poll.voted_option_id === o.id ? " voted" : "");
      rowEl.type = "button";
      const fill = document.createElement("span");
      fill.className = "poll-fill";
      fill.style.width = pct + "%";
      const label = document.createElement("span");
      label.className = "poll-label";
      label.textContent = o.text;
      const num = document.createElement("span");
      num.className = "poll-num";
      num.textContent = (p.poll.voted_option_id != null
        ? pct + "% · " + o.votes
        : o.votes + (o.votes === 1 ? " vote" : " votes"));
      rowEl.append(fill, label, num);
      if (p.poll.voted_option_id == null) {
        rowEl.onclick = async () => {
          try {
            const r = await api("/posts/" + p.id + "/poll/vote",
              { method: "POST",
                body: JSON.stringify({ option_id: o.id }) });
            p.poll = r;
            paint();
          } catch (e) { setStatus("Could not vote."); }
        };
      } else rowEl.disabled = true;
      box.appendChild(rowEl);
    });
    const foot = document.createElement("div");
    foot.className = "poll-foot";
    foot.textContent = total + (total === 1 ? " vote" : " votes") +
      (p.poll.voted_option_id != null ? " · You voted ✓" : "");
    box.appendChild(foot);
  };
  paint();
  return box;
}
// Phase 170: @mentions — render a caption/comment with tappable
// mention links. Only usernames the server resolved (mentions)
// become links; unknown names stay plain text. The text is
// escaped by construction (text nodes only, never innerHTML).
function renderRichText(el, text, mentions) {
  el.innerHTML = "";
  const list = (mentions || []).filter(m => m && m.username);
  if (!text) return;
  if (!list.length) { el.textContent = text; return; }
  const byName = {};
  list.forEach(m => { byName[m.username.toLowerCase()] = m; });
  const re = /(^|[^\w@])@([A-Za-z0-9_]{3,32})/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    const hit = byName[m[2].toLowerCase()];
    if (!hit) continue;
    const at = m.index + m[1].length;
    if (at > last) el.appendChild(document.createTextNode(text.slice(last, at)));
    const a = document.createElement("a");
    a.className = "mention";
    a.href = "javascript:void(0)";
    a.textContent = "@" + m[2];
    a.onclick = (e) => { e.stopPropagation(); openProfile(hit.telegram_id); };
    el.appendChild(a);
    last = at + 1 + m[2].length;
  }
  if (last < text.length) el.appendChild(document.createTextNode(text.slice(last)));
}
// Phase 170: @ autocomplete — type @ + a prefix in the composer
// or a comment box and pick a member from the dropdown (uses the
// existing GET /search). Tap inserts "@username ".
function attachMentionAutocomplete(ta) {
  if (!ta || ta._mentionWired) return;
  ta._mentionWired = true;
  let drop = null, timer = null;
  const close = () => { if (drop) { drop.remove(); drop = null; } };
  ta.addEventListener("input", () => {
    clearTimeout(timer);
    const pos = ta.selectionStart;
    const before = ta.value.slice(0, pos == null ? 0 : pos);
    const m = /@([A-Za-z0-9_]{1,32})$/.exec(before);
    if (!m) { close(); return; }
    timer = setTimeout(async () => {
      try {
        const d = await api("/search?q=" + encodeURIComponent(m[1]));
        const users = (d.users || []).filter(u => u.username).slice(0, 5);
        close();
        if (!users.length) return;
        drop = document.createElement("div");
        drop.className = "mention-drop";
        users.forEach(u => {
          const b = document.createElement("button");
          b.type = "button";
          b.textContent = "@" + u.username + (u.first_name ? " — " + u.first_name : "");
          b.addEventListener("mousedown", (e) => {
            e.preventDefault();
            const start = pos - m[1].length - 1;
            ta.value = ta.value.slice(0, start) + "@" + u.username + " " + ta.value.slice(pos);
            ta.focus();
            ta.selectionStart = ta.selectionEnd = start + u.username.length + 2;
            close();
          });
          drop.appendChild(b);
        });
        const r = ta.getBoundingClientRect();
        drop.style.left = Math.max(8, r.left) + "px";
        drop.style.top = (r.bottom + 4) + "px";
        document.body.appendChild(drop);
      } catch (e) { close(); }
    }, 200);
  });
  ta.addEventListener("blur", () => setTimeout(close, 250));
}
attachMentionAutocomplete($("composer-text"));
// Phase 171: albums — one photo renders exactly as before;
// 2-10 photos render as a swipeable carousel (dots + counter).
function albumItems(p) {
  if (p.media && p.media.length) {
    return p.media.slice().sort((a, b) => (a.position || 0) - (b.position || 0));
  }
  if (p.media_file_id) return [{ file_id: p.media_file_id, media_type: p.type, position: 0 }];
  return [];
}
function albumFrame(p) {
  const items = albumItems(p);
  const frame = document.createElement("div");
  frame.className = "post-media";
  if (items.length <= 1) {
    const img = document.createElement("img");
    img.src = mediaUrl(items[0].file_id, {feed: true});
    img.loading = "lazy";
    img.alt = "photo";
    img.onclick = () => openPhotoViewer(items[0].file_id, "", items, 0);
    frame.appendChild(img);
    return frame;
  }
  const track = document.createElement("div");
  track.className = "carousel-track";
  items.forEach((it, i) => {
    const img = document.createElement("img");
    img.src = mediaUrl(it.file_id, {feed: true});
    img.loading = "lazy";
    img.alt = "photo " + (i + 1);
    img.onclick = () => openPhotoViewer(it.file_id, "", items, i);
    track.appendChild(img);
  });
  frame.appendChild(track);
  const dots = document.createElement("div");
  dots.className = "carousel-dots";
  const count = document.createElement("div");
  count.className = "carousel-count";
  let idx = 0;
  const paint = () => {
    track.style.transform = "translateX(-" + (idx * 100) + "%)";
    count.textContent = (idx + 1) + "/" + items.length;
    [...dots.children].forEach((d, i) => d.classList.toggle("on", i === idx));
  };
  items.forEach((_, i) => {
    const d = document.createElement("button");
    d.className = "carousel-dot";
    d.onclick = (e) => { e.stopPropagation(); idx = i; paint(); };
    dots.appendChild(d);
  });
  const prev = document.createElement("button");
  prev.className = "carousel-arrow left";
  prev.textContent = "‹";
  prev.onclick = (e) => { e.stopPropagation(); idx = (idx - 1 + items.length) % items.length; paint(); };
  const next = document.createElement("button");
  next.className = "carousel-arrow right";
  next.textContent = "›";
  next.onclick = (e) => { e.stopPropagation(); idx = (idx + 1) % items.length; paint(); };
  frame.append(prev, next, dots, count);
  let sx = null;
  track.addEventListener("touchstart", (e) => { sx = e.touches[0].clientX; }, { passive: true });
  track.addEventListener("touchend", (e) => {
    if (sx == null) return;
    const dx = e.changedTouches[0].clientX - sx;
    if (Math.abs(dx) > 40) idx = (idx + (dx < 0 ? 1 : -1) + items.length) % items.length;
    sx = null; paint();
  }, { passive: true });
  paint();
  return frame;
}
// Phase 334: post time on every card (postSub).
function postTime(iso, full) {
  if (!iso) return "";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso + "Z");
  if (isNaN(d)) return "";
  const abs = d.toLocaleDateString(undefined,
    { day: "numeric", month: "short", year: "numeric" }) + " \u00b7 " +
    d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (full) return abs;
  const s = Math.max(0, (Date.now() - d) / 1000);
  return s < 60 ? "just now" : s < 3600 ? Math.floor(s / 60) + "m ago"
    : s < 86400 ? Math.floor(s / 3600) + "h ago"
    : s < 604800 ? Math.floor(s / 86400) + "d ago" : abs;
}
function postSub(p) {
  const who = p.author_username ? "@" + p.author_username : "";
  const when = p.created_at ? postTime(p.created_at) : "";
  return who && when ? who + " \u00b7 " + when : who || when;
}
// Phase 334/336: comment bottom sheet (posts + reels).
function closeComments() {
  if (cmtSheetEl) { cmtSheetEl.remove(); cmtSheetEl = null; }
  const sc = $("app-scroll");
  if (sc && $("reel-sheet-wrap").hidden &&
      $("design-sheet-wrap").hidden)
    sc.classList.remove("sheet-open");
  updateBackButton();
}
async function openComments(p, onCount) {
  closeComments();
  const wrap = mkEl("div", "cmt-sheet");
  const panel = mkEl("div", "cmt-panel");
  cmtSheetEl = wrap;
  wrap.onclick = e => { if (e.target === wrap) closeComments(); };
  const head = mkEl("div", "cmt-head");
  head.append(mkEl("span", "cmt-handle"),
    mkEl("span", "cmt-title", "Comments"));
  let dragY = null;
  head.addEventListener("touchstart", e => {
    dragY = e.touches[0].clientY; }, { passive: true });
  head.addEventListener("touchmove", e => {
    if (dragY == null) return;
    const dy = Math.max(0, e.touches[0].clientY - dragY);
    panel.style.transform = "translateY(" + dy + "px)";
  }, { passive: true });
  head.addEventListener("touchend", e => {
    const dy = dragY == null ? 0
      : e.changedTouches[0].clientY - dragY;
    dragY = null; panel.style.transform = "";
    if (dy > 70) closeComments();
  }, { passive: true });
  const post = mkEl("button", "cmt-post");
  const who = mkEl("span", "post-who");
  const nm = mkEl("span", "post-name vname");
  nm.appendChild(mkEl("span", "vname-text", p.author_name));
  if (p.author_verified) nm.appendChild(verifiedBadge());
  const sub = mkEl("span", "post-sub", postSub(p));
  sub.title = postTime(p.created_at, true);
  who.append(nm, sub);
  if (p.caption) {
    const cap = mkEl("span", "cmt-caption");
    renderRichText(cap, p.caption, p.mentions);
    who.appendChild(cap);
  }
  post.append(avatarEl(p.author_name, p.author_id, false,
    p.author_photo), who);
  post.onclick = () => { closeComments(); openProfile(p.author_id); };
  const list = mkEl("div", "cmt-list");
  const hint = mkEl("p", "hint cmt-empty", "Loading comments\u2026");
  list.appendChild(hint);
  let replyTarget = null;
  const replyChip = mkEl("div", "reply-chip"); replyChip.hidden = true;
  const paintReplyChip = () => {
    replyChip.hidden = !replyTarget;
    if (replyTarget) replyChip.textContent =
      "Replying to " + replyTarget.author_name + "  \u2715";
  };
  replyChip.onclick = () => { replyTarget = null; paintReplyChip(); };
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = "What do you think of this?";
  input.maxLength = 500;
  attachMentionAutocomplete(input);
  const addText = t => { input.value += t; input.focus(); };
  const emojis = mkEl("div", "cmt-emojis");
  ["\u2764\uFE0F", "\uD83D\uDE4C", "\uD83D\uDD25",
   "\uD83D\uDC4F", "\uD83D\uDE0D", "\uD83D\uDE2E",
   "\uD83D\uDE02", "\uD83E\uDD70"].forEach(e => {
    const b = mkEl("button", "cmt-emoji", e);
    b.title = "Add emoji"; b.onclick = () => addText(e);
    emojis.appendChild(b);
  });
  const form = mkEl("div", "comment-form");
  if (me) form.appendChild(avatarEl(me.first_name,
    me.telegram_id, false, me.photo_file_id));
  const imgB = mkEl("button", "cmt-tool");
  imgB.title = "Add picture emoji"; imgB.innerHTML = icon("image");
  imgB.onclick = () => addText("\uD83D\uDDBC\uFE0F");
  const gifB = mkEl("button", "cmt-tool", "GIF");
  gifB.title = "Add GIF emoji";
  gifB.onclick = () => addText("\uD83C\uDFAC");
  const send = mkEl("button", "cmt-send", "Send");
  form.append(input, imgB, gifB, send);
  const onReply = (cm) => { replyTarget = cm; paintReplyChip(); input.focus(); };
  panel.append(head, post, list, replyChip, emojis, form);
  wrap.appendChild(panel);
  document.body.appendChild(wrap);
  $("app-scroll").classList.add("sheet-open");
  updateBackButton();
  fitVerifiedNamesSoon(wrap);
  const load = async () => {
    try {
      const data = await api("/posts/" + p.id + "/comments");
      list.innerHTML = "";
      if (!data.comments.length) {
        const none = mkEl("div", "hint cmt-empty");
        none.append(mkEl("b", null, "No comments yet"),
          mkEl("span", null, "Start the conversation."));
        list.appendChild(none);
      }
      data.comments.forEach(cm => list.appendChild(commentRow(cm, onReply)));
    } catch (e) {
      hint.textContent = "Could not load comments. Tap to retry.";
      hint.onclick = () => { hint.onclick = null; load(); };
      if (!hint.isConnected) list.appendChild(hint);
    }
  };
  load();
  const doSend = async () => {
    const text = input.value.trim();
    if (!text) return;
    const body = { text };
    if (replyTarget) body.parent_id = replyTarget.id;
    try {
      const cm = await api("/posts/" + p.id + "/comments", {
        method: "POST", body: JSON.stringify(body) });
      const none = list.querySelector(".cmt-empty");
      if (none) none.remove();
      const parentRow = replyTarget && list.querySelector(
        '[data-comment-id="' + replyTarget.id + '"]');
      if (parentRow && parentRow._showReplies)
        parentRow._showReplies();
      (parentRow && parentRow._repliesBox || list)
        .appendChild(commentRow(cm, onReply));
      input.value = "";
      replyTarget = null;
      paintReplyChip();
      p.comment_count = (p.comment_count || 0) + 1;
      if (onCount) onCount(p.comment_count);
      list.scrollTop = list.scrollHeight;
    } catch (e) { setStatus("Could not send the comment."); }
  };
  send.onclick = doSend;
  input.addEventListener("keydown", e => { if (e.key === "Enter") doSend(); });
}
function postCard(p) {
  const el = document.createElement("article");
  el.className = "post";
  const head = document.createElement("button");
  head.className = "post-top";
  const who = document.createElement("span");
  who.className = "post-who";
  const nm = document.createElement("span");
  nm.className = "post-name vname";
  const nmText = document.createElement("span");
  nmText.className = "vname-text";
  nmText.textContent = p.author_name;
  nm.appendChild(nmText);
  if (p.author_verified) nm.appendChild(verifiedBadge());
  const sub = document.createElement("span");
  sub.className = "post-sub";
  sub.textContent = postSub(p);
  sub.title = postTime(p.created_at, true);
  who.append(nm, sub);
  head.append(avatarEl(p.author_name, p.author_id, false, p.author_photo), who);
  head.onclick = () => openProfile(p.author_id);
  // Phase 118: a repost card says who shared it, on top.
  if (p.reposted) {
    const rp = document.createElement("button");
    rp.className = "repost-banner";
    rp.innerHTML = icon("repeat") + " ";
    rp.appendChild(document.createTextNode(p.reposted_by_name + " reposted"));
    rp.onclick = () => openProfile(p.reposted_by_id);
    el.appendChild(rp);
  }
  el.appendChild(head);
  // Phase 123: a pinned post wears its badge on every card.
  if (p.is_pinned) {
    const pin = document.createElement("div");
    pin.className = "pin-badge";
    pin.innerHTML = icon("pin") + " Pinned";
    el.appendChild(pin);
  }
  if (p.category && p.category !== "General") {
    const cc = document.createElement("div");
    cc.className = "cat-chip"; cc.textContent = p.category;
    el.appendChild(cc);
  }
  if (p.media_file_id && p.type === "photo") {
    // Phase 171: albums render through albumFrame (one photo
    // exactly as before; 2-10 as a swipeable carousel).
    el.appendChild(albumFrame(p));
  } else if (p.media_file_id && p.type === "video") {
    const frame = document.createElement("div");
    frame.className = "post-media";
    const vid = document.createElement("video");
    vid.src = mediaUrl(p.media_file_id);
    vid.controls = true;
    vid.preload = "metadata";
    vid.playsInline = true;
    // Phase 51: a preview frame before play — Telegram's own
    // thumbnail as the poster; posts too old to have one get a
    // seek-paint nudge (preload=metadata alone paints nothing
    // inside the Telegram WebView, just a blank pink frame).
    if (p.thumb_file_id) vid.poster = mediaUrl(p.thumb_file_id);
    else vid.addEventListener("loadedmetadata", () => {
      try { vid.currentTime = 0.1; } catch (e) {}
    }, { once: true });
    // Phase 30: feed/profile videos stop when scrolled away.
    feedVidObserver.observe(vid);
    frame.appendChild(vid);
    const playBadge = document.createElement("div");
    playBadge.className = "play-badge";
    playBadge.textContent = "▶";
    playBadge.onclick = () => { vid.play(); };
    vid.onplay = () => {
      playBadge.style.display = "none";
      // Phase 31: a feed video that actually plays earns its view.
      markViewed("posts", p.id, views => { p.views = views; });
    };
    vid.onpause = () => { playBadge.style.display = ""; };
    frame.appendChild(playBadge);
    el.appendChild(frame);
  }
  if (p.caption) {
    const body = document.createElement("p");
    body.className = "caption";
    renderRichText(body, p.caption, p.mentions);
    el.appendChild(body);
  }
  if (p.hashtags) {
    const tags = document.createElement("div");
    tags.className = "tags";
    p.hashtags.split(" ").filter(Boolean).forEach(t => {
      const chip = document.createElement("button");
      chip.className = "chip";
      chip.textContent = "#" + t;
      chip.onclick = () => searchTag(t);
      tags.appendChild(chip);
    });
    el.appendChild(tags);
  }
  // Phase 123: a poll rides under the caption.
  if (p.poll) el.appendChild(pollBlock(p));
  const actions = document.createElement("div");
  actions.className = "actions";
  const likeBtn = document.createElement("button");
  const paintLike = () => {
    likeBtn.innerHTML = icon("heart") + " " + p.like_count;
    likeBtn.classList.toggle("liked", !!p.liked);
  };
  paintLike();
  likeBtn.onclick = async () => {
    const was = !!p.liked;
    p.liked = !was; p.like_count += was ? -1 : 1; paintLike();
    if (p.liked) { popOnce(likeBtn); heartBurst(likeBtn); }
    try {
      const r = await api("/posts/" + p.id + "/like", { method: "POST" });
      p.liked = r.liked; p.like_count = r.like_count; paintLike();
    } catch (e) {
      p.liked = was; p.like_count += was ? 1 : -1; paintLike();
      setStatus("Could not update like.");
    }
  };
  actions.appendChild(likeBtn);
  const cBtn = document.createElement("button");
  cBtn.className = "cmt-btn";
  cBtn.innerHTML = icon("message-circle") + " " + p.comment_count;
  actions.appendChild(cBtn);
  // Phase 118: repost — share a post to your own feed (toggle).
  const rpBtn = document.createElement("button");
  let prevReposted = !!p.reposted_by_me;
  const paintRepost = () => {
    rpBtn.innerHTML = icon("repeat") + " " + (p.repost_count || 0);
    rpBtn.classList.toggle("reposted", !!p.reposted_by_me);
    if (p.reposted_by_me && !prevReposted) popOnce(rpBtn);
    prevReposted = !!p.reposted_by_me;
  };
  paintRepost();
  rpBtn.onclick = async () => {
    try {
      const r = await api("/posts/" + p.id + "/repost", { method: "POST" });
      p.reposted_by_me = r.reposted;
      p.repost_count = r.repost_count;
      paintRepost();
      if (!r.reposted && p.reposted &&
          p.reposted_by_id === (me && me.telegram_id)) el.remove();
      setStatus(r.reposted ? "Reposted to your feed."
                           : "Repost removed.");
    } catch (e) { setStatus("Could not repost."); }
  };
  actions.appendChild(rpBtn);
  // Phase 133: Stars tip — not on your own posts.
  if (!me || p.author_id !== me.telegram_id) {
    const tipBtn = document.createElement("button");
    tipBtn.className = "tip-btn";
    tipBtn.innerHTML = icon("star") + " Tip";
    tipBtn.onclick = () => openTipSheet({
      postId: p.id, name: p.author_name });
    actions.appendChild(tipBtn);
  }
  const spacer = document.createElement("span");
  spacer.className = "spacer";
  actions.appendChild(spacer);
  // Phase 54 (owner): every post gets a Facebook-style ⋮
  // options button — the old lone 🗑/⚑ icons were all a feed
  // post had. The sheet (built for reels, fully generic) has
  // Save, Share, Copy link, Download, View profile, Follow,
  // Not interested, Report and Delete.
  const menuBtn = document.createElement("button");
  menuBtn.textContent = "⋮";
  menuBtn.title = "Options";
  menuBtn.onclick = () => openReelMenu(p, el);
  actions.appendChild(menuBtn);
  el.appendChild(actions);
  cBtn.onclick = () => openComments(p, n => {
    cBtn.innerHTML = icon("message-circle") + " " + n;
  });
  fitVerifiedNamesSoon(el);
  return el;
}
function commentRow(cm, onReply) {
  const row = document.createElement("div");
  row.className = "comment";
  row.dataset.commentId = cm.id;
  row.appendChild(avatarEl(cm.author_name, cm.user_id, false, cm.author_photo));
  const body = mkEl("div", "comment-body");
  const meta = mkEl("div", "comment-meta");
  const nm = mkEl("span", "vname");
  nm.appendChild(mkEl("b", "vname-text", cm.author_name));
  if (cm.author_verified) nm.appendChild(verifiedBadge());
  meta.appendChild(nm);
  if (cm.created_at) {
    const ct = mkEl("span", "comment-time", postTime(cm.created_at));
    ct.title = postTime(cm.created_at, true);
    meta.appendChild(ct);
  }
  const cmText = mkEl("div", "comment-text");
  renderRichText(cmText, cm.text, cm.mentions);
  body.append(meta, cmText);
  const acts = mkEl("div", "comment-acts");
  if (onReply) {
    const rb = mkEl("button", "comment-reply-btn", "Reply");
    rb.onclick = () => onReply(cm);
    acts.appendChild(rb);
  }
  const replies = mkEl("div", "comment-replies");
  const kids = cm.replies || [];
  kids.forEach(r => replies.appendChild(commentRow(r, onReply)));
  if (kids.length) {
    replies.hidden = true;
    const vb = mkEl("button", "comment-view-btn",
      "View " + kids.length + (kids.length === 1 ? " reply" : " replies"));
    vb.onclick = () => {
      replies.hidden = !replies.hidden;
      vb.textContent = replies.hidden
        ? "View " + kids.length + (kids.length === 1 ? " reply" : " replies")
        : "Hide replies";
    };
    acts.appendChild(vb);
    row._showReplies = () => { replies.hidden = false; };
  }
  body.append(acts, replies);
  row.appendChild(body);
  const lb = mkEl("button", "comment-like-btn");
  const paintCl = () => {
    lb.innerHTML = icon("heart") + "<span>" + (cm.like_count || 0) + "</span>";
    lb.classList.toggle("liked", !!cm.liked_by_me);
  };
  paintCl();
  lb.onclick = async () => {
    try {
      const r = await api("/posts/" + cm.post_id + "/comments/" +
        cm.id + "/like", { method: "POST" });
      cm.liked_by_me = r.liked;
      cm.like_count = r.like_count;
      paintCl();
    } catch (e) { setStatus("Could not like the comment."); }
  };
  row.appendChild(lb);
  row._repliesBox = replies;
  fitVerifiedNamesSoon(row);
  return row;
}
// --- feed ---
// Phase 95 (owner): the bot suggests people to follow, in
// the Feed, while scrolling — a little way down, after the
// 4th post (not at the very top, not buried at the bottom).
const SUGGEST_AFTER_POSTS = 4;
let suggestInserted = false;
let suggestDismissed = false;
let feedPostCount = 0;
let feedSeq = 0;  // Phase 313: feed tab-switch sequence guard
// Phase 340: session feed cache — reopen paints instantly,
 // fresh fetch replaces it. Keyed to member + act-as, 10 min.
function feedCachePaint() {
  try {
    const c = JSON.parse(sessionStorage.getItem("nx_feed_cache") || "null");
    if (!c || !me || c.uid !== me.telegram_id ||
        c.act !== actAsId() || Date.now() - c.ts > 600000 ||
        !c.posts || !c.posts.length) return false;
    const list = $("feed-list");
    if (!list || list.querySelector(".post")) return false;
    list.innerHTML = ""; feedPostCount = 0; suggestInserted = true;
    c.posts.forEach(p => { list.appendChild(postCard(p));
      feedPostCount += 1; });
    feedCursor = c.cursor || null;
    return true;
  } catch (e) { return false; }
}
function feedCacheSave(posts, cursor) {
  try {
    if (!me) return;
    sessionStorage.setItem("nx_feed_cache", JSON.stringify(
      { uid: me.telegram_id, act: actAsId(), ts: Date.now(),
        posts: posts.slice(0, 20), cursor: cursor || null }));
  } catch (e) {}
}
async function loadFeed(reset) {
  // Phase 313 (audit): capture tab/cursor and a sequence number;
  // a slow earlier tab must never paint over a newer one.
  const seq = ++feedSeq;
  if (reset && tab === "explore") feedCachePaint();
  if (reset) feedSkeleton();
  const myTab = tab;
  const myCursor = feedCursor;
  try {
    // Phase 140: the Hashtags tab reads the followed-hashtag
    // feed instead of the Explore/Following tabs.
    const url = myTab === "hashtags"
      ? "/feed/hashtags" + (reset || !myCursor ? "" : "?cursor=" + myCursor)
      : "/feed?tab=" + myTab + (reset || !myCursor ? "" : "&cursor=" + myCursor);
    const data = await api(url);
    if (seq !== feedSeq) return;  // superseded by a newer load
    if (reset) {
      $("feed-list").innerHTML = "";
      feedPostCount = 0;
      suggestInserted = false;
    }
    let suggestSlot = null;
    data.posts.forEach(p => {
      $("feed-list").appendChild(postCard(p));
      feedPostCount += 1;
      if (reset && myTab === "explore" && !suggestInserted &&
          !suggestDismissed && feedPostCount === SUGGEST_AFTER_POSTS) {
        suggestSlot = document.createElement("div");
        suggestSlot.className = "suggest-slot";
        $("feed-list").appendChild(suggestSlot);
        suggestInserted = true;
      }
    });
    // Short feed: suggest card at the end.
    if (reset && myTab === "explore" && !suggestInserted &&
        !suggestDismissed && data.posts.length > 0) {
      suggestSlot = document.createElement("div");
      suggestSlot.className = "suggest-slot";
      $("feed-list").appendChild(suggestSlot);
      suggestInserted = true;
    }
    if (suggestSlot) loadSuggestedInto(suggestSlot);
    feedCursor = data.next_cursor;
    if (reset && myTab === "explore")
      feedCacheSave(data.posts, data.next_cursor);
    $("feed-more").hidden = !feedCursor;
    $("feed-empty").hidden = data.posts.length > 0 || !reset;
    if (myTab === "hashtags") {
      $("feed-empty").textContent = "Follow a hashtag to see its " +
        "posts here — tap any #tag to follow it.";
    } else {
      $("feed-empty").textContent = "No posts yet. Be the first to post.";
    }
    fitVerifiedNames($("feed-list"));
    data.posts.slice(0, 3).forEach(p => {
      const m = albumItems(p)[0];
      if (m && m.media_type !== "video") {
        const im = new Image();
        im.src = mediaUrl(m.file_id, {feed: true});
      }
    });
  } catch (e) {
    if (seq === feedSeq) setStatus("Could not load the feed.");
    if (seq === feedSeq && reset) feedRetry();
  }
}
// --- trending ---
async function loadTrending() {
  const list = $("trend-list");
  const tagsBox = $("trend-tags");
  const empty = $("trend-empty");
  if (!list) return;
  try {
    const [posts, tags] = await Promise.all([
      api("/trending/posts"),
      api("/trending/hashtags"),
    ]);
    tagsBox.innerHTML = "";
    (tags.hashtags || []).forEach(h => {
      const chip = document.createElement("button");
      chip.className = "chip trend-tag";
      chip.textContent = "#" + h.tag + " · " + h.count;
      chip.onclick = () => searchTag(h.tag);
      tagsBox.appendChild(chip);
    });
    list.innerHTML = "";
    (posts.posts || []).forEach((p, i) => {
      const wrap = document.createElement("div");
      wrap.className = "trend-item";
      const rank = document.createElement("div");
      rank.className = "trend-rank";
      const hot = (p.trend_24h || 0) > 0
        ? "🔥 " + p.trend_24h + " in 24h"
        : "🔥 " + (p.trend_7d || 0) + " this week";
      rank.textContent = "#" + (i + 1) + " · " + hot;
      wrap.append(rank, postCard(p));
      list.appendChild(wrap);
    });
    empty.hidden = (posts.posts || []).length > 0;
    fitVerifiedNames(list);
  } catch (e) { setStatus("Could not load Trending."); }
}
// --- Phase 151: blood donors ---
const BLOOD_GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"];
let bloodTab = "donors";
let bloodGroupFilter = "";
function bloodGroupBadge(group) {
  const b = document.createElement("span");
  b.className = "blood-group-badge";
  b.textContent = "🩸 " + group;
  return b;
}
// Phase 152: donor distance — under 1 km in metres, else km with
// one decimal. Null/undefined means nobody shares location.
function bloodDistance(d) {
  if (d == null) return "";
  if (d < 1) return Math.round(d * 1000) + " m away";
  return d.toFixed(1) + " km away";
}
// Phase 153: ask for location when the Blood page opens, so donor
// distances can show. At most once per app session (bloodLocAsked
// is in-memory: a reload starts a new session). A denial — or an
// unavailable location — shows an inline hint with a retry button
// instead of nagging. Reuses nbLocate() and POST /me/location;
// Nearby's own toggle, timer and map behaviour are untouched.
let bloodLocAsked = false;
async function bloodMaybeAskLocation() {
  if (bloodLocAsked) return;
  bloodLocAsked = true;
  const hint = $("blood-loc-hint");
  let sharing = false;
  try { sharing = !!(await api("/me/nearby")).sharing; } catch (e) {}
  if (sharing) { if (hint) hint.hidden = true; return; }
  const pos = await nbLocate();
  if (!pos) { if (hint) hint.hidden = false; return; }
  try {
    const r = await api("/me/location", { method: "POST",
      body: JSON.stringify({ lat: pos.lat, lon: pos.lon, share: true }) });
    if (r && r.sharing) {
      if (hint) hint.hidden = true;
      nbSharing = true;
      if (bloodTab === "donors") loadBloodDonors(); else loadBloodRequests();
    } else if (hint) hint.hidden = false;
  } catch (e) { if (hint) hint.hidden = false; }
}
// Phase 153: the hint's retry button — user-initiated, so it is
// NOT gated by the once-per-session flag.
async function bloodRetryLocation() {
  const hint = $("blood-loc-hint");
  const pos = await nbLocate();
  if (!pos) return;
  try {
    const r = await api("/me/location", { method: "POST",
      body: JSON.stringify({ lat: pos.lat, lon: pos.lon, share: true }) });
    if (r && r.sharing) {
      if (hint) hint.hidden = true;
      nbSharing = true;
      if (bloodTab === "donors") loadBloodDonors(); else loadBloodRequests();
    }
  } catch (e) {}
}
async function loadBlood() {
  const dTab = $("blood-tab-donors");
  const rTab = $("blood-tab-requests");
  if (!dTab) return;
  // Phase 153: location permission for donor distances — once
  // per session, only when sharing is off; a denial shows the
  // inline hint with a retry button instead of re-prompting.
  bloodMaybeAskLocation();
  $("blood-loc-on").onclick = () => bloodRetryLocation();
  // Tabs + new-request form (bound every open; .onclick replaces).
  dTab.onclick = () => { bloodTab = "donors"; loadBlood(); };
  rTab.onclick = () => { bloodTab = "requests"; loadBlood(); };
  const form = $("blood-form");
  $("blood-new-btn").onclick = () => { form.hidden = !form.hidden; };
  const gsel = $("blood-form-group");
  if (!gsel.options.length) BLOOD_GROUPS.forEach(g => {
    const o = document.createElement("option");
    o.value = g; o.textContent = g; gsel.appendChild(o);
  });
  $("blood-form-send").onclick = async () => {
    const units = parseInt($("blood-form-units").value, 10);
    try {
      await api("/blood/requests", { method: "POST",
        body: JSON.stringify({ blood_group: gsel.value,
          hospital: $("blood-form-hospital").value,
          city: $("blood-form-city").value,
          units: isNaN(units) ? 1 : units,
          note: $("blood-form-note").value,
          contact: $("blood-form-contact").value }) });
      form.hidden = true;
      $("blood-form-hospital").value = "";
      $("blood-form-city").value = "";
      $("blood-form-note").value = "";
      $("blood-form-contact").value = "";
      setStatus("Blood request posted — matching donors have been notified. 🩸");
      loadBloodRequests();
    } catch (e) { setStatus("Could not post the request — check the hospital, city and units."); }
  };
  dTab.classList.toggle("active", bloodTab === "donors");
  rTab.classList.toggle("active", bloodTab === "requests");
  $("blood-donor-filters").hidden = bloodTab !== "donors";
  $("blood-donor-list").hidden = bloodTab !== "donors";
  $("blood-request-pane").hidden = bloodTab !== "requests";
  if (bloodTab === "donors") loadBloodDonors();
  else loadBloodRequests();
}
async function loadBloodDonors() {
  const box = $("blood-donor-list");
  const filters = $("blood-donor-filters");
  const empty = $("blood-empty");
  if (!box) return;
  filters.innerHTML = "";
  const mkChip = (label, val) => {
    const c = document.createElement("button");
    c.className = "chip" + (bloodGroupFilter === val ? " active" : "");
    c.textContent = label;
    c.onclick = () => { bloodGroupFilter = val; loadBloodDonors(); };
    filters.appendChild(c);
  };
  mkChip("All groups", "");
  BLOOD_GROUPS.forEach(g => mkChip(g, g));
  box.innerHTML = "Loading…";
  empty.hidden = true;
  try {
    const d = await api("/blood/donors" +
      (bloodGroupFilter ? "?group=" + encodeURIComponent(bloodGroupFilter) : ""));
    box.innerHTML = "";
    (d.donors || []).forEach(u => {
      // Phase 152: two-row card — top row avatar + full name on
      // ONE line + group badge; bottom row country (+ distance)
      // + Message. No username anywhere on donor cards.
      const card = document.createElement("div");
      card.className = "card blood-card blood-donor-card";
      const top = document.createElement("div");
      top.className = "blood-top";
      // Phase 154: the real profile photo — avatarEl falls back
      // to initials when photo_file_id is null (member has no photo).
      const av = avatarEl(u.first_name, u.telegram_id, false, u.photo_file_id);
      const info = document.createElement("div");
      info.className = "blood-info";
      // Phase 163 (owner): verified donors show the blue tick
      // on the card, on the shared .vname line — long names
      // shrink (floor 12px) and the tick hugs the name, exactly
      // as everywhere else (Phases 160/162).
      const nm = document.createElement("div");
      nm.className = "blood-name vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = u.first_name;
      nm.appendChild(nmText);
      if (u.is_verified) nm.appendChild(verifiedBadge());
      info.append(nm);
      top.append(av, info, bloodGroupBadge(u.blood_group));
      const bottom = document.createElement("div");
      bottom.className = "blood-bottom";
      const sub = document.createElement("div");
      sub.className = "muted";
      const dist = bloodDistance(u.distance_km);
      sub.textContent = [u.country || "", dist].filter(Boolean)
        .join(" · ");
      const msg = document.createElement("button");
      msg.className = "btn blood-msg";
      msg.innerHTML = icon("message-circle") + " Message";
      msg.onclick = () => openChat(u.telegram_id);
      bottom.append(sub, msg);
      card.append(top, bottom);
      box.appendChild(card);
    });
    fitVerifiedNamesSoon(box);
    if (!(d.donors || []).length) {
      empty.hidden = false;
      empty.textContent = bloodGroupFilter
        ? "No donors of " + bloodGroupFilter + " yet — opt in from Settings to be the first."
        : "No donors yet — opt in from Settings → Profile to be the first.";
    }
  } catch (e) { box.innerHTML = ""; empty.hidden = false; empty.textContent = "Could not load donors."; }
}
async function loadBloodRequests() {
  const box = $("blood-request-list");
  const empty = $("blood-empty");
  if (!box) return;
  box.innerHTML = "Loading…";
  empty.hidden = true;
  try {
    const d = await api("/blood/requests");
    box.innerHTML = "";
    (d.requests || []).forEach(r => {
      const card = document.createElement("div");
      card.className = "card blood-card blood-req";
      const info = document.createElement("div");
      info.className = "blood-info";
      const head = document.createElement("div");
      head.className = "blood-name";
      head.textContent = r.hospital + " · " + r.city;
      const sub = document.createElement("div");
      sub.className = "muted";
      sub.textContent = r.units + " unit" + (r.units === 1 ? "" : "s") + " · by " + (r.author_name || "?") + (r.note ? " · " + r.note : "") + (r.contact ? " · " + r.contact : "");
      info.append(head, sub);
      card.append(bloodGroupBadge(r.blood_group), info);
      if (r.mine) {
        const done = document.createElement("button");
        done.className = "btn blood-act";
        done.textContent = "Fulfilled ✓";
        done.onclick = async () => {
          try { await api("/blood/requests/" + r.id + "/fulfill", { method: "POST" }); setStatus("Marked fulfilled — thank you! 🩸"); loadBloodRequests(); }
          catch (e) { setStatus("Could not update the request."); }
        };
        const cancel = document.createElement("button");
        cancel.className = "btn blood-act";
        cancel.textContent = "Cancel";
        cancel.onclick = async () => {
          try { await api("/blood/requests/" + r.id + "/cancel", { method: "POST" }); setStatus("Request cancelled."); loadBloodRequests(); }
          catch (e) { setStatus("Could not update the request."); }
        };
        card.append(done, cancel);
      } else {
        const go = document.createElement("button");
        go.className = "btn blood-act";
        go.textContent = "I'll donate";
        go.onclick = async () => {
          try {
            const res = await api("/blood/requests/" + r.id + "/respond", { method: "POST" });
            setStatus("The requester has been notified — opening your chat with them. 🩸");
            openChat(res.author_id);
          } catch (e) { setStatus("Could not respond to the request."); }
        };
        card.appendChild(go);
      }
      box.appendChild(card);
    });
    if (!(d.requests || []).length) {
      empty.hidden = false;
      empty.textContent = "No open requests right now.";
    }
  } catch (e) { box.innerHTML = ""; empty.hidden = false; empty.textContent = "Could not load requests."; }
}
// --- Phase 158: Skill Swap (দক্ষতা বিনিময়) ---
// Directory (search + teach/learn filter) and computed matches.
// Connect notifies the member and opens a DM — the swap itself is
// arranged there, never in the app. No points, no payments.
let skillTab = "directory";
let skillKindFilter = "";
let skillQuery = "";
async function loadSkills() {
  const dTab = $("skill-tab-directory");
  const mTab = $("skill-tab-matches");
  if (!dTab) return;
  dTab.onclick = () => { skillTab = "directory"; loadSkills(); };
  mTab.onclick = () => { skillTab = "matches"; loadSkills(); };
  const search = $("skill-search");
  search.onkeydown = (e) => {
    if (e.key === "Enter") {
      skillQuery = search.value.trim();
      loadSkillsDirectory();
    }
  };
  $("skill-search-btn").onclick = () => {
    skillQuery = search.value.trim();
    loadSkillsDirectory();
  };
  const filters = $("skill-kind-filters");
  filters.innerHTML = "";
  const mkChip = (label, val) => {
    const c = document.createElement("button");
    c.className = "chip" + (skillKindFilter === val ? " active" : "");
    c.innerHTML = label;
    c.onclick = () => { skillKindFilter = val; loadSkillsDirectory(); };
    filters.appendChild(c);
  };
  mkChip("All", "");
  mkChip(icon("grad-cap") + " Teach", "teach");
  mkChip(icon("book-open") + " Learn", "learn");
  dTab.classList.toggle("active", skillTab === "directory");
  mTab.classList.toggle("active", skillTab === "matches");
  $("skill-directory-pane").hidden = skillTab !== "directory";
  $("skill-match-pane").hidden = skillTab !== "matches";
  if (skillTab === "directory") loadSkillsDirectory();
  else loadSkillsMatches();
}
function skillChip(text, kind) {
  const c = document.createElement("span");
  c.className = "skill-chip skill-chip-" + kind;
  c.innerHTML = icon(kind === "teach" ? "grad-cap" : "book-open") + " ";
  c.appendChild(document.createTextNode(text));
  return c;
}
function skillMemberCard(m) {
  const card = document.createElement("div");
  card.className = "card skill-card";
  const top = document.createElement("div");
  top.className = "skill-top";
  const av = avatarEl(m.first_name, m.telegram_id, false, m.photo_file_id);
  av.onclick = () => openProfile(m.telegram_id);
  const info = document.createElement("div");
  info.className = "skill-info";
  const nm = document.createElement("div");
  nm.className = "skill-name";
  nm.textContent = m.first_name;
  info.append(nm);
  const lists = document.createElement("div");
  lists.className = "skill-lists";
  (m.teach || []).forEach(s => lists.appendChild(skillChip(s, "teach")));
  (m.learn || []).forEach(s => lists.appendChild(skillChip(s, "learn")));
  info.append(lists);
  const go = document.createElement("button");
  go.className = "btn skill-connect";
  go.textContent = "🤝 Connect";
  go.onclick = async () => {
    try {
      const res = await api("/skills/" + m.telegram_id + "/connect",
                            { method: "POST" });
      setStatus("🤝 " + m.first_name +
        " has been notified — opening your chat to arrange the swap.");
      openChat(res.user_id);
    } catch (e) { setStatus("Could not connect."); }
  };
  top.append(av, info, go);
  card.appendChild(top);
  return card;
}
async function loadSkillsDirectory() {
  const box = $("skill-directory-list");
  const empty = $("skill-empty");
  if (!box) return;
  box.innerHTML = "Loading…";
  empty.hidden = true;
  try {
    const params = new URLSearchParams();
    if (skillQuery) params.set("q", skillQuery);
    if (skillKindFilter) params.set("kind", skillKindFilter);
    const qs = params.toString();
    const d = await api("/skills/directory" + (qs ? "?" + qs : ""));
    box.innerHTML = "";
    (d.members || []).forEach(m => box.appendChild(skillMemberCard(m)));
    if (!(d.members || []).length) {
      empty.hidden = false;
      empty.textContent = skillQuery
        ? "Nobody lists “" + skillQuery +
          "” yet — add it in Settings → Profile → My skills."
        : "Nobody lists skills yet — be the first from Settings → Profile → My skills.";
    }
  } catch (e) { box.innerHTML = ""; empty.hidden = false; empty.textContent = "Could not load skills."; }
}
async function loadSkillsMatches() {
  const box = $("skill-match-list");
  const empty = $("skill-empty");
  if (!box) return;
  box.innerHTML = "Loading…";
  empty.hidden = true;
  try {
    const d = await api("/skills/matches");
    box.innerHTML = "";
    (d.matches || []).forEach(m => {
      const card = skillMemberCard(m);
      const note = document.createElement("div");
      note.className = "skill-match-note";
      const bits = [];
      if (m.match.teach_for_me.length)
        bits.push("Teaches what you want to learn: " +
                  m.match.teach_for_me.join(", "));
      if (m.match.learn_from_me.length)
        bits.push("Wants to learn what you teach: " +
                  m.match.learn_from_me.join(", "));
      note.textContent = "🤝 " + bits.join(" · ");
      card.appendChild(note);
      box.appendChild(card);
    });
    if (!(d.matches || []).length) {
      empty.hidden = false;
      empty.textContent = "No matches yet — list what you teach and want to learn in Settings → Profile → My skills.";
    }
  } catch (e) { box.innerHTML = ""; empty.hidden = false; empty.textContent = "Could not load matches."; }
}
async function loadMySkills() {
  const box = $("settings-skill-list");
  if (!box) return;
  box.innerHTML = "Loading…";
  try {
    const d = await api("/me/skills");
    box.innerHTML = "";
    (d.skills || []).forEach(e => {
      const row = document.createElement("div");
      row.className = "settings-skill-row";
      row.appendChild(skillChip(e.skill, e.kind));
      if (e.note) {
        const nt = document.createElement("span");
        nt.className = "muted";
        nt.textContent = e.note;
        row.appendChild(nt);
      }
      const rm = document.createElement("button");
      rm.className = "btn";
      rm.textContent = "Remove";
      rm.onclick = async () => {
        try {
          await api("/me/skills/" + e.id, { method: "DELETE" });
          loadMySkills();
        } catch (err) { setStatus("Could not remove the skill."); }
      };
      row.appendChild(rm);
      box.appendChild(row);
    });
    if (!(d.skills || []).length)
      box.textContent = "No skills listed yet.";
  } catch (e) { box.innerHTML = ""; box.textContent = "Could not load your skills."; }
}
// --- Phase 230: personal habit tracker ---
// Streaks are computed server-side (Dhaka days); the client only
// renders them. Ticking never touches points — there is no points
// call anywhere on this page, by design.
let habitCalHabit = null;
let habitCalYear = 0;
let habitCalMonth = 0;
const HABIT_MONTHS = ["January", "February", "March", "April", "May",
  "June", "July", "August", "September", "October", "November", "December"];
const HABIT_DOW = ["S", "M", "T", "W", "T", "F", "S"];
function habitStreakText(h) {
  const s = h.streak || 0;
  const best = h.best_streak || 0;
  let t = s === 1 ? "1 day streak" : s + " day streak";
  if (best > s) t += " · best " + best;
  return t;
}
function habitMilestone(h) {
  const s = h.streak || 0;
  if (s >= 30) return { text: "30-day done", cls: "warm" };
  if (s >= 7) return { text: "7-day done", cls: "" };
  return { text: (7 - s) + " more days to 7-day", cls: "plain" };
}
let habitData = null;
async function loadHabits() {
  const list = $("habit-list");
  const empty = $("habit-empty");
  if (!list) return;
  $("habit-add-btn").onclick = async () => {
    const inp = $("habit-new-name");
    const name = (inp.value || "").trim();
    if (!name) { setStatus("Type a habit name first."); return; }
    try {
      await api("/me/habits", { method: "POST",
        body: JSON.stringify({ name }) });
      inp.value = "";
      setStatus("Habit added.");
      loadHabits();
    } catch (e) { setStatus("Could not add that habit — check the name and try again."); }
  };
  let d;
  try {
    d = await api("/me/habits");
  } catch (e) {
    list.innerHTML = "";
    empty.hidden = false;
    empty.textContent = "Could not load your habits.";
    return;
  }
  habitData = d;
  renderHabits(d);
}
// Phase 278: the Focus Cards week bar — seven Mon-Sun segments. A
function habitWeekFill(h) {
  const fill = [false, false, false, false, false, false, false];
  const s = h.streak || 0;
  if (!s) return fill;
  const now = new Date();
  const end = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  if (!h.ticked_today) end.setDate(end.getDate() - 1);
  const start = new Date(end);
  start.setDate(start.getDate() - (s - 1));
  const monday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  monday.setDate(monday.getDate() - ((monday.getDay() + 6) % 7));
  for (let i = 0; i < 7; i++) {
    const d = new Date(monday);
    d.setDate(d.getDate() + i);
    fill[i] = d >= start && d <= end;
  }
  return fill;
}
function renderHabits(d, popId) {
  const list = $("habit-list");
  const empty = $("habit-empty");
  const today = $("habit-today");
  if (!list) return;
  const sugg = $("habit-suggest");
  sugg.innerHTML = "";
  (d.suggestions || []).forEach(s => {
    const b = document.createElement("button");
    b.className = "chip";
    b.type = "button";
    b.textContent = s;
    b.onclick = async () => {
      try {
        await api("/me/habits", { method: "POST",
          body: JSON.stringify({ name: s }) });
        setStatus("Habit added.");
        loadHabits();
      } catch (e) { setStatus("That habit is already on your list."); }
    };
    sugg.appendChild(b);
  });
  list.innerHTML = "";
  $("habit-cal").hidden = true;
  const habits = d.habits || [];
  empty.hidden = habits.length > 0;
  if (!habits.length) {
    empty.textContent = "No habits yet — add one below, or tap a suggestion.";
    if (today) today.innerHTML = "";
    return;
  }
  // Phase 278: compact header chip — the hero is gone (Focus Cards
  // carry the big streak number per habit). The chip keeps the exact
  // "Today · X of N done" text.
  if (today) {
    const done = habits.filter(h => h.ticked_today).length;
    const chip = document.createElement("span");
    chip.className = "habit-today-chip";
    chip.innerHTML = icon("lock");
    chip.appendChild(document.createTextNode("Today · " + done + " of " + habits.length + " done"));
    today.innerHTML = "";
    today.appendChild(chip);
  }
  habits.forEach((h, idx) => {
    // Phase 278: Focus Card — tall card in its own soft tint (4 tints
    // cycle), big streak number, 7-segment Mon-Sun week bar,
    // milestone pill, large tick circle. The whole card is tappable
    // and opens the habit calendar; the tick circle stays the tick
    // action (inner buttons stop the card tap).
    const card = document.createElement("div");
    card.className = "habit-focus habit-focus-t" + (idx % 4);
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", h.name + " — open calendar");
    card.title = habitStreakText(h);
    card.onclick = () => openHabitCalendar(h);
    card.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openHabitCalendar(h);
      }
    };
    const top = document.createElement("div");
    top.className = "habit-focus-top";
    const nm = document.createElement("div");
    nm.className = "habit-focus-name";
    nm.textContent = h.name;
    const tick = document.createElement("button");
    tick.className = "habit-focus-tick" + (h.ticked_today ? " on" : "") +
      (popId === h.id ? " pop" : "");
    tick.type = "button";
    tick.setAttribute("aria-label", h.ticked_today ? "Ticked today" : "Tick today");
    tick.innerHTML = icon("check");
    tick.onclick = async (e) => {
      e.stopPropagation();
      try {
        const r = await api("/me/habits/" + h.id +
          (h.ticked_today ? "/untick" : "/tick"), { method: "POST" });
        h.ticked_today = r.ticked;
        h.streak = r.habit.streak;
        h.best_streak = r.habit.best_streak;
        const calOpen = !$("habit-cal").hidden && habitCalHabit && habitCalHabit.id === h.id;
        renderHabits(habitData, h.id);
        if (calOpen) renderHabitCalendar();
      } catch (e) { setStatus("Could not save that tick — try again."); }
    };
    top.append(nm, tick);
    card.appendChild(top);
    const num = document.createElement("div");
    num.className = "habit-focus-num";
    num.textContent = h.streak || 0;
    card.appendChild(num);
    const sub = document.createElement("div");
    sub.className = "habit-focus-sub";
    sub.textContent = "day streak";
    card.appendChild(sub);
    const fill = habitWeekFill(h);
    const week = document.createElement("div");
    week.className = "habit-focus-week";
    week.setAttribute("aria-label", "This week: " +
      fill.filter(Boolean).length + " of 7 days");
    fill.forEach(on => {
      const seg = document.createElement("span");
      seg.className = "habit-focus-seg" + (on ? " on" : "");
      week.appendChild(seg);
    });
    card.appendChild(week);
    const pillRow = document.createElement("div");
    pillRow.className = "habit-focus-pillrow";
    const ms = habitMilestone(h);
    const chip = document.createElement("span");
    chip.className = "habit-chip" + (ms.cls ? " " + ms.cls : "");
    chip.textContent = ms.text;
    pillRow.appendChild(chip);
    card.appendChild(pillRow);
    const sec = document.createElement("div");
    sec.className = "habit-sec";
    const cal = document.createElement("button");
    cal.className = "habit-secbtn";
    cal.type = "button";
    cal.innerHTML = icon("calendar") + "Calendar";
    cal.onclick = (e) => { e.stopPropagation(); openHabitCalendar(h); };
    const show = document.createElement("button");
    show.className = "habit-secbtn" + (h.show_on_profile ? " on" : "");
    show.type = "button";
    show.innerHTML = icon(h.show_on_profile ? "eye" : "eyeoff") +
      (h.show_on_profile ? "Shown on profile" : "Show on profile");
    show.onclick = async (e) => {
      e.stopPropagation();
      try {
        const r = await api("/me/habits/" + h.id + "/show",
          { method: "POST",
            body: JSON.stringify({ show: !h.show_on_profile }) });
        h.show_on_profile = r.show_on_profile;
        loadHabits();
      } catch (e) { setStatus("Could not change that setting — try again."); }
    };
    const del = document.createElement("button");
    del.className = "habit-secbtn habit-del";
    del.type = "button";
    del.innerHTML = icon("trash");
    del.title = "Delete habit";
    del.setAttribute("aria-label", "Delete habit");
    del.onclick = async (e) => {
      e.stopPropagation();
      try {
        await api("/me/habits/" + h.id, { method: "DELETE" });
        setStatus("Habit deleted.");
        loadHabits();
      } catch (e) { setStatus("Could not delete that habit."); }
    };
    sec.append(cal, show, del);
    card.appendChild(sec);
    list.appendChild(card);
  });
}
async function openHabitCalendar(h) {
  habitCalHabit = h;
  const now = new Date();
  habitCalYear = now.getFullYear();
  habitCalMonth = now.getMonth() + 1;
  $("habit-cal-prev").onclick = () => {
    habitCalMonth--;
    if (habitCalMonth < 1) { habitCalMonth = 12; habitCalYear--; }
    renderHabitCalendar();
  };
  $("habit-cal-next").onclick = () => {
    habitCalMonth++;
    if (habitCalMonth > 12) { habitCalMonth = 1; habitCalYear++; }
    renderHabitCalendar();
  };
  $("habit-cal-close").onclick = () => { $("habit-cal").hidden = true; };
  renderHabitCalendar();
}
async function renderHabitCalendar() {
  const h = habitCalHabit;
  if (!h) return;
  const box = $("habit-cal");
  box.hidden = false;
  $("habit-cal-title").textContent = h.name + " — " +
    HABIT_MONTHS[habitCalMonth - 1] + " " + habitCalYear;
  const grid = $("habit-cal-grid");
  grid.innerHTML = "";
  HABIT_DOW.forEach(d => {
    const w = document.createElement("span");
    w.className = "habit-dow";
    w.textContent = d;
    grid.appendChild(w);
  });
  let days = [];
  try {
    const d = await api("/me/habits/calendar?habit_id=" + h.id +
      "&year=" + habitCalYear + "&month=" + habitCalMonth);
    days = d.days || [];
  } catch (e) { /* empty month on error */ }
  const ticked = new Set(days);
  const firstDow = new Date(habitCalYear, habitCalMonth - 1, 1).getDay();
  for (let i = 0; i < firstDow; i++) {
    const blank = document.createElement("span");
    blank.className = "habit-day blank";
    grid.appendChild(blank);
  }
  const dim = new Date(habitCalYear, habitCalMonth, 0).getDate();
  const now = new Date();
  const isCurrent = now.getFullYear() === habitCalYear &&
    now.getMonth() + 1 === habitCalMonth;
  for (let i = 1; i <= dim; i++) {
    const key = habitCalYear + "-" +
      String(habitCalMonth).padStart(2, "0") + "-" +
      String(i).padStart(2, "0");
    const done = ticked.has(key);
    const isToday = isCurrent && i === now.getDate();
    const cell = document.createElement("span");
    cell.className = "habit-day" + (done ? " on" : "") +
      (isToday ? " today" : "");
    if (done && isToday) cell.innerHTML = icon("check");
    else cell.textContent = i;
    grid.appendChild(cell);
  }
  const cap = $("habit-cal-cap");
  if (cap) {
    const st = h.streak || 0;
    let started = "";
    if (h.ticked_today && st > 0) {
      const sd = new Date(now.getFullYear(), now.getMonth(),
        now.getDate() - (st - 1));
      started = " · started " + sd.getDate() + " " +
        HABIT_MONTHS[sd.getMonth()].slice(0, 3);
    }
    cap.textContent = (st === 1 ? "1-day streak" : st + "-day streak") +
      started + " · " + (h.ticked_today ? "ticked today" : "not ticked yet today");
  }
}
async function loadSuggestedInto(slot) {
  try {
    const data = await api("/suggested-users?limit=10");
    if (!slot.isConnected) return;
    if (!data.users || !data.users.length) { slot.remove(); return; }
    slot.replaceWith(suggestCard(data.users));
  } catch (e) { if (slot.isConnected) slot.remove(); }
}
// Phase 252 (owner, confirmed Dec 6): after a successful follow /
// follow-request in the Suggested card, the followed person's card
const SUGGEST_LEAVE_MS = 220;
function suggestAdvance(scroll, person) {
  const next = person.nextElementSibling;
  const card = (typeof scroll.closest === "function")
    ? scroll.closest(".suggest-card") : null;
  person.classList.add("suggest-leaving");
  setTimeout(() => {
    if (!person.isConnected) return;
    person.remove();
    const left = (typeof scroll.querySelectorAll === "function")
      ? scroll.querySelectorAll(".suggest-person").length : 0;
    if (left === 0) {
      suggestDismissed = true;
      if (card) card.remove();
      return;
    }
    const target = (next && next.isConnected) ? next : null;
    if (target && typeof target.scrollIntoView === "function") {
      target.scrollIntoView({ behavior: "smooth", inline: "start",
                              block: "nearest" });
    }
  }, SUGGEST_LEAVE_MS);
}
function suggestCard(users) {
  const el = document.createElement("section");
  el.className = "suggest-card blob";
  el.id = "suggest-card";
  const head = document.createElement("div");
  head.className = "suggest-head";
  const hcol = document.createElement("div");
  const title = document.createElement("div");
  title.className = "suggest-title";
  title.innerHTML = icon("users") + " Suggested for you";
  const sub = document.createElement("div");
  sub.className = "suggest-sub";
  sub.textContent = "People you may like to follow";
  hcol.append(title, sub);
  const close = document.createElement("button");
  close.className = "suggest-close";
  close.textContent = "✕";
  close.title = "Hide suggestions";
  close.onclick = () => { suggestDismissed = true; el.remove(); };
  head.append(hcol, close);
  el.appendChild(head);
  const scroll = document.createElement("div");
  scroll.className = "suggest-scroll";
  users.forEach(u => {
    const person = document.createElement("div");
    person.className = "suggest-person";
    const avBtn = document.createElement("button");
    avBtn.className = "suggest-ava";
    avBtn.appendChild(avatarEl(u.first_name, u.telegram_id, true,
                               u.photo_file_id));
    avBtn.onclick = () => openProfile(u.telegram_id);
    person.appendChild(avBtn);
    const nm = document.createElement("div");
    nm.className = "suggest-name vname";
    const nmText = document.createElement("span");
    nmText.className = "suggest-name-text vname-text";
    nmText.textContent = u.first_name;
    nm.appendChild(nmText);
    if (u.is_verified) nm.appendChild(verifiedBadge());
    nm.onclick = () => openProfile(u.telegram_id);
    person.appendChild(nm);
    const sub2 = document.createElement("div");
    sub2.className = "suggest-user";
    sub2.textContent = u.username ? "@" + String(u.username).replace(/^@+/, "") : "";
    person.appendChild(sub2);
    const reason = document.createElement("div");
    reason.className = "suggest-reason";
    reason.textContent = u.reason || (u.followers + " followers");
    person.appendChild(reason);
    const fBtn = document.createElement("button");
    fBtn.className = "suggest-follow";
    let following = false, requested = false;
    // Phase 136: a private account shows Requested until the
    // owner accepts the follow request.
    let prevOn = false;
    const paint = () => {
      fBtn.textContent = requested ? "Requested ✓"
        : following ? "Following ✓" : "Follow";
      const on = following || requested;
      if (on && !prevOn) popOnce(fBtn);
      prevOn = on;
      fBtn.classList.toggle("on", on);
    };
    paint();
    fBtn.onclick = async () => {
      fBtn.disabled = true;
      try {
        // Phase 136: while a request is pending, tapping
        // cancels it (a second POST /follow would be a 400).
        if (requested) {
          await api("/users/" + u.telegram_id + "/follow-request",
                    { method: "DELETE" });
          requested = false;
          paint();
          setStatus("Follow request to " + u.first_name + " cancelled.");
        } else {
          const wasOn = following || requested;
          const r = await api("/users/" + u.telegram_id + "/follow",
                              { method: "POST" });
          following = !!r.following;
          requested = !!r.requested;
          paint();
          setStatus(r.requested ? "Follow request sent to " + u.first_name + "."
                    : following ? "Following " + u.first_name + "."
                    : "Unfollowed " + u.first_name + ".");
          // Phase 252: a fresh follow / request slides this card
          // away and brings the next suggestion forward. An
          // unfollow (r says neither) leaves the card in place.
          if ((following || requested) && !wasOn)
            suggestAdvance(scroll, person);
        }
      } catch (e) { setStatus("Could not update follow."); }
      fBtn.disabled = false;
    };
    person.appendChild(fBtn);
    scroll.appendChild(person);
  });
  el.appendChild(scroll);
  fitVerifiedNamesSoon(el);
  return el;
}
function setTab(next) {
  tab = next;
  feedCursor = null;
  $("tab-explore").classList.toggle("active", tab === "explore");
  $("tab-following").classList.toggle("active", tab === "following");
  $("tab-hashtags").classList.toggle("active", tab === "hashtags");
  loadFeed(true);
}
// --- videos ---
// Reels mode (owner request, Oct 31): full-screen vertical videos that
// autoplay (muted) as they snap into view, like other social apps.
// Tap a video to pause/resume; the corner button toggles sound.
let vtab = "explore";
let vCursor = null;
let reelMuted = true;
// Phase 282: True Full-Screen Cinema — while a reel plays, the app
// chrome (bottom nav, sidebar pill, Nexa) hides; a tap on the video
// pauses/resumes and reveals it, and it hides again after a short
// idle. The in-reel UI (pills, rail, author) always stays.
let vidChromeTimer = null;
function videosChromeHide() {
  clearTimeout(vidChromeTimer);
  document.body.classList.add("vid-chrome-hidden");
  if (typeof mascotSync === "function") mascotSync();
}
function videosChromeShow() {
  clearTimeout(vidChromeTimer);
  document.body.classList.remove("vid-chrome-hidden");
  if (typeof mascotSync === "function") mascotSync();
}
function videosChromeIdle() {
  clearTimeout(vidChromeTimer);
  vidChromeTimer = setTimeout(() => {
    if (currentView === "videos") videosChromeHide();
  }, 3000);
}
function toggleReelMute() {
  reelMuted = !reelMuted;
  document.querySelectorAll("#video-list video").forEach(v => { v.muted = reelMuted; });
  paintReelMuteButtons();
}
function paintReelMuteButtons() {
  document.querySelectorAll(".reel-mute").forEach(b => {
    b.innerHTML = icon(reelMuted ? "volume-x" : "volume-2");
  });
}
const reelObserver = new IntersectionObserver(entries => {
  entries.forEach(en => {
    const v = en.target.querySelector("video");
    if (!v) return;
    if (en.isIntersecting) {
      v.play().catch(() => {});
      videosChromeHide();
      // Phase 288: a member reel on screen starts the Weekly
      // Challenge 20s watch timer (Phase 260) — it had no caller,
      // so the watch task could never complete.
      chWatchStart(en.target);
      // Phase 31: a reel on screen is a view (unique per member).
      if (en.target.dataset.pid) {
        markViewed("posts", en.target.dataset.pid, views => {
          if (en.target._viewCount) en.target._viewCount.textContent = views;
        });
      }
    }
    else {
      v.pause();
      // Phase 288: leaving before 20s cancels the watch timer —
      // unless a newer reel already owns it (observer batches can
      // deliver the new intersect before the old leave).
      if (chWatchPid && chWatchPid === en.target.dataset.pid)
        chWatchStop();
    }
  });
}, { root: document.getElementById("view-videos"), threshold: 0.6 });
function reelCard(p) {
  const el = document.createElement("section");
  el.className = "reel";
  el.dataset.pid = p.id;
  const vid = document.createElement("video");
  vid.src = mediaUrl(p.media_file_id);
  vid.loop = true;
  vid.muted = reelMuted;
  vid.playsInline = true;
  vid.preload = "metadata";
  if (p.thumb_file_id) vid.poster = mediaUrl(p.thumb_file_id);
  // Phase 282: tap toggles pause/resume and reveals the chrome;
  // it hides again after a short idle (only while playing — a
  // paused reel keeps the chrome up).
  vid.onclick = () => {
    if (vid.paused) {
      vid.play().catch(() => {});
      // Phase 288: resume restarts the 20s watch timer, so only
      // a full 20s of actual playing credits the challenge task.
      chWatchStart(el);
      videosChromeShow();
      videosChromeIdle();
    } else {
      vid.pause();
      chWatchStop();
      videosChromeShow();
    }
  };
  el.appendChild(vid);
  // Phase 282: cinema progress bar + mute, bottom edge of the reel.
  const prog = document.createElement("div");
  prog.className = "reel-progress";
  const progFill = document.createElement("i");
  prog.appendChild(progFill);
  el.appendChild(prog);
  const paintProg = () => {
    const d = vid.duration;
    progFill.style.width = (d && isFinite(d) && d > 0)
      ? Math.min(100, (vid.currentTime / d) * 100) + "%" : "0%";
  };
  vid.addEventListener("timeupdate", paintProg);
  vid.addEventListener("loadedmetadata", paintProg);
  const muteBtn = document.createElement("button");
  muteBtn.className = "reel-mute";
  muteBtn.type = "button";
  muteBtn.title = "Sound on/off";
  muteBtn.innerHTML = icon(reelMuted ? "volume-x" : "volume-2");
  muteBtn.onclick = () => { toggleReelMute(); };
  el.appendChild(muteBtn);
  const shade = document.createElement("div");
  shade.className = "reel-shade";
  const author = document.createElement("button");
  author.className = "reel-author";
  const nm = document.createElement("span");
  nm.className = "post-name vname";
  const nmText = document.createElement("span");
  nmText.className = "vname-text";
  nmText.textContent = p.author_name;
  nm.appendChild(nmText);
  if (p.author_verified) nm.appendChild(verifiedBadge());
  const who = document.createElement("span");
  who.className = "post-who";
  const sub = document.createElement("span");
  sub.className = "post-sub";
  sub.textContent = postSub(p);
  sub.title = postTime(p.created_at, true);
  who.append(nm, sub);
  author.append(avatarEl(p.author_name, p.author_id, false, p.author_photo), who);
  author.onclick = () => openProfile(p.author_id);
  shade.appendChild(author);
  // Phase 118: a reposted video says who shared it.
  if (p.reposted) {
    const rp = document.createElement("div");
    rp.className = "reel-repost";
    const rpIc = document.createElement("span");
    rpIc.className = "ic";
    rpIc.innerHTML = icon("repeat");
    rp.append(rpIc, document.createTextNode(" " + p.reposted_by_name + " reposted"));
    rp.onclick = () => openProfile(p.reposted_by_id);
    shade.appendChild(rp);
  }
  if (p.caption) {
    const cap = document.createElement("p");
    cap.className = "reel-caption";
    renderRichText(cap, p.caption, p.mentions);
    shade.appendChild(cap);
  }
  el.appendChild(shade);
  const side = document.createElement("div");
  side.className = "reel-side";
  const likeWrap = document.createElement("div");
  likeWrap.className = "reel-act";
  const likeBtn = document.createElement("button");
  const likeCount = document.createElement("span");
  const paintLike = () => {
    likeBtn.innerHTML = icon("heart");
    likeBtn.classList.toggle("liked", !!p.liked);
    likeCount.textContent = p.like_count;
  };
  paintLike();
  likeBtn.onclick = async () => {
    const was = !!p.liked;
    p.liked = !was; p.like_count += was ? -1 : 1; paintLike();
    if (p.liked) { popOnce(likeBtn); heartBurst(likeBtn); }
    try {
      const r = await api("/posts/" + p.id + "/like", { method: "POST" });
      p.liked = r.liked; p.like_count = r.like_count; paintLike();
    } catch (e) {
      p.liked = was; p.like_count += was ? 1 : -1; paintLike();
      setStatus("Could not update like.");
    }
  };
  likeWrap.append(likeBtn, likeCount);
  const cWrap = document.createElement("div");
  cWrap.className = "reel-act";
  const cBtn = document.createElement("button");
  cBtn.innerHTML = icon("message-circle");
  const cCount = document.createElement("span");
  cCount.textContent = p.comment_count;
  cWrap.append(cBtn, cCount);
  // Phase 118: repost — same toggle as the Feed's repost button.
  const rWrap = document.createElement("div");
  rWrap.className = "reel-act";
  const rBtn = document.createElement("button");
  const rCount = document.createElement("span");
  const paintRepost = () => {
    rBtn.innerHTML = icon("repeat");
    rBtn.classList.toggle("reposted", !!p.reposted_by_me);
    rCount.textContent = p.repost_count || 0;
  };
  paintRepost();
  rBtn.onclick = async () => {
    try {
      const r = await api("/posts/" + p.id + "/repost", { method: "POST" });
      p.reposted_by_me = r.reposted;
      p.repost_count = r.repost_count;
      paintRepost();
      if (!r.reposted && p.reposted &&
          p.reposted_by_id === (me && me.telegram_id)) el.remove();
      setStatus(r.reposted ? "Reposted to your feed."
                           : "Repost removed.");
    } catch (e) { setStatus("Could not repost."); }
  };
  rWrap.append(rBtn, rCount);
  // Phase 282: save on the rail (bookmark, visible saved state);
  // the Stars tip moved to the options sheet.
  const sWrap = document.createElement("div");
  sWrap.className = "reel-act";
  const sBtn = document.createElement("button");
  const paintSave = () => {
    sBtn.innerHTML = icon("bookmark");
    sBtn.classList.toggle("saved", !!p.saved);
    sBtn.title = p.saved ? "Saved — tap to remove" : "Save";
  };
  paintSave();
  sBtn.onclick = async () => {
    try {
      const r = await api("/posts/" + p.id + "/save", { method: "POST" });
      p.saved = r.saved;
      paintSave();
      setStatus(r.saved ? "Saved to your collection." : "Removed from Saved.");
    } catch (e) { setStatus("Could not save."); }
  };
  sWrap.appendChild(sBtn);
  // Phase 31: the unique-view count, under comments.
  const vWrap = document.createElement("div");
  vWrap.className = "reel-act";
  const vBtn = document.createElement("button");
  vBtn.innerHTML = icon("eye");
  vBtn.title = "Views";
  const vCount = document.createElement("span");
  vCount.textContent = p.views || 0;
  vWrap.append(vBtn, vCount);
  el._viewCount = vCount;
  const mWrap = document.createElement("div");
  mWrap.className = "reel-act";
  const mBtn = document.createElement("button");
  mBtn.textContent = "⋮";
  mBtn.title = "Options";
  mBtn.onclick = () => openReelMenu(p, el);
  mWrap.appendChild(mBtn);
  const rail = [likeWrap, cWrap, rWrap, sWrap];
  rail.push(vWrap, mWrap);
  side.append(...rail);
  el.appendChild(side);
  cBtn.onclick = () => openComments(p, n => {
    cCount.textContent = n;
  });
  fitVerifiedNamesSoon(el);
  return el;
}
// ------------------------------------------------------- options sheet ---
// Phase 299: SHEET SCROLL LOCK (owner recording Dec 14: the post
let sheetScrollTop = null;
function showReelSheet() {
  const sc = $("app-scroll");
  if ($("reel-sheet-wrap").hidden) sheetScrollTop = sc.scrollTop;
  $("reel-sheet-wrap").hidden = false;
  sc.classList.add("sheet-open");
  updateBackButton();
}
function closeReelMenu() {
  $("reel-sheet-wrap").hidden = true;
  const sc = $("app-scroll");
  if ($("design-sheet-wrap").hidden)
    sc.classList.remove("sheet-open");
  if (sheetScrollTop !== null) {
    sc.scrollTop = sheetScrollTop;
    sheetScrollTop = null;
  }
  updateBackButton();
}
// Phase 133: Stars tipping — a Mini App cannot take a Stars
// payment itself, so the sheet asks the bot to send an XTR
// invoice into the member's Telegram chat; the member pays
// there. The tip is recorded only once that payment lands.
const TIP_AMOUNTS = [10, 50, 100, 250];
async function openTipSheet(target) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  const tic = document.createElement("span");
  tic.className = "ic";
  tic.innerHTML = icon("star");
  title.append(tic, document.createTextNode(" Tip " + (target.name || "this creator")));
  sheet.appendChild(title);
  const chips = document.createElement("div");
  chips.className = "tip-chips";
  let amount = 50;
  const chipBtns = [];
  TIP_AMOUNTS.forEach(n => {
    const b = document.createElement("button");
    b.className = "tip-chip" + (n === amount ? " active" : "");
    b.innerHTML = n + " " + icon("star");
    b.onclick = () => {
      amount = n; custom.value = "";
      chipBtns.forEach(c => c.classList.remove("active"));
      b.classList.add("active");
    };
    chips.appendChild(b); chipBtns.push(b);
  });
  sheet.appendChild(chips);
  const custom = document.createElement("input");
  custom.type = "number"; custom.min = "1"; custom.max = "10000";
  custom.placeholder = "Custom amount (1–10000 Stars)";
  custom.className = "tip-custom";
  custom.oninput = () => {
    const v = parseInt(custom.value, 10);
    if (v > 0) {
      amount = v;
      chipBtns.forEach(c => c.classList.remove("active"));
    }
  };
  sheet.appendChild(custom);
  const note = document.createElement("p");
  note.className = "tip-note";
  note.textContent = "Payment happens in your Telegram chat with "
    + "the bot — the invoice arrives there right after you send "
    + "this. Stars go to the creator's total.";
  sheet.appendChild(note);
  const send = document.createElement("button");
  send.className = "wide btn";
  send.textContent = "Send tip invoice";
  send.onclick = async () => {
    if (!amount || amount < 1 || amount > 10000) {
      setStatus("Pick an amount between 1 and 10000 Stars.");
      return;
    }
    send.disabled = true; send.textContent = "Sending…";
    const body = { amount_stars: amount };
    if (target.postId) body.post_id = target.postId;
    else body.user_id = target.userId;
    try {
      const r = await api("/tips/create", {
        method: "POST", body: JSON.stringify(body) });
      sheet.innerHTML = "";
      const done = document.createElement("div");
      done.className = "sheet-title";
      done.innerHTML = icon("star") + " Invoice sent — pay in the bot chat";
      sheet.appendChild(done);
      const dNote = document.createElement("p");
      dNote.className = "tip-note";
      dNote.textContent = "Pay in the bot chat — the invoice came "
        + "from Telegram. " + r.amount_stars + " Stars for "
        + r.to_name + ".";
      sheet.appendChild(dNote);
      const open = document.createElement("a");
      open.className = "wide btn";
      open.href = "https://t.me/" + (me && me.bot_username
        ? me.bot_username : "NexoraSocial_bot");
      open.target = "_blank";
      open.textContent = "Open chat with bot";
      sheet.appendChild(open);
      const close = document.createElement("button");
      close.className = "wide";
      close.textContent = "Close";
      close.onclick = () => closeReelMenu();
      sheet.appendChild(close);
    } catch (e) {
      send.disabled = false; send.textContent = "Send tip invoice";
      setStatus("Could not send the tip invoice.");
    }
  };
  sheet.appendChild(send);
  const cancel = document.createElement("button");
  cancel.className = "wide";
  cancel.textContent = "Cancel";
  cancel.onclick = () => closeReelMenu();
  sheet.appendChild(cancel);
  showReelSheet();
}
// Phase 175: pick collections for a post — tap toggles membership,
// so the same sheet moves a post between collections or removes it.
async function openSaveToCollection(p) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.textContent = "Save to collection";
  sheet.appendChild(title);
  const list = document.createElement("div");
  sheet.appendChild(list);
  const draw = async () => {
    list.innerHTML = "";
    try {
      const d = await api("/saved/collections?post_id=" + p.id);
      if (!d.collections.length) {
        const none = document.createElement("p");
        none.className = "hint";
        none.textContent = "No collections yet — create one below.";
        list.appendChild(none);
      }
      d.collections.forEach(coll => {
        const b = document.createElement("button");
        b.className = "sheet-row";
        b.textContent = (coll.has_post ? "✓ " : "") + coll.name +
          " (" + coll.post_count + ")";
        b.onclick = async () => {
          try {
            if (coll.has_post) {
              await api("/saved/collections/" + coll.id +
                "/posts/" + p.id, { method: "DELETE" });
              setStatus("Removed from " + coll.name + ".");
            } else {
              await api("/saved/collections/" + coll.id + "/posts",
                { method: "POST",
                  body: JSON.stringify({ post_id: p.id }) });
              p.saved = true;
              setStatus("Saved to " + coll.name + ".");
            }
            closeReelMenu();
          } catch (e) { setStatus("Could not update the collection."); }
        };
        list.appendChild(b);
      });
    } catch (e) {
      const err = document.createElement("p");
      err.className = "hint";
      err.textContent = "Could not load collections.";
      list.appendChild(err);
    }
  };
  await draw();
  const row = document.createElement("div");
  row.className = "saved-new-row";
  const inp = document.createElement("input");
  inp.type = "text"; inp.maxLength = 50;
  inp.placeholder = "New collection name";
  const ok = document.createElement("button");
  ok.textContent = "Create + save here";
  ok.onclick = async () => {
    if (!inp.value.trim()) return;
    try {
      const r = await api("/saved/collections", { method: "POST",
        body: JSON.stringify({ name: inp.value.trim() }) });
      await api("/saved/collections/" + r.id + "/posts",
        { method: "POST", body: JSON.stringify({ post_id: p.id }) });
      p.saved = true;
      setStatus("Saved to " + r.name + ".");
      closeReelMenu();
    } catch (e) { setStatus("Could not create the collection."); }
  };
  row.append(inp, ok);
  sheet.appendChild(row);
  const cancel = document.createElement("button");
  cancel.className = "wide";
  cancel.textContent = "Cancel";
  cancel.onclick = () => closeReelMenu();
  sheet.appendChild(cancel);
  showReelSheet();
}
async function openReelMenu(p, reelEl) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const row = (icon, label, fn, danger) => {
    const b = document.createElement("button");
    b.className = "sheet-row" + (danger ? " danger" : "");
    const ic = document.createElement("span");
    ic.className = "ic";
    ic.innerHTML = icon;
    b.append(ic, document.createTextNode(label));
    b.onclick = async () => { closeReelMenu(); await fn(); };
    sheet.appendChild(b);
    return b;
  };
  const appLink = "https://t.me/" +
    (me && me.bot_username ? me.bot_username : "NexoraSocial_bot");
  const mine = me && p.author_id === me.telegram_id;
  row(icon("bookmark"), p.saved ? "Saved — tap to remove" : "Save", async () => {
    try {
      const r = await api("/posts/" + p.id + "/save", { method: "POST" });
      p.saved = r.saved;
      setStatus(r.saved ? "Saved to your collection." : "Removed from Saved.");
    } catch (e) { setStatus("Could not save."); }
  });
  row(icon("folder"), "Save to collection", () => openSaveToCollection(p));
  // Phase 282: the Stars tip moved here from the reel rail.
  if (!mine) row(icon("star"), "Tip", () => openTipSheet({
    postId: p.id, name: p.author_name }));
  row(icon("send"), "Share", () => openSharePicker(p));
  // Phase 118: repost — a post to your own feed.
  if (!mine) row(icon("repeat"), p.reposted_by_me ? "Reposted — tap to remove" : "Repost", async () => {
    try {
      const r = await api("/posts/" + p.id + "/repost", { method: "POST" });
      p.reposted_by_me = r.reposted;
      p.repost_count = r.repost_count;
      setStatus(r.reposted ? "Reposted to your feed." : "Repost removed.");
      if (!r.reposted && p.reposted &&
          p.reposted_by_id === (me && me.telegram_id)) reelEl.remove();
    } catch (e) { setStatus("Could not repost."); }
  });
  row(icon("link"), "Copy link", async () => {
    const link = appLink + "?start=post_" + p.id;
    try {
      await navigator.clipboard.writeText(link);
      setStatus("Link copied.");
    } catch (e) { setStatus(link); }
  });
  // Phase 176: the public link opens the post outside Telegram.
  row(icon("link"), "Copy public link", async () => {
    try {
      const r = await api("/posts/" + p.id + "/share-link");
      await navigator.clipboard.writeText(r.share_link);
      setStatus("Public link copied.");
    } catch (e) { setStatus("Could not get the public link."); }
  });
  if (p.media_file_id) row(icon("download"), "Download", () => {
    const a = document.createElement("a");
    a.href = mediaUrl(p.media_file_id);
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
  });
  row(icon("user"), "View profile", () => openProfile(p.author_id));
  if (!mine) {
    const fRow = row(icon("plus"), "Follow @" + (p.author_username || p.author_name),
                     async () => {});
    try {
      const u = await api("/users/" + p.author_id);
      if (u.is_official) fRow.remove();
      else {
        fRow.lastChild.textContent =
          (u.has_pending_request ? "Requested ✓ @"
           : u.following ? "Unfollow @" : "Follow @") +
          (p.author_username || p.author_name);
        fRow.onclick = async () => {
          closeReelMenu();
          try {
            // Phase 136: while a request is pending, tapping
            // cancels it (a second POST /follow would be a 400).
            if (u.has_pending_request) {
              await api("/users/" + p.author_id + "/follow-request",
                        { method: "DELETE" });
              setStatus("Follow request to " + p.author_name + " cancelled.");
              return;
            }
            const r = await api("/users/" + p.author_id + "/follow",
                                { method: "POST" });
            setStatus(r.requested ? "Follow request sent to " + p.author_name + "."
                      : r.following ? "Following " + p.author_name + "."
                      : "Unfollowed " + p.author_name + ".");
          } catch (e) { setStatus("Could not update follow."); }
        };
      }
    } catch (e) { /* keep the generic row */ }
    row(icon("ban"), "Not interested", () => {
      reelEl.remove();
      setStatus("Got it — this post was hidden.");
    });
    row(icon("flag"), "Report", async () => {
      try {
        await api("/reports", { method: "POST",
          body: JSON.stringify({ post_id: p.id, reason: "user report" }) });
        setStatus("Thanks, the post was reported.");
      } catch (e) { setStatus("Could not report."); }
    }, true);
  }
  // Phase 123: pin one of your own posts (a repost cannot be
  // pinned — only your own originals); pinning a second post
  // unpins the first.
  if (mine && !p.reposted) row(icon("pushpin"), p.is_pinned ? "Pinned — tap to unpin" : "Pin to profile", async () => {
    try {
      const r = await api("/posts/" + p.id + "/pin", { method: "POST" });
      p.is_pinned = r.pinned;
      setStatus(r.pinned ? "Pinned to your profile." : "Pin removed.");
      if (profileId === (me && me.telegram_id)) loadProfilePosts(true);
    } catch (e) { setStatus("Could not pin this post."); }
  });
  if (mine) row(icon("edit"), "Edit", () => openPostEditor(p, reelEl));
  // Phase 134: per-post analytics for the author — originals
  // and reposts of your own posts (the endpoint resolves a
  // repost to its original).
  if (mine) row(icon("chart-bar"), "Insights", () => openInsights(p.id, p));
  if (mine) row(icon("trash"), "Delete", async () => {
    try {
      await api("/posts/" + p.id, { method: "DELETE" });
      reelEl.remove();
      setStatus("Deleted.");
    } catch (e) { setStatus("Could not delete."); }
  }, true);
  row("✕", "Cancel", () => {});
  showReelSheet();
}
// Phase 59: caption editor for your own post, inside the
// Phase 134: per-post analytics sheet for the author —
// totals, a 14-day bar chart of daily views (plain divs,
// no chart library) and a daily table.
async function openInsights(postId, p) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.innerHTML = icon("chart-bar") + " Insights";
  sheet.appendChild(title);
  const load = document.createElement("div");
  load.className = "hint";
  load.textContent = "Loading insights…";
  sheet.appendChild(load);
  showReelSheet();
  try {
    const ins = await api("/posts/" + postId + "/insights");
    load.remove();
    const t = ins.totals;
    const totals = document.createElement("div");
    totals.className = "ins-totals";
    [["eye", t.views, "Views"], ["heart", t.likes, "Likes"],
     ["message-circle", t.comments, "Comments"], ["repeat", t.reposts, "Reposts"],
     ["star", t.tips_stars, "Tips"]].forEach(([ic, n, label]) => {
      const cell = document.createElement("div");
      cell.className = "ins-total";
      const v = document.createElement("div");
      v.className = "ins-num";
      v.innerHTML = icon(ic) + " " + n;
      const l = document.createElement("div");
      l.className = "ins-label";
      l.textContent = label;
      cell.append(v, l);
      totals.appendChild(cell);
    });
    sheet.appendChild(totals);
    if (ins.best_day) {
      const best = document.createElement("div");
      best.className = "hint";
      best.textContent = "Best day: " + ins.best_day.date + " · " +
        ins.best_day.views + " views";
      sheet.appendChild(best);
    }
    const maxV = Math.max(1, ...ins.daily.map(d => d.views));
    const chart = document.createElement("div");
    chart.className = "ins-chart";
    ins.daily.forEach(d => {
      const col = document.createElement("div");
      col.className = "ins-col";
      const wrap = document.createElement("div");
      wrap.className = "ins-barwrap";
      const bar = document.createElement("div");
      bar.className = "ins-bar";
      bar.style.height = Math.max(2, Math.round(d.views / maxV * 100)) + "%";
      bar.title = d.date + ": " + d.views + " views";
      wrap.appendChild(bar);
      const lab = document.createElement("div");
      lab.className = "ins-day";
      lab.textContent = Number(d.date.slice(8, 10));
      col.append(wrap, lab);
      chart.appendChild(col);
    });
    sheet.appendChild(chart);
    const table = document.createElement("table");
    table.className = "ins-table";
    const head = document.createElement("tr");
    ["Date", "Views", "Likes", "Comments"].forEach(h => {
      const th = document.createElement("th");
      th.textContent = h;
      head.appendChild(th);
    });
    table.appendChild(head);
    ins.daily.forEach(d => {
      const tr = document.createElement("tr");
      [d.date, d.views, d.likes, d.comments].forEach(v => {
        const td = document.createElement("td");
        td.textContent = v;
        tr.appendChild(td);
      });
      table.appendChild(tr);
    });
    sheet.appendChild(table);
  } catch (e) { load.textContent = "Could not load insights."; }
  const cancel = document.createElement("button");
  cancel.className = "sheet-row";
  cancel.textContent = "✕ Close";
  cancel.onclick = () => closeReelMenu();
  sheet.appendChild(cancel);
}
// Phase 134: open one post (from the My-insights top list) as
// a full card inside the sheet — the app has no single-post
// view, so the card itself is the view.
async function openTopPost(postId) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const load = document.createElement("div");
  load.className = "hint";
  load.textContent = "Loading post…";
  sheet.appendChild(load);
  showReelSheet();
  try {
    const p = await api("/posts/" + postId);
    load.remove();
    sheet.appendChild(postCard(p));
  } catch (e) { load.textContent = "Could not load this post."; }
  const cancel = document.createElement("button");
  cancel.className = "sheet-row";
  cancel.textContent = "✕ Close";
  cancel.onclick = () => closeReelMenu();
  sheet.appendChild(cancel);
}
// same sheet. On save the card's caption + hashtag chips
// repaint in place (feed/profile cards); reels just keep
// the updated data.
function openPostEditor(p, cardEl) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.textContent = "Edit post";
  const ta = document.createElement("textarea");
  ta.className = "sheet-edit-ta";
  ta.maxLength = 2000;
  ta.rows = 4;
  ta.value = p.caption || "";
  const save = document.createElement("button");
  save.className = "sheet-row";
  const sic = document.createElement("span");
  sic.className = "ic";
  sic.innerHTML = icon("check");
  save.append(sic, document.createTextNode("Save changes"));
  save.onclick = async () => {
    try {
      const r = await api("/posts/" + p.id + "/edit", {
        method: "POST",
        body: JSON.stringify({ caption: ta.value }) });
      p.caption = r.caption;
      p.hashtags = r.hashtags;
      const actions = cardEl.querySelector(".actions");
      if (actions) {
        let cap = cardEl.querySelector(".caption");
        if (r.caption) {
          if (!cap) {
            cap = document.createElement("p");
            cap.className = "caption";
            actions.before(cap);
          }
          renderRichText(cap, r.caption, r.mentions);
        } else if (cap) cap.remove();
        const oldTags = cardEl.querySelector(".tags");
        if (oldTags) oldTags.remove();
        if (r.hashtags) {
          const tags = document.createElement("div");
          tags.className = "tags";
          r.hashtags.split(" ").filter(Boolean).forEach(t => {
            const chip = document.createElement("button");
            chip.className = "chip";
            chip.textContent = "#" + t;
            chip.onclick = () => searchTag(t);
            tags.appendChild(chip);
          });
          actions.before(tags);
        }
      }
      closeReelMenu();
      setStatus("Post updated.");
    } catch (e) { setStatus("Could not update the post."); }
  };
  const cancel = document.createElement("button");
  cancel.className = "sheet-row";
  const cic = document.createElement("span");
  cic.className = "ic";
  cic.textContent = "✕";
  cancel.append(cic, document.createTextNode("Cancel"));
  cancel.onclick = () => closeReelMenu();
  sheet.append(title, ta, save, cancel);
  showReelSheet();
  ta.focus();
}
// --- sharing ---
function shareViaTelegram(p) {
  const appLink = "https://t.me/" +
    (me && me.bot_username ? me.bot_username : "NexoraSocial_bot");
  const text = (p.caption || "Check this out on Nexora Social").slice(0, 200);
  const url = "https://t.me/share/url?url=" + encodeURIComponent(appLink) +
    "&text=" + encodeURIComponent(text);
  if (tg.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank");
}
async function openSharePicker(p) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.textContent = "Send to…";
  const searchRow = document.createElement("div");
  searchRow.className = "sheet-search";
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = "Search people…";
  searchRow.appendChild(input);
  const list = document.createElement("div");
  sheet.append(title, searchRow, list);
  const render = users => {
    list.innerHTML = "";
    const visible = users.filter(u => !me || u.telegram_id !== me.telegram_id);
    if (!visible.length) {
      const e = document.createElement("p");
      e.className = "hint";
      e.textContent = "No people here yet. Follow someone, or search by name.";
      list.appendChild(e);
    }
    visible.forEach(u => {
      const r = document.createElement("div");
      r.className = "pick-row";
      const nm = document.createElement("span");
      nm.className = "pick-name";
      const line = document.createElement("span");
      line.className = "vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = u.first_name;
      line.appendChild(nmText);
      if (u.is_verified) line.appendChild(verifiedBadge());
      nm.appendChild(line);
      if (u.username) {
        const sm = document.createElement("small");
        sm.textContent = "@" + u.username;
        nm.appendChild(sm);
      }
      const send = document.createElement("button");
      send.className = "pick-send";
      send.textContent = "Send";
      send.onclick = async () => {
        send.disabled = true;
        try {
          await api("/posts/" + p.id + "/share", { method: "POST",
            body: JSON.stringify({ to_user_id: u.telegram_id }) });
          send.textContent = "Sent ✓";
          send.classList.add("sent");
          setStatus("Shared with " + u.first_name + ".");
        } catch (e) {
          send.disabled = false;
          setStatus("Could not share.");
        }
      };
      r.append(avatarEl(u.first_name, u.telegram_id, false, u.photo_file_id), nm, send);
      list.appendChild(r);
    });
    const tgRow = document.createElement("button");
    tgRow.className = "sheet-row";
    const ic = document.createElement("span");
    ic.className = "ic";
    ic.textContent = "↗";
    tgRow.append(ic, document.createTextNode("Share via Telegram"));
    tgRow.onclick = () => { closeReelMenu(); shareViaTelegram(p); };
    const cancel = document.createElement("button");
    cancel.className = "sheet-row";
    const ic2 = document.createElement("span");
    ic2.className = "ic";
    ic2.textContent = "✕";
    cancel.append(ic2, document.createTextNode("Cancel"));
    cancel.onclick = () => closeReelMenu();
    list.append(tgRow, cancel);
    fitVerifiedNames(list);
  };
  try {
    const data = await api("/me/following");
    render(data.users);
  } catch (e) { render([]); }
  let timer = null;
  input.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = input.value.trim();
      try {
        const d = q ? await api("/search?q=" + encodeURIComponent(q))
                    : await api("/me/following");
        render(d.users);
      } catch (e) { /* keep the current list */ }
    }, 250);
  };
  showReelSheet();
}
async function loadShared(more) {
  const box = $("shared-list");
  if (!more) {
    box.innerHTML = "Loading…";
    sharedCursor = null;
  } else {
    const old = $("shared-more");
    if (old) old.remove();
  }
  try {
    const data = await api("/me/shared"
      + (sharedCursor ? "?cursor=" + sharedCursor : ""));
    if (!more) box.innerHTML = "";
    data.posts.forEach(p => {
      const head = document.createElement("div");
      head.className = "shared-by";
      head.textContent = "📤 Shared by " + p.shared_by_name;
      box.append(head, postCard(p));
    });
    sharedCursor = data.next_cursor;
    if (sharedCursor) {
      const mb = document.createElement("button");
      mb.id = "shared-more";
      mb.className = "wide";
      mb.textContent = "Load more";
      mb.onclick = () => loadShared(true);
      box.appendChild(mb);
    }
    // Phase 66: designs shared via the long-press popup.
    const dd = await api("/me/design-shared");
    const grid = $("shared-designs");
    grid.innerHTML = "";
    dd.designs.forEach(d => {
      const wrap = document.createElement("div");
      const head = document.createElement("div");
      head.className = "shared-by";
      head.textContent = "🎨 Shared by " + d.shared_by_name;
      wrap.append(head, designCard(d));
      grid.appendChild(wrap);
    });
    $("shared-designs-title").hidden = dd.designs.length === 0;
    $("shared-empty").hidden =
      data.posts.length > 0 || dd.designs.length > 0;
  } catch (e) {
    if (!more) box.textContent = "Could not load shared posts.";
    else setStatus("Could not load more shared posts.");
  }
}
// Phase 184 (audit L9): tappable followers / following lists.
// The profile counts open this sheet (the shared reel-sheet
// container): avatar + name + follow state per member; tapping
// a row opens their profile. Private lists stay followers-only
// and blocked pairs 404 on the server.
async function openFollowList(userId, kind) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.innerHTML = kind === "followers" ? icon("users") + " Followers"
    : icon("user") + " Following";
  sheet.appendChild(title);
  const list = document.createElement("div");
  list.id = "follow-list";
  list.dataset.kind = kind;
  list.dataset.userId = userId;
  sheet.appendChild(list);
  const show = users => {
    list.innerHTML = "";
    if (!users.length) {
      const em = document.createElement("div");
      em.className = "sheet-row";
      em.textContent = "Nobody here yet.";
      list.appendChild(em);
    }
    users.forEach(u => {
      const row = document.createElement("button");
      row.className = "sheet-row follow-list-row";
      row.type = "button";
      row.append(avatarEl(u.first_name, u.telegram_id, false,
        u.photo_file_id));
      const nm = document.createElement("span");
      nm.className = "follow-list-name person-lines";
      const nmLine = document.createElement("span");
      nmLine.className = "person-name vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = u.first_name || "Member";
      nmLine.appendChild(nmText);
      if (u.is_verified) nmLine.appendChild(verifiedBadge());
      nm.appendChild(nmLine);
      if (u.username) {
        const un = document.createElement("span");
        un.className = "person-user";
        un.textContent = "@" + String(u.username).replace(/^@+/, "");
        nm.appendChild(un);
      }
      const st = document.createElement("span");
      st.className = "follow-list-state";
      st.textContent = u.telegram_id === (me && me.telegram_id)
        ? "You" : u.following ? "Following ✓" : "Follow";
      row.append(nm, st);
      row.onclick = () => { closeReelMenu(); openProfile(u.telegram_id); };
      list.appendChild(row);
    });
    const cancel = document.createElement("button");
    cancel.className = "sheet-row";
    const ic = document.createElement("span");
    ic.className = "ic";
    ic.textContent = "✕";
    cancel.append(ic, document.createTextNode("Cancel"));
    cancel.onclick = closeReelMenu;
    sheet.appendChild(cancel);
    fitVerifiedNames(sheet);
  };
  try {
    const data = await api("/users/" + userId + "/" + kind);
    show(data.users || []);
  } catch (e) {
    list.innerHTML = "";
    const em = document.createElement("div");
    em.className = "sheet-row";
    em.textContent = "Could not load this list.";
    list.appendChild(em);
    const cancel = document.createElement("button");
    cancel.className = "sheet-row";
    cancel.textContent = "✕ Cancel";
    cancel.onclick = closeReelMenu;
    sheet.appendChild(cancel);
  }
  showReelSheet();
}
// ---------------------------------------------------------------- saved ---
// Phase 285: Saved Minimal Tiles (owner pick Dec 11). The home is
let savedCollectionOpen = null; // null = tiles home, "all" = All saved list, else collection id
let savedCursor = null; // Phase 184 (audit L3): Saved "Load more" cursor
let sharedCursor = null; // Phase 184 (audit L3): Shared "Load more" cursor
function savedCountLabel(n) {
  return n + (n === 1 ? " item" : " items");
}
function savedThumbId(p) {
  const items = albumItems(p);
  for (const it of items) {
    if (it.media_type === "photo") return it.file_id;
  }
  return p.thumb_file_id || null;
}
function savedCoverEl(fileId, fallbackIcon) {
  const cov = document.createElement("span");
  cov.className = "saved-tile-cover";
  if (fileId) {
    const img = document.createElement("img");
    img.src = mediaUrl(fileId, { thumb: true });
    img.loading = "lazy";
    img.alt = "";
    cov.appendChild(img);
  } else {
    cov.innerHTML = icon(fallbackIcon);
  }
  return cov;
}
async function loadSavedCollections() {
  const bar = $("saved-collections");
  if (!bar) return null;
  bar.innerHTML = "";
  const mkTile = (name, count, cover, active, fn, fallback) => {
    const b = document.createElement("button");
    b.className = "saved-tile" + (active ? " active" : "");
    const nm = document.createElement("span");
    nm.className = "saved-tile-name";
    nm.textContent = name;
    const ct = document.createElement("span");
    ct.className = "saved-tile-count";
    ct.textContent = count === null ? "" : savedCountLabel(count);
    b.append(savedCoverEl(cover, fallback || "folder"), nm, ct);
    b.onclick = fn;
    bar.appendChild(b);
    return b;
  };
  let d = null;
  try { d = await api("/saved/collections"); } catch (e) { /* tiles degrade */ }
  const all = (d && d.all_saved) || null;
  mkTile("All saved", all ? all.post_count : null,
    all ? all.cover_file_id : null,
    savedCollectionOpen === "all", () => {
      savedCollectionOpen = "all"; loadSaved();
    }, "bookmark");
  if (d) {
    d.collections.forEach(coll => {
      mkTile(coll.name, coll.post_count, coll.cover_file_id,
        savedCollectionOpen === coll.id, () => {
          savedCollectionOpen = coll.id; loadSaved();
        });
    });
  }
  const nb = document.createElement("button");
  nb.className = "saved-tile saved-tile-new";
  nb.innerHTML = icon("plus") + "<span>+ New</span>";
  nb.onclick = () => {
    const row = document.createElement("div");
    row.className = "saved-new-row";
    const inp = document.createElement("input");
    inp.type = "text"; inp.maxLength = 50;
    inp.placeholder = "Collection name";
    const ok = document.createElement("button");
    ok.textContent = "Create";
    ok.onclick = async () => {
      if (!inp.value.trim()) return;
      try {
        const r = await api("/saved/collections", { method: "POST",
          body: JSON.stringify({ name: inp.value.trim() }) });
        savedCollectionOpen = r.id;
        setStatus("Collection created.");
        loadSaved();
      } catch (e) { setStatus("Could not create the collection."); }
    };
    const cx = document.createElement("button");
    cx.textContent = "Cancel";
    cx.onclick = () => loadSavedCollections();
    row.append(inp, ok, cx);
    bar.appendChild(row);
    inp.focus();
  };
  bar.appendChild(nb);
  return d;
}
function renderSavedRecent(posts) {
  const wrap = $("saved-recent-wrap");
  const row = $("saved-recent");
  if (!wrap || !row) return;
  row.innerHTML = "";
  const recent = (posts || []).slice(0, 4);
  wrap.hidden = savedCollectionOpen !== null || recent.length === 0;
  recent.forEach(p => {
    const b = document.createElement("button");
    b.className = "saved-recent-thumb";
    b.title = p.caption || "Saved post";
    const fid = savedThumbId(p);
    if (fid) {
      const img = document.createElement("img");
      img.src = mediaUrl(fid, { thumb: true });
      img.loading = "lazy";
      img.alt = "";
      b.appendChild(img);
    } else {
      b.innerHTML = icon(p.type === "video" ? "play" : "bookmark");
    }
    if (p.type === "video") {
      const badge = document.createElement("span");
      badge.className = "saved-recent-badge";
      badge.textContent = "▶";
      b.appendChild(badge);
    }
    b.onclick = () => openTopPost(p.id);
    row.appendChild(b);
  });
}
function savedListHead(title) {
  const head = document.createElement("div");
  head.className = "saved-coll-head";
  const back = document.createElement("button");
  back.className = "saved-coll-back";
  back.textContent = "← Saved";
  back.onclick = () => { savedCollectionOpen = null; loadSaved(); };
  const nm = document.createElement("span");
  nm.className = "saved-coll-name";
  nm.textContent = title;
  head.append(back, nm);
  return head;
}
async function loadSaved(more) {
  const box = $("saved-list");
  if (!more) {
    box.innerHTML = "";
    savedCursor = null;
    await loadSavedCollections();
  } else {
    const old = $("saved-more");
    if (old) old.remove();
  }
  let shownPosts = 0;
  try {
    if (savedCollectionOpen === null) {
      // Tiles home: only the Recently saved row (newest first).
      const data = await api("/me/saved");
      renderSavedRecent(data.posts);
      shownPosts = data.posts.length;
    } else if (savedCollectionOpen === "all") {
      renderSavedRecent([]);
      const data = await api("/me/saved"
        + (savedCursor ? "?cursor=" + savedCursor : ""));
      if (!more) {
        box.innerHTML = "";
        box.appendChild(savedListHead("All saved"));
      }
      data.posts.forEach(p => box.appendChild(postCard(p)));
      shownPosts = data.posts.length;
      if (!more && shownPosts === 0) {
        const none = document.createElement("p");
        none.className = "hint";
        none.textContent = "Nothing here yet.";
        box.appendChild(none);
      }
      savedCursor = data.next_cursor;
      if (savedCursor) {
        const mb = document.createElement("button");
        mb.id = "saved-more";
        mb.className = "wide";
        mb.textContent = "Load more";
        mb.onclick = () => loadSaved(true);
        box.appendChild(mb);
      }
    } else {
      renderSavedRecent([]);
      const data = await api("/saved/collections/" + savedCollectionOpen
        + (savedCursor ? "?cursor=" + savedCursor : ""));
      if (!more) box.innerHTML = "";
      const head = savedListHead(
        data.name + " · " + savedCountLabel(data.post_count));
      const ren = document.createElement("button");
      ren.textContent = "Rename";
      ren.onclick = () => {
        const inp = document.createElement("input");
        inp.type = "text"; inp.maxLength = 50; inp.value = data.name;
        const ok = document.createElement("button");
        ok.textContent = "Save";
        ok.onclick = async () => {
          try {
            await api("/saved/collections/" + data.id,
              { method: "PATCH",
                body: JSON.stringify({ name: inp.value.trim() }) });
            setStatus("Collection renamed.");
            loadSaved();
          } catch (e) { setStatus("Could not rename."); }
        };
        head.innerHTML = "";
        head.append(inp, ok);
        inp.focus();
      };
      head.appendChild(ren);
      // Phase 184 (audit L3): on "Load more" the collection head
      // (name + Rename/Delete) is built but not re-appended.
      const del = document.createElement("button");
      del.textContent = "Delete";
      del.onclick = async () => {
        if (del.dataset.armed) {
          try {
            await api("/saved/collections/" + data.id,
              { method: "DELETE" });
            savedCollectionOpen = null;
            setStatus("Collection deleted — its posts stay saved.");
            loadSaved();
          } catch (e) { setStatus("Could not delete."); }
        } else {
          del.dataset.armed = "1";
          del.textContent = "Tap again to delete";
        }
      };
      head.appendChild(del);
      if (!more) box.appendChild(head);
      data.posts.forEach(p => box.appendChild(postCard(p)));
      shownPosts = data.posts.length;
      if (!more && shownPosts === 0) {
        const none = document.createElement("p");
        none.className = "hint";
        none.textContent = "Nothing here yet.";
        box.appendChild(none);
      }
      savedCursor = data.next_cursor;
      if (savedCursor) {
        const mb = document.createElement("button");
        mb.id = "saved-more";
        mb.className = "wide";
        mb.textContent = "Load more";
        mb.onclick = () => loadSaved(true);
        box.appendChild(mb);
      }
    }
    // Phase 66: designs saved via the long-press popup's 📌.
    const dd = await api("/me/design-saved");
    const grid = $("saved-designs");
    grid.innerHTML = "";
    dd.designs.forEach(d => grid.appendChild(designCard(d)));
    $("saved-designs-title").hidden = dd.designs.length === 0;
    // Phase 285: designed empty state on the tiles home only.
    $("saved-empty").hidden = !(savedCollectionOpen === null
      && shownPosts === 0 && dd.designs.length === 0);
  } catch (e) {
    if (!more) box.textContent = "Could not load your saved posts.";
    else setStatus("Could not load more saved posts.");
  }
}
// Phase 292: member reels only — YouTube Shorts removed from the
// Videos page (owner, Dec 13). No interleave, no Shorts fetch.
let vidPreload = null;  // Phase 340: idle-prefetched page 1
async function loadVideos(reset) {
  try {
    const url = "/feed?type=video&tab=" + vtab +
      (reset || !vCursor ? "" : "&cursor=" + vCursor);
    let data = null;
    if (reset && vtab === "explore" && vidPreload) {
      data = await vidPreload; vidPreload = null;
    }
    if (!data) data = await api(url);
    if (reset) {
      $("video-list").querySelectorAll(".reel").forEach(r => reelObserver.unobserve(r));
      $("video-list").innerHTML = "";
    }
    data.posts.forEach(p => {
      const card = reelCard(p);
      $("video-list").appendChild(card);
      reelObserver.observe(card);
    });
    vCursor = data.next_cursor;
    $("video-more").hidden = !vCursor;
    $("video-empty").hidden = data.posts.length > 0 || !reset;
  } catch (e) { setStatus("Could not load videos."); }
}
function setVTab(next) {
  vtab = next;
  vCursor = null;
  $("vtab-explore").classList.toggle("active", vtab === "explore");
  $("vtab-following").classList.toggle("active", vtab === "following");
  loadVideos(true);
}
// ----------------------------------------------------------- leaderboard ---
async function loadRanks() {
  const box = $("rank-list");
  box.innerHTML = "Loading…";
  try {
    const data = await api("/leaderboard");
    box.innerHTML = "";
    const medals = { 1: "🥇", 2: "🥈", 3: "🥉" };
    const rowFor = (r, isMe) => {
      const row = document.createElement("div");
      row.className = "rank-row" + (isMe ? " rank-me" : "");
      const num = document.createElement("span");
      num.className = "rank-num";
      num.textContent = medals[r.rank] || r.rank;
      const nm = document.createElement("span");
      nm.className = "rank-name";
      // Phase 65 (owner): the name must stay on ONE line — a long
      // name plus " (You)" used to wrap under itself. The name gets
      // its own ellipsis span and " (You)" moves to the muted
      // username line, where there is room.
      const title = document.createElement("span");
      title.className = "rank-title vname-text";
      title.textContent = r.first_name;
      // Phase 160 (owner): a long name pushed the blue tick
      // onto the second line. Title + tick now live in one
      // shared .vname line and shrink until they fit.
      const line = document.createElement("span");
      line.className = "rank-title-line vname";
      line.appendChild(title);
      if (r.is_verified) line.appendChild(verifiedBadge());
      nm.appendChild(line);
      if (r.username || isMe) {
        const small = document.createElement("small");
        small.textContent = [
          r.username ? "@" + r.username : "",
          isMe ? "(You)" : ""].filter(Boolean).join(" ");
        nm.appendChild(small);
      }
      // Phase 82 (owner): tapping the NAME opens the profile
      // too — the avatar button already did, the name did not.
      nm.classList.add("rank-link");
      nm.onclick = () => openProfile(r.telegram_id);
      const pts = document.createElement("span");
      pts.className = "rank-points";
      pts.textContent = "⭐ " + r.points;
      const btn = document.createElement("button");
      btn.append(avatarEl(r.first_name, r.telegram_id, false, r.photo_file_id));
      btn.className = "post-top";
      btn.style.width = "auto";
      btn.onclick = () => openProfile(r.telegram_id);
      row.append(num, btn, nm, pts);
      return row;
    };
    let meInList = false;
    data.leaders.forEach(r => {
      const isMe = me && r.telegram_id === me.telegram_id;
      if (isMe) meInList = true;
      box.appendChild(rowFor(r, isMe));
    });
    if (!meInList && data.me) {
      const sep = document.createElement("div");
      sep.className = "rank-sep";
      sep.textContent = "···";
      box.append(sep, rowFor(data.me, true));
    }
    fitVerifiedNames(box);
  } catch (e) { box.textContent = "Could not load the leaderboard."; }
}
// --------------------------------------------------------------- search ---
// Phase 140: the set of hashtags the caller follows, cached
// for the search page's Follow button and the Me card.
let followedTags = new Set();
let followedTagsLoaded = false;
async function runSearch(q) {
  try {
    // Phase 140: a #tag search shows a Follow button for the
    // tag; its label comes from the cached followed set.
    const tagBtn = $("search-tag-follow");
    const tagMatch = q.trim().match(/^#([^\s#]{1,50})$/);
    if (tagMatch) {
      const tag = tagMatch[1].toLowerCase();
      tagBtn.hidden = false;
      const paintTagBtn = () => {
        tagBtn.textContent = followedTags.has(tag)
          ? "✓ Following #" + tag : "Follow #" + tag;
      };
      paintTagBtn();
      tagBtn.onclick = async () => {
        try {
          if (followedTags.has(tag)) {
            await api("/hashtags/" + tag + "/follow", { method: "DELETE" });
            followedTags.delete(tag);
          } else {
            await api("/hashtags/" + tag + "/follow", { method: "POST" });
            followedTags.add(tag);
          }
          paintTagBtn();
          setStatus(followedTags.has(tag) ? "Following #" + tag + "."
                    : "Unfollowed #" + tag + ".");
        } catch (e) { setStatus("Could not update hashtag follow."); }
      };
      if (!followedTagsLoaded) {
        followedTagsLoaded = true;
        try {
          const mine = await api("/me/hashtags");
          mine.hashtags.forEach(h => followedTags.add(h.tag));
          paintTagBtn();
        } catch (e) { /* label stays "Follow" until it loads */ }
      }
    } else {
      tagBtn.hidden = true;
    }
    const data = await api("/search?q=" + encodeURIComponent(q));
    const usersBox = $("search-users");
    const postsBox = $("search-posts");
    usersBox.innerHTML = "";
    postsBox.innerHTML = "";
    data.users.forEach(u => {
      const row = document.createElement("button");
      row.className = "user-row";
      row.appendChild(avatarEl(u.first_name, u.telegram_id, false, u.photo_file_id));
      const lines = document.createElement("span");
      lines.className = "person-lines";
      const nm = document.createElement("span");
      nm.className = "person-name vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = u.first_name;
      nm.appendChild(nmText);
      if (u.is_verified) nm.appendChild(verifiedBadge());
      lines.appendChild(nm);
      if (u.username) {
        const un = document.createElement("span");
        un.className = "person-user";
        un.textContent = "@" + String(u.username).replace(/^@+/, "");
        lines.appendChild(un);
      }
      row.appendChild(lines);
      row.onclick = () => openProfile(u.telegram_id);
      usersBox.appendChild(row);
    });
    data.posts.forEach(p => postsBox.appendChild(postCard(p)));
    fitVerifiedNames();
    if (!data.users.length && !data.posts.length) setStatus("No results.");
    else setStatus("");
  } catch (e) { setStatus("Search failed."); }
}
function searchTag(tag) {
  showView("search");
  $("search-input").value = "#" + tag;
  runSearch("#" + tag);
}
// --- themes -----
// Phase 90 (owner): members pick colour shades (one for all,
// or per zone); palettes from the owner's screenshots. Ink is
// darkened until WCAG contrast vs card clears 7:1 (dim 4.2:1).
// THEME-ENGINE-BEGIN
const THEME_PALETTES = [
  { id: "navy-mirage", name: "Navy Mirage",
    stops: ["#28344A", "#486789"] },
  { id: "emerald-depth", name: "Emerald Depth",
    stops: ["#233A44", "#3C734D"] },
  { id: "obsidian-plum", name: "Obsidian Plum",
    stops: ["#443447", "#623E62"] },
  { id: "walnut-noir", name: "Walnut Noir",
    stops: ["#463530", "#6E5C55"] },
  { id: "crimson-velvet", name: "Crimson Velvet",
    stops: ["#482326", "#7C3236"] },
  { id: "marple", name: "Marple",
    stops: ["#C34565", "#EE7E7E", "#EEB688", "#F4DEB9"] },
  { id: "sunset", name: "Sunset",
    stops: ["#DA7238", "#E39748", "#E6B654", "#F4DEB9"] },
  { id: "forest-mist", name: "Forest Mist",
    stops: ["#164042", "#1E4842", "#2A514A", "#37675B",
            "#98B6A2", "#D7ECDA"] },
  { id: "berry-rose", name: "Berry Rose",
    stops: ["#462336", "#6E3350", "#98486E", "#BC7595",
            "#E0ACC1", "#F4DEE6"] },
  { id: "terracotta", name: "Terracotta",
    stops: ["#472924", "#703E32", "#A35C44", "#C88766",
            "#E2B996", "#F2E2CE"] },
  { id: "copper-bordeaux", name: "Copper Bordeaux",
    stops: ["#491C24", "#722E36", "#984148", "#BE7A62",
            "#E0AE95", "#F5E4D6"] },
  { id: "mustard-anthracite", name: "Mustard Anthracite",
    stops: ["#303030", "#4E4E49", "#807C6E", "#BD9E4A",
            "#DFCC8E", "#F4EED3"] },
  { id: "sage-cream", name: "Sage Cream",
    stops: ["#A8B294", "#ECE4CE"] },
  { id: "rose-olive", name: "Rose Olive",
    stops: ["#C7A8A8", "#929578"] },
  { id: "lavender-beige", name: "Lavender Beige",
    stops: ["#ADA3BE", "#D4C4AE"] },
  // Phase 93: eight more from the owner's second batch
  // (uxintace combos, dopely wedding sets, aayudesigns103
  // pairs) — none duplicated the first fifteen.
  { id: "milk-plum", name: "Milk & Plum",
    stops: ["#502E4A", "#F9EDE0"] },
  { id: "night-kiwi", name: "Night & Kiwi",
    stops: ["#3A3A3A", "#90D729"] },
  { id: "black-gold", name: "Black & Gold",
    stops: ["#202020", "#414141", "#C5B488", "#F2ECE0", "#F8F8F8"] },
  { id: "peach-bloom", name: "Peach Bloom",
    stops: ["#F3BAAC", "#DEA2A4", "#F6DED0", "#FAF2E8", "#6D5247"] },
  { id: "champagne-slate", name: "Champagne & Slate",
    stops: ["#6A6C72", "#E0CF9A"] },
  { id: "cocoa-cloud", name: "Cocoa & Cloud",
    stops: ["#66463E", "#BCCCDE"] },
  { id: "meadow-violet", name: "Meadow & Violet",
    stops: ["#6D4C8A", "#A2B16A"] },
  { id: "winter-cherry", name: "Winter & Cherry",
    stops: ["#BE2030", "#9EB7D2"] },
  // Phase 98: four more from the owner's third batch of Pinterest
  // screenshots — Natural Leaf sampled from the leaf board's flat
  // discs, Teal Ribbon sampled from the infographic bands, Modern
  // Palette read from its printed hex labels, Copper Pay read from
  // the Rel-Pay brand sheet's printed hex labels (two cross-checked
  // by sampling). None duplicates the existing twenty-three.
  { id: "natural-leaf", name: "Natural Leaf",
    stops: ["#325C49", "#589B74", "#90B981", "#B09A7A", "#ECD8A4"] },
  { id: "teal-ribbon", name: "Teal Ribbon",
    stops: ["#2A708A", "#61AEBB", "#F7EACE", "#DA8440", "#282E3E"] },
  { id: "modern-palette", name: "Modern Palette",
    stops: ["#16334E", "#AE2548", "#EAA86C", "#2CBCC2", "#1E8E94"] },
  { id: "copper-pay", name: "Copper Pay",
    stops: ["#2A2828", "#784A29", "#B77039", "#F8F8F8"] },
  // Phase 104: six more from the owner's fourth batch of
  // screenshots — Instagram colour posts by
  // illustrator.blog_artist (Nov 12), each a nature photo
  // with its printed hex labels below it. Labels used
  // as printed and cross-checked by sampling the pills'
  // own fills (band order and hues match within JPEG
  // tolerance). None duplicates the existing twenty-seven.
  { id: "pink-hibiscus", name: "Pink Hibiscus",
    stops: ["#951A60", "#D93A8D", "#EE82B5", "#F4BCD7",
            "#F8DEEC", "#799838", "#426232"] },
  { id: "blue-hibiscus", name: "Blue Hibiscus",
    stops: ["#951A38", "#D34060", "#6EB2DB", "#9AD1EC",
            "#D2EAF8", "#609841", "#2F6342"] },
  { id: "ripe-mango", name: "Ripe Mango",
    stops: ["#D43039", "#DE862C", "#E6A877", "#E2C63E",
            "#A5BE54", "#5E9841", "#336233"] },
  { id: "red-rose", name: "Red Rose",
    stops: ["#7C182A", "#AF2538", "#D44456", "#426E42",
            "#60984D", "#AAC36C", "#D4E2BC"] },
  { id: "autumn-maple", name: "Autumn Maple",
    stops: ["#982222", "#CE3939", "#DE6344", "#E29A44",
            "#EACA5C", "#96B43E", "#66561F"] },
  { id: "avocado", name: "Avocado",
    stops: ["#233D26", "#3A5430", "#506C42", "#6A8A5A",
            "#8EA77C", "#E1E8DA"] },
  // Phase 316: two Aurora colour combos from the owner's
  // lockscreen reference (Dec 15) — navy/cream/sage and
  // burgundy/grey. Phase 318 softened every palette;
  // Phase 320: rebalanced midway back (318 too pale) —
  // colour presence restored, not harsh; hues kept.
  { id: "aurora-navy", name: "Aurora Navy",
    stops: ["#2A4861", "#6E7E74", "#50866B", "#E8E4DC"] },
  { id: "aurora-wine", name: "Aurora Wine",
    stops: ["#7D3E4C", "#7C7C7C", "#9E5E6E", "#EADFE2"] },
];
const TH_WHITE = [255, 255, 255], TH_BLACK = [0, 0, 0];
function thRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}
function thHex(c) {
  return "#" + c.map(v => Math.max(0, Math.min(255, Math.round(v)))
    .toString(16).padStart(2, "0")).join("");
}
function thRgba(c, a) {
  return "rgba(" + c.map(v => Math.round(v)).join(",") + "," + a + ")";
}
function thMix(a, b, t) {
  return a.map((v, i) => v + (b[i] - v) * t);
}
function thLum(c) {
  const f = v => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  };
  return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
}
function thContrast(a, b) {
  const x = thLum(a), y = thLum(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
function thSat(c) {
  const mx = Math.max(...c) / 255, mn = Math.min(...c) / 255;
  if (mx === mn) return 0;
  const l = (mx + mn) / 2;
  return (mx - mn) / (1 - Math.abs(2 * l - 1) || 1);
}
function deriveTheme(stops) {
  const rgbs = stops.map(thRgb);
  const byLum = [...rgbs].sort((a, b) => thLum(a) - thLum(b));
  const dark = byLum[0], light = byLum[byLum.length - 1];
  // Cards are always a light surface: ramps that end in a
  // pale stop use it as-is, while the dark pairs (Navy
  // Mirage and friends) get lifted toward white until the
  // surface is light enough for dark text — the palette's
  // deep colour then lives in the ink and the accents.
  let card = light;
  for (let i = 0; i < 12 && thLum(card) < 0.72; i++)
    card = thMix(card, TH_WHITE, 0.12);
  const bgDeep = byLum.length > 2 ? byLum[byLum.length - 2] : dark;
  const bg = thMix(card, bgDeep, byLum.length > 2 ? 0.14 : 0.10);
  const input = thMix(card, TH_WHITE, 0.45);
  let ink = dark;
  for (let i = 0; i < 16 && thContrast(ink, card) < 7.15; i++)
    ink = thMix(ink, TH_BLACK, 0.14);
  let dim = thMix(ink, card, 0.36);
  for (let i = 0; i < 14 && thContrast(dim, card) < 4.6; i++)
    dim = thMix(dim, ink, 0.22);
  const faint = thMix(ink, card, 0.58);
  const bySat = [...rgbs].sort((a, b) => thSat(b) - thSat(a));
  let accDeep = bySat.find(c => thLum(c) <= 0.45) || thMix(bySat[0], TH_BLACK, 0.25);
  let accLight = bySat.find(c => c !== accDeep && thLum(c) > thLum(accDeep));
  if (!accLight) accLight = thMix(accDeep, TH_WHITE, 0.30);
  const thGrey = c => { const g = (c[0] + c[1] + c[2]) / 3;
    return [g, g, g]; };
  accDeep = thMix(thMix(accDeep, thGrey(accDeep), 0.10),
                  TH_WHITE, 0.06);
  accLight = thMix(accLight, thGrey(accLight), 0.10);
  const accMid = thMix(accLight, accDeep, 0.5);
  const nearBlack = thRgb("#14090F");
  const onWhite = thContrast(TH_WHITE, accMid) >=
    thContrast(nearBlack, accMid);
  const onAcc = onWhite ? "#FFFFFF" : "#14090F";
  const onRgb = onWhite ? TH_WHITE : nearBlack;
  const thFixAcc = c => {
    for (let i = 0; i < 20 && thContrast(onRgb, c) < 4.6; i++)
      c = thMix(c, onWhite ? TH_BLACK : TH_WHITE, 0.10);
    return c;
  };
  accDeep = thFixAcc(accDeep);
  accLight = thFixAcc(accLight);
  let accText = accDeep;
  for (let i = 0; i < 14 && thContrast(accText, card) < 4.6; i++)
    accText = thMix(accText, TH_BLACK, 0.12);
  const tint = thMix(dark, accDeep, 0.3);
  return {
    bg: thHex(bg), glow1: thRgba(accLight, 0.38),
    glow2: thRgba(accDeep, 0.28),
    card: thHex(card), cardA: thRgba(card, 0.92),
    input: thHex(input), line: thRgba(ink, 0.10),
    ink: thHex(ink), dim: thHex(dim), faint: thHex(faint),
    acc1: thHex(accLight), acc2: thHex(accDeep), onAcc,
    accText: thHex(accText), chip: thHex(thMix(accLight, TH_WHITE, 0.84)),
    tile: thHex(thMix(card, accDeep, 0.10)),
    shadow: thRgba(tint, 0.29), shadowIn: thRgba(tint, 0.22),
  };
}
// THEME-ENGINE-END
let themeState = { zone: "all",
                   picks: { bg: null, card: null, accent: null } };
let themeDropOpen = false;
// Phase 96: a theme belongs to ONE account, never to the device.
// The server stores each member's picks on their own account (sent
// back by /auth); locally they are cached under a per-account key.
// Before Phase 96 one shared "nx_theme" key was used, so on a phone
// with two Telegram accounts the second account saw the first
// account's theme — it looked like everyone's theme changed.
function themeKey() {
  return "nx_theme_" + (me && me.telegram_id ? me.telegram_id : "anon");
}
function loadAccountTheme() {
  let picks = null;
  if (me && me.theme && (me.theme.bg || me.theme.card ||
      me.theme.accent)) picks = me.theme;
  if (!picks) {
    try {
      const s = JSON.parse(localStorage.getItem(themeKey()) || "null");
      if (s && s.picks) picks = s.picks;
    } catch (e) { /* no cache for this account yet */ }
  }
  if (!picks) {
    // One-time migration: claim the old shared key for the account
    // that is signed in now, then delete it for everyone else.
    try {
      const legacy = JSON.parse(
        localStorage.getItem("nx_theme") || "null");
      if (legacy && legacy.picks) picks = legacy.picks;
    } catch (e) { /* nothing to migrate */ }
  }
  try { localStorage.removeItem("nx_theme"); } catch (e) {}
  themeState = { zone: "all", picks: {
    bg: (picks && picks.bg) || null,
    card: (picks && picks.card) || null,
    accent: (picks && picks.accent) || null } };
  applyUserTheme();
  saveTheme();
}
function palById(id) {
  return THEME_PALETTES.find(p => p.id === id) || null;
}
function saveTheme() {
  try { localStorage.setItem(themeKey(), JSON.stringify(themeState)); }
  catch (e) { /* private mode: the theme lasts for the session */ }
  if (me && me.telegram_id) {
    api("/me/theme", { method: "POST", body: JSON.stringify(
      { picks: themeState.picks }) }).catch(() => {});
  }
}
const TH_CARD_VARS = ["--t-card", "--t-carda", "--t-input", "--t-line",
  "--t-tile", "--ink", "--ink-dim", "--ink-faint", "--glass-bg",
  "--clay-shadow", "--clay-shadow-sm", "--clay-inset"];
const TH_ACC_VARS = ["--t-acc1", "--t-acc2", "--t-onacc", "--t-chip",
  "--t-acctext"];
function applyUserTheme() {
  const root = document.documentElement;
  const st = root.style;
  const any = themeState.picks.bg || themeState.picks.card ||
              themeState.picks.accent;
  if (!any) {
    delete root.dataset.theme;
    ["--t-bg", "--t-glow1", "--t-glow2", ...TH_CARD_VARS,
     ...TH_ACC_VARS].forEach(v => st.removeProperty(v));
    return;
  }
  root.dataset.theme = "on";
  const bgP = palById(themeState.picks.bg);
  if (bgP) {
    const d = deriveTheme(bgP.stops);
    st.setProperty("--t-bg", d.bg);
    st.setProperty("--t-glow1", d.glow1);
    st.setProperty("--t-glow2", d.glow2);
  } else {
    ["--t-bg", "--t-glow1", "--t-glow2"]
      .forEach(v => st.removeProperty(v));
  }
  const cardP = palById(themeState.picks.card);
  if (cardP) {
    const d = deriveTheme(cardP.stops);
    st.setProperty("--t-card", d.card);
    st.setProperty("--t-carda", d.cardA);
    st.setProperty("--t-input", d.input);
    st.setProperty("--t-line", d.line);
    st.setProperty("--t-tile", d.tile);
    st.setProperty("--ink", d.ink);
    st.setProperty("--ink-dim", d.dim);
    st.setProperty("--ink-faint", d.faint);
    st.setProperty("--glass-bg", d.cardA);
    st.setProperty("--clay-shadow",
      "10px 14px 28px " + d.shadow +
      ", -6px -6px 14px rgba(255,255,255,.9)" +
      ", inset 2px 2px 4px rgba(255,255,255,.95)" +
      ", inset -6px -8px 12px " + d.shadowIn);
    st.setProperty("--clay-shadow-sm",
      "6px 8px 16px " + d.shadow +
      ", -4px -4px 10px rgba(255,255,255,.85)" +
      ", inset 1px 1px 3px rgba(255,255,255,.9)" +
      ", inset -4px -5px 9px " + d.shadowIn);
    st.setProperty("--clay-inset",
      "inset 5px 6px 12px " + d.shadow +
      ", inset -5px -5px 10px rgba(255,255,255,.95)");
  } else {
    TH_CARD_VARS.forEach(v => st.removeProperty(v));
  }
  const accP = palById(themeState.picks.accent);
  if (accP) {
    const d = deriveTheme(accP.stops);
    st.setProperty("--t-acc1", d.acc1);
    st.setProperty("--t-acc2", d.acc2);
    st.setProperty("--t-onacc", d.onAcc);
    st.setProperty("--t-chip", d.chip);
    st.setProperty("--t-acctext", d.accText);
  } else {
    TH_ACC_VARS.forEach(v => st.removeProperty(v));
  }
  try { auroraAdminTheme(); } catch (e) {}
}
applyUserTheme();
// The picker card that lives in the Me section (own profile).
function dataCard() {
  const card = document.createElement("div");
  card.className = "card data-card";
  const title = document.createElement("b");
  title.textContent = "Data Control";
  card.appendChild(title);
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "Download a copy of your main data — " +
    "profile, posts, comments, points history, " +
    "followers and following — as one JSON file.";
  card.appendChild(hint);
  const row = document.createElement("div");
  row.className = "data-actions";
  const dl = document.createElement("button");
  dl.className = "data-btn";
  dl.innerHTML = icon("download") + " Download my data";
  dl.onclick = async () => {
    dl.disabled = true;
    setStatus("Preparing your export…");
    try {
      const data = await api("/me/export");
      const blob = new Blob([JSON.stringify(data, null, 1)],
                            { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = "nexora-export.json";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      setStatus("Export downloaded ✓");
    } catch (e) {
      setStatus("Download did not work here — try \u201cSend to " +
                "my Telegram\u201d instead.");
    }
    dl.disabled = false;
  };
  const send = document.createElement("button");
  send.className = "data-btn";
  send.innerHTML = icon("send") + " Send to my Telegram";
  send.onclick = async () => {
    send.disabled = true;
    setStatus("Sending your export to the bot chat…");
    try {
      const r = await api("/me/export/send", { method: "POST" });
      if (r.sent) setStatus("Sent ✓ — check your chat with the " +
                            "bot for nexora-export.json.");
      else setStatus("The bot could not message you (it may be " +
                     "blocked) — use Download instead.");
    } catch (e) { setStatus("Could not send the export."); }
    send.disabled = false;
  };
  row.append(dl, send);
  card.appendChild(row);
  // The delete endpoint has existed since Phase 28 with the same
  // problem — no button anywhere. It lives here, behind a typed
  // DELETE confirmation exactly as the server demands: the first
  // tap only reveals the confirmation; nothing is sent until the
  // member types DELETE and taps the final button.
  const delBtn = document.createElement("button");
  delBtn.className = "data-btn danger";
  delBtn.innerHTML = icon("trash") + " Delete my account";
  const delBox = document.createElement("div");
  delBox.className = "data-del-box";
  delBox.hidden = true;
  const delHint = document.createElement("p");
  delHint.className = "hint";
  delHint.textContent = "This permanently deletes your account, " +
    "posts, comments and points. It cannot be undone. Type " +
    "DELETE to confirm.";
  const delInput = document.createElement("input");
  delInput.type = "text";
  delInput.placeholder = "Type DELETE";
  delInput.autocomplete = "off";
  const delGo = document.createElement("button");
  delGo.className = "data-btn danger";
  delGo.textContent = "Permanently delete";
  delGo.disabled = true;
  delInput.oninput = () => {
    delGo.disabled = delInput.value !== "DELETE";
  };
  delBtn.onclick = () => {
    delBox.hidden = !delBox.hidden;
    if (!delBox.hidden) delInput.focus();
  };
  delGo.onclick = async () => {
    delGo.disabled = true;
    try {
      await api("/me/delete-account", { method: "POST",
        body: JSON.stringify({ confirm: "DELETE" }) });
      localStorage.removeItem("nx_remember");
      sessionStorage.removeItem("nx_entered");
      sessionStorage.removeItem("nx_actas");
      sessionStorage.removeItem("nx_actas_name");
  sessionStorage.removeItem("nx_feed_cache");  // Phase 340
      entryMode = "login";
      paintEntry();
      setStatus("Your account has been deleted.");
    } catch (e) {
      setStatus("Could not delete the account.");
      delGo.disabled = false;
    }
  };
  delBox.append(delHint, delInput, delGo);
  card.append(delBtn, delBox);
  return card;
}
// --- Phase 101: After Rain Effect (Me view) ---
// Owner (Nov 8): "Bot এ Me তে After Rain Effect এড করো" - droplets
let rainRAF = null;
let rainDrops = [];
let rainDpr = 1;
function rainKey() {
  return "nx_rain_" + (me && me.telegram_id ? me.telegram_id : "anon");
}
function rainEnabled() {
  try { return localStorage.getItem(rainKey()) === "1"; }
  catch (e) { return false; }
}
function rainCanvas() {
  let c = $("rain-fx");
  if (!c) {
    c = document.createElement("canvas");
    c.id = "rain-fx";
    c.hidden = true;
    document.body.appendChild(c);
  }
  return c;
}
function rainResize(c) {
  rainDpr = Math.min(window.devicePixelRatio || 1, 2);
  c.width = Math.floor(window.innerWidth * rainDpr);
  c.height = Math.floor(window.innerHeight * rainDpr);
}
function rainSpawn(w, h) {
  return { x: Math.random() * w, y: Math.random() * h,
           r: (0.8 + Math.random() * 2.2) * rainDpr, slide: 0,
           vy: 0, a: 0.25 + Math.random() * 0.4 };
}
function rainStep() {
  const c = rainCanvas();
  if (c.width !== Math.floor(window.innerWidth * rainDpr))
    rainResize(c);
  const ctx = c.getContext("2d");
  const w = c.width, h = c.height;
  ctx.clearRect(0, 0, w, h);
  const maxDrops = Math.min(110, Math.floor(w / 9));
  if (rainDrops.length < maxDrops && Math.random() < 0.5)
    rainDrops.push(rainSpawn(w, h));
  rainDrops = rainDrops.filter(d => d.y - d.r < h + 8);
  const trail = [];
  for (const d of rainDrops) {
    if (!d.slide) {
      if (d.r < 4.6 * rainDpr) d.r += (0.006 + Math.random() * 0.01) * rainDpr;
      if (d.r > 3.4 * rainDpr && Math.random() < 0.004) {
        d.slide = 1; d.vy = 0.4;
      }
    } else {
      d.vy = Math.min(d.vy + 0.06, 3.2);
      d.y += d.vy * rainDpr * 1.4;
      d.r = Math.max(1.1 * rainDpr, d.r - 0.012 * rainDpr);
      if (Math.random() < 0.35)
        trail.push({ x: d.x + (Math.random() - 0.5) * 3 * rainDpr,
          y: d.y - d.r * 2, r: Math.max(0.7 * rainDpr, d.r * 0.4),
          slide: 0, vy: 0, a: d.a * 0.8 });
    }
    const g = ctx.createRadialGradient(
      d.x - d.r * 0.35, d.y - d.r * 0.35, d.r * 0.1,
      d.x, d.y, d.r);
    g.addColorStop(0, "rgba(255,255,255," + (d.a * 0.9) + ")");
    g.addColorStop(0.55, "rgba(190,220,250," + (d.a * 0.45) + ")");
    g.addColorStop(1, "rgba(150,190,235," + (d.a * 0.12) + ")");
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(d.x, d.y, d.r, 0, Math.PI * 2);
    ctx.fill();
  }
  if (trail.length) rainDrops = rainDrops.concat(trail);
  rainRAF = requestAnimationFrame(rainStep);
}
function rainStart() {
  if (rainRAF !== null) return;
  if (window.matchMedia &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches)
    return;
  const c = rainCanvas();
  rainResize(c);
  c.hidden = false;
  rainDrops = [];
  rainRAF = requestAnimationFrame(rainStep);
}
function rainStop() {
  if (rainRAF !== null) cancelAnimationFrame(rainRAF);
  rainRAF = null;
  const c = $("rain-fx");
  if (c) {
    c.hidden = true;
    const ctx = c.getContext("2d");
    if (ctx) ctx.clearRect(0, 0, c.width, c.height);
  }
}
function syncRainFx() {
  if (currentView === "profile" && rainEnabled()) rainStart();
  else rainStop();
}
function rainCard() {
  const card = document.createElement("div");
  card.className = "card data-card rain-card";
  const title = document.createElement("b");
  title.textContent = "After Rain Effect";
  card.appendChild(title);
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "Raindrops rest on the glass over your Me " +
    "screen — they gather, grow, and slide down, like the moments " +
    "just after rain. Only on this screen, and only for you.";
  card.appendChild(hint);
  const btn = document.createElement("button");
  btn.className = "data-btn rain-toggle";
  const paint = () => {
    btn.textContent = rainEnabled()
      ? "Rain is on — tap to turn off"
      : "Turn on the rain";
  };
  paint();
  btn.onclick = () => {
    try {
      localStorage.setItem(rainKey(), rainEnabled() ? "0" : "1");
    } catch (e) { /* storage unavailable; the card still paints */ }
    paint();
    syncRainFx();
    setStatus(rainEnabled() ? "After Rain Effect on"
                            : "After Rain Effect off");
  };
  card.appendChild(btn);
  return card;
}
function themeCard() {
  const card = document.createElement("div");
  card.className = "card theme-card";
  const head = document.createElement("div");
  head.className = "theme-head";
  const title = document.createElement("b");
  title.textContent = "Theme Colours";
  const reset = document.createElement("button");
  reset.className = "theme-reset";
  reset.textContent = "Reset";
  reset.onclick = () => {
    themeState.picks = { bg: null, card: null, accent: null };
    themeDropOpen = false;
    saveTheme(); applyUserTheme();
    card.replaceWith(themeCard());
  };
  head.append(title, reset);
  card.appendChild(head);
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "Pick a shade and the whole app wears it. " +
    "Choose a zone first to give the background, cards and " +
    "buttons different shades. Text colours adjust on their " +
    "own so everything stays easy to read.";
  card.appendChild(hint);
  const zLabel = document.createElement("div");
  zLabel.className = "theme-label";
  zLabel.textContent = "Apply the shade to:";
  card.appendChild(zLabel);
  const zones = document.createElement("div");
  zones.className = "theme-zones";
  [["all", "All"], ["bg", "Background"], ["card", "Cards"],
   ["accent", "Accent"]].forEach(([z, label]) => {
    const b = document.createElement("button");
    b.className = "theme-zone" + (themeState.zone === z ? " on" : "");
    b.textContent = label;
    b.onclick = () => {
      themeState.zone = z; themeDropOpen = false; saveTheme();
      card.replaceWith(themeCard());
    };
    zones.appendChild(b);
  });
  card.appendChild(zones);
  // Phase 91 (owner): the fifteen shades as one tidy
  // dropdown instead of the long grid — a button showing
  // the current shade for the chosen zone, opening a neat
  // scrollable list; picking applies at once and closes it.
  const drop = document.createElement("div");
  drop.className = "theme-drop";
  const dropBtn = document.createElement("button");
  dropBtn.className = "theme-drop-btn";
  const curFor = z => z === "all"
    ? (themeState.picks.bg &&
       themeState.picks.bg === themeState.picks.card &&
       themeState.picks.bg === themeState.picks.accent
         ? palById(themeState.picks.bg) : null)
    : palById(themeState.picks[z]);
  const cur = curFor(themeState.zone);
  const swatch = document.createElement("span");
  swatch.className = "theme-drop-swatch";
  swatch.style.background = cur
    ? "linear-gradient(90deg," + cur.stops.join(",") + ")"
    : "linear-gradient(90deg,#8ED4F7,#FBB931,#7BE0A3,#38BDF8)";
  const dtext = document.createElement("span");
  dtext.className = "theme-drop-text";
  dtext.textContent = cur ? "Shade: " + cur.name : "Choose your shade";
  const chev = document.createElement("span");
  chev.className = "theme-drop-chev";
  chev.textContent = themeDropOpen ? "▲" : "▼";
  dropBtn.append(swatch, dtext, chev);
  dropBtn.onclick = () => {
    themeDropOpen = !themeDropOpen;
    card.replaceWith(themeCard());
  };
  drop.appendChild(dropBtn);
  if (themeDropOpen) {
    const list = document.createElement("div");
    list.className = "theme-drop-list";
    const lhead = document.createElement("div");
    lhead.className = "theme-drop-head";
    lhead.textContent = "Choose a shade";
    list.appendChild(lhead);
    THEME_PALETTES.forEach(p => {
      const row = document.createElement("button");
      const onThisZone = themeState.zone === "all"
        ? themeState.picks.bg === p.id &&
          themeState.picks.card === p.id &&
          themeState.picks.accent === p.id
        : themeState.picks[themeState.zone] === p.id;
      row.className = "theme-drop-item" + (onThisZone ? " on" : "");
      const strip = document.createElement("span");
      strip.className = "theme-strip";
      strip.style.background = "linear-gradient(90deg," +
        p.stops.join(",") + ")";
      const nm = document.createElement("span");
      nm.className = "theme-name";
      nm.textContent = p.name;
      row.append(strip, nm);
      const where = [];
      if (themeState.picks.bg === p.id) where.push("Bg");
      if (themeState.picks.card === p.id) where.push("Cards");
      if (themeState.picks.accent === p.id) where.push("Accent");
      if (where.length) {
        const w = document.createElement("span");
        w.className = "theme-where";
        w.textContent = "✓ " + where.join(" · ");
        row.appendChild(w);
      }
      row.onclick = () => {
        const z = themeState.zone;
        if (z === "all")
          themeState.picks = { bg: p.id, card: p.id, accent: p.id };
        else themeState.picks[z] = p.id;
        themeDropOpen = false;
        saveTheme(); applyUserTheme();
        card.replaceWith(themeCard());
      };
      list.appendChild(row);
    });
    drop.appendChild(list);
  }
  card.appendChild(drop);
  const now = document.createElement("p");
  now.className = "hint theme-now";
  const nmOf = id => (palById(id) || {}).name || "Default pink";
  now.textContent = "Now: Background " + nmOf(themeState.picks.bg) +
    " · Cards " + nmOf(themeState.picks.card) +
    " · Accent " + nmOf(themeState.picks.accent);
  card.appendChild(now);
  return card;
}
// --- profile ---
// Phase 137: Levels & badges — one shared renderer for the
// profile hero and the Me "My level" card. Earned badges in
// colour, locked ones greyed with their requirement as a hint.
function renderLevelBlock(level, badges) {
  const wrap = document.createElement("div");
  wrap.className = "level-block";
  if (!level) { wrap.textContent = ""; return wrap; }
  const head = document.createElement("div");
  head.className = "level-head";
  head.textContent = "Level " + level.level + " · " + level.name;
  wrap.appendChild(head);
  const bar = document.createElement("div");
  bar.className = "level-bar";
  const fill = document.createElement("div");
  fill.className = "level-fill";
  fill.style.width = Math.round(level.progress * 100) + "%";
  bar.appendChild(fill);
  wrap.appendChild(bar);
  const sub = document.createElement("div");
  sub.className = "level-sub";
  sub.textContent = level.next_level
    ? (level.next_level.points_needed + " points to Level "
       + level.next_level.level + " · " + level.next_level.name)
    : "Max level — " + level.name;
  wrap.appendChild(sub);
  if (badges && badges.length) {
    const row = document.createElement("div");
    row.className = "badge-row";
    badges.forEach(b => {
      const chip = document.createElement("span");
      chip.className = "badge-chip" + (b.earned ? "" : " badge-locked");
      chip.title = b.hint || b.name;
      chip.textContent = b.icon + " " + b.name;
      row.appendChild(chip);
    });
    wrap.appendChild(row);
  }
  return wrap;
}
// Phase 146 (owner): a reload must re-open the profile being
// viewed, not the viewer's own. The viewed id is remembered
// in sessionStorage (same pattern as nx_open_admin / nx_actas):
// it survives a reload in the same WebView and dies with the
// session. Leaving the profile view forgets it, so a reload
// from anywhere else boots normally.
function rememberProfile(id) {
  try { sessionStorage.setItem("nx_profile", String(id)); }
  catch (e) {}
}
function forgetProfile() {
  try { sessionStorage.removeItem("nx_profile"); } catch (e) {}
}
function readRememberedProfile() {
  let id = 0;
  try {
    id = parseInt(sessionStorage.getItem("nx_profile") || "", 10)
      || 0;
  } catch (e) {}
  return id;
}
function restoreProfile() {
  const id = readRememberedProfile();
  if (id > 0) openProfile(id);
}
// Phase 308 (owner): who viewed your profile — own profile
// only. Unique people + total views, latest viewers as person
// rows (297 style), tap opens that member.
async function loadProfileViews(box) {
  try {
    const r = await api("/me/profile-views");
    const sec = document.createElement("div");
    sec.className = "pv-section";
    const head = document.createElement("div");
    head.className = "pv-head";
    head.innerHTML = icon("eye") + " Profile views: "
      + r.unique_viewers + (r.unique_viewers === 1 ? " person" : " people")
      + " · " + r.total_views + " total";
    sec.appendChild(head);
    if (!r.viewers.length) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "No profile views yet. Share your profile "
        + "to get discovered.";
      sec.appendChild(p);
    }
    r.viewers.forEach(v => {
      const when = new Date(v.viewed_at);
      const sub = (v.username ? "@" + v.username + " · " : "")
        + when.toLocaleDateString(undefined,
            { day: "numeric", month: "short" })
        + " " + when.toLocaleTimeString(undefined,
            { hour: "numeric", minute: "2-digit" })
        + (v.view_count > 1 ? " · " + v.view_count + " views" : "");
      sec.appendChild(personRow(v, sub,
        () => openProfile(v.telegram_id)));
    });
    box.appendChild(sec);
  } catch (e) { /* profile still renders without the section */ }
}
async function openProfile(userId) {
  profileId = userId;
  // Phase 146: remember the profile being viewed so a reload
  // re-opens it instead of defaulting to the viewer's own.
  rememberProfile(userId);
  profileCursor = null;
  showView("profile");
  const box = $("profile-box");
  box.innerHTML = "Loading…";
  $("profile-posts").innerHTML = "";
  try {
    const u = await api("/users/" + userId);
    // Phase 199: the portfolio tab renders from this user —
    // the default tab is always Profile.
    profileUser = u;
    box.innerHTML = "";
    // Phase 40: the cover banner tops every profile (a soft
    // gradient placeholder until the member sets one).
    const cover = document.createElement("div");
    cover.className = "profile-cover";
    if (u.cover_file_id) {
      const ci = document.createElement("img");
      ci.src = mediaUrl(u.cover_file_id);
      ci.alt = "";
      cover.appendChild(ci);
    }
    const ownProfile = me && userId === me.telegram_id;
    if (ownProfile) {
      // Phase 55 (owner): no wide "Change cover photo" button —
      // a camera badge ON the cover does the job.
      const cam = document.createElement("button");
      cam.className = "cam-badge cover-cam";
      cam.innerHTML = icon("camera");
      cam.title = "Change cover photo";
      cam.onclick = () => $("cover-file").click();
      cover.appendChild(cam);
    }
    // Phase 105 (owner): the profile header is a two-tone hero —
    // cover + avatar + name + bio + followers in one gradient zone,
    // with a glowing snake wave where it meets the body below.
    const hero = document.createElement("div");
    hero.className = "profile-hero";
    hero.appendChild(cover);
    const headWrap = document.createElement("div");
    headWrap.className = "profile-head";
    const col = document.createElement("div");
    const name = document.createElement("div");
    name.className = "profile-name vname";
    const nameText = document.createElement("span");
    nameText.className = "vname-text";
    nameText.textContent = u.first_name;
    name.appendChild(nameText);
    if (u.is_verified) name.appendChild(verifiedBadge());
    const sub = document.createElement("div");
    sub.className = "profile-sub";
    sub.textContent = u.username ? "@" + u.username : "";
    col.append(name, sub);
    const avEl = avatarEl(u.first_name, u.telegram_id, true,
                          u.photo_file_id);
    if (ownProfile) {
      // Phase 55: same for the profile photo — camera badge on
      // the avatar itself opens the photo picker.
      const avWrap = document.createElement("div");
      avWrap.className = "avatar-wrap";
      const cam = document.createElement("button");
      cam.className = "cam-badge avatar-cam";
      cam.innerHTML = icon("camera");
      cam.title = "Change profile photo";
      cam.onclick = () => $("profile-file").click();
      avWrap.append(avEl, cam);
      headWrap.append(avWrap, col);
    } else {
      headWrap.append(avEl, col);
    }
    const bio = document.createElement("p");
    bio.textContent = u.bio || "";
    const stats = document.createElement("div");
    stats.className = "stats";
    // Phase 57 (owner): no posts count and no points in this
    // line — posts are listed below and points have their own
    // card. Followers / following only.
    // Phase 184 (audit L9): the counts are tappable — they open
    // the followers / following list sheet.
    const refreshStats = () => {
      stats.textContent = "";
      const mkStat = (label, kind) => {
        const b = document.createElement("button");
        b.className = "stats-link";
        b.type = "button";
        b.textContent = label;
        b.onclick = () => openFollowList(userId, kind);
        return b;
      };
      stats.append(mkStat(u.followers + " followers", "followers"),
        document.createTextNode(" · "),
        mkStat(u.following_count + " following", "following"));
    };
    refreshStats();
    hero.append(headWrap, bio, stats);
    // Phase 151: blood-donor badge — only when the member opted
    // in (the API sends blood_group only for opted-in donors).
    if (u.blood_group) {
      const bb = document.createElement("div");
      bb.className = "blood-badge";
      bb.textContent = "🩸 Blood donor · " + u.blood_group;
      hero.appendChild(bb);
    }
    // Phase 158: skills the member teaches / wants to learn —
    // the API sends them only when the viewer may see this
    // profile (private strangers get empty lists).
    if (u.skills && (u.skills.teach.length || u.skills.learn.length)) {
      const sk = document.createElement("div");
      sk.className = "skill-block";
      if (u.skills.teach.length) {
        const t = document.createElement("div");
        t.className = "skill-line";
        t.innerHTML = icon("grad-cap") + " Teaches: ";
        t.appendChild(document.createTextNode(u.skills.teach.join(", ")));
        sk.appendChild(t);
      }
      if (u.skills.learn.length) {
        const l = document.createElement("div");
        l.className = "skill-line";
        l.innerHTML = icon("book-open") + " Wants to learn: ";
        l.appendChild(document.createTextNode(u.skills.learn.join(", ")));
        sk.appendChild(l);
      }
      hero.appendChild(sk);
    }
    // Phase 230: habits the member chose to show — name + streak
    // only, never the tick history (the API sends shown habits
    // only when the viewer may see this profile).
    if (u.habits && u.habits.length) {
      const hb = document.createElement("div");
      hb.className = "habit-block";
      u.habits.forEach(hh => {
        const l = document.createElement("div");
        l.className = "habit-line";
        l.innerHTML = icon("check") + " ";
        l.appendChild(document.createTextNode(
          hh.name + " · " + (hh.streak === 1 ? "1 day streak"
            : hh.streak + " day streak")
          + (hh.ticked_today ? " · done today" : "")));
        hb.appendChild(l);
      });
      hero.appendChild(hb);
    }
    // Phase 145 (owner): Stars-received line removed from the
    // profile hero — it already lives in Settings ("My tips").
    // Phase 145 (owner): level + badges removed from the profile
    // hero — they already live in Settings ("My level"). The
    // shared level renderer stays: Settings still uses it.
    box.appendChild(hero);
    if (ownProfile) loadProfileViews(box);
    await loadHighlights(userId, box);
    // Phase 199: Profile/Portfolio dropdown — only when this
    // member's portfolio is on and the viewer may see it
    // (a muted member's portfolio stays hidden, as does a
    // private-not-followed one; the server 404s it too).
    if (u.portfolio_enabled && !u.muted_by_me
        && (ownProfile || !u.is_private || u.following)) {
      box.insertBefore(portfolioDropdownEl(userId, "profile"),
                       box.firstChild);
    }
    fitVerifiedNames(box);
    const wave = document.createElement("div");
    wave.className = "wave-div";
    wave.innerHTML = '<svg viewBox="0 0 720 56" preserveAspectRatio="none" aria-hidden="true">'
      + '<path class="wave-fill" d="M0,30 C120,8 240,52 360,30 C480,8 600,52 720,30 L720,56 L0,56 Z"/>'
      + '<path class="wave-line" d="M0,30 C120,8 240,52 360,30 C480,8 600,52 720,30" fill="none"/>'
      + '</svg>';
    box.appendChild(wave);
    if (u.is_official) {
      const chip = document.createElement("button");
      chip.className = "wide";
      chip.disabled = true;
      chip.textContent = "✓ Following — Official";
      box.appendChild(chip);
      const omBtn = document.createElement("button");
      omBtn.className = "wide";
      omBtn.innerHTML = icon("message-circle") + " Message";
      omBtn.onclick = () => openChat(userId);
      box.appendChild(omBtn);
    } else if (me && userId !== me.telegram_id) {
      const fBtn = document.createElement("button");
      fBtn.className = "wide btn";
      // Phase 136: a private account shows Requested until the
      // owner accepts; tapping again cancels the request.
      let prevFollow = !!u.following || !!u.has_pending_request;
      const paint = () => {
        fBtn.textContent = u.has_pending_request
          ? "Requested ✓ — tap to cancel"
          : u.following ? "Unfollow" : "Follow";
        const on = !!u.following || !!u.has_pending_request;
        if (on && !prevFollow) popOnce(fBtn);
        prevFollow = on;
      };
      paint();
      fBtn.onclick = async () => {
        try {
          // Phase 136: while a request is pending, tapping
          // cancels it (a second POST /follow would be a 400).
          if (u.has_pending_request) {
            await api("/users/" + userId + "/follow-request",
                      { method: "DELETE" });
            u.has_pending_request = false;
            paint();
            setStatus("Follow request cancelled.");
            return;
          }
          const r = await api("/users/" + userId + "/follow", { method: "POST" });
          u.following = r.following;
          u.has_pending_request = !!r.requested;
          u.followers = r.followers;
          refreshStats();
          paint();
          if (r.requested) setStatus("Follow request sent — you'll see their posts once it's accepted.");
        } catch (e) { setStatus("Could not update follow."); }
      };
      box.appendChild(fBtn);
      // Phase 133: tip this member, beside Follow.
      const tBtn = document.createElement("button");
      tBtn.className = "wide";
      tBtn.innerHTML = icon("star") + " Tip ";
      tBtn.appendChild(document.createTextNode(u.first_name));
      tBtn.onclick = () => openTipSheet({
        userId, name: u.first_name });
      box.appendChild(tBtn);
      const mBtn = document.createElement("button");
      mBtn.className = "wide";
      mBtn.innerHTML = icon("message-circle") + " Message";
      mBtn.onclick = () => openChat(userId);
      box.appendChild(mBtn);
      // R5 (security §5): Block/Unblock — the member's self-help
      // control. While blocked, the follow button hides (the server
      // refuses follows between blocked pairs anyway).
      const bBtn = document.createElement("button");
      bBtn.className = "wide block-btn";
      const paintBlock = () => {
        bBtn.innerHTML = icon("ban") + " " + (u.blocked_by_me
          ? "Blocked — tap to unblock" : "Block this member");
        fBtn.hidden = !!u.blocked_by_me;
        mBtn.hidden = !!u.blocked_by_me;
        tBtn.hidden = !!u.blocked_by_me;
      };
      paintBlock();
      bBtn.onclick = async () => {
        try {
          const r = await api("/users/" + userId + "/block",
                              { method: "POST" });
          u.blocked_by_me = r.blocked;
          if (r.blocked) { u.following = false; paint(); }
          paintBlock();
          setStatus(r.blocked
            ? "Member blocked — you will no longer see each other's posts."
            : "Member unblocked.");
        } catch (e) { setStatus("Could not update block."); }
      };
      box.appendChild(bBtn);
      // Phase 174: Mute/Unmute — hides their posts, comments
      // and stories from YOUR feed only; DMs and follows are
      // untouched, and they can still see your posts.
      const muBtn = document.createElement("button");
      muBtn.className = "wide";
      const paintMute = () => {
        muBtn.innerHTML = icon("volume-x") + " " + (u.muted_by_me
          ? "Muted — tap to unmute" : "Mute this member");
      };
      paintMute();
      muBtn.onclick = async () => {
        try {
          const r = await api("/users/" + userId + "/mute",
                              { method: "POST" });
          u.muted_by_me = r.muted;
          paintMute();
          setStatus(r.muted
            ? "Member muted — their posts, comments and stories "
              + "won't show in your feed."
            : "Member unmuted.");
        } catch (e) { setStatus("Could not update mute."); }
      };
      box.appendChild(muBtn);
    }
    if (me && userId === me.telegram_id) {
      // Phase 55: the wide Change-photo / Change-cover buttons
      // are gone — camera badges on the photo and cover above
      // open the same pickers.
      // Phase 40: write your own name + bio.
      const eBtn = document.createElement("button");
      eBtn.className = "wide";
      eBtn.innerHTML = icon("edit") + " Edit name & bio";
      const form = document.createElement("div");
      form.className = "card profile-edit";
      form.hidden = true;
      const nameIn = document.createElement("input");
      nameIn.type = "text";
      nameIn.maxLength = 128;
      nameIn.placeholder = "Your name";
      nameIn.value = u.first_name || "";
      // Phase 42: the name changes once every 60 days — while
      // the lock runs, the field is disabled and says why.
      if (u.name_locked_days > 0) nameIn.disabled = true;
      const bioIn = document.createElement("textarea");
      bioIn.maxLength = 500;
      bioIn.rows = 3;
      bioIn.placeholder = "Write something about yourself…";
      bioIn.value = u.bio || "";
      const saveBtn = document.createElement("button");
      saveBtn.className = "wide";
      saveBtn.textContent = "Save profile";
      saveBtn.onclick = async () => {
        try {
          const r = await api("/me/profile", { method: "POST",
            body: JSON.stringify({ first_name: nameIn.value,
                                   bio: bioIn.value }) });
          if (me) { me.first_name = r.first_name; }
          setStatus("Profile updated.");
          openProfile(userId);
        } catch (e) { setStatus("Could not save the profile."); }
      };
      // Phase 144 (owner): the private-account toggle moved to
      // Settings (Privacy) — the edit form keeps name and bio.
      form.append(nameIn, bioIn, saveBtn);
      if (u.name_locked_days > 0) {
        const note = document.createElement("div");
        note.className = "gb-foot-sub";
        note.innerHTML = icon("lock") + " Name can be changed once every"
          + " 60 days — available again in " + u.name_locked_days
          + " day" + (u.name_locked_days === 1 ? "" : "s")
          + ". Your bio can still be edited anytime.";
        form.insertBefore(note, bioIn);
      }
      eBtn.onclick = () => { form.hidden = !form.hidden; };
      box.append(eBtn, form);
    }
    // Phase 188 (Job 3): the Settings button lived here (Me) — it
    // moved to the sidebar (ACCOUNT section). Me keeps only name,
    // photo, bio, cover and posts.
    // Phase 136: a private account's posts stay hidden until a
    // follow request is accepted — show the lock, not the posts.
    if (u.is_private && !u.following && !ownProfile) {
      const lock = document.createElement("div");
      lock.className = "card private-lock";
      lock.innerHTML = icon("lock") + " This account is private — follow to see their posts.";
      $("profile-posts").appendChild(lock);
      $("profile-more").hidden = true;
    } else {
      await loadProfilePosts(true);
    }
  } catch (e) { box.textContent = "Could not load the profile."; }
}
// ---------- Phase 199: Portfolio ---
// Showcase inside profile view; invisible until enabled.
function portfolioDropdownEl(userId, currentTab) {
  const wrap = document.createElement("div");
  wrap.className = "pf-dd-wrap";
  const btn = document.createElement("button");
  btn.className = "pf-dd-btn";
  btn.type = "button";
  btn.textContent = (currentTab === "portfolio" ? "Portfolio" : "Profile") + " ▾";
  const menu = document.createElement("div");
  menu.className = "pf-dd-menu";
  menu.hidden = true;
  const mkOpt = (label, tab) => {
    const b = document.createElement("button");
    b.className = "pf-dd-opt" + (tab === currentTab ? " active" : "");
    b.type = "button";
    b.textContent = (tab === currentTab ? "✓ " : "") + label;
    b.onclick = async () => {
      menu.hidden = true;
      if (tab === currentTab) return;
      if (tab === "portfolio") {
        await renderPortfolioTab(userId);
      } else {
        await openProfile(userId);
      }
    };
    return b;
  };
  menu.append(mkOpt("Profile", "profile"), mkOpt("Portfolio", "portfolio"));
  btn.onclick = () => { menu.hidden = !menu.hidden; };
  wrap.append(btn, menu);
  return wrap;
}
// Phase 216: the 10 visiting-card templates — the owner's 10
const CARD_DESIGNS = [
  { id: "jalilian-gold", name: "Jalilian Gold" },
  { id: "kaysa", name: "KAYSA" },
  { id: "maxwell-gold", name: "Maxwell Gold" },
  { id: "karnabhushanam", name: "Karnabhushanam" },
  { id: "royal-monogram", name: "Royal Monogram" },
  { id: "laeeq-gold", name: "Laeeq Gold" },
  { id: "masum-rana", name: "Masum Rana" },
  { id: "larana", name: "Larana" },
  { id: "beige-wave", name: "Beige Wave" },
  { id: "royal-crown", name: "Royal Crown" },
];
const CARD_DESIGN_IDS = CARD_DESIGNS.map(d => d.id);
function visitingCardEl(pf) {
  const id = CARD_DESIGN_IDS.includes(pf.card_design)
    ? pf.card_design : "jalilian-gold";
  const card = document.createElement("div");
  card.className = "vc-card vc-" + id;
  card.dataset.design = id;
  const idBox = document.createElement("div");
  idBox.className = "vc-id";
  const mark = document.createElement("div");
  mark.className = "vc-mark";
  // Royal Crown's mark is the crown itself; every other
  // template uses the member's initial as its logo mark.
  mark.textContent = id === "royal-crown" ? "\u265B"
    : (pf.first_name || "N").trim().charAt(0).toUpperCase();
  const who = document.createElement("div");
  who.className = "vc-who";
  const nm = document.createElement("div");
  nm.className = "vc-name vname";
  const nmText = document.createElement("span");
  nmText.className = "vname-text";
  nmText.textContent = pf.first_name || "";
  nm.appendChild(nmText);
  if (pf.is_verified) nm.appendChild(verifiedBadge());
  const role = document.createElement("div");
  role.className = "vc-role";
  role.textContent = pf.role || "";
  who.append(nm, role);
  idBox.append(mark, who);
  card.appendChild(idBox);
  // Contact lines: ONLY the fields the member filled in.
  const contacts = [
    ["Phone", pf.card_phone], ["Email", pf.card_email],
    ["Website", pf.card_website], ["Address", pf.card_address],
  ].filter(([, v]) => (v || "").trim());
  if (contacts.length) {
    const cl = document.createElement("div");
    cl.className = "vc-contacts";
    contacts.forEach(([label, value]) => {
      const ln = document.createElement("div");
      ln.className = "vc-line";
      const lb = document.createElement("span");
      lb.className = "vc-label";
      lb.textContent = label;
      const vl = document.createElement("span");
      vl.className = "vc-value";
      vl.textContent = value;
      ln.append(lb, vl);
      cl.appendChild(ln);
    });
    card.appendChild(cl);
  }
  const foot = document.createElement("div");
  foot.className = "vc-foot";
  foot.textContent = "Nexora Social";
  card.appendChild(foot);
  return card;
}
async function renderPortfolioTab(userId) {
 const box=$("profile-box"),postsEl=$("profile-posts"),moreBtn=$("profile-more");
 if (postsEl) postsEl.innerHTML="";
 if (moreBtn) moreBtn.hidden=true;
 if (!box) return;
 box.innerHTML="Loading…";
 const E=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e;};
 try {
  const pf=await api("/users/"+userId+"/portfolio");
  box.innerHTML="";
  const ownPf=!!(me&&userId === me.telegram_id);
  const items=pf.items||[];
  const roleTxt=(pf.role||"").replace(/Markerter/g,"Marketer");
  const toks=roleTxt.split(/[\u00b7,|/]/).map(x=>x.trim()).filter(Boolean);
  const sheet=E("div","pf-card pf-card-profile pf356");
  sheet.appendChild(portfolioDropdownEl(userId,"portfolio"));
  const hero=E("div","pf-hero"),idEl=E("div","pf-id");
  const loc=(pf.card_address||"").trim();
  if (loc||pf.username) {
   const pill=E("div","pf-loc");
   pill.innerHTML=icon(loc?"pin":"user");
   pill.appendChild(E("span","",loc||("@"+pf.username)));
   idEl.appendChild(pill);
  }
  const nm=E("div","pf-name vname"),nmText=E("span","vname-text",pf.first_name||"");
  nm.appendChild(nmText);
  if (pf.is_verified) nm.appendChild(verifiedBadge());
  const role=E("div","pf-role",roleTxt);
  idEl.append(nm,role);
  if (pf.username&&loc)
   idEl.appendChild(E("div","pf-handle","@"+pf.username));
  const avail=E("div","pf-avail");
  avail.innerHTML=icon("folder");
  avail.appendChild(E("span","",
   items.length+" selected work"+(items.length === 1?"":"s")));
  const share=E("button","pf-share","Share");
  share.type="button";
  share.onclick=async () => {
   const txt=(pf.first_name||"")+(roleTxt?" — "+roleTxt:"");
   try { if (navigator.share) await navigator.share({text: txt});
    else { await navigator.clipboard.writeText(txt);
     setStatus("Copied ✓"); } }
   catch(e){}
  };
  idEl.append(avail,share);
  const cover=E("div","pf-cover");
  if (pf.cover_file_id) {
   const img=E("img"); img.src=mediaUrl(pf.cover_file_id);
   img.alt=""; cover.appendChild(img);
  } else {
   cover.classList.add("pf-cover-empty");
   cover.appendChild(E("div","pf-cover-empty-note",
    "No cover photo yet"));
  }
  hero.append(idEl,cover);
  sheet.appendChild(hero);
  if (!ownPf) {
   const row=E("div","pf-actions"),fBtn=E("button","pf-follow");
   fBtn.type="button";
   let prev=!!(profileUser&&(profileUser.following||profileUser.has_pending_request));
   const paintF=() => {
    fBtn.textContent=profileUser&&profileUser.has_pending_request?"Requested ✓":(profileUser&&profileUser.following?"Unfollow":"Follow");
    const on=!!(profileUser&&(profileUser.following||profileUser.has_pending_request));
    if (on&&!prev) popOnce(fBtn);
    prev=on;
   };
   paintF();
   fBtn.onclick=async () => {
    try {
     if (profileUser&&profileUser.has_pending_request) {
      await api("/users/"+userId+"/follow-request",{method:"DELETE"});
      profileUser.has_pending_request=false; paintF(); return;
     }
     const r=await api("/users/"+userId+"/follow",{method:"POST"});
     if (profileUser) { profileUser.following=r.following;
      profileUser.has_pending_request=!!r.requested; }
     paintF();
    } catch (e) { setStatus("Could not update follow."); }
   };
   const mBtn=E("button","pf-msg","💬 Message");
   mBtn.type="button"; mBtn.onclick=() => openChat(userId);
   row.append(fBtn,mBtn); sheet.appendChild(row);
  }
  const head=(t,link)=>{const h=E("div","pf-head");h.appendChild(E("div","pf-sec-title",t));if(link)h.appendChild(link);return h;};
  sheet.appendChild(E("div","pf-about-pill","✦ ABOUT ME"));
  sheet.appendChild(E("p","pf-about",pf.about||"No about yet."));
  const svcIcon=t=>/design/i.test(t)?"palette":/brand/i.test(t)?"star":/market/i.test(t)?"megaphone":/develop|code/i.test(t)?"file-text":"check";
  if (toks.length) {
   sheet.appendChild(head("Services"));
   const chips=E("div","pf-chips");
   toks.forEach((t,i) => { const c=E("span",i?"":"on");
    c.innerHTML=icon(svcIcon(t));
    c.appendChild(E("span","",t)); chips.appendChild(c); });
   sheet.appendChild(chips);
  }
  let viewAll=null;
  if (items.length > 4) {
   viewAll=E("button","pf-viewall","View All →");
   viewAll.type="button";
  }
  sheet.appendChild(head("Selected Works",viewAll));
  const grid=E("div","pf-work-grid");
  items.forEach((it,i) => {
   const card=E("div","pf-work-card"+(i > 3?" pf-more":""));
   const th=E("img"); th.src=mediaUrl(it.image_file_id,{thumb: true});
   th.alt=""; th.loading="lazy";
   const meta=E("div","pf-work-meta");
   meta.append(E("div","pf-work-title",it.title||""),
    E("div","pf-work-kind",
     it.kind === "design"?"Design":it.kind === "post"
     ?"Post":"Project"));
   card.append(th,meta); grid.appendChild(card);
  });
  if (!items.length)
   grid.appendChild(E("p","pf-none","No work samples yet."));
  if (viewAll) viewAll.onclick=() => {
   grid.querySelectorAll(".pf-more").forEach(c=>c.classList.remove("pf-more"));
   viewAll.remove();
  };
  sheet.appendChild(grid);
  if (toks.length) {
   sheet.appendChild(head("My Skills"));
   const sk=E("div","pf-skills");
   toks.forEach(t => { const r=E("div","pf-skill");
    const l=E("div","pf-skill-l"); l.innerHTML=icon(svcIcon(t));
    l.appendChild(E("span","",t));
    const track=E("div","pf-track"); track.appendChild(E("i"));
    r.append(l,track); sk.appendChild(r); });
   sheet.appendChild(sk);
  }
  const stats=E("div","pf-stats");
  [[items.length,"Selected Works","folder"],
[pf.followers||0,"Followers","users"],[pf.posts||0,"Posts","image"],
  [pf.following_count||0,"Following","user"]].forEach(([n,label,ic]) => {
   const c=E("div","pf-stat"),b=E("div","pf-stat-ic");
   b.innerHTML=icon(ic);
   c.append(b,E("b","",String(n)),E("span","",label));
   stats.appendChild(c);
  });
  sheet.appendChild(stats);
  const hireRow=E("div","pf-hire-row");
  const hire=E("button","pf-hire",ownPf?"Edit portfolio":"Hire Me");
  hire.type="button";
  hire.onclick=() => ownPf?openPortfolioEditor():openChat(userId);
  hireRow.appendChild(hire);
  if (!ownPf) {
   const chat=E("button","pf-chat");
   chat.type="button"; chat.setAttribute("aria-label","Message");
   chat.innerHTML=icon("message-circle");
   chat.onclick=() => openChat(userId);
   hireRow.appendChild(chat);
  }
  sheet.appendChild(hireRow);
  sheet.appendChild(head("Visiting card"));
  sheet.appendChild(visitingCardEl(pf));
  box.appendChild(sheet);
  fitVerifiedNames(box);
  const sc=$("app-scroll");
  if (sc) sc.scrollTop=0;
 } catch (e) {
  box.textContent="Portfolio is not available.";
 }
}
// Pickers — everything comes from the member's own content:
async function openPortfolioEditor() {
  const box = $("profile-box");
  if (!box || !me) return;
  box.innerHTML = "Loading…";
  let pf = null;
  try {
    pf = await api("/me/portfolio");
  } catch (e) {
    box.textContent = "Could not load your portfolio.";
    return;
  }
  box.innerHTML = "";
  const back = document.createElement("button");
  back.className = "settings-back";
  back.type = "button";
  back.textContent = "‹ Portfolio";
  back.onclick = () => renderPortfolioTab(me.telegram_id);
  box.appendChild(back);
  const head = document.createElement("b");
  head.className = "settings-head";
  head.innerHTML = icon("image") + " Edit portfolio";
  box.appendChild(head);
  // Enable toggle — saves immediately, like the Privacy toggle.
  const enRow = document.createElement("label");
  enRow.className = "privacy-row";
  const enChk = document.createElement("input");
  enChk.type = "checkbox";
  enChk.checked = !!pf.enabled;
  const enTx = document.createElement("span");
  enTx.textContent = "Show my portfolio — Profile/Portfolio dropdown appears on my profile.";
  enRow.append(enChk, enTx);
  box.appendChild(enRow);
  // Role + About.
  const roleIn = document.createElement("input");
  roleIn.type = "text";
  roleIn.maxLength = 100;
  roleIn.placeholder = "What you do — e.g. Graphic Designer & Photographer";
  roleIn.value = pf.role || "";
  const aboutIn = document.createElement("textarea");
  aboutIn.rows = 3;
  aboutIn.maxLength = 1000;
  aboutIn.placeholder = "About you…";
  aboutIn.value = pf.about || "";
  box.append(roleIn, aboutIn);
  // Phase 216 (owner): Visiting card — pick one of the 10
  // business-card designs from the dropdown; the card below
  // the Work grid shows the selected one. The preview below
  // re-renders on every change. Contact fields are optional;
  // empty ones are hidden on the card, never sample-filled.
  const vcH = document.createElement("b");
  vcH.className = "settings-head";
  vcH.textContent = "\u{1FAAA} Visiting card";
  const vcSel = document.createElement("select");
  vcSel.className = "vc-select";
  CARD_DESIGNS.forEach(d => {
    const o = document.createElement("option");
    o.value = d.id;
    o.textContent = d.name;
    vcSel.appendChild(o);
  });
  vcSel.value = pf.card_design || "jalilian-gold";
  const vcPrev = document.createElement("div");
  vcPrev.className = "vc-preview";
  const vcPhone = document.createElement("input");
  vcPhone.type = "tel";
  vcPhone.maxLength = 64;
  vcPhone.placeholder = "Phone (optional)";
  vcPhone.value = pf.card_phone || "";
  const vcEmail = document.createElement("input");
  vcEmail.type = "email";
  vcEmail.maxLength = 128;
  vcEmail.placeholder = "Email (optional)";
  vcEmail.value = pf.card_email || "";
  const vcWeb = document.createElement("input");
  vcWeb.type = "text";
  vcWeb.maxLength = 256;
  vcWeb.placeholder = "Website (optional)";
  vcWeb.value = pf.card_website || "";
  const vcAddr = document.createElement("input");
  vcAddr.type = "text";
  vcAddr.maxLength = 256;
  vcAddr.placeholder = "Address (optional)";
  vcAddr.value = pf.card_address || "";
  const paintVcPreview = () => {
    vcPrev.innerHTML = "";
    vcPrev.appendChild(visitingCardEl({
      first_name: pf.first_name, is_verified: pf.is_verified,
      role: roleIn.value, card_design: vcSel.value,
      card_phone: vcPhone.value, card_email: vcEmail.value,
      card_website: vcWeb.value, card_address: vcAddr.value }));
  };
  vcSel.onchange = paintVcPreview;
  [vcPhone, vcEmail, vcWeb, vcAddr, roleIn].forEach(
    el => el.addEventListener("input", paintVcPreview));
  paintVcPreview();
  box.append(vcH, vcSel, vcPrev, vcPhone, vcEmail, vcWeb, vcAddr);
  // Phase 204 (owner): the cover comes FRESH from the phone
  // gallery — not from previous posts/designs. The upload goes
  // up at once (shrink + progress + retry, like every other
  // upload point) and the preview updates from the response.
  let coverFileId = pf.cover_file_id || null;
  const coverPrev = document.createElement("div");
  coverPrev.className = "pf-edit-cover";
  const paintCover = () => {
    coverPrev.innerHTML = "";
    if (coverFileId) {
      const im = document.createElement("img");
      im.src = mediaUrl(coverFileId);
      im.alt = "";
      coverPrev.appendChild(im);
    } else {
      coverPrev.textContent = "No cover photo yet.";
    }
  };
  paintCover();
  const coverInput = document.createElement("input");
  coverInput.type = "file";
  coverInput.accept = "image/*";
  coverInput.hidden = true;
  const coverBtn = document.createElement("button");
  coverBtn.className = "wide";
  coverBtn.innerHTML = icon("camera") + " Upload cover from gallery";
  // Phase 213 (owner: a Portfolio upload looked dead — its only
  // feedback was the page-top status line, scrolled out of view
  // down here): upload feedback lives right under the button it
  // belongs to, where the user is looking.
  const coverHint = document.createElement("div");
  coverHint.className = "hint pf-hint";
  coverBtn.onclick = () => coverInput.click();
  coverInput.onchange = async () => {
    const f = coverInput.files[0];
    coverInput.value = "";
    if (!f) return;
    coverHint.textContent = "";
    coverBtn.disabled = true;
    coverBtn.textContent = "Uploading cover…";
    setBtnState(coverBtn, "loading");
    const form = new FormData();
    form.append("file", await shrinkForUpload(f));
    const upId = newUploadId();
    const attempt = async () => {
      const up = await apiFormProgress("/me/portfolio/cover/upload",
        form, pct => {
          coverBtn.textContent = pct === null ? "Uploading cover…"
            : "Uploading cover… " + pct + "%";
        }, upId);
      coverFileId = up.cover_file_id || coverFileId;
      pf = up;
      paintCover();
      coverHint.textContent = "Cover photo updated.";
      setBtnState(coverBtn, "success");
      setStatus("Cover photo updated.");
    };
    try { await attempt(); }
    catch (e) {
      showUploadError(coverHint, e, attempt, "Could not upload the cover photo.");
      setBtnState(coverBtn, "error");
      setStatus((e && e.message) || "Could not upload the cover photo.");
    }
    coverBtn.disabled = false;
    coverBtn.innerHTML = icon("camera") + " Upload cover from gallery";
  };
  box.append(coverPrev, coverBtn, coverHint, coverInput);
  // Save.
  const saveBtn = document.createElement("button");
  saveBtn.className = "wide btn";
  saveBtn.textContent = "Save portfolio";
  saveBtn.onclick = async () => {
    try {
      pf = await api("/me/portfolio", { method: "POST",
        body: JSON.stringify({ about: aboutIn.value,
                               role: roleIn.value,
                               cover_file_id: coverFileId,
                               enabled: enChk.checked,
                               card_design: vcSel.value,
                               card_phone: vcPhone.value,
                               card_email: vcEmail.value,
                               card_website: vcWeb.value,
                               card_address: vcAddr.value }) });
      settingsPortfolio = pf;
      setStatus("Portfolio saved.");
      renderPortfolioTab(me.telegram_id);
    } catch (e) { setStatus("Could not save the portfolio."); }
  };
  box.appendChild(saveBtn);
  enChk.onchange = async () => {
    try {
      pf = await api("/me/portfolio", { method: "POST",
        body: JSON.stringify({ about: aboutIn.value,
                               role: roleIn.value,
                               cover_file_id: coverFileId,
                               enabled: enChk.checked,
                               card_design: vcSel.value,
                               card_phone: vcPhone.value,
                               card_email: vcEmail.value,
                               card_website: vcWeb.value,
                               card_address: vcAddr.value }) });
      settingsPortfolio = pf;
      setStatus(enChk.checked ? "Portfolio is now visible on your profile." : "Portfolio hidden.");
    } catch (e) {
      enChk.checked = !!pf.enabled;
      setStatus("Could not change the portfolio setting.");
    }
  };
  // Work samples — list with move/remove, then add.
  const workH = document.createElement("b");
  workH.className = "settings-head";
  workH.textContent = "Work samples";
  box.appendChild(workH);
  const workList = document.createElement("div");
  workList.id = "pf-edit-list";
  box.appendChild(workList);
  const loadWork = () => {
    workList.innerHTML = "";
    (pf.items || []).forEach((it, idx) => {
      const row = document.createElement("div");
      row.className = "pf-edit-row";
      const th = document.createElement("img");
      th.src = mediaUrl(it.image_file_id, {thumb: true});
      th.alt = "";
      const ti = document.createElement("span");
      ti.className = "pf-edit-title";
      ti.textContent = it.title || "";
      const up = document.createElement("button");
      up.textContent = "↑";
      up.disabled = idx === 0;
      up.onclick = () => moveWork(idx, -1);
      const dn = document.createElement("button");
      dn.textContent = "↓";
      dn.disabled = idx === pf.items.length - 1;
      dn.onclick = () => moveWork(idx, 1);
      const rm = document.createElement("button");
      rm.textContent = "✕";
      rm.onclick = async () => {
        try {
          await api("/me/portfolio/items/" + it.id, { method: "DELETE" });
          pf.items = pf.items.filter(x => x.id !== it.id);
          loadWork();
        } catch (e) { setStatus("Could not remove the sample."); }
      };
      row.append(th, ti, up, dn, rm);
      workList.appendChild(row);
    });
    if (!(pf.items || []).length) workList.textContent = "No work samples yet.";
  };
  const moveWork = async (idx, dir) => {
    const ids = pf.items.map(x => x.id);
    const j = idx + dir;
    if (j < 0 || j >= ids.length) return;
    const tmp = ids[idx]; ids[idx] = ids[j]; ids[j] = tmp;
    try {
      await api("/me/portfolio/items/reorder", { method: "POST",
        body: JSON.stringify({ item_ids: ids }) });
      const items = pf.items.slice();
      const t2 = items[idx]; items[idx] = items[j]; items[j] = t2;
      pf.items = items;
      loadWork();
    } catch (e) { setStatus("Could not reorder the samples."); }
  };
  loadWork();
  // Phase 204 (owner): a work sample comes FRESH from the
  // phone gallery — not from previous posts/designs. The kind
  // select and the three pick buttons are gone; a title plus
  // one gallery upload is the whole add flow now.
  const addH = document.createElement("div");
  addH.className = "settings-sub";
  addH.textContent = "Add a work sample";
  box.appendChild(addH);
  const titleIn = document.createElement("input");
  titleIn.type = "text";
  titleIn.maxLength = 100;
  titleIn.placeholder = "Work sample title";
  // Phase 213: the upload outcome — and the "title first"
  // prompt for a staged photo — is shown right here, where
  // the user is looking, not on the page-top status line.
  const workHint = document.createElement("div");
  workHint.className = "hint pf-hint";
  // Typing a title clears the flag the upload button raises.
  titleIn.oninput = () => {
    titleIn.classList.remove("pf-title-needed");
    if (workHint.textContent === "Give the work sample a title first."
        || workHint.textContent === "Photo ready — give the work sample a title first, then tap Upload again.")
      workHint.textContent = "";
  };
  const workInput = document.createElement("input");
  workInput.type = "file";
  workInput.accept = "image/*";
  workInput.hidden = true;
  const upBtn = document.createElement("button");
  upBtn.className = "wide";
  upBtn.innerHTML = icon("camera") + " Upload from gallery";
  // Phase 213: the picker opens on tap, like every other upload
  let stagedWorkFile = null;
  // Phase 236: the work upload id lives here, not inside
  // uploadWorkFile — a retry must reuse it, or a first attempt
  // that secretly landed would stage a duplicate work sample.
  let workUploadId = null;
  upBtn.onclick = async () => {
    if (stagedWorkFile) {
      if (!titleIn.value.trim()) {
        workHint.textContent = "Photo ready — give the work sample a title first, then tap Upload again.";
        titleIn.classList.add("pf-title-needed");
        titleIn.focus();
        setStatus("Give the work sample a title first.");
        return;
      }
      const f = stagedWorkFile;
      stagedWorkFile = null;
      await uploadWorkFile(f);
      return;
    }
    workInput.click();
  };
  // Phase 213: the upload itself, shared by a fresh pick and by
  // a staged photo uploaded on the next tap.
  async function uploadWorkFile(f) {
    workHint.textContent = "";
    upBtn.disabled = true;
    upBtn.textContent = "Uploading…";
    setBtnState(upBtn, "loading");
    if (!workUploadId) workUploadId = newUploadId();
    try {
      const form = new FormData();
      form.append("file", await shrinkForUpload(f));
      form.append("title", titleIn.value.trim());
      await apiFormProgress("/me/portfolio/items/upload", form,
        pct => {
          upBtn.textContent = pct === null ? "Uploading…"
            : "Uploading… " + pct + "%";
        }, workUploadId);
      workUploadId = null;
      pf = await api("/me/portfolio");
      titleIn.value = "";
      loadWork();
      workHint.textContent = "Work sample added.";
      setBtnState(upBtn, "success");
      setStatus("Work sample added.");
    } catch (e) {
      showUploadError(workHint, e, () => uploadWorkFile(f), "Could not add the sample.");
      setBtnState(upBtn, "error");
      setStatus((e && e.message) || "Could not add the sample.");
    }
    upBtn.disabled = false;
    upBtn.innerHTML = icon("camera") + " Upload from gallery";
  }
  workInput.onchange = async () => {
    const f = workInput.files[0];
    workInput.value = "";
    if (!f) return;
    if (!titleIn.value.trim()) {
      // No title yet: keep the photo staged and ask for the
      // title right here — the server 400s a title-less sample,
      // and an auto-title from the file name would look bad in
      // a portfolio. The button label says what the next tap
      // will do now.
      stagedWorkFile = f;
      workHint.textContent = "Photo ready — give the work sample a title first, then tap Upload again.";
      titleIn.classList.add("pf-title-needed");
      titleIn.focus();
      setStatus("Give the work sample a title first.");
      upBtn.textContent = "⬆️ Upload photo";
      return;
    }
    await uploadWorkFile(f);
  };
  box.append(titleIn, workHint, upBtn, workInput);
}
async function loadProfilePosts(reset) {
  try {
    const url = "/users/" + profileId + "/posts" +
      (reset || !profileCursor ? "" : "?cursor=" + profileCursor);
    const data = await api(url);
    // Phase 136: the server locks a private account's posts
    // for non-followers — show the lock, not an error.
    if (data.locked) {
      if (reset) $("profile-posts").innerHTML = "";
      const lock = document.createElement("div");
      lock.className = "card private-lock";
      lock.innerHTML = icon("lock") + " This account is private — follow to see their posts.";
      $("profile-posts").appendChild(lock);
      $("profile-more").hidden = true;
      return;
    }
    if (reset) $("profile-posts").innerHTML = "";
    data.posts.forEach(p => $("profile-posts").appendChild(postCard(p)));
    profileCursor = data.next_cursor;
    $("profile-more").hidden = !profileCursor;
  } catch (e) { setStatus("Could not load posts."); }
}
// Phase 245: one shared /me/monetization loader (hub row, link
// card, Criteria detail read the same response, once per visit).
function mkEl(t, c, x) {
  const e = document.createElement(t);
  if (c) e.className = c;
  if (x != null) e.textContent = x;
  return e;
}
let monetizationData = null, monetizationError = null,
    monetizationPromise = null;
async function loadMonetization(force) {
  if (force) {
    monetizationData = null; monetizationError = null;
    monetizationPromise = null;
  }
  if (monetizationData) return monetizationData;
  if (monetizationError) throw monetizationError;
  if (!monetizationPromise) {
    monetizationPromise = api("/me/monetization").then(mon => {
      if (!mon || !Array.isArray(mon.checks)) throw new Error("bad payload");
      monetizationData = mon; return mon;
    }).catch(e => { monetizationError = e; throw e; });
  }
  return monetizationPromise;
}
// Phase 245: the monetization card, extracted from myExtras —
// one renderer for the Criteria detail (buried card is a link).
function renderMonetizationCard(mon) {
  const card = mkEl("div", "mon-card fancy");
  const hero = mkEl("div", "mon-hero");
  const blob = mkEl("div", "mon-blob");
  blob.innerHTML = icon("coins");
  const hCol = mkEl("div");
  const hSub = mkEl("div", "mon-sub", "Creator earnings");
  const hTitle = mkEl("div", "mon-title", "Monetization");
  hCol.append(hSub, hTitle);
  const badge = mkEl("span", "mon-badge" + (mon.unlocked ? " open" : ""),
    mon.unlocked ? "Unlocked" : "Locked");
  hero.append(blob, hCol, badge);
  card.appendChild(hero);
  const doneCount = mon.checks.filter(c => c.done).length;
  const ov = mkEl("div", "mon-overall");
  const ovL = mkEl("span", null, doneCount + " of " + mon.checks.length +
    " targets met");
  const ovR = mkEl("span", null, mon.checks.length
    ? Math.round(doneCount / mon.checks.length * 100) + "%" : "");
  ov.append(ovL, ovR);
  const ovBar = mkEl("div", "mon-bar big");
  const ovFill = mkEl("i");
  ovFill.style.width = (mon.checks.length
    ? doneCount / mon.checks.length * 100 : 0) + "%";
  ovBar.appendChild(ovFill);
  card.append(ov, ovBar);
  const MON_ICONS = [
    ["Referral", "link"],
    ["Follower", "users"], ["Posts", "file-text"], ["age", "calendar"],
    ["points", "star"], ["streak", "trending-up"],
  ];
  mon.checks.forEach(c => {
    const row = mkEl("div", "mon-check");
    const ic = mkEl("span", "ph-ic");
    const found = MON_ICONS.find(([k]) => c.label.includes(k));
    ic.innerHTML = icon(found ? found[1] : "flag");
    const main = mkEl("div", "mc-main");
    const lb = mkEl("div", "mc-label", c.label);
    if (c.done) {
      const ck = mkEl("span", "mc-done-ic");
      ck.innerHTML = icon("check");
      lb.appendChild(ck);
    }
    const bar = mkEl("div", "mon-bar");
    const fill = mkEl("i");
    fill.style.width = Math.min(100, c.required
      ? c.current / c.required * 100 : 0) + "%";
    if (c.done) fill.className = "done";
    bar.appendChild(fill);
    main.append(lb, bar);
    const right = mkEl("span", "mc-count" + (c.done ? " done" : ""),
      c.current + " / " + c.required);
    row.append(ic, main, right);
    card.appendChild(row);
  });
  const note = mkEl("p", "hint", mon.unlocked
    ? "You meet every target — monetization is unlocked for your account."
    : "Meet every target to unlock monetization for your account.");
  card.appendChild(note);
  loadPayoutBox(card, mon);
  return card;
}
async function myExtras() {
  const wrap = document.createElement("div");
  wrap.className = "extras";
  // Phase 144 (owner): myExtras no longer renders on Me — it
  // renders inside Settings only. The cards are grouped by
  // headings (Creator / Library / Posts / Social / Account);
  // Theme, Data Control and Rain live in their own Settings
  // sections, not here.
  const creatorHead = document.createElement("b");
  creatorHead.className = "settings-head";
  creatorHead.textContent = "Points & creator";
  wrap.appendChild(creatorHead);
  try {
    const pts = await api("/me/points");
    const refs = await api("/me/referrals");
    // Phase 55 (owner): the points section was a plain bullet
    // list of raw ledger codes — now a proper card: gradient
    // balance header (+ today's earnings chip) and friendly
    // labelled history rows with icons and amount pills.
    const REASON_META = {
      "task:checkin": ["calendar", "Daily check-in"],
      "task:follow2": ["users", "Follow task"],
      "task:follow3": ["users", "Follow task"],
      "task:comment5": ["message-circle", "Comment task"],
      "task:react6": ["heart", "React task"],
      "task:adwatch": ["film", "Ad task"],
      "referral": ["link", "Referral bonus"],
      "post": ["file-text", "New post"],
      "admin_adjust": ["shield", "Admin adjustment"],
      "payout": ["coins", "Payout"],
    };
    const card = document.createElement("div");
    card.className = "points-card";
    const pHead = document.createElement("div");
    pHead.className = "points-head";
    const star = document.createElement("div");
    star.className = "points-star";
    star.innerHTML = icon("star");
    const pCol = document.createElement("div");
    const pLabel = document.createElement("div");
    pLabel.className = "points-label";
    pLabel.textContent = "My Points";
    const pBal = document.createElement("div");
    pBal.className = "points-balance";
    pBal.textContent = pts.balance;
    pCol.append(pLabel, pBal);
    pHead.append(star, pCol);
    const todayStr = new Date().toDateString();
    const todaySum = pts.entries
      .filter(e => e.created_at &&
              new Date(e.created_at).toDateString() === todayStr)
      .reduce((s, e) => s + e.amount, 0);
    if (todaySum > 0) {
      const chip = document.createElement("div");
      chip.className = "points-today";
      chip.textContent = "+" + todaySum + " today";
      pHead.appendChild(chip);
    }
    card.appendChild(pHead);
    // Phase 124 (owner): the history was one big row per entry —
    // long, jumbled, space-hungry. Now: grouped by day (newest
    // first, "Today" / "Yesterday" / date), compact one-line rows,
    // filter chips per reason type, and "Show more" paging (the
    // server caps at 20 rows; /me/points?before=<id> fetches older
    // ones). Grouping only re-orders — no entry is ever dropped.
    const phState = { all: pts.entries.slice(), filter: "all",
                      shown: 20, more: pts.entries.length === 20 };
    const phWrap = document.createElement("div");
    phWrap.className = "ph-wrap";
    card.appendChild(phWrap);
    const phDayLabel = (d) => {
      const today = new Date(), yest = new Date();
      yest.setDate(today.getDate() - 1);
      if (d.toDateString() === today.toDateString()) return "Today";
      if (d.toDateString() === yest.toDateString()) return "Yesterday";
      const opts = { day: "numeric", month: "short" };
      if (d.getFullYear() !== today.getFullYear()) opts.year = "numeric";
      return d.toLocaleDateString(undefined, opts);
    };
    const renderPh = () => {
      phWrap.innerHTML = "";
      const list = phState.all.filter(e =>
        phState.filter === "all" || e.reason === phState.filter);
      const seen = [];
      list.forEach(e => {
        if (seen.indexOf(e.reason) < 0) seen.push(e.reason);
      });
      const chips = document.createElement("div");
      chips.className = "ph-chips";
      const mkChip = (key, label) => {
        const ch = document.createElement("button");
        ch.className = "ph-chip" +
          (phState.filter === key ? " active" : "");
        ch.textContent = label;
        ch.onclick = () => {
          phState.filter = key; phState.shown = 20; renderPh();
        };
        chips.appendChild(ch);
      };
      mkChip("all", "All");
      seen.forEach(r => mkChip(r, (REASON_META[r] || ["star", r])[1]));
      phWrap.appendChild(chips);
      let lastDay = "";
      list.slice(0, phState.shown).forEach(e => {
        const dt = e.created_at ? new Date(e.created_at) : null;
        const day = dt ? dt.toDateString() : "";
        if (day !== lastDay) {
          lastDay = day;
          const hd = document.createElement("div");
          hd.className = "ph-day";
          hd.textContent = dt ? phDayLabel(dt) : "Unknown date";
          phWrap.appendChild(hd);
        }
        const meta = REASON_META[e.reason] || ["star", e.reason];
        const rowEl = document.createElement("div");
        rowEl.className = "ph-row";
        const ic = document.createElement("span");
        ic.className = "ph-ic";
        ic.innerHTML = icon(meta[0]);
        const main = document.createElement("div");
        main.className = "ph-main";
        const lb = document.createElement("div");
        lb.className = "ph-label";
        lb.textContent = meta[1];
        if (dt) {
          const when = document.createElement("span");
          when.className = "ph-when";
          when.textContent = " · " + dt.toLocaleDateString(undefined,
            { day: "numeric", month: "short" }) + ", " +
            dt.toLocaleTimeString(undefined,
              { hour: "numeric", minute: "2-digit" });
          lb.appendChild(when);
        }
        main.appendChild(lb);
        const amt = document.createElement("span");
        amt.className = "ph-amt " + (e.amount >= 0 ? "plus" : "minus");
        amt.textContent = (e.amount >= 0 ? "+" : "") + e.amount;
        rowEl.append(ic, main, amt);
        phWrap.appendChild(rowEl);
      });
      const hiddenCount = list.length - phState.shown;
      if (hiddenCount > 0 || phState.more) {
        const more = document.createElement("button");
        more.className = "ph-more btn";
        more.textContent = hiddenCount > 0
          ? "Show more (" + hiddenCount + " more)" : "Show more";
        more.onclick = async () => {
          if (hiddenCount > 0) { phState.shown += 20; renderPh(); return; }
          more.disabled = true;
          more.textContent = "Loading…";
          try {
            const oldest = phState.all[phState.all.length - 1];
            const next = await api("/me/points?before=" + oldest.id);
            phState.all = phState.all.concat(next.entries || []);
            phState.more = (next.entries || []).length === 20;
            phState.shown += 20;
          } catch (e) { setStatus("Could not load older entries."); }
          renderPh();
        };
        phWrap.appendChild(more);
      }
      if (!list.length) {
        const empty = document.createElement("div");
        empty.className = "ph-empty";
        empty.textContent = "No entries of this type yet.";
        phWrap.appendChild(empty);
      }
    };
    renderPh();
    wrap.appendChild(card);
    // Phase 133: My tips — Stars sent and received.
    const tipsBtn = document.createElement("button");
    tipsBtn.className = "wide";
    tipsBtn.innerHTML = icon("star") + " My tips";
    const tipsBox = document.createElement("div");
    tipsBox.className = "card tips-card";
    tipsBox.hidden = true;
    let tipsLoaded = false;
    tipsBtn.onclick = async () => {
      tipsBox.hidden = !tipsBox.hidden;
      if (tipsBox.hidden || tipsLoaded) return;
      tipsLoaded = true;
      try {
        const t = await api("/me/tips");
        const mkList = (title, rows, other) => {
          const h = document.createElement("div");
          h.className = "tips-head";
          h.textContent = title;
          tipsBox.appendChild(h);
          if (!rows.length) {
            const e = document.createElement("div");
            e.className = "hint";
            e.textContent = "Nothing yet.";
            tipsBox.appendChild(e);
            return;
          }
          rows.forEach(r => {
            const row = document.createElement("div");
            row.className = "tips-row";
            row.textContent = (other === "to" ? r.to_name
              : r.from_name) + " · " + r.amount_stars + " Stars";
            tipsBox.appendChild(row);
          });
        };
        mkList("Received", t.received, "from");
        mkList("Sent", t.sent, "to");
      } catch (e) { tipsBox.textContent = "Could not load tips."; }
    };
    wrap.append(tipsBtn, tipsBox);
    // Phase 134: My insights — totals across your posts plus
    // your top 5 posts by views; tap a post to open it.
    const insBtn = document.createElement("button");
    insBtn.className = "wide";
    insBtn.innerHTML = icon("chart-bar") + " My insights";
    const insBox = document.createElement("div");
    insBox.className = "card ins-card";
    insBox.hidden = true;
    let insLoaded = false;
    insBtn.onclick = async () => {
      insBox.hidden = !insBox.hidden;
      if (insBox.hidden || insLoaded) return;
      insLoaded = true;
      try {
        const ins = await api("/me/insights");
        const t = ins.totals;
        const head = document.createElement("div");
        head.className = "ins-totals";
        [["eye", t.views, "Views"], ["heart", t.likes, "Likes"],
         ["message-circle", t.comments, "Comments"],
         ["file-text", t.posts, "Posts"],
         ["star", t.tips_stars, "Tips"]].forEach(([ic, n, label]) => {
          const cell = document.createElement("div");
          cell.className = "ins-total";
          const v = document.createElement("div");
          v.className = "ins-num";
          v.innerHTML = icon(ic) + " " + n;
          const l = document.createElement("div");
          l.className = "ins-label";
          l.textContent = label;
          cell.append(v, l);
          head.appendChild(cell);
        });
        insBox.appendChild(head);
        const h = document.createElement("div");
        h.className = "tips-head";
        h.textContent = "Top posts";
        insBox.appendChild(h);
        if (!ins.top_posts.length) {
          const e = document.createElement("div");
          e.className = "hint";
          e.textContent = "No posts yet.";
          insBox.appendChild(e);
        }
        ins.top_posts.forEach(tp => {
          const r = document.createElement("button");
          r.className = "sheet-row ins-top-row";
          const eyeIc = document.createElement("span");
          eyeIc.innerHTML = icon("eye");
          const heartIc = document.createElement("span");
          heartIc.innerHTML = icon("heart");
          r.append(eyeIc, document.createTextNode(" " + tp.views + " · "),
                   heartIc, document.createTextNode(" " + tp.likes + " — " +
                     (tp.caption_excerpt || "(no caption)")));
          r.onclick = () => openTopPost(tp.id);
          insBox.appendChild(r);
        });
      } catch (e) { insBox.textContent = "Could not load insights."; }
    };
    wrap.append(insBtn, insBox);
    // Phase 137: My level — current level, progress to the
    // next, and the full badge list (earned + locked). Fetched
    // fresh from your own profile so points earned this session
    // already count.
    const lvlBtn = document.createElement("button");
    lvlBtn.className = "wide";
    lvlBtn.innerHTML = icon("trophy") + " My level";
    const lvlBox = document.createElement("div");
    lvlBox.className = "card level-card";
    lvlBox.hidden = true;
    let lvlLoaded = false;
    lvlBtn.onclick = async () => {
      lvlBox.hidden = !lvlBox.hidden;
      if (lvlBox.hidden || lvlLoaded) return;
      lvlLoaded = true;
      try {
        const prof = await api("/users/" + me.telegram_id);
        lvlBox.appendChild(renderLevelBlock(prof.level, prof.badges));
      } catch (e) { lvlBox.textContent = "Could not load your level."; }
    };
    wrap.append(lvlBtn, lvlBox);
    if (me.bot_username) {
      const link = "https://t.me/" + me.bot_username + "?start=ref_" + me.telegram_id;
      const rh = document.createElement("h3");
      rh.textContent = "Referrals: " + refs.total +
        " (" + refs.referrals.filter(r => r.qualified).length + " qualified)";
      const a = document.createElement("a");
      a.href = link;
      a.textContent = link;
      const copy = document.createElement("button");
      copy.textContent = "Copy link";
      copy.onclick = () => {
        if (navigator.clipboard) navigator.clipboard.writeText(link);
        setStatus("Referral link copied.");
      };
      wrap.append(rh, a, copy);
    }
  } catch (e) { setStatus("Could not load points/referrals."); }
  const libHead = document.createElement("b");
  libHead.className = "settings-head";
  libHead.textContent = "Library";
  wrap.appendChild(libHead);
  const savedBtn = document.createElement("button");
  savedBtn.className = "wide";
  savedBtn.innerHTML = icon("bookmark") + " Saved posts & videos";
  savedBtn.onclick = () => showView("saved");
  wrap.appendChild(savedBtn);
  const sharedBtn = document.createElement("button");
  sharedBtn.className = "wide";
  sharedBtn.innerHTML = icon("folder") + " Shared with me";
  sharedBtn.onclick = () => showView("shared");
  wrap.appendChild(sharedBtn);
  // Phase 123: My drafts — unfinished posts saved from the
  // composer. Resume loads the text back into the composer,
  // Publish posts it (and earns its points), Delete drops it.
  const postsHead = document.createElement("b");
  postsHead.className = "settings-head";
  postsHead.textContent = "Posts";
  wrap.appendChild(postsHead);
  const draftsBtn = document.createElement("button");
  draftsBtn.className = "wide";
  draftsBtn.innerHTML = icon("file-text") + " My drafts";
  const draftsBox = document.createElement("div");
  draftsBox.className = "drafts-box";
  draftsBox.hidden = true;
  const loadDrafts = async () => {
    draftsBox.innerHTML = "Loading…";
    try {
      const data = await api("/drafts");
      draftsBox.innerHTML = "";
      if (!data.drafts.length) {
        draftsBox.textContent = "No drafts yet — write something in the composer and tap Save draft.";
        return;
      }
      data.drafts.forEach(d => {
        const rowEl = document.createElement("div");
        rowEl.className = "draft-row";
        const tx = document.createElement("span");
        tx.className = "draft-text";
        tx.textContent = (d.text || (d.media_type ? d.media_type : "…")).slice(0, 120);
        rowEl.appendChild(tx);
        const resume = document.createElement("button");
        resume.textContent = "Resume";
        resume.onclick = () => {
          $("composer-text").value = d.text || "";
          showView("feed");
          setTab("explore");
          window.scrollTo(0, 0);
          $("composer-text").focus();
        };
        const pub = document.createElement("button");
        pub.textContent = "Publish";
        pub.onclick = async () => {
          try {
            await api("/drafts/" + d.id + "/publish", { method: "POST" });
            setStatus("Draft published");
            loadDrafts();
            loadMe().catch(() => {});
          } catch (e) { setStatus("Could not publish the draft."); }
        };
        const del = document.createElement("button");
        del.textContent = "Delete";
        del.onclick = async () => {
          try {
            await api("/drafts/" + d.id, { method: "DELETE" });
            loadDrafts();
          } catch (e) { setStatus("Could not delete the draft."); }
        };
        rowEl.append(resume, pub, del);
        draftsBox.appendChild(rowEl);
      });
    } catch (e) { draftsBox.textContent = "Could not load drafts."; }
  };
  draftsBtn.onclick = () => {
    draftsBox.hidden = !draftsBox.hidden;
    if (!draftsBox.hidden) loadDrafts();
  };
  wrap.appendChild(draftsBtn);
  wrap.appendChild(draftsBox);
  // Phase 135: Scheduled posts — what is queued, what went out,
  // what failed (with the reason), and Cancel for pending rows.
  const schedBtn = document.createElement("button");
  schedBtn.className = "wide";
  schedBtn.innerHTML = icon("calendar") + " Scheduled";
  const schedBox = document.createElement("div");
  schedBox.className = "drafts-box";
  schedBox.hidden = true;
  const loadScheduled = async () => {
    schedBox.innerHTML = "Loading…";
    try {
      const data = await api("/scheduled-posts");
      schedBox.innerHTML = "";
      if (!data.scheduled_posts.length) {
        schedBox.textContent = "Nothing scheduled — write something in the composer and tap Schedule.";
        return;
      }
      data.scheduled_posts.forEach(s => {
        const rowEl = document.createElement("div");
        rowEl.className = "draft-row";
        const tx = document.createElement("span");
        tx.className = "draft-text";
        const when = new Date(s.scheduled_at).toLocaleString();
        const st = s.status === "pending" ? "Pending" :
                   s.status === "posted" ? "Posted" :
                   s.status === "failed" ? "Failed" : "Cancelled";
        tx.textContent = st + " · " + when + " — " +
          (s.text || (s.media_type ? s.media_type : "…")).slice(0, 100);
        if (s.status === "failed" && s.error) {
          tx.textContent += " (" + s.error + ")";
        }
        rowEl.appendChild(tx);
        if (s.status === "pending") {
          const cancel = document.createElement("button");
          cancel.textContent = "Cancel";
          cancel.onclick = async () => {
            try {
              await api("/scheduled-posts/" + s.id, { method: "DELETE" });
              loadScheduled();
            } catch (e) { setStatus("Could not cancel."); }
          };
          rowEl.appendChild(cancel);
        }
        schedBox.appendChild(rowEl);
      });
    } catch (e) { schedBox.textContent = "Could not load scheduled posts."; }
  };
  schedBtn.onclick = () => {
    schedBox.hidden = !schedBox.hidden;
    if (!schedBox.hidden) loadScheduled();
  };
  wrap.appendChild(schedBtn);
  wrap.appendChild(schedBox);
  // Phase 136: Follow requests — people waiting to follow your
  // private account. Accept lets them in, Reject turns them away.
  const socHead = document.createElement("b");
  socHead.className = "settings-head";
  socHead.textContent = "Social";
  wrap.appendChild(socHead);
  const frBtn = document.createElement("button");
  frBtn.className = "wide";
  frBtn.innerHTML = icon("users") + " Follow requests";
  const frBox = document.createElement("div");
  frBox.className = "drafts-box";
  frBox.hidden = true;
  const loadFollowRequests = async () => {
    frBox.innerHTML = "Loading…";
    try {
      const data = await api("/me/follow-requests");
      frBox.innerHTML = "";
      if (!data.follow_requests.length) {
        frBox.textContent = "No follow requests — turn on Private account and requests will show up here.";
        return;
      }
      data.follow_requests.forEach(fr => {
        const rowEl = document.createElement("div");
        rowEl.className = "draft-row";
        const tx = document.createElement("span");
        tx.className = "draft-text";
        tx.textContent = (fr.first_name || "?") +
          (fr.username ? " (@" + fr.username + ")" : "");
        rowEl.appendChild(tx);
        const ok = document.createElement("button");
        ok.textContent = "Accept";
        ok.onclick = async () => {
          try {
            await api("/follow-requests/" + fr.id + "/accept", { method: "POST" });
            setStatus("Follow request accepted");
            loadFollowRequests();
          } catch (e) { setStatus("Could not accept the request."); }
        };
        const no = document.createElement("button");
        no.textContent = "Reject";
        no.onclick = async () => {
          try {
            await api("/follow-requests/" + fr.id + "/reject", { method: "POST" });
            loadFollowRequests();
          } catch (e) { setStatus("Could not reject the request."); }
        };
        rowEl.append(ok, no);
        frBox.appendChild(rowEl);
      });
      frBtn.innerHTML = icon("users") + " Follow requests (" + data.follow_requests.length + ")";
    } catch (e) { frBox.textContent = "Could not load follow requests."; }
  };
  frBtn.onclick = () => {
    frBox.hidden = !frBox.hidden;
    if (!frBox.hidden) loadFollowRequests();
  };
  wrap.appendChild(frBtn);
  wrap.appendChild(frBox);
  // Show the pending count on the button without opening it.
  api("/me/follow-requests").then(d => {
    if (d.follow_requests && d.follow_requests.length) {
      frBtn.innerHTML = icon("users") + " Follow requests (" + d.follow_requests.length + ")";
    }
  }).catch(() => {});
  // Phase 140: Hashtags I follow — each followed tag with its
  // live post count, and an Unfollow button per row.
  const htagBtn = document.createElement("button");
  htagBtn.className = "wide";
  htagBtn.innerHTML = icon("tag") + " Hashtags I follow";
  const htagBox = document.createElement("div");
  htagBox.className = "card hashtag-card";
  htagBox.hidden = true;
  const renderHtagList = async () => {
    htagBox.innerHTML = "";
    try {
      const mine = await api("/me/hashtags");
      if (!mine.hashtags.length) {
        const e = document.createElement("div");
        e.className = "hint";
        e.textContent = "No hashtags followed yet — tap any #tag " +
          "in a post or search to follow it.";
        htagBox.appendChild(e);
        return;
      }
      mine.hashtags.forEach(h => {
        const row = document.createElement("div");
        row.className = "tips-row hashtag-row";
        const label = document.createElement("span");
        label.textContent = "#" + h.tag + " · " + h.count + " posts";
        const un = document.createElement("button");
        un.textContent = "Unfollow";
        un.onclick = async () => {
          try {
            await api("/hashtags/" + h.tag + "/follow",
                      { method: "DELETE" });
            followedTags.delete(h.tag);
            renderHtagList();
          } catch (e) { setStatus("Could not unfollow #" + h.tag + "."); }
        };
        row.append(label, un);
        htagBox.appendChild(row);
      });
    } catch (e) { htagBox.textContent = "Could not load hashtags."; }
  };
  htagBtn.onclick = async () => {
    htagBox.hidden = !htagBox.hidden;
    if (htagBox.hidden) return;
    renderHtagList();
  };
  wrap.append(htagBtn, htagBox);
  const acctHead = document.createElement("b");
  acctHead.className = "settings-head";
  acctHead.textContent = "Account";
  wrap.appendChild(acctHead);
  // Phase 245: buried card is a link now — full criteria live
  // in the detail. Never hides: failure shows "Couldn't load".
  const monLink = mkEl("div", "mon-card mon-link");
  const monLinkTitle = mkEl("div", "mon-title", "Monetization");
  const monLinkValue = mkEl("div", "mon-overall");
  const monLinkBtn = mkEl("button", "wide", "View criteria");
  monLinkBtn.type = "button";
  monLinkBtn.onclick = () => openSettingsDetail("monetization");
  monLink.append(monLinkTitle, monLinkValue, monLinkBtn);
  const paintMonLink = async (force) => {
    try {
      const mon = await loadMonetization(force);
      const done = mon.checks.filter(c => c.done).length;
      monLinkValue.textContent = done + " of " + mon.checks.length +
        " targets met";
      settingsMonetizationSummary = done + " of " + mon.checks.length;
    } catch (e) {
      monLinkValue.textContent = "Couldn't load monetization.";
      settingsMonetizationSummary = "Couldn't load";
    }
  };
  await paintMonLink(false);
  wrap.appendChild(monLink);
  try {
    // Phase 22: blue-tick verification card. Phase 117 (owner):
    // TWO conditions, either one qualifies — 50 qualified
    // referrals or 1,000 followers; the admin reviews them.
    const ver = await api("/me/verification");
    const card = document.createElement("div");
    card.className = "mon-card";
    const vh = document.createElement("div");
    vh.className = "mon-head";
    const vt = document.createElement("b");
    vt.textContent = "Verification";
    const vb = document.createElement("span");
    if (ver.is_verified) {
      vb.className = "mon-badge open";
      vb.textContent = "Verified";
    } else if (ver.pending) {
      vb.className = "mon-badge";
      vb.textContent = "Under review";
    } else {
      vb.className = "mon-badge";
      vb.textContent = ver.can_apply ? "You can apply" : "Locked";
    }
    vh.append(vt, vb);
    card.appendChild(vh);
    const mkRow = (done, label, have, need) => {
      const row = document.createElement("div");
      row.className = "mon-row";
      const left = document.createElement("span");
      const mkIc = document.createElement("span");
      mkIc.innerHTML = icon(done ? "check" : "clock");
      left.append(mkIc, document.createTextNode(" " + label));
      const right = document.createElement("span");
      right.className = done ? "done" : "";
      right.textContent = have + " / " + need;
      row.append(left, right);
      card.appendChild(row);
    };
    mkRow(ver.followers >= ver.required,
          "Followers for the blue tick",
          ver.followers, ver.required);
    mkRow(ver.referrals >= ver.referrals_required,
          "Referrals for the blue tick",
          ver.referrals, ver.referrals_required);
    const note = document.createElement("p");
    note.className = "hint";
    if (ver.is_verified) {
      note.textContent = "Your account carries the blue tick ✓.";
      card.appendChild(note);
    } else if (ver.pending) {
      note.textContent = "Your application is with the admin team. " +
        "You will get a notification when it is decided.";
      card.appendChild(note);
    } else if (ver.can_apply) {
      const metHow = (ver.met || []).includes("referrals") &&
        (ver.met || []).includes("followers")
        ? "with 1,000 followers and 50 referrals"
        : (ver.met || []).includes("referrals")
        ? "with 50 referrals"
        : "with 1,000 followers";
      note.textContent = (ver.last_status === "rejected"
        ? "Your last application was not approved. You may apply again. "
        : "") + "Either one qualifies — you meet the blue tick " +
        "conditions " + metHow + ".";
      card.appendChild(note);
      const btn = document.createElement("button");
      btn.className = "wide";
      btn.textContent = "Apply for the Blue Tick";
      btn.onclick = async () => {
        btn.disabled = true;
        try {
          await api("/me/verification/apply", { method: "POST" });
          btn.textContent = "Application sent — under review";
          setStatus("Verification application sent.");
        } catch (e) {
          btn.disabled = false;
          setStatus("Could not send the application.");
        }
      };
      card.appendChild(btn);
    } else {
      note.textContent = "Either one qualifies — reach " + ver.required +
        " followers or " + ver.referrals_required +
        " referrals to apply for the blue tick.";
      card.appendChild(note);
    }
    wrap.appendChild(card);
  } catch (e) { /* verification card is optional decoration */ }
  // Phase 144 (owner): Theme, Data Control and Rain moved to
  // their own Settings sections — no longer in this stack.
  return wrap;
}
// ---
// Phase 144: Settings — one page per member gathering what used to
// be scattered: profile, theme, privacy, notification toggles,
// Data Control and payout wallet. Every section reuses the existing
// endpoint or card builder; nothing here is admin-only and nothing
// touches another member's settings (all calls are /me/...).
// ---
const NOTIF_PREF_META = [
  ["likes", "Likes", "Someone likes your post"],
  ["comments", "Comments & replies", "Someone comments or replies on your post"],
  ["follows", "New followers", "Someone follows you"],
  ["follow_requests", "Follow requests", "Someone asks to follow your private account"],
  ["tips", "Tips", "Someone tips you Stars"],
  ["messages", "Direct messages", "Someone sends you a DM"],
  ["system", "System", "Payouts, verification decisions, your posts going live, admin announcements"],
  ["blood", "🩸 Blood requests", "A matching blood request needs your group, or a donor answers your request"],
  ["skills", "🤝 Skill swap", "Someone wants to swap skills with you"],
  ["mention", "Mentions", "Someone mentions you in a post or comment"],
];
// ---
let settingsDetails = {};
let settingsHubUser = null;
// Phase 199: the hub row + detail read the portfolio state.
let settingsPortfolio = null;
// Phase 210: the hub row + detail read the PIN state.
let settingsPinSet = null;
let settingsConsentAt = null;
let settingsDetailKey = null;
// Phase 200: hub summaries, search query and load guard. The
// summaries are what the hub rows display as current values;
// the query survives hub re-renders so a refresh never wipes
// what the member typed; the load sequence stops a stale
// (superseded) load from repainting over a newer one.
let settingsNotifSummary = null;
let settingsWalletSummary = null;
let settingsMonetizationSummary = null;
let settingsSearchQuery = "";
let settingsLoadSeq = 0;
// Phase 200: the hub opens instantly from the last cached render
// (per account, this session only) and fresh data replaces it in
// place — a repeat open never waits on the network first.
function settingsCacheKey() {
  return "nx_settings_hub_" + (me && me.telegram_id ? me.telegram_id : "anon");
}
function settingsCacheRead() {
  try {
    const raw = sessionStorage.getItem(settingsCacheKey());
    if (!raw) return null;
    const d = JSON.parse(raw);
    if (!d || typeof d !== "object") return null;
    return d;
  } catch (e) { return null; }
}
function settingsCacheWrite() {
  try {
    const u = settingsHubUser;
    sessionStorage.setItem(settingsCacheKey(), JSON.stringify({
      name: (u && u.first_name) || (me && me.first_name) || null,
      username: u && u.username ? u.username : null,
      photo_file_id: u && u.photo_file_id ? u.photo_file_id : null,
      is_private: !!(u && u.is_private),
      portfolioEnabled: !!(settingsPortfolio && settingsPortfolio.enabled),
      pinSet: settingsPinSet,
      notifSummary: settingsNotifSummary,
      walletNetwork: settingsWalletSummary,
    }));
  } catch (e) { /* the cache is best-effort; a failed write is silent */ }
}
function settingsThemeName() {
  try {
    const p = themeState && themeState.picks
      ? palById(themeState.picks.bg) : null;
    if (p) return p.name;
  } catch (e) { /* theme state unreadable; keep the default label */ }
  return "Default pink";
}
function settingsVersion() {
  const s = document.querySelector('script[src*="app.js?v="]');
  const m = s && /[?&]v=(\d+)/.exec(s.src || "");
  return m ? m[1] : null;
}
// Phase 273: temporary diagnostics overlay — prints LIVE-DOM facts on
// screen so the owner can read what the phone actually renders (V271
const DIAG_LABELS = ["Site Backup", "Payout requests", "Recent posts",
  "Recent comments", "Dashboard", "Earnings", "Members"];
let diagEl = null;
let diagIdentify = false;
function diagCollect() {
  const va = document.querySelectorAll("#view-admin");
  const va0 = va.length ? va[0] : null;
  let cs = null;
  if (va0) { try { cs = getComputedStyle(va0); } catch (e) { cs = null; } }
  const bodyText = (document.body && document.body.innerText) || "";
  // Phase 274: the panel itself renders the label lines, so body
  const panelText = (diagEl && diagEl.innerText) || "";
  const counts = {};
  DIAG_LABELS.forEach(l => {
    const inBody = bodyText.split(l).length - 1;
    const inPanel = panelText.split(l).length - 1;
    counts[l] = Math.max(0, inBody - inPanel);
  });
  const gb = document.querySelector("#glassbar");
  const gbAdmin = document.querySelector("#gb-admin");
  return {
    version: settingsVersion(),
    view: (typeof currentView !== "undefined" ? currentView : "?"),
    adminCount: va.length,
    adminConnected: va0 ? !!va0.isConnected : false,
    adminHiddenAttr: va0 ? va0.hasAttribute("hidden") : null,
    adminDisplay: cs ? cs.display : "n/a",
    adminVisibility: cs ? cs.visibility : "n/a",
    headers: document.querySelectorAll("h3.admin-sec").length,
    labels: counts,
    glassbarOpen: !!(gb && gb.classList.contains("open")),
    gbAdminHidden: gbAdmin ? !!gbAdmin.hidden : null
  };
}
function diagText(d) {
  const lines = [];
  lines.push("build v" + (d.version || "?") + "  view: " + d.view);
  lines.push("#view-admin count: " + d.adminCount +
    "  connected: " + d.adminConnected +
    "  hidden: " + d.adminHiddenAttr +
    "  display: " + d.adminDisplay +
    "  visibility: " + d.adminVisibility);
  lines.push("h3.admin-sec in DOM: " + d.headers);
  DIAG_LABELS.forEach(l => { lines.push('"' + l + '": ' + d.labels[l]); });
  lines.push("glassbar open: " + d.glassbarOpen +
    "  #gb-admin hidden: " + d.gbAdminHidden);
  return lines.join("\n");
}
function diagDescribeEl(el) {
  if (!el) return "elementFromPoint: null (nothing there)";
  let cls = "";
  if (el.className && typeof el.className === "string" && el.className) {
    cls = "." + el.className.trim().split(/\s+/).join(".");
  }
  const t = (el.textContent || "").trim().replace(/\s+/g, " ").slice(0, 60);
  return el.tagName.toLowerCase() + (el.id ? "#" + el.id : "") + cls +
    (t ? ' "' + t + '"' : "");
}
function diagTapHandler(ev) {
  if (!diagIdentify || !diagEl) return;
  if (ev.target && ev.target.closest &&
      ev.target.closest("#diag-panel")) return;
  ev.preventDefault();
  ev.stopPropagation();
  let el = null;
  try { el = document.elementFromPoint(ev.clientX, ev.clientY); }
  catch (e) { el = null; }
  const line = diagEl.querySelector(".diag-tap");
  if (line) line.textContent = "TAP " + ev.clientX + "," + ev.clientY +
    " -> " + diagDescribeEl(el);
  diagRender();
}
function diagRender() {
  if (!diagEl) return;
  const pre = diagEl.querySelector(".diag-facts");
  if (pre) pre.textContent = diagText(diagCollect());
}
function diagOpenOverlay() {
  // Phase 275: admin-only (owner order Dec 10) — defense in
  // depth: the Settings row is gated too, but no other path
  // may open the overlay for a member.
  if (!(me && me.is_admin)) return;
  if (diagEl) { diagRender(); return; }
  const p = document.createElement("div");
  p.id = "diag-panel";
  const head = document.createElement("div");
  head.className = "diag-head";
  const title = document.createElement("span");
  title.textContent = "DIAGNOSTICS \u2014 temporary";
  const btnId = document.createElement("button");
  btnId.type = "button";
  btnId.className = "diag-btn";
  btnId.textContent = "Tap to identify: OFF";
  btnId.onclick = () => {
    diagIdentify = !diagIdentify;
    btnId.textContent = "Tap to identify: " +
      (diagIdentify ? "ON" : "OFF");
  };
  const btnRef = document.createElement("button");
  btnRef.type = "button";
  btnRef.className = "diag-btn";
  btnRef.textContent = "Refresh";
  btnRef.onclick = () => diagRender();
  const btnClose = document.createElement("button");
  btnClose.type = "button";
  btnClose.className = "diag-btn";
  btnClose.textContent = "Close";
  btnClose.onclick = () => diagCloseOverlay();
  head.append(title, btnId, btnRef, btnClose);
  const pre = document.createElement("pre");
  pre.className = "diag-facts";
  const tap = document.createElement("div");
  tap.className = "diag-tap";
  tap.textContent = "Tap \"Tap to identify\", then tap a ghost header.";
  p.append(head, pre, tap);
  document.body.appendChild(p);
  diagEl = p;
  document.addEventListener("click", diagTapHandler, true);
  diagRender();
}
function diagCloseOverlay() {
  if (!diagEl) return;
  document.removeEventListener("click", diagTapHandler, true);
  diagEl.remove();
  diagEl = null;
  diagIdentify = false;
}
function settingsHubRow(iconName, label, sub, valueText, onOpen, valueClass, opts) {
  const b = document.createElement("button");
  b.className = "settings-row-btn";
  b.type = "button";
  // Phase 200: search matches on the label + subtitle only — the
  // value text and chevron are display, not searchable.
  b.dataset.search = (label + " " + (sub || "")).toLowerCase();
  const ic = document.createElement("span");
  ic.className = "settings-row-ic";
  ic.innerHTML = icon(iconName);
  const tx = document.createElement("div");
  tx.className = "settings-row-tx";
  const lb = document.createElement("div");
  lb.className = "settings-row-label";
  lb.textContent = label;
  tx.appendChild(lb);
  if (sub) {
    const s = document.createElement("div");
    s.className = "settings-row-sub";
    s.textContent = sub;
    tx.appendChild(s);
  }
  b.append(ic, tx);
  if (valueText) {
    const v = document.createElement("span");
    v.className = "settings-row-value" + (valueClass ? " " + valueClass : "");
    v.textContent = valueText;
    b.appendChild(v);
  }
  if (opts && opts.toggle) {
    // Phase 200: an inline switch on the hub row — a span, not a
    // nested button (a button inside a button is invalid HTML);
    // its click never opens the detail.
    const sw = document.createElement("span");
    sw.className = "settings-switch";
    sw.setAttribute("role", "switch");
    sw.setAttribute("aria-checked", opts.toggle.checked ? "true" : "false");
    sw.setAttribute("tabindex", "0");
    sw.setAttribute("aria-label", label);
    const knob = document.createElement("span");
    knob.className = "settings-switch-knob";
    sw.appendChild(knob);
    sw.onclick = (e) => {
      e.stopPropagation();
      opts.toggle.onFlip(sw, b);
    };
    sw.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        e.stopPropagation();
        opts.toggle.onFlip(sw, b);
      }
    };
    b.appendChild(sw);
  }
  const ch = document.createElement("span");
  ch.className = "settings-row-chev";
  ch.textContent = "›";
  b.appendChild(ch);
  b.onclick = onOpen;
  return b;
}
// Phase 200: one shared flip for every inline hub switch —
// optimistic UI (switch + value flip at once), the row's value
// text follows, and a failed save flips it back. The cached
// detail checkbox (if that section was already built) is kept
// in step so the detail agrees with the hub.
function settingsSetToggleUI(switchEl, rowBtn, on, valueText) {
  switchEl.setAttribute("aria-checked", on ? "true" : "false");
  const v = rowBtn.querySelector(".settings-row-value");
  if (v && valueText != null) v.textContent = valueText;
}
function settingsSyncDetailCheckbox(key, checked) {
  const det = settingsDetails && settingsDetails[key];
  if (!det) return;
  const cb = det.querySelector('input[type="checkbox"]');
  if (cb) cb.checked = checked;
}
async function settingsFlipToggle(switchEl, rowBtn, spec) {
  if (switchEl.dataset.busy) return;
  const prev = switchEl.getAttribute("aria-checked") === "true";
  const next = !prev;
  switchEl.dataset.busy = "1";
  settingsSetToggleUI(switchEl, rowBtn, next, spec.valueFor(next));
  try {
    await spec.save(next);
    settingsSyncDetailCheckbox(spec.detailKey, next);
    settingsCacheWrite();
  } catch (e) {
    settingsSetToggleUI(switchEl, rowBtn, prev, spec.valueFor(prev));
    setStatus("Could not save that setting.");
  } finally {
    delete switchEl.dataset.busy;
  }
}
function settingsFlipPortfolio(switchEl, rowBtn) {
  settingsFlipToggle(switchEl, rowBtn, {
    detailKey: "portfolio",
    valueFor: (on) => (on ? "On" : "Off"),
    save: async (next) => {
      const cur = settingsPortfolio || {};
      const r = await api("/me/portfolio", { method: "POST",
        body: JSON.stringify({ about: cur.about || "",
                               role: cur.role || "",
                               cover_file_id: cur.cover_file_id || null,
                               enabled: next }) });
      settingsPortfolio = r;
    },
  });
}
function settingsFlipPrivate(switchEl, rowBtn) {
  settingsFlipToggle(switchEl, rowBtn, {
    detailKey: "privacy",
    valueFor: (on) => (on ? "Private" : "Public"),
    save: async (next) => {
      const r = await api("/me/privacy", { method: "POST",
        body: JSON.stringify({ is_private: next }) });
      if (settingsHubUser) settingsHubUser.is_private = r.is_private;
    },
  });
}
function settingsGroupEl(label, rows) {
  const wrap = document.createElement("div");
  const lab = document.createElement("div");
  lab.className = "settings-group-label";
  lab.textContent = label;
  const card = document.createElement("div");
  card.className = "card settings-group";
  rows.forEach(r => card.appendChild(r));
  wrap.append(lab, card);
  return wrap;
}
// Phase 200: the skeleton — the first paint while the hub data
// loads. Same shape as the hub (search bar + profile card + 3
// groups) so the layout never jumps, theme-aware (tile
// backgrounds), no text.
function renderSettingsSkeleton() {
  const box = $("settings-box");
  if (!box) return;
  settingsDetailKey = null;
  box.innerHTML = "";
  const wrap = document.createElement("div");
  wrap.className = "settings-skel";
  wrap.setAttribute("aria-hidden", "true");
  const search = document.createElement("div");
  search.className = "settings-skel-search";
  wrap.appendChild(search);
  const pc = document.createElement("div");
  pc.className = "card settings-profile-card";
  const ava = document.createElement("span");
  ava.className = "settings-skel-ava";
  const lines = document.createElement("span");
  lines.className = "settings-skel-lines";
  const l1 = document.createElement("span");
  l1.className = "settings-skel-line w60";
  const l2 = document.createElement("span");
  l2.className = "settings-skel-line w40";
  lines.append(l1, l2);
  pc.append(ava, lines);
  wrap.appendChild(pc);
  [["ACCOUNT", 6], ["PREFERENCES", 3], ["SUPPORT", 2]].forEach(([label, n]) => {
    const lab = document.createElement("div");
    lab.className = "settings-group-label";
    const ll = document.createElement("span");
    ll.className = "settings-skel-line w40";
    lab.appendChild(ll);
    wrap.appendChild(lab);
    const card = document.createElement("div");
    card.className = "card settings-group";
    for (let i = 0; i < n; i++) {
      const row = document.createElement("div");
      row.className = "settings-skel-row";
      const ic = document.createElement("span");
      ic.className = "settings-skel-ic";
      const tx = document.createElement("span");
      tx.className = "settings-skel-lines";
      const a = document.createElement("span");
      a.className = "settings-skel-line w60";
      const b2 = document.createElement("span");
      b2.className = "settings-skel-line w40";
      tx.append(a, b2);
      row.append(ic, tx);
      card.appendChild(row);
    }
    wrap.appendChild(card);
  });
  box.appendChild(wrap);
  const sc = $("app-scroll");
  if (sc) sc.scrollTop = 0;
}
function renderSettingsHub() {
  const box = $("settings-box");
  if (!box) return;
  settingsDetailKey = null;
  box.innerHTML = "";
  const u = settingsHubUser;
  const name = (u && u.first_name) || (me && me.first_name) || "Member";
  const uname = u && u.username;
  // Profile card — the mockup's email line cannot be copied:
  // Nexora members are Telegram-identified and have no email on
  // file, so the second line is the @username.
  const card = document.createElement("div");
  card.className = "card settings-profile-card";
  card.appendChild(avatarEl(name, me.telegram_id, true,
                            u && u.photo_file_id));
  const col = document.createElement("div");
  col.className = "settings-profile-col";
  const nm = document.createElement("div");
  nm.className = "settings-profile-name";
  nm.textContent = name;
  const sub = document.createElement("div");
  sub.className = "settings-profile-sub";
  sub.textContent = uname ? "@" + uname : "Nexora member";
  col.append(nm, sub);
  card.appendChild(col);
  const edit = document.createElement("button");
  edit.className = "settings-edit";
  edit.type = "button";
  edit.innerHTML = icon("edit") + " Edit";
  edit.onclick = () => openSettingsDetail("profile");
  card.appendChild(edit);
  box.appendChild(card);
  // Phase 200: search sits above the groups and filters the hub
  // rows live; the query survives re-renders.
  const search = document.createElement("input");
  search.type = "search";
  search.className = "settings-search";
  search.placeholder = "Search settings…";
  search.setAttribute("aria-label", "Search settings");
  search.value = settingsSearchQuery;
  search.oninput = () => {
    settingsSearchQuery = search.value;
    applySettingsSearch();
  };
  box.appendChild(search);
  const ver = settingsVersion();
  const themeName = settingsThemeName();
  box.appendChild(settingsGroupEl("ACCOUNT", [
    settingsHubRow("user", "Profile", null, null,
                   () => openSettingsDetail("profile")),
    settingsHubRow("image", "Portfolio", null,
                   settingsPortfolio
                     ? (settingsPortfolio.enabled ? "On" : "Off") : null,
                   () => openSettingsDetail("portfolio"), null,
                   { toggle: { checked: !!(settingsPortfolio && settingsPortfolio.enabled),
                               onFlip: settingsFlipPortfolio } }),
    settingsHubRow("lock", "Privacy", null,
                   u ? (u.is_private ? "Private" : "Public") : null,
                   () => openSettingsDetail("privacy"), null,
                   { toggle: { checked: !!(u && u.is_private),
                               onFlip: settingsFlipPrivate } }),
    settingsHubRow("key", "App PIN", null,
                   settingsPinSet === null ? null
                     : (settingsPinSet ? "On" : "Off"),
                   () => openSettingsDetail("app_pin")),
    settingsHubRow("coins", "Payout wallet", null, settingsWalletSummary,
                   () => openSettingsDetail("wallet")),
    settingsHubRow("trophy", "Monetization Criteria", null,
                   settingsMonetizationSummary || "…",
                   () => openSettingsDetail("monetization")),
    settingsHubRow("grid", "My QR", null, null,
                   () => openSettingsDetail("qr")),
    settingsHubRow("package", "From your profile", null, null,
                   () => openSettingsDetail("extras")),
  ]));
  box.appendChild(settingsGroupEl("PREFERENCES", [
    settingsHubRow("palette", "Theme", null, themeName,
                   () => openSettingsDetail("theme")),
    settingsHubRow("bell", "Notifications", "In-app & Telegram bot",
                   settingsNotifSummary,
                   () => openSettingsDetail("notif")),
    settingsHubRow("database", "Data Control", null, null,
                   () => openSettingsDetail("data")),
  ]));
  // Phase 275: Diagnostics is an admin-only debug row (owner
  // order Dec 10) — members must never see it. Gate on
  // me.is_admin (the same predicate loadAdmin uses);
  // settingsHubUser is unreliable here because the cached path
  // builds it without is_admin.
  const supportRows = [
    settingsHubRow("help-circle", "Help & Support", null, null,
                   () => openSettingsDetail("help")),
    settingsHubRow("info", "About", null, ver ? "v" + ver : null,
                   () => openSettingsDetail("about"),
                   "settings-ver-pill"),
  ];
  if (me && me.is_admin) {
    supportRows.push(settingsHubRow("search", "Diagnostics",
                   "Live page facts \u2014 temporary",
                   null, () => diagOpenOverlay()));
  }
  box.appendChild(settingsGroupEl("SUPPORT", supportRows));
  box.appendChild(settingsGroupEl("LEGAL", [
    settingsHubRow("shield", "Privacy Policy", null, null,
                   () => openSettingsDetail("privacy_policy")),
    settingsHubRow("check", "Consent", null, null,
                   () => openSettingsDetail("consent")),
    settingsHubRow("file-text", "Terms & Conditions", null, null,
                   () => openSettingsDetail("terms")),
  ]));
  // Phase 200: empty state for search, then re-apply a preserved
  // query and refresh the instant-open cache with fresh data.
  const empty = document.createElement("div");
  empty.className = "settings-search-empty";
  empty.hidden = true;
  empty.textContent = "No settings match your search.";
  box.appendChild(empty);
  if (settingsSearchQuery) applySettingsSearch();
  settingsCacheWrite();
  const sc = $("app-scroll");
  if (sc) sc.scrollTop = 0;
  updateBackButton();
}
// Phase 200: live search over the hub rows — matches the label +
// subtitle only; a group with no matching row hides whole; when
// nothing matches, the empty state shows instead.
function applySettingsSearch() {
  const box = $("settings-box");
  if (!box) return;
  const q = (settingsSearchQuery || "").trim().toLowerCase();
  const empty = box.querySelector(".settings-search-empty");
  let visible = 0;
  box.querySelectorAll(".settings-group").forEach(card => {
    let groupVisible = 0;
    card.querySelectorAll(".settings-row-btn").forEach(btn => {
      const show = !q || (btn.dataset.search || "").includes(q);
      btn.hidden = !show;
      if (show) groupVisible++;
    });
    const wrap = card.parentElement;
    if (wrap) wrap.hidden = groupVisible === 0;
    visible += groupVisible;
  });
  if (empty) empty.hidden = visible !== 0;
}
// Phase 205: the detail top bar — a back pill + a large title,
// like a current social-media app's settings detail, instead of
// the bare "‹ Settings" text link. The pill keeps the exact
// "‹ Settings" label (pinned by test_phase187 + the Phase 200
// harness); the title comes from a static map, so no DOM lookup
// is needed and the section heads stay in the cards.
const SETTINGS_DETAIL_TITLES = {
  profile: "Profile", portfolio: "Portfolio",
  privacy: "Privacy", wallet: "Payout wallet",
  qr: "My QR", extras: "From your profile",
  monetization: "Monetization Criteria",
  theme: "Theme", notif: "Notifications",
  data: "Data Control", help: "Help & Support",
  about: "About", app_pin: "App PIN",
  privacy_policy: "Privacy Policy", consent: "Consent",
  terms: "Terms & Conditions" };
function openSettingsDetail(key) {
  const box = $("settings-box");
  const node = settingsDetails[key];
  if (!box || !node) return;
  settingsDetailKey = key;
  box.innerHTML = "";
  const head = document.createElement("div");
  head.className = "settings-detail-head";
  const back = document.createElement("button");
  back.className = "settings-back";
  back.type = "button";
  back.textContent = "‹ Settings";
  back.onclick = () => renderSettingsHub();
  const title = document.createElement("div");
  title.className = "settings-detail-title";
  title.textContent = SETTINGS_DETAIL_TITLES[key] || "Settings";
  head.append(back, title);
  const wrap = document.createElement("div");
  wrap.className = "settings-detail";
  wrap.appendChild(node);
  box.append(head, wrap);
  const sc = $("app-scroll");
  if (sc) sc.scrollTop = 0;
  updateBackButton();
}
async function loadSettings() {
  const box = $("settings-box");
  if (!box || !me) return;
  const seq = ++settingsLoadSeq;
  monetizationData = monetizationError = monetizationPromise = null;
  // Phase 200 (owner bug, Nov 27): the first paint is never the
  const cached = settingsCacheRead();
  if (cached) {
    settingsHubUser = { first_name: cached.name,
                        username: cached.username || null,
                        photo_file_id: cached.photo_file_id || null,
                        is_private: !!cached.is_private };
    settingsPortfolio = { enabled: !!cached.portfolioEnabled };
    settingsPinSet = cached.pinSet === undefined ? null : !!cached.pinSet;
    settingsNotifSummary = cached.notifSummary || null;
    settingsWalletSummary = cached.walletNetwork || null;
    renderSettingsHub();
  } else {
    renderSettingsSkeleton();
  }
  // Hidden build container: attached (so id lookups work) but
  // never visible.
  const buildBox = document.createElement("div");
  buildBox.className = "settings-build";
  buildBox.style.display = "none";
  box.appendChild(buildBox);
  try {
    // Phase 183 (audit L13): sections render independently
    // — the profile fetch failing must not kill the whole
    // page. A failed fetch leaves u null: the Profile
    // section shows its own inline error and the other
    // sections still load.
    let u = null;
    try {
      u = await api("/users/" + me.telegram_id);
    } catch (e) {
      u = null;
    }
    if (seq !== settingsLoadSeq) return;
    // Phase 199: the hub row + detail need the portfolio state.
    try {
      settingsPortfolio = await api("/me/portfolio");
    } catch (e) {
      settingsPortfolio = null;
    }
    // Phase 210: the hub row + detail need the PIN state.
    try {
      const pinSt = await api("/me/pin/status");
      settingsPinSet = !!(pinSt && pinSt.pin_set);
    } catch (e) {
      settingsPinSet = null;
    }
    // Phase 247: the Consent page needs the recorded tick.
    try {
      const cst = await api("/me/consent");
      settingsConsentAt = (cst && cst.consent_at) || null;
    } catch (e) {
      settingsConsentAt = null;
    }
    if (seq !== settingsLoadSeq) return;
    // Phase 187: sections register under hub keys; a row tap
    // moves the node into the detail view (listeners/state keep).
    // Phase 247: legal pages from the owner-approved Dec 3 drafts.
const LEGAL_DOCS = {"privacy_policy": {"updated": "15 December 2026", "sections": [["Who we are", ["Nexora Social is a social app that runs inside Telegram as a bot and a Mini App.", "• Bot: @NexoraSocial_bot", "• App: https://nexora-xfg0.onrender.com", "Nexora Social is run by an individual, not a registered company. There is no company address and no email address for the service. If you need to reach the admin, send a message to Nexora Social (the official account) inside the app — Settings → Help & Support explains how."]], ["What we collect", []], ["From Telegram when you open the app", ["When you log in with Telegram, Telegram gives us your Telegram ID, your first name, your username (if you have one) and your language. That is how we know who you are. We do not get your phone number from Telegram, and we never ask you for it."]], ["What you add yourself", ["• Your bio, profile photo and cover photo.", "• Your posts, photos, videos, stories, polls, comments and replies.", "• Your direct messages — text, photos and voice notes (voice notes are limited to 120 seconds and 5 MB).", "• Your follows, follow requests, saved posts and collections, albums and portfolio items.", "• Your habits, your skills (what you can teach or want to learn), and your game scores.", "• Your blood group, only if you choose to register as a blood donor, and any blood request you post (blood group, hospital, city, number of units, a note, and any contact details you choose to type in).", "• Your payout wallet address and network (TON, Gram or USDT), only if you save a wallet for payouts."]], ["Location — only if you turn it on", ["Location sharing is off by default. If you turn it on, we store your latitude and longitude. Turning it off deletes them straight away. We only show you to other members while your location is fresh (less than 10 minutes old), and only within 500 metres. People you follow back see your exact spot; everyone else sees a spot shifted by a fixed 50–100 metres, so your exact position is never shown to strangers. Blood donor cards never include coordinates — they show a distance in kilometres, and only when both you and the donor share location."]], ["What we record automatically", ["• When you were last seen, and how long the app was open each day (a heartbeat every 30 seconds while the app is open).", "• Your country, worked out once from your IP address through ipapi.co — only the country name is kept, never the IP itself. Your device timezone is also stored so daily tasks reset at your midnight.", "• Views: who viewed your profile (you can see your viewers on your own profile), and views of posts and stories.", "• Points you earn and spend (posting, check-ins, referrals, daily tasks).", "• If an upload fails, a diagnostic note (file name, size, type and the error) so the admin can fix upload problems.", "• Security, such as failed logins and rejected uploads. This log keeps at most 1,000 entries; older ones are deleted."]], ["What we do with it", ["We use your data only to run Nexora Social: to show your profile and posts, to deliver your messages, to run Nearby, blood donors, skill matching, habits, games, points and payouts, and to keep the service safe. We do not use your data for advertising, and we do not sell it or share it with data brokers."]], ["What we do NOT collect", ["• We do not collect your phone number, your home address, or your precise location unless you turn location sharing on.", "• We do not run ads. No ad provider is live, and no ad network receives your data.", "• We do not use third-party analytics or advertising trackers. The activity records above are our own, kept only to run the app."]], ["Who can see what", ["• Public posts can be seen by anyone using the app.", "• Private accounts: if you make your account private, only your followers can see your posts. Others must send a follow request first.", "• Direct messages are private between you and the person you message.", "• Stories leave the story row after 24 hours. If you put a story in a highlight, it stays visible there until you remove it.", "• Habits are private by default. They only appear on your profile if you choose to show them.", "• Saved posts and collections are only visible to you.", "• Your wallet address is only visible to you and the admin who handles your payout.", "You can block or mute other members, and you can report posts or members that break the rules."]], ["Photo and video checks", ["Videos, stories and photos sent in direct messages are checked by an automated system (Google Gemini) before they appear, when the checker is switched on. Videos are checked using three frames. Anything showing adult or sexual content, or graphic blood and violence, is rejected. Feed photos and official Design posts are not checked automatically — report anything that breaks the rules and the admin will remove it.", "Voice notes are not checked automatically, because the checker cannot hear audio. If a voice note breaks the rules, report it or block the sender.", "Messages you send to Nexa, the in-app assistant, are also processed by Google Gemini so Nexa can answer you."]], ["Third parties", ["Your data passes through a small number of services that help run Nexora Social:", "• Telegram — login, messages, and hosting of the photos and videos you upload. Telegram handles your Telegram account data under Telegram's own privacy policy.", "• Render — where the app is hosted.", "• OpenStreetMap — the map tiles and walking routes in Nearby. They receive map requests, not your name or account details.", "• Mapillary — Street View photos in Nearby.", "• ipapi.co — a one-time lookup of your IP address to work out your country; only the country name is kept.", "• Google Gemini — the photo and video checks described above, and Nexa's answers.", "These are the services your data passes through. We do not sell your data."]], ["How long we keep it", ["• Stories leave the story row after 24 hours. They stay in your account (and in any highlight you added them to) until you delete them or delete your account.", "• Everything else stays until you delete it. Posts, comments, messages and your profile remain until you remove them or delete your account.", "• Security log entries are deleted once the log passes 1,000 entries."]], ["Your choices", ["• Download your data: Settings → Data Control → Download. You get a file with your profile, posts, comments, points history and follow lists. You can also have the file sent to you through the bot chat.", "• Delete your account: Settings → Data Control → Delete account. Type DELETE to confirm. This permanently deletes your profile, posts, comments, likes, follows, messages, stories, points and referrals from our live database. The official Nexora Social account cannot be deleted.", "• Stop sharing location: turn location sharing off. Your saved location is deleted immediately.", "• Make your account private: Settings → Privacy.", "• Block, mute or report any member or post from inside the app."]], ["Security", ["We protect your data with the measures the app actually uses:", "• Login is checked against Telegram on every request, and a login is valid for at most one hour before you must log in again.", "• Photos and videos can only be opened with a short-lived token (one hour) that belongs to you and only works for things you are allowed to see.", "• Admin actions need a second step (a time-based code from the admin's own device).", "• An encrypted backup is sent to the admin once a day.", "• The app limits how often each action can be repeated, to slow down abuse.", "No system is perfect. If you think your account has been misused, tell the admin through the official Nexora Social account as soon as you can."]], ["Changes to this policy", ["If this policy changes, we will update the date at the top and show the new version in the app. If you keep using Nexora Social after a change, you accept the new version."]], ["Contact", ["There is no email address for Nexora Social. To ask about your data, report a problem, or request help, send a message to Nexora Social (the official account) inside the app — see Settings → Help & Support."]]]}, "consent": {"updated": null, "sections": [[null, ["Short agreement shown when you first use Nexora Social. By tapping \"I agree\" you accept it.", "Welcome to Nexora Social. Before you start, please read this short agreement. It is written in plain language."]], ["What you agree to", ["Your Telegram account. Nexora Social logs you in with Telegram. We receive your Telegram ID, your first name, your username and your language, and we store them so your profile, posts and messages work. We do not receive your phone number.", "What you post is public by default. Posts, photos, videos and stories you share can be seen by other members. If you make your account private, only your followers can see your posts. Direct messages stay private between you and the person you message.", "Videos, stories and direct-message photos are checked by an automated system (Google Gemini) for adult or graphic content when the checker is on, and anything that fails is not posted. Feed photos are not checked automatically — report anything that breaks the rules. Voice notes are not checked automatically — if one breaks the rules, report it or block the sender.", "Location is your choice. We only use your location if you turn location sharing on. You can turn it off at any time, and your saved location is deleted straight away. People you follow back see your exact spot; everyone else sees a spot shifted by 50–100 metres.", "Points and payouts. You earn points for posting, checking in and inviting others. Points have no cash value on their own. You can ask for a payout in crypto (TON, Gram or USDT) only after you meet all six monetisation targets, and only the admin can approve it. The admin decides the amount.", "The rules. You will follow the Terms & Conditions: no illegal or harmful content, no spam, no pretending to be someone else, and no harassing other members. If you break the rules, the admin can remove your content or suspend your account.", "Your data, your control. You can download a copy of your data and delete your account at any time from Settings → Data Control. Deleting your account permanently removes it from our live database.", "Please read the full Privacy Policy and Terms & Conditions in Settings before you continue. If you do not agree, do not use Nexora Social."]]]}, "terms": {"updated": "15 December 2026", "sections": [["1. What Nexora Social is", ["Nexora Social is a social app that runs inside Telegram as a bot (@NexoraSocial_bot) and a Mini App (https://nexora-xfg0.onrender.com). It is run by an individual, not a registered company. If you need to reach the admin, send a message to Nexora Social (the official account) inside the app — see Settings → Help & Support.", "By using Nexora Social you accept these terms and the Privacy Policy. If you do not accept them, do not use the app."]], ["2. Your account", ["• You log in with your Telegram account. You are responsible for keeping your Telegram account safe.", "• You may only use your own account. You may not use someone else's account, and you may not create accounts to pretend to be someone else.", "• You can protect your account with an app PIN in Settings. If you forget it, you will need to verify yourself with a fresh Telegram login.", "• We can suspend or delete your account if you break these terms. If your account is suspended, you will see a message saying so when you try to open the app.", "• The official Nexora Social account cannot be deleted or suspended."]], ["3. What you post", ["• You own what you post. By posting it on Nexora Social, you give us permission to show it to other members as the service needs — in feeds, search results, profiles, and anywhere else the app displays posts. You can delete your posts at any time, and they will stop being shown.", "• You are responsible for what you post. Do not post anything you do not have the right to share.", "• Your posts, photos and videos may be checked automatically before they appear (see the Privacy Policy). Anything showing adult or graphic content is rejected."]], ["4. Acceptable use", ["You must not:", "• Post or send anything illegal, or anything that encourages illegal activity.", "• Post or send adult or sexual content, graphic blood or violence, or anything that harasses, threatens or bullies another member.", "• Pretend to be another person, a company, or Nexora Social itself.", "• Send spam, or send the same message to many people who did not ask for it.", "• Try to break, overload or misuse the app, or try to access other members' private data.", "• Use the app to advertise or sell things that are illegal, or to run scams.", "We may remove any content that breaks these rules, without warning, and we may suspend or delete the account that posted it."]], ["5. Reports, blocks and moderation", ["• You can report any post or member, and you can block or mute any member, from inside the app.", "• The admin reviews reports and decides what happens. The admin can remove content, suspend accounts, and refuse payouts.", "• If you think a decision was wrong, message the official Nexora Social account and explain."]], ["6. Points and payouts", ["• You earn points for posting, checking in, inviting others, and completing daily tasks. The app shows how many points each action earns.", "• Points have no cash value. They are not money, and you cannot sell, transfer or exchange them except through a payout approved by the admin.", "• To ask for a payout you must meet all six monetisation targets: 500 followers, 12 qualified referrals (people you invited who have posted), 25 published posts, an account at least 14 days old, 5,000 lifetime points, and a 30-day unbroken check-in streak. You can see your progress in Settings → Monetization Criteria.", "• Payouts are paid in crypto (TON, Gram or USDT) to the wallet address you saved. The admin decides the amount and the currency when approving your request. There is no fixed exchange rate.", "• If your payout request is rejected, your points are not spent and you can ask again. If it is approved, the points are deducted.", "• We can change how points are earned or what the targets are. If we do, the app will show the new values."]], ["6A. Paid features, ticks and challenges", ["• Services (testing, bug hunting, feedback, promotion) are paid upfront in Telegram Stars or TON, at the price shown before you pay. The admin approves or rejects each request. There is no automatic refund in the app — if your paid request is rejected, message the official account and the admin will sort it out with you.", "• A blue tick can be earned permanently (1,000 followers, or the admin approving your application) or granted for a limited time, including as a Weekly Challenge or 90-Day Challenge prize. A timed tick ends by itself when its time runs out; an earned tick does not expire.", "• Weekly Challenge prizes are blue ticks only. The 90-Day Challenge gift is a 3-month blue tick while rewarded ads are not live; no money is promised or paid for check-ins until an ad provider is live and the app says so.", "• Stars tips go to the bot balance, not directly to the creator. Creators are paid through the crypto payout flow in section 6.", "• Prices and prizes can change. The price or prize shown when you pay or complete a challenge is the one that applies."]], ["7. Your data", ["• The Privacy Policy explains what we collect, how we use it, and how you can download or delete it.", "• You can download a copy of your data and delete your account at any time from Settings → Data Control. Deleting your account permanently removes it from our live database."]], ["8. The service as it is", ["• Nexora Social is provided \"as it is\". We work to keep it running, but we do not promise it will always be available, free of errors, or free of interruptions. The app runs on a free hosting plan, so it can be slow to start after being idle.", "• We can change, pause or stop any feature at any time, including points, games, Nearby and Nexa.", "• We are not responsible for what other members post, for messages other members send you, or for any loss caused by your use of the app, as far as the law allows.", "• If a feature depends on another service (for example Telegram, or the map provider), and that service stops working, the feature will stop working too. That is outside our control."]], ["9. Changes to these terms", ["If these terms change, we will update the date at the top and show the new version in the app. If you keep using Nexora Social after a change, you accept the new version."]], ["10. Contact", ["There is no email address for Nexora Social. To ask a question, report a problem, or appeal a decision, send a message to Nexora Social (the official account) inside the app — see Settings → Help & Support."]]]}};
    function buildLegalDoc(key) {
      const doc = LEGAL_DOCS[key];
      const card = document.createElement("div");
      card.className = "card settings-sec";
      if (doc.updated) {
        const upd = document.createElement("p");
        upd.className = "hint";
        upd.textContent = "Last updated: " + doc.updated;
        card.appendChild(upd);
      }
      (doc.sections || []).forEach(([h, paras]) => {
        if (h) {
          const hEl = document.createElement("b");
          hEl.className = "settings-faq-q";
          hEl.textContent = h;
          card.appendChild(hEl);
        }
        paras.forEach((txt) => {
          const p = document.createElement("p");
          p.className = "hint settings-faq-a";
          p.textContent = txt;
          card.appendChild(p);
        });
      });
      return card;
    }
    function buildConsentDoc() {
      const card = buildLegalDoc("consent");
      const state = document.createElement("p");
      state.className = "hint";
      state.id = "settings-consent-state";
      const btn = document.createElement("button");
      btn.className = "wide";
      btn.type = "button";
      btn.id = "settings-consent-agree";
      btn.innerHTML = icon("check")
        + " I agree to the Privacy Policy and the Terms & Conditions";
      const fmtConsentDate = (iso) => {
        try {
          return new Date(iso).toLocaleDateString(undefined,
            { day: "numeric", month: "long", year: "numeric" });
        } catch (e) { return iso; }
      };
      const syncConsent = () => {
        state.textContent = settingsConsentAt
          ? "Agreed on " + fmtConsentDate(settingsConsentAt) + "."
          : "You have not agreed yet.";
      };
      btn.onclick = async () => {
        btn.disabled = true;
        try {
          const r = await api("/me/consent", { method: "POST" });
          settingsConsentAt = (r && r.consent_at) || null;
          syncConsent();
        } catch (e) {
          state.textContent = "Could not record your agreement"
            + " — tap to retry.";
        } finally { btn.disabled = false; }
      };
      syncConsent();
      card.append(state, btn);
      return card;
    }
    const details = {};
    const reg = (key, node) => { details[key] = node; return node; };
    const sec = (title) => {
      const s = document.createElement("div");
      s.className = "card settings-sec";
      const h = document.createElement("b");
      h.className = "settings-head";
      h.textContent = title;
      s.appendChild(h);
      buildBox.appendChild(s);
      return s;
    };
    // 1. Profile — the same name/bio save as the profile edit
    // form, plus the same photo/cover pickers (the pickers live
    // in the profile view; after a photo change the app shows
    // your profile, as it does from Me today).
    const prof = reg("profile", sec("Profile"));
    const nameIn = document.createElement("input");
    nameIn.type = "text";
    nameIn.maxLength = 128;
    nameIn.placeholder = "Your name";
    nameIn.value = u ? u.first_name || "" : "";
    if (u && u.name_locked_days > 0) nameIn.disabled = true;
    const bioIn = document.createElement("textarea");
    bioIn.rows = 3;
    bioIn.maxLength = 500;
    bioIn.placeholder = "Write something about yourself…";
    bioIn.value = u ? u.bio || "" : "";
    const saveBtn = document.createElement("button");
    saveBtn.className = "wide";
    saveBtn.textContent = "Save profile";
    saveBtn.onclick = async () => {
      try {
        const r = await api("/me/profile", { method: "POST",
          body: JSON.stringify({ first_name: nameIn.value,
                                 bio: bioIn.value }) });
        if (me) me.first_name = r.first_name;
        setStatus("Profile updated.");
      } catch (e) { setStatus("Could not save the profile."); }
    };
    prof.append(nameIn, bioIn, saveBtn);
    if (!u) {
      const err = document.createElement("p");
      err.className = "hint";
      err.textContent = "Could not load your profile — your name "
        + "and bio are unavailable right now, but the rest of "
        + "Settings still works.";
      prof.appendChild(err);
    }
    if (u && u.name_locked_days > 0) {
      const note = document.createElement("div");
      note.className = "hint";
      note.textContent = "Name can be changed once every 60 days — available again in " + u.name_locked_days + " day" + (u.name_locked_days === 1 ? "" : "s") + ". Your bio can still be edited anytime.";
      prof.appendChild(note);
    }
    // Phase 55 (owner): no wide Change-photo/cover buttons anywhere
    // — the camera badges ON the photo and cover do that job. So
    // Settings links to the profile instead of duplicating them.
    const photoHint = document.createElement("p");
    photoHint.className = "hint";
    photoHint.textContent = "To change your photo or cover, tap the camera badge on your photo or cover on your profile.";
    const photoBtn = document.createElement("button");
    photoBtn.className = "btn";
    photoBtn.id = "settings-open-profile";
    photoBtn.innerHTML = icon("user") + " Open my profile";
    photoBtn.onclick = () => openProfile(me.telegram_id);
    prof.append(photoHint, photoBtn);
    // Phase 151: blood donor opt-in — group picker + toggle.
    // The group is shown to others ONLY while opted in.
    const bloodHead = document.createElement("div");
    bloodHead.className = "settings-sub";
    bloodHead.textContent = "🩸 Blood donor";
    const bloodSel = document.createElement("select");
    bloodSel.id = "settings-blood-group";
    const noGroup = document.createElement("option");
    noGroup.value = "";
    noGroup.textContent = "No blood group set";
    bloodSel.appendChild(noGroup);
    BLOOD_GROUPS.forEach(g => {
      const o = document.createElement("option");
      o.value = g;
      o.textContent = g;
      bloodSel.appendChild(o);
    });
    bloodSel.value = u ? u.blood_group || "" : "";
    const bloodRow = document.createElement("label");
    bloodRow.className = "privacy-row";
    const bloodChk = document.createElement("input");
    bloodChk.type = "checkbox";
    bloodChk.checked = !!(u && u.blood_donor);
    const bloodTx = document.createElement("span");
    bloodTx.textContent = "I want to donate blood — show me as a donor of this group.";
    bloodRow.append(bloodChk, bloodTx);
    const bloodSave = document.createElement("button");
    bloodSave.className = "btn";
    bloodSave.id = "settings-blood-save";
    bloodSave.textContent = "Save blood donor status";
    bloodSave.onclick = async () => {
      try {
        const r = await api("/me/blood-group", { method: "POST",
          body: JSON.stringify({ blood_group: bloodSel.value || null,
                                 is_donor: bloodChk.checked }) });
        setStatus(r.blood_donor ? "You are now listed as a 🩸 " + r.blood_group + " donor." : "Blood donor status cleared.");
      } catch (e) { setStatus("Could not save blood donor status."); }
    };
    const bloodHint = document.createElement("p");
    bloodHint.className = "hint";
    bloodHint.textContent = "Your blood group is shown only while you opt in as a donor. Contact happens only by DM — no phone number is ever shown.";
    prof.append(bloodHead, bloodSel, bloodRow, bloodSave, bloodHint);
    // Phase 158: Skill Swap — list what you teach / want to learn.
    // No money, no scheduling: the swap is arranged in a DM after
    // someone taps Connect on your card. Removing all skills
    // removes you from the directory.
    const skillHead = document.createElement("div");
    skillHead.className = "settings-sub";
    skillHead.textContent = "🤝 My skills";
    const skillName = document.createElement("input");
    skillName.id = "settings-skill-name";
    skillName.type = "text";
    skillName.maxLength = 80;
    skillName.placeholder = "Skill — e.g. English, Guitar, Coding";
    const skillKind = document.createElement("select");
    skillKind.id = "settings-skill-kind";
    ["teach", "learn"].forEach(k => {
      const o = document.createElement("option");
      o.value = k;
      o.textContent = k === "teach" ? "I can teach this" : "I want to learn this";
      skillKind.appendChild(o);
    });
    const skillNote = document.createElement("input");
    skillNote.id = "settings-skill-note";
    skillNote.type = "text";
    skillNote.maxLength = 200;
    skillNote.placeholder = "Note (optional) — e.g. weekends, beginner level";
    const skillAdd = document.createElement("button");
    skillAdd.className = "btn";
    skillAdd.id = "settings-skill-add";
    skillAdd.textContent = "Add skill";
    skillAdd.onclick = async () => {
      try {
        await api("/me/skills", { method: "POST",
          body: JSON.stringify({ skill: skillName.value,
                                 kind: skillKind.value,
                                 note: skillNote.value }) });
        skillName.value = "";
        skillNote.value = "";
        setStatus("Skill added — you now appear in the Skills directory.");
        loadMySkills();
      } catch (e) { setStatus("Could not add the skill."); }
    };
    const skillList = document.createElement("div");
    skillList.id = "settings-skill-list";
    const skillHint = document.createElement("p");
    skillHint.className = "hint";
    skillHint.textContent = "Teach what you know, learn what you don't — no money, just time. Your skills show on your profile and in the Skills directory.";
    prof.append(skillHead, skillName, skillKind, skillNote, skillAdd, skillList, skillHint);
    loadMySkills();
    // Phase 199: Portfolio — the toggle lives here (Settings is
    // where the owner asked for it); the editor itself opens
    // from the profile page.
    const pfSec = reg("portfolio", sec("Portfolio"));
    const pfRow = document.createElement("label");
    pfRow.className = "privacy-row";
    const pfChk = document.createElement("input");
    pfChk.type = "checkbox";
    pfChk.checked = !!(settingsPortfolio && settingsPortfolio.enabled);
    const pfTx = document.createElement("span");
    pfTx.textContent = "Show my portfolio — Profile/Portfolio dropdown appears on my profile.";
    pfRow.append(pfChk, pfTx);
    pfSec.appendChild(pfRow);
    pfChk.onchange = async () => {
      try {
        const cur = settingsPortfolio || {};
        const r = await api("/me/portfolio", { method: "POST",
          body: JSON.stringify({ about: cur.about || "",
                                 role: cur.role || "",
                                 cover_file_id: cur.cover_file_id || null,
                                 enabled: pfChk.checked }) });
        settingsPortfolio = r;
        settingsCacheWrite();
        setStatus(pfChk.checked ? "Portfolio is now visible on your profile." : "Portfolio hidden.");
      } catch (e) {
        pfChk.checked = !!(settingsPortfolio && settingsPortfolio.enabled);
        setStatus("Could not change the portfolio setting.");
      }
    };
    const pfHint = document.createElement("p");
    pfHint.className = "hint";
    pfHint.textContent = "Your portfolio shows a full-screen cover photo, your role, an About text and your work samples. Add samples fresh from your phone gallery.";
    pfSec.appendChild(pfHint);
    const pfEdit = document.createElement("button");
    pfEdit.className = "wide";
    pfEdit.innerHTML = icon("edit") + " Edit portfolio";
    pfEdit.onclick = async () => {
      await openProfile(me.telegram_id);
      await renderPortfolioTab(me.telegram_id);
      openPortfolioEditor();
    };
    pfSec.appendChild(pfEdit);
    // 2. Theme — the same picker as Me (themeCard is reused).
    const themeNode = reg("theme", themeCard());
    buildBox.appendChild(themeNode);
    // 3. Privacy — the same toggle as the profile edit form,
    // plus the blocked list with Unblock (GET /me/blocked,
    // POST /users/{id}/block toggles the block off).
    const priv = reg("privacy", sec("Privacy"));
    const privRow = document.createElement("label");
    privRow.className = "privacy-row";
    const privChk = document.createElement("input");
    privChk.type = "checkbox";
    privChk.checked = !!(u && u.is_private);
    const privTx = document.createElement("span");
    privTx.textContent = "Private account — only approved followers will see your posts.";
    privRow.append(privChk, privTx);
    privChk.onchange = async () => {
      try {
        const r = await api("/me/privacy", { method: "POST",
          body: JSON.stringify({ is_private: privChk.checked }) });
        if (u) u.is_private = r.is_private;
        settingsCacheWrite();
        setStatus(r.is_private ? "Your account is now private" : "Your account is now public.");
      } catch (e) {
        privChk.checked = !!(u && u.is_private);
        setStatus("Could not change privacy.");
      }
    };
    priv.appendChild(privRow);
    const blkHead = document.createElement("div");
    blkHead.className = "settings-sub";
    blkHead.textContent = "Blocked members";
    priv.appendChild(blkHead);
    const blkBox = document.createElement("div");
    blkBox.className = "settings-blocked";
    priv.appendChild(blkBox);
    const loadBlocked = async () => {
      blkBox.innerHTML = "Loading…";
      try {
        const d = await api("/me/blocked");
        blkBox.innerHTML = "";
        if (!d.blocked.length) {
          blkBox.textContent = "Nobody blocked.";
          return;
        }
        d.blocked.forEach(b => {
          const row = document.createElement("div");
          row.className = "settings-blocked-row";
          const nm = document.createElement("span");
          nm.textContent = (b.first_name || "?") + (b.username ? " (@" + b.username + ")" : "");
          const un = document.createElement("button");
          un.textContent = "Unblock";
          un.onclick = async () => {
            try {
              await api("/users/" + b.telegram_id + "/block", { method: "POST" });
              setStatus("Member unblocked.");
              loadBlocked();
            } catch (e) { setStatus("Could not unblock."); }
          };
          row.append(nm, un);
          blkBox.appendChild(row);
        });
      } catch (e) { blkBox.textContent = "Could not load blocked members."; }
    };
    loadBlocked();
    // Phase 174: Muted members — same list shape as blocked,
    // Unmute toggles the mute off (POST /users/{id}/mute).
    const mutHead = document.createElement("div");
    mutHead.className = "settings-sub";
    mutHead.textContent = "Muted members";
    priv.appendChild(mutHead);
    const mutBox = document.createElement("div");
    mutBox.className = "settings-blocked";
    priv.appendChild(mutBox);
    const loadMuted = async () => {
      mutBox.innerHTML = "Loading…";
      try {
        const d = await api("/me/muted");
        mutBox.innerHTML = "";
        if (!d.muted.length) {
          mutBox.textContent = "Nobody muted.";
          return;
        }
        d.muted.forEach(b => {
          const row = document.createElement("div");
          row.className = "settings-blocked-row";
          const nm = document.createElement("span");
          nm.textContent = (b.first_name || "?") +
            (b.username ? " (@" + b.username + ")" : "");
          const un = document.createElement("button");
          un.textContent = "Unmute";
          un.onclick = async () => {
            try {
              await api("/users/" + b.telegram_id + "/mute",
                        { method: "POST" });
              setStatus("Member unmuted.");
              loadMuted();
            } catch (e) { setStatus("Could not unmute."); }
          };
          row.append(nm, un);
          mutBox.appendChild(row);
        });
      } catch (e) { mutBox.textContent = "Could not load muted members."; }
    };
    loadMuted();
    // 4. Notifications — per-type toggles, all ON by default.
    // Every change posts the full prefs object, so toggling one
    // type never resets the others.
    const notif = reg("notif", sec("Notifications"));
    const notifHint = document.createElement("p");
    notifHint.className = "hint";
    notifHint.textContent = "Turn off a type to stop getting those notifications — in the app and from the bot. Everything is on until you change it.";
    notif.appendChild(notifHint);
    const notifBox = document.createElement("div");
    notif.appendChild(notifBox);
    try {
      const d = await api("/me/notification-prefs");
      const prefs = d.prefs || {};
      // Phase 200: the hub row shows the current state.
      const offCount = NOTIF_PREF_META.filter(([key]) => prefs[key] === false).length;
      settingsNotifSummary = offCount === 0 ? "All on"
        : (offCount === NOTIF_PREF_META.length ? "All off" : offCount + " off");
      NOTIF_PREF_META.forEach(([key, label, desc]) => {
        const row = document.createElement("label");
        row.className = "privacy-row notif-row";
        row.id = "notif-row-" + key;
        const chk = document.createElement("input");
        chk.type = "checkbox";
        chk.checked = prefs[key] !== false;
        // Phase 205: label + description as two lines (like a
        // modern settings row) instead of one "Label — desc" line.
        const tx = document.createElement("div");
        tx.className = "settings-notif-tx";
        const lb = document.createElement("span");
        lb.className = "settings-notif-label";
        lb.textContent = label;
        const ds = document.createElement("span");
        ds.className = "settings-notif-desc";
        ds.textContent = desc;
        tx.append(lb, ds);
        row.append(chk, tx);
        chk.onchange = async () => {
          prefs[key] = chk.checked;
          try {
            await api("/me/notification-prefs", { method: "POST",
              body: JSON.stringify(prefs) });
            setStatus(chk.checked ? label + " notifications on." : label + " notifications off.");
          } catch (e) {
            chk.checked = !chk.checked;
            prefs[key] = chk.checked;
            setStatus("Could not save notification settings.");
          }
        };
        notifBox.appendChild(row);
      });
    } catch (e) {
      notifBox.textContent = "Could not load notification settings.";
    }
    // 5. Data Control — the same card as Me (dataCard is reused).
    // Phase 187: Data Control and the After Rain card share one
    // detail — Phase 144 (owner): the After Rain toggle sat under
    // Data Control in Me, so it sits under it here too.
    const dataWrap = document.createElement("div");
    dataWrap.className = "settings-detail-body";
    dataWrap.append(dataCard(), rainCard());
    buildBox.appendChild(reg("data", dataWrap));
    // 6. Payout wallet — the same /me/wallet save as the
    const pinSec = reg("app_pin", sec("App PIN"));
    const pinState = document.createElement("p");
    pinState.className = "hint";
    pinState.id = "settings-pin-state";
    pinState.textContent = settingsPinSet
      ? "App PIN is On — the app asks for your 4-digit PIN every time it opens."
      : "App PIN is Off — set a 4-digit PIN and the app will ask for it every time it opens.";
    const pinSetBtn = document.createElement("button");
    pinSetBtn.className = "btn";
    pinSetBtn.id = "settings-pin-set";
    pinSetBtn.textContent = settingsPinSet ? "Change PIN" : "Set PIN";
    pinSetBtn.onclick = () => showPinLock(settingsPinSet ? "change" : "set");
    const pinRemoveBtn = document.createElement("button");
    pinRemoveBtn.className = "btn";
    pinRemoveBtn.id = "settings-pin-remove";
    pinRemoveBtn.textContent = "Remove PIN";
    pinRemoveBtn.hidden = !settingsPinSet;
    pinRemoveBtn.onclick = () => showPinLock("remove");
    const pinHint = document.createElement("p");
    pinHint.className = "hint";
    pinHint.textContent = "Your PIN is stored as a hash on the server, never as plain digits. If you forget it, tap Forgot PIN on the lock screen — your Telegram identity verifies you, so you are never locked out.";
    pinSec.append(pinState, pinSetBtn, pinRemoveBtn, pinHint);
    const wal = reg("wallet", sec("Payout wallet"));
    const walHint = document.createElement("p");
    walHint.className = "hint";
    walHint.textContent = "The wallet your crypto payouts go to. Payout requests live in Monetization Criteria in Settings.";
    wal.appendChild(walHint);
    try {
      const w = await api("/me/wallet");
      // Phase 200: the hub row shows the current network.
      settingsWalletSummary = w.wallet_network || null;
      const netSel = document.createElement("select");
      netSel.id = "settings-wallet-network";
      ["TON", "Gram", "USDT"].forEach(n => {
        const o = document.createElement("option");
        o.value = n;
        o.textContent = n;
        netSel.appendChild(o);
      });
      if (w.wallet_network) netSel.value = w.wallet_network;
      const addr = document.createElement("input");
      addr.id = "settings-wallet-address";
      addr.type = "text";
      addr.maxLength = 256;
      addr.placeholder = "Your wallet address";
      addr.value = w.wallet_address || "";
      const walSave = document.createElement("button");
      walSave.className = "wide";
      walSave.id = "settings-wallet-save";
      walSave.textContent = "Save wallet";
      walSave.onclick = async () => {
        try {
          await api("/me/wallet", { method: "POST",
            body: JSON.stringify({ network: netSel.value,
                                   address: addr.value.trim() }) });
          setStatus("Wallet saved.");
        } catch (e) { setStatus("Could not save the wallet."); }
      };
      wal.append(netSel, addr, walSave);
    } catch (e) {
      const err = document.createElement("p");
      err.className = "hint";
      err.textContent = "Could not load the payout wallet.";
      wal.appendChild(err);
    }
    // Phase 245: Monetization Criteria detail — full card +
    // error + retry. Payout box lives here (fixed ids: once).
    const monSec = reg("monetization", sec("Monetization Criteria"));
    const monBody = document.createElement("div");
    monSec.appendChild(monBody);
    const paintMonDetail = async (force) => {
      monBody.innerHTML = "";
      try {
        const mon = await loadMonetization(force);
        monBody.appendChild(renderMonetizationCard(mon));
        const done = mon.checks.filter(c => c.done).length;
        settingsMonetizationSummary = done + " of " + mon.checks.length;
      } catch (e) {
        const err = mkEl("p", "hint",
          "Couldn't load monetization — tap to retry.");
        const retry = mkEl("button", "wide", "↻ Retry");
        retry.type = "button";
        retry.onclick = () => paintMonDetail(true);
        monBody.append(err, retry);
        settingsMonetizationSummary = "Couldn't load";
      }
    };
    await paintMonDetail(false);
    // 7. Everything that used to live on Me — points, tips,
    //    insights, level, referrals, saved, shared, drafts,
    //    scheduled, follow requests, hashtags, monetization
    //    and verification — same cards, same buttons, now here.
    const more = reg("extras", sec("From your profile"));
    const moreHint = document.createElement("p");
    moreHint.className = "hint";
    moreHint.textContent = "Everything that used to live on your profile — same cards, same buttons, now gathered here.";
    more.appendChild(moreHint);
    try {
      more.appendChild(await myExtras());
    } catch (e) {
      const err = document.createElement("p");
      err.className = "hint";
      err.textContent = "Could not load the rest of your profile cards.";
      more.appendChild(err);
    }
    buildBox.appendChild(more);
    // 8. My QR — rendered inline (same loader as the QR view).
    const qrSec = reg("qr", sec("My QR"));
    const qrBox = document.createElement("div");
    qrBox.id = "settings-qr-box";
    qrSec.appendChild(qrBox);
    buildBox.appendChild(qrSec);
    try {
      await loadMyQrInto("settings-qr-box");
    } catch (e) {
      const err = document.createElement("p");
      err.className = "hint";
      err.textContent = "Could not load your QR code.";
      qrSec.appendChild(err);
    }
    if (seq !== settingsLoadSeq) return;
    // Phase 187: every section built — hand the nodes to the hub
    // and show the hub (profile card + ACCOUNT / PREFERENCES /
    // SUPPORT groups). The About detail is built here too: it is
    // information only (app name + live build version), not a
    // setting.
    const aboutSec = document.createElement("div");
    aboutSec.className = "card settings-sec";
    const aboutHead = document.createElement("b");
    aboutHead.className = "settings-head";
    aboutHead.textContent = "About";
    const aboutName = document.createElement("div");
    aboutName.className = "settings-about-name";
    aboutName.textContent = "Nexora Social";
    const aboutVer = document.createElement("div");
    aboutVer.className = "hint settings-ver-pill";
    const ver = settingsVersion();
    aboutVer.textContent = ver
      ? "Version v" + ver + " (build ?v=" + ver + ")"
      : "Version unknown";
    const aboutHint = document.createElement("p");
    aboutHint.className = "hint";
    aboutHint.textContent = "Runs inside Telegram — your account is "
      + "your Telegram account.";
    aboutSec.append(aboutHead, aboutName, aboutVer, aboutHint);
    // Phase 188 (Job 2): Help & Support — FAQ with real facts only,
    const helpSec = document.createElement("div");
    helpSec.className = "card settings-sec";
    const helpHead = document.createElement("b");
    helpHead.className = "settings-head";
    helpHead.textContent = "Help & Support";
    helpSec.appendChild(helpHead);
    const helpFaq = [
      ["How do I post a photo or video?",
       "Use the composer at the top of Feed to post a photo, video or poll in the app. You can also send it to @NexoraSocial_bot in chat with a caption and it becomes a post."],
      ["How do I earn points?",
       "Every post earns 10 points. Daily tasks on the Tasks page earn more: check-in 20, follow 3 people 10, comment 5 times 5, react 6 times 10 — each once a day, tap Claim."],
      ["How do I unlock monetisation?",
       "Six targets, all shown in Settings under Monetization Criteria: 500 followers, 12 qualified referrals, 25 posts, an account 14 days old, 5000 lifetime points, and a 30-day check-in streak."],
      ["What is a qualified referral?",
       "A friend who joins from your invite link AND makes their first post. Your link is in Settings, under From your profile. A qualified referral also earns you 20 points."],
      ["How do Stars tips work?",
       "Tap Tip on a post (in the ⋮ menu on reels) to tip 10, 50, 100 or 250 Stars, or a custom amount. Stars go to the bot's balance; payouts to creators are in crypto (TON, Gram or USDT) — see Payout wallet in Settings."],
      ["How do Blood donors work?",
       "Opt in from Settings → Profile and pick your blood group. Donors are listed by group. No phone numbers are shown anywhere — you contact a donor by DM."],
      ["What is Skill Swap?",
       "List a skill you teach and one you want to learn (Settings → Profile → My skills). Matches show on the Skills page; Connect opens a DM."],
      ["Can I send voice messages?",
       "Yes, in DMs — tap the mic. A voice note can be up to 120 seconds and 5 MB."],
      ["What is Nexa?",
       "Nexa is the in-app AI assistant — open her from the side menu. The floating mascot gives tips. Nexa answers in text only — no voice messages."],
      ["How do I stay safe?",
       "Report any post from its ⋮ menu. Block or mute someone from their profile — a blocked person cannot see your posts or message you. A private account (Settings → Privacy) shows posts to followers only."],
    ];
    helpFaq.forEach(([q, a]) => {
      const qEl = document.createElement("b");
      qEl.className = "settings-faq-q";
      qEl.textContent = q;
      const aEl = document.createElement("p");
      aEl.className = "hint settings-faq-a";
      aEl.textContent = a;
      helpSec.append(qEl, aEl);
    });
    const helpAsk = document.createElement("button");
    helpAsk.className = "wide";
    helpAsk.type = "button";
    helpAsk.innerHTML = icon("message-circle") + " Ask Nexa";
    helpAsk.onclick = () => showView("assistant");
    const helpReport = document.createElement("button");
    helpReport.className = "wide";
    helpReport.type = "button";
    helpReport.innerHTML = icon("flag") + " Report a problem";
    helpReport.onclick = () => openChat(1);
    const helpHint = document.createElement("p");
    helpHint.className = "hint";
    helpHint.textContent = "Reporting a problem opens a message to Nexora Social — describe the problem and the admin will read it. To report a post, tap ⋮ on the post, then Report.";
    helpSec.append(helpAsk, helpReport, helpHint);
    // Phase 247: the three legal pages (builders above).
    details.privacy_policy = buildLegalDoc("privacy_policy");
    details.terms = buildLegalDoc("terms");
    details.consent = buildConsentDoc();
    details.help = helpSec;
    details.about = aboutSec;
    settingsDetails = details;
    settingsHubUser = u;
    if (seq !== settingsLoadSeq) return;
    renderSettingsHub();
  } catch (e) {
    if (!cached) box.textContent = "Could not load Settings.";
    else setStatus("Could not refresh Settings.");
  }
}
// ---------------------------------------------------------------- tasks ---
// Phase 124 (owner): an incomplete task card is a door, not a
// label — tap it and you land where the task is done. Claimed
// tasks go nowhere. The feed is already loaded at boot, so the
// helpers just wait briefly for the target element to exist.
function goFeedTo(selector) {
  showView("feed");
  let tries = 0;
  const tick = () => {
    const el = document.querySelector(selector);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      return;
    }
    if (++tries < 15) setTimeout(tick, 200);
  };
  tick();
}
function goFeedToFirstComment() {
  showView("feed");
  let tries = 0;
  const tick = () => {
    const btn = document.querySelector("#feed-list .post .cmt-btn");
    if (btn) {
      btn.scrollIntoView({ behavior: "smooth", block: "center" });
      btn.click();
      return;
    }
    if (++tries < 15) setTimeout(tick, 200);
  };
  tick();
}
// Phase 279: Journey Map — daily tasks as stations on a winding
const TJM_X = [28, 72, 28, 72, 28, 50];
const TJM_ROW_H = 176, TJM_H = 6 * TJM_ROW_H;
const TJM_SCENES = {
  checkin: '<svg viewBox="0 0 120 52"><circle cx="60" cy="24" r="13" fill="#F5B942"/><path d="M60 4v5M42 10l-3-4M78 10l3-4" stroke="#F5B942" stroke-width="2" stroke-linecap="round"/><path d="M6 52Q30 32 60 46T114 52Z" fill="#8FAE6B"/><path d="M38 52Q60 38 82 52Z" fill="#6E9A52"/></svg>',
  follow3: '<svg viewBox="0 0 120 52"><circle cx="90" cy="14" r="13" fill="#7CB86B"/><rect x="87" y="24" width="6" height="20" fill="#8B5E3C"/><circle cx="42" cy="16" r="6" fill="#F2C49B"/><circle cx="62" cy="16" r="6" fill="#F2C49B"/><path d="M36 44Q42 30 48 44Z" fill="#5FA8E8"/><path d="M56 44Q62 30 68 44Z" fill="#EE8FA8"/><circle cx="18" cy="44" r="3" fill="#E87A7A"/><circle cx="106" cy="44" r="3" fill="#F5B942"/></svg>',
  comment5: '<svg viewBox="0 0 120 52"><circle cx="42" cy="20" r="14" fill="#7CB86B"/><rect x="39" y="30" width="6" height="14" fill="#8B5E3C"/><rect x="70" y="4" width="42" height="17" rx="8" fill="#FFF" stroke="#D8E6F2"/><path d="M79 12h19" stroke="#3E8FD0" stroke-width="4" stroke-linecap="round" stroke-dasharray="0.1 7"/><rect x="8" y="32" width="30" height="14" rx="7" fill="#E8F3FB"/><circle cx="23" cy="39" r="2" fill="#3E8FD0"/></svg>',
  react6: '<svg viewBox="0 0 120 52"><path d="M6 52Q34 26 60 40T114 52Z" fill="#8FAE6B"/><path d="M60 34C48 24 42 14 50 10c4-2 8 1 10 5 2-4 6-7 10-5 8 4 2 14-10 24Z" fill="#E85D6B"/></svg>',
  adwatch: '<svg viewBox="0 0 120 52"><path d="M60 4 96 48H24Z" fill="#5FA8E8"/><path d="M60 4 78 48H60Z" fill="#3E8FD0"/><path d="M60 4 42 48H24Z" fill="#8ED4F7"/><path d="M52 48h16l-3-12h-10Z" fill="#2E2A33"/><rect x="14" y="38" width="16" height="10" fill="#F5B942"/><rect x="94" y="38" width="14" height="10" fill="#E87A7A"/></svg>',
};
const TJM_TROPHY = '<svg viewBox="0 0 120 52"><ellipse cx="60" cy="44" rx="46" ry="8" fill="#8FAE6B"/><path d="M46 8h28v8c0 9-6 13-14 13s-14-4-14-13Z" fill="#F5B942"/><path d="M46 10h-5c0 8 3 11 8 11M74 10h5c0 8-3 11-8 11" fill="none" stroke="#D99A1F" stroke-width="2"/><rect x="55" y="29" width="10" height="5" fill="#D99A1F"/><rect x="49" y="34" width="22" height="4" fill="#C9930A"/></svg>';
function tjmPathPts() {
  const pts = [];
  const cy = r => r * TJM_ROW_H + 26;
  for (let y = 0; y <= TJM_H; y += 12) {
    let x;
    if (y <= cy(0)) x = TJM_X[0];
    else if (y >= cy(5)) x = TJM_X[5];
    else {
      const r = Math.floor((y - cy(0)) / TJM_ROW_H);
      const f = (y - cy(r)) / TJM_ROW_H;
      const e = (1 - Math.cos(f * Math.PI)) / 2;
      x = TJM_X[r] + (TJM_X[r + 1] - TJM_X[r]) * e;
    }
    pts.push(x.toFixed(1) + "," + y);
  }
  return pts.join(" ");
}
function tjmGo(t, btn, doClaim) {
  // Phase 279: station tap = the Phase 278 card tap, verbatim
  if (t.claimed) return;
  if (t.key === "checkin" && doClaim) { doClaim(); return; }
  if (t.key === "follow3") { goFeedTo("#suggest-card"); return; }
  if (t.key === "comment5") { goFeedToFirstComment(); return; }
  if (t.key === "react6") { showView("feed"); return; }
  if (t.key === "adwatch" && !btn.disabled) showTaskAd(btn);
}
async function loadTasks() {
  loadDaily346();
  // Phase 263: also load the Weekly Challenge box below the
  // daily cards (fire-and-forget, so it never blocks them).
  loadChallenge();
  const box = $("task-list");
  box.innerHTML = "Loading…";
  try {
    const data = await api("/me/tasks");
    box.innerHTML = "";
    const done = data.tasks.filter(t => t.claimed).length;
    const pts = data.tasks.reduce((s, t) => s + (t.claimed ? t.points : 0), 0);
    const head = document.createElement("div");
    head.className = "card tjm-head";
    head.append(
      chEl("span", "tjm-head-star", "\u2B50"),
      chEl("span", "tjm-head-text",
        "Today: " + done + " of " + data.tasks.length +
        " done \u00B7 +" + pts + " pts"));
    box.appendChild(head);
    const map = document.createElement("div");
    map.className = "tjm-map";
    const line = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    line.setAttribute("class", "tjm-path-line");
    line.setAttribute("viewBox", "0 0 100 " + TJM_H);
    line.setAttribute("preserveAspectRatio", "none");
    const pl = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    pl.setAttribute("points", tjmPathPts());
    line.appendChild(pl);
    map.appendChild(line);
    const next = data.tasks.findIndex(t => !t.claimed);
    data.tasks.forEach((t, i) => {
      const row = document.createElement("div");
      row.className = "tjm-step";
      const wrap = document.createElement("div");
      wrap.className = "tjm-wrap";
      wrap.style.left = TJM_X[i] + "%";
      const scene = document.createElement("div");
      scene.className = "tjm-scene tjm-scene-" + t.key;
      scene.innerHTML = TJM_SCENES[t.key];
      wrap.appendChild(scene);
      const card = document.createElement("div");
      card.className = "task-card tjm-label";
      const top = document.createElement("div");
      top.className = "task-top";
      top.append(
        chEl("span", "task-title", t.title),
        chEl("span", "task-points", "+" + t.points + " pts"));
      if (!t.claimed) {
        const chev = document.createElement("span");
        chev.className = "task-go-chev";
        chev.textContent = "\u203A";
        top.appendChild(chev);
      }
      const bar = document.createElement("div");
      bar.className = "bar";
      const fill = document.createElement("div");
      fill.style.width = Math.round(100 * t.progress / t.target) + "%";
      bar.appendChild(fill);
      const meta = document.createElement("div");
      meta.className = "task-meta";
      const prog = document.createElement("span");
      prog.textContent = t.progress + " / " + t.target +
        (t.streak != null ? " \u00B7 \uD83D\uDD25 " + t.streak + " day streak" : "");
      const btn = document.createElement("button");
      let doClaim = null;
      if (t.claimed) {
        btn.textContent = "\u2713 Claimed";
        btn.className = "task-claim claimed btn";
        btn.disabled = true;
      } else if (t.claimable) {
        btn.textContent = "Claim";
        btn.className = "task-claim btn";
        doClaim = async () => {
          try {
            const r = await api("/me/tasks/" + t.key + "/claim", { method: "POST" });
            setStatus("+" + r.points_awarded + " points! Balance: " + r.balance);
            loadMe().catch(() => {});
            loadTasks();
          } catch (e) { setStatus("Could not claim this task."); }
        };
        btn.onclick = doClaim;
      } else if (t.key === "adwatch" && t.available === false) {
        // Phase 180 (audit H14): no ad provider is live (AdsGram
        // declined) — the task is paused, not claimable, and there
        // is no Watch button to tap. It returns with a provider.
        btn.textContent = "No ad available";
        btn.className = "task-claim btn";
        btn.disabled = true;
      } else if (t.key === "adwatch") {
        // Phase 113 (owner): the ad task is done by tapping to watch
        // an ad — a real completed show reports /ads/shown, which is
        // what unlocks the claim. No fill, no points.
        btn.textContent = "▶️ Watch ad";
        btn.className = "task-claim btn";
        btn.onclick = () => showTaskAd(btn);
      } else {
        btn.textContent = "In progress";
        // Phase 279: HEAD left this branch classless (unstyled native
        // button); the station label keeps the claim-button look.
        btn.className = "task-claim btn";
        btn.disabled = true;
      }
      meta.append(prog, btn);
      card.append(top, bar, meta);
      wrap.appendChild(card);
      if (!t.claimed) {
        wrap.classList.add("task-go");
        wrap.setAttribute("role", "button");
        wrap.tabIndex = 0;
      }
      wrap.onclick = (ev) => { if (ev.target.closest("button")) return; tjmGo(t, btn, doClaim); };
      wrap.onkeydown = (ev) => {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); tjmGo(t, btn, doClaim); }
      };
      row.appendChild(wrap);
      if (i === next) {
        const m = document.createElement("div");
        m.className = "tjm-mascot-spot";
        m.style.left = (100 - TJM_X[i]) + "%";
        const mm = document.createElement("span");
        mm.className = "c90-mascot";
        mm.append(
          chEl("span", "mf-eye mf-eye-l"),
          chEl("span", "mf-eye mf-eye-r"),
          chEl("span", "mf-smile"));
        m.appendChild(mm);
        row.appendChild(m);
      }
      map.appendChild(row);
    });
    const trow = document.createElement("div");
    trow.className = "tjm-step";
    const twrap = document.createElement("div");
    twrap.className = "tjm-wrap tjm-trophy-wrap";
    twrap.style.left = "50%";
    const tb = document.createElement("button");
    tb.type = "button";
    tb.className = "tjm-trophy";
    tb.setAttribute("aria-label", "Weekly Challenge \u2014 open details");
    tb.innerHTML = TJM_TROPHY + '<span class="tjm-trophy-label">Weekly Challenge</span>';
    tb.onclick = () => {
      const cb = $("challenge-box");
      if (cb && typeof cb.scrollIntoView === "function")
        cb.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    twrap.appendChild(tb);
    if (next === -1) {
      const m = document.createElement("div");
      m.className = "tjm-mascot-spot";
      m.style.left = "88%";
      const mm = document.createElement("span");
      mm.className = "c90-mascot";
      mm.append(
        chEl("span", "mf-eye mf-eye-l"),
        chEl("span", "mf-eye mf-eye-r"),
        chEl("span", "mf-smile"));
      m.appendChild(mm);
      trow.appendChild(m);
    }
    trow.appendChild(twrap);
    map.appendChild(trow);
    box.appendChild(map);
  } catch (e) {
    box.textContent = "Could not load tasks.";
  }
}
// --------------------------------------- Phase 260: Weekly Challenge ----
// At the bottom of the Tasks page: 7 daily tasks + 1 weekly task
// client reports 20s video watches (member reels only).
let chTab = "week";
let chState = null;
const chWatched = new Set();
let chWatchT = null;
let chWatchPid = null;
function chWatchStop() {
  if (chWatchT) { clearTimeout(chWatchT); chWatchT = null; }
  chWatchPid = null;
}
function chWatchStart(el) {
  chWatchStop();
  const pid = el && el.dataset ? el.dataset.pid : null;
  if (!pid || chWatched.has(pid)) return;
  chWatchPid = pid;
  chWatchT = setTimeout(() => {
    chWatchT = null;
    chWatchPid = null;
    const v = el.querySelector("video");
    if (v && v.paused) return;
    chWatched.add(pid);
    api("/me/challenge/watch", { method: "POST",
      body: JSON.stringify({ post_id: Number(pid) }) }).catch(() => {});
  }, 20000);
}
function chEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text != null) el.textContent = text;
  return el;
}
function chTimeLeft(s) {
  if (s <= 0) return "ending now";
  const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600),
        m = Math.floor(s % 3600 / 60);
  return d > 0 ? d + "d " + h + "h left" : h + "h " + m + "m left";
}
function chGo(t) {
  // Phase 296 (owner Dec 14): every Weekly Challenge row is a door,
  // same rule as daily tasks (Phase 124) — tap lands where the task
  // is done. Ads/open-app explain honestly instead of faking.
  if (t.key === "follow50") { goFeedTo("#suggest-card"); return; }
  if (t.key === "followers5" || t.key === "refer5") {
    showView("qr"); return;
  }
  if (t.key === "comment20") { goFeedToFirstComment(); return; }
  if (t.key === "like100") { showView("feed"); return; }
  if (t.key === "watch30") { showView("videos"); return; }
  if (t.key === "ads2") {
    setStatus("No ads are live yet \u2014 this task completes " +
      "automatically."); return;
  }
  if (t.key === "openapp1") {
    setStatus(t.done ? "Done \u2014 opening the app counts " +
      "automatically." : "You are already here \u2014 opening " +
      "the app counts automatically."); return;
  }
}
function chTaskRow(t) {
  const card = chEl("div", "task-card task-go ch-task-go");
  card.setAttribute("role", "button");
  card.tabIndex = 0;
  card.setAttribute("aria-label", t.title);
  card.onclick = () => chGo(t);
  card.onkeydown = (ev) => {
    if (ev.key === "Enter" || ev.key === " ") {
      ev.preventDefault(); chGo(t);
    }
  };
  const top = chEl("div", "task-top");
  top.append(chEl("span", "task-icon", (t.done ? "\u2713 " : "") + t.icon),
    chEl("span", "task-title", t.title),
    chEl("span", "task-go-chev", "\u203A"));
  const bar = chEl("div", "bar");
  const fill = chEl("div");
  fill.style.width = Math.round(100 * t.progress / t.target) + "%";
  bar.appendChild(fill);
  const meta = chEl("div", "task-meta");
  meta.append(chEl("span", null, t.progress + " / " + t.target +
    (t.done ? " \u00b7 Done" : "") + (t.note ? " \u00b7 " + t.note : "")));
  card.append(top, bar, meta);
  return card;
}
function chPersonRow(p) {
  const row = chEl("div", "ch-leader");
  row.append(chEl("span", "ch-rank", "#" + p.rank),
    chEl("span", "ch-name", (p.first_name || "") +
      (p.username ? " @" + p.username : "")),
    chEl("span", "ch-tick", p.prize_months + "-month tick"));
  return row;
}
function renderChallenge() {
  const box = $("challenge-box");
  if (!box || !chState) return;
  box.innerHTML = "";
  const s = chState;
  const ban = chEl("div", "ch-banner");
  ban.append(chEl("h3", null, "\uD83C\uDFC6 Weekly Challenge"),
    chEl("p", null, "Finish all tasks — win a blue tick! 1st: 3 months \u00b7 2nd: 2 months \u00b7 Everyone else: 1 month"),
    chEl("p", null, s.completed
      ? "Completed! You ranked #" + s.rank + " — " + s.prize_months + "-month blue tick"
      : "Day " + s.day_number + " of 7 \u00b7 Ends Sunday 11:59 PM \u00b7 " + chTimeLeft(s.seconds_left)));
  box.appendChild(ban);
  const tabs = chEl("div", "ch-tabs");
  [["week", "This week"], ["history", "History"]].forEach(([k, label]) => {
    const b = chEl("button", "ch-tab" + (chTab === k ? " on" : ""), label);
    b.onclick = () => { chTab = k; renderChallenge(); };
    tabs.appendChild(b);
  });
  box.appendChild(tabs);
  if (chTab === "week") {
    s.tasks.forEach(t => box.appendChild(chTaskRow(t)));
    if (!s.completed && s.all_done) {
      const b = chEl("button", "task-claim btn ch-complete", "Claim your blue tick");
      b.onclick = async () => {
        try {
          const r = await api("/me/challenge/complete", { method: "POST" });
          setStatus("Weekly Challenge complete! You ranked #" + r.rank +
            " — " + r.prize_months + "-month blue tick.");
          loadChallenge();
        } catch (e) { setStatus("Could not claim the challenge prize."); }
      };
      box.appendChild(b);
    }
    if (s.leaders.length) {
      box.appendChild(chEl("h3", "ch-sub", "This week's winners"));
      s.leaders.forEach(p => box.appendChild(chPersonRow(p)));
    }
  } else {
    if (!s.history.length) {
      box.appendChild(chEl("p", "hint", "No past winners yet — finish this week's tasks to be the first."));
    }
    s.history.forEach(w => {
      const wk = chEl("div", "ch-week");
      wk.appendChild(chEl("h3", "ch-sub", "Week of " + w.week_key));
      w.winners.forEach(p => {
        const row = chEl("div", "ch-win");
        const medal = p.rank === 1 ? "\uD83E\uDD47" : p.rank === 2 ? "\uD83E\uDD48" : p.rank === 3 ? "\uD83E\uDD49" : "#" + p.rank;
        row.append(chEl("span", "ch-rank", medal),
          chEl("span", "ch-name", (p.first_name || "") +
            (p.username ? " @" + p.username : "")),
          chEl("span", "ch-tick", p.prize_months + "-month tick"));
        wk.appendChild(row);
      });
      box.appendChild(wk);
    });
  }
}
async function loadChallenge() {
  const box = $("challenge-box");
  if (!box) return;
  try {
    try {
      await api("/me/timezone", { method: "POST",
        body: JSON.stringify({ timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }) });
    } catch (e) {}
    chState = await api("/me/challenge");
    renderChallenge();
  } catch (e) {
    // Phase 263: never leave the box silently blank.
    box.innerHTML = '<p class="hint">Weekly Challenge unavailable right now.</p>';
  }
}
// --- Phase 269: 90-day check-in challenge ----
// Sidebar section: check in every day for 90 days. Each check-in
let c90State = null;
let c90SelNode = null;
function c90Money(milli) {
  return "$" + ((milli || 0) / 1000).toFixed(3);
}
async function loadChallenge90() {
  const box = $("c90-box");
  if (!box) return;
  try {
    try {
      await api("/me/timezone", { method: "POST",
        body: JSON.stringify({ timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }) });
    } catch (e) {}
    c90State = await api("/me/challenge90");
    renderChallenge90();
  } catch (e) {
    // Phase 269: never leave the box silently blank (263 lesson).
    box.innerHTML = '<p class="hint">90-Day Challenge unavailable right now.</p>';
  }
}
function renderChallenge90() {
  const box = $("c90-box");
  if (!box || !c90State) return;
  box.innerHTML = "";
  c90SelNode = null;
  const s = c90State;
  const ban = chEl("div", "c90-hero");
  const dayLine = s.day > 0 ? "Day " + s.day + " of 90" : "Day 1 starts today";
  // Phase 314: no money amounts while rewarded ads are not live
  // (s.ads_live false) — streak and gift only, honestly.
  const adsLive = !!s.ads_live;
  ban.append(chEl("h3", null, "\uD83C\uDFC6 90-Day Challenge"),
    chEl("p", null, adsLive
      ? "Check in every day for 90 days — finish the ads and the day's reward is yours. Miss a day and the cycle restarts at Day 1."
      : "Check in every day for 90 days and keep your streak alive. Miss a day and the cycle restarts at Day 1. Finish all 90 and a gift waits at the end."),
    chEl("p", null, dayLine + (adsLive ? " · Balance " + c90Money(s.balance_milli) : "") +
      (s.completed_cycles ? " · " + s.completed_cycles + " cycle" + (s.completed_cycles > 1 ? "s" : "") + " complete" : "")));
  box.appendChild(ban);
  if (s.streak_broken) {
    box.appendChild(chEl("p", "hint", "You missed a day — the cycle restarts at Day 1. Check in today to start again."));
  }
  // Phase 276: today card sits above the path, so the daily
  // action is one glance away at any cycle day.
  // Today: check-in button or today's status.
  const todayCard = chEl("div", "card");
  todayCard.id = "c90-today-card";
  if (s.today_done) {
    todayCard.appendChild(chEl("p", null, "Day " + s.day + " checked in \u2713"));
    if (s.today_ads_required > 0) {
      todayCard.appendChild(chEl("p", "hint", "Ads finished: " + s.today_ads_completed + " of " + s.today_ads_required +
        (s.today_reward_milli > 0 ? " — " + c90Money(s.today_reward_milli) + " credited." : " — reward credits when every ad finishes.")));
      // Ad slots render here when a provider is live (the provider's
      // completion callback calls c90AdComplete(slot)).
      const adsBox = document.createElement("div");
      adsBox.id = "c90-ads";
      todayCard.appendChild(adsBox);
    } else {
      todayCard.appendChild(chEl("p", "hint", "Rewarded ads aren't available yet, so no reward credits for today — your streak keeps going."));
    }
  } else {
    todayCard.appendChild(chEl("p", null, adsLive
      ? "Today is Day " + s.next_day + " — reward " + c90Money(s.next_reward_milli) + " when the ads finish."
      : "Today is Day " + s.next_day + " — check in to keep your streak going."));
    const btn = chEl("button", "btn wide", "Check in — Day " + s.next_day);
    btn.id = "c90-checkin-btn";
    btn.onclick = () => c90Checkin(btn);
    todayCard.appendChild(btn);
  }
  box.appendChild(todayCard);
  // Phase 277: node status line — tapping a path node shows that
  // day's status here. A tap never triggers a check-in or a reward.
  const nodeStatus = chEl("p", "hint c90-node-status",
    adsLive ? "Tap a day on the path to see its reward and status."
            : "Tap a day on the path to see its status.");
  nodeStatus.id = "c90-node-status";
  box.appendChild(nodeStatus);
  // Phase 276: Journey Path — winding S-curve, one node per day.
  // Node x follows a sine (period 8 days); the SVG polyline samples
  // the same sine, so the spine passes through every node centre.
  const c90X = (y) => 50 + 42 * Math.sin(2 * Math.PI * (y / 54 - 0.5) / 8);
  const todayDay = s.today_done ? s.day : s.next_day;
  const path = document.createElement("div");
  path.className = "c90-path";
  const pline = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  pline.setAttribute("class", "c90-path-line");
  pline.setAttribute("viewBox", "0 0 100 4860");
  pline.setAttribute("preserveAspectRatio", "none");
  const pl = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  const pts = [];
  for (let y = 27; y <= 4833; y += 27) pts.push(c90X(y).toFixed(1) + "," + y);
  pl.setAttribute("points", pts.join(" "));
  pline.appendChild(pl);
  path.appendChild(pline);
  for (let d = 1; d <= 90; d++) {
    const row = document.createElement("div");
    row.className = "c90-step";
    const x = c90X((d - 1) * 54 + 27);
    const wrap = document.createElement("div");
    wrap.className = "c90-node-wrap" + (x >= 50 ? " flip" : "");
    wrap.style.left = x.toFixed(1) + "%";
    const node = document.createElement("button");
    node.type = "button";
    const done = s.days.indexOf(d) !== -1;
    const mile = d === 7 || d === 30 || d === 60 || d === 90;
    node.className = "c90-node" + (done ? " done" : "") +
      (d === todayDay ? " today" : "") + (mile ? " milestone" : "");
    node.textContent = mile ? "\uD83C\uDFC6" : (done ? "\u2713" : "");
    node.title = "Day " + d;
    node.setAttribute("aria-label", "Day " + d +
      (done ? ", completed" : d === todayDay ? ", today" : ", upcoming"));
    node.onclick = () => c90NodeTap(d, node);
    wrap.appendChild(node);
    const lbl = mile ? "Day " + d + (adsLive ? " \u00B7 " + c90Money(d + 2) : " \u00B7 Milestone") :
      d === todayDay ? "Day " + d + " \u00B7 Today" :
      d % 15 === 0 ? "Day " + d :
      (d === 1 && done ? "Day 1 \u00B7 Completed" : null);
    if (lbl) wrap.appendChild(chEl("span", "c90-node-label", lbl));
    if (d === todayDay) {
      const m = document.createElement("span");
      m.className = "c90-mascot";
      m.append(chEl("span", "mf-eye mf-eye-l"),
        chEl("span", "mf-eye mf-eye-r"), chEl("span", "mf-smile"));
      wrap.appendChild(m);
    }
    row.appendChild(wrap);
    path.appendChild(row);
  }
  box.appendChild(path);
  // Balance + payout.
  const bal = chEl("div", "card");
  bal.appendChild(chEl("b", null, adsLive ? "Challenge balance" : "Your gift"));
  bal.appendChild(chEl("p", null, adsLive
    ? c90Money(s.balance_milli) + " — paid out in TON after a full 90-day cycle."
    : "Finish a full 90-day cycle to unlock your gift."));
  if (s.payout_pending) {
    bal.appendChild(chEl("p", "hint", "A payout request is waiting for the admin."));
  } else if (s.payout_available) {
    if (!s.wallet_saved) {
      bal.appendChild(chEl("p", "hint", "Save your crypto wallet first (Me → Payout), then request the payout."));
    }
    const pb = chEl("button", "btn wide", "Request payout (" + c90Money(s.balance_milli) + " in TON)");
    pb.disabled = !s.wallet_saved;
    pb.onclick = () => c90Payout(pb);
    bal.appendChild(pb);
  } else if (s.completed_cycles === 0) {
    bal.appendChild(chEl("p", "hint", "Payout unlocks after you complete a full 90-day cycle."));
  }
  box.appendChild(bal);
  // Gift picker — the completing member picks: $2 or 3-month tick.
  if (s.gift_available) {
    const g = chEl("div", "card");
    g.appendChild(chEl("b", null, "You completed 90 days — pick your gift"));
    const row = document.createElement("div");
    const b2 = chEl("button", "btn", "3-month blue tick");
    b2.onclick = () => c90Gift("tick", b2);
    if (adsLive) {
      const b1 = chEl("button", "btn", "$2");
      b1.onclick = () => c90Gift("usd", b1);
      row.append(b1, b2);
    } else {
      row.append(b2);
    }
    g.appendChild(row);
    box.appendChild(g);
  } else if (s.gift_choice) {
    box.appendChild(chEl("p", "hint", "Gift picked: " + (s.gift_choice === "usd" && adsLive ? "$2" : s.gift_choice === "usd" ? "challenge gift" : "3-month blue tick") + "."));
  }
}
// Phase 277: tapping a path node shows that day's status in the
// status line under the today card. Today (not yet checked in)
// scrolls to the check-in button and focuses it — the tap itself
// never checks in and never credits a reward.
function c90NodeTap(d, node) {
  const s = c90State;
  if (!s) return;
  if (c90SelNode && c90SelNode !== node) {
    c90SelNode.className = c90SelNode.className.replace(" sel", "");
  }
  c90SelNode = node || null;
  if (node && node.className.indexOf(" sel") === -1) node.className += " sel";
  const line = $("c90-node-status");
  if (!line) return;
  const todayDay = s.today_done ? s.day : s.next_day;
  const done = s.days.indexOf(d) !== -1;
  const mile = d === 7 || d === 30 || d === 60 || d === 90;
  const amt = c90Money(d + 2);
  if (d === todayDay && !s.today_done) {
    line.textContent = "Today is Day " + d + (mile ? " \u00B7 Milestone" : "") +
      " \u2014 tap Check in above to finish today's check-in.";
    const tc = $("c90-today-card");
    if (tc && typeof tc.scrollIntoView === "function") {
      tc.scrollIntoView({ behavior: "smooth", block: "center" });
    }
    const b = $("c90-checkin-btn");
    if (b && typeof b.focus === "function") b.focus();
    return;
  }
  if (done) {
    const tail = d === todayDay ? " today" :
      " \u00B7 " + c90DayDate(s, d, todayDay);
    line.textContent = "Day " + d + (mile ? " \u00B7 Milestone" : "") +
      " \u00B7 Completed" + tail + (s.ads_live ? " \u00B7 " + amt : "");
    return;
  }
  line.textContent = "Day " + d + (mile ? " \u00B7 Milestone" : "") +
    (s.ads_live ? " \u00B7 " + amt + " on completion" : " \u00B7 Upcoming");
}
function c90DayDate(s, d, todayDay) {
  // The calendar date day d was checked in: cycle_start + (d - 1)
  // days when the server knows the cycle start, else today minus
  // the gap to today. Local dates only (no UTC shift).
  let base = null;
  if (s.cycle_start) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s.cycle_start);
    if (m) base = new Date(+m[1], +m[2] - 1, +m[3] + (d - 1));
  }
  if (!base) {
    base = new Date();
    base.setDate(base.getDate() - (todayDay - d));
  }
  return base.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}
function renderC90Ads(slots) {
  const box = $("c90-ads");
  if (!box) return;
  box.innerHTML = "";
  slots.forEach((a, i) => {
    const card = chEl("div", "card", "Ad " + (i + 1) + " of " + slots.length);
    card.id = "c90-ad-slot-" + a.slot;
    box.appendChild(card);
  });
  box.appendChild(chEl("p", "hint", "Finish every ad — the day's reward credits when the last one completes."));
}
async function c90Checkin(btn) {
  if (btn) btn.disabled = true;
  try {
    const r = await api("/me/challenge90/checkin", { method: "POST" });
    c90State = r;
    renderChallenge90();
    if (r.ads && r.ads.length) renderC90Ads(r.ads);
    setStatus(r.already ? "Already checked in today." :
      "Day " + r.day + " checked in." +
      (r.ads_required > 0 ? " Finish the " + r.ads_required + " ads to earn " + c90Money(r.reward_milli) + "." :
       " Rewarded ads aren't available yet, so no reward credits today."));
  } catch (e) {
    setStatus(e.message || "Could not check in.");
    if (btn) btn.disabled = false;
  }
}
// Phase 269: the ad provider's completion callback calls this with
// the finished slot. There is NO button for it in the UI — a member
// must never self-report an ad they did not watch.
async function c90AdComplete(slot) {
  try {
    const r = await api("/me/challenge90/ad-complete", {
      method: "POST", body: JSON.stringify({ slot }) });
    if (r.credited) {
      setStatus("Reward credited: " + c90Money(r.reward_milli) + ".");
      c90State = await api("/me/challenge90");
      renderChallenge90();
    } else if (r.counted) {
      setStatus("Ad " + (slot + 1) + " finished — " + r.ads_completed + " of " + r.ads_required + " done.");
      if (c90State) {
        c90State.today_ads_completed = r.ads_completed;
        c90State.today_reward_milli = r.reward_milli;
        renderChallenge90();
      }
    }
  } catch (e) {
    setStatus(e.message || "Could not record that ad.");
  }
}
async function c90Gift(choice, btn) {
  if (btn) btn.disabled = true;
  try {
    await api("/me/challenge90/gift", {
      method: "POST", body: JSON.stringify({ choice }) });
    setStatus(choice === "usd" ? "$2 gift added to your challenge balance." :
      "3-month blue tick granted.");
    c90State = await api("/me/challenge90");
    renderChallenge90();
  } catch (e) {
    setStatus(e.message || "Could not pick the gift.");
    if (btn) btn.disabled = false;
  }
}
async function c90Payout(btn) {
  if (btn) btn.disabled = true;
  try {
    await api("/me/challenge90/payout", { method: "POST" });
    setStatus("Payout requested — the admin will review it.");
    c90State = await api("/me/challenge90");
    renderChallenge90();
  } catch (e) {
    setStatus(e.message || "Could not request the payout.");
    if (btn) btn.disabled = false;
  }
}
// ------------------------------------------- Phase 114: My QR ---
// Each member's own profile link as a QR code: the image comes from
// /me/qr (server-generated, branded with NEXORA SOCIAL), the link is
// shown for copying, and Download uses Telegram's native downloadFile
// (Phase 110 pattern — anchor downloads are ignored in the WebView).
async function loadMyQr() { return loadMyQrInto("qr-box"); }
async function loadMyQrInto(boxId) {
  const box = $(boxId);
  box.innerHTML = "Loading…";
  try {
    const link = "https://t.me/" + me.bot_username +
      "?start=profile_" + me.telegram_id;
    const tok = await api("/me/qr-token");
    const qrUrl = "/me/qr?qt=" + encodeURIComponent(tok.token);
    box.innerHTML = "";
    const card = document.createElement("div");
    card.className = "card qr-card";
    // Phase 284: the profile card paints at once from the boot-time
    const pc = document.createElement("div");
    pc.className = "qr-profile-card";
    const prow = document.createElement("button");
    prow.className = "qr-profile-row";
    prow.type = "button";
    prow.onclick = () => openProfile(me.telegram_id);
    prow.appendChild(avatarEl(me.first_name, me.telegram_id, false,
                              me.photo_file_id));
    const idCol = document.createElement("div");
    idCol.className = "qr-profile-id";
    const nm = document.createElement("div");
    nm.className = "qr-name vname";
    const nmText = document.createElement("span");
    nmText.className = "vname-text";
    nmText.textContent = me.first_name || "Member";
    nm.appendChild(nmText);
    let badgeEl = null;
    if (me.is_verified) { badgeEl = verifiedBadge(); nm.appendChild(badgeEl); }
    const handle = document.createElement("div");
    handle.className = "qr-handle";
    handle.textContent = me.username ? "@" + me.username : "";
    idCol.append(nm, handle);
    prow.append(idCol);
    pc.appendChild(prow);
    const stats = document.createElement("div");
    stats.className = "qr-stats";
    const statNums = {};
    const mkStat = (num, label, kind) => {
      const b = document.createElement("button");
      b.className = "qr-stat";
      b.type = "button";
      const n = document.createElement("span");
      n.className = "qr-stat-num";
      n.textContent = String(num);
      statNums[kind] = n;
      const l = document.createElement("span");
      l.className = "qr-stat-label";
      l.textContent = label;
      b.append(n, l);
      b.onclick = () => {
        if (kind === "posts") openProfile(me.telegram_id);
        else openFollowList(me.telegram_id, kind);
      };
      return b;
    };
    stats.append(
      mkStat(me.followers == null ? 0 : me.followers, "Followers", "followers"),
      mkStat(me.posts == null ? 0 : me.posts, "Posts", "posts"),
      mkStat(me.following == null ? 0 : me.following, "Following", "following"));
    pc.appendChild(stats);
    card.appendChild(pc);
    // --- QR card: the same QR, same link — only the page is new. -----
    const qc = document.createElement("div");
    qc.className = "qr-code-card";
    const img = document.createElement("img");
    img.className = "qr-img";
    img.alt = "My Nexora profile QR code";
    img.src = qrUrl;
    const cap = document.createElement("p");
    cap.className = "qr-caption";
    cap.textContent = "Scan to open my profile";
    qc.append(img, cap);
    card.appendChild(qc);
    // --- link pill: full link, cleanly wrapped, Copy beside it. ------
    const pill = document.createElement("div");
    pill.className = "qr-link-pill";
    const a = document.createElement("a");
    a.className = "qr-link";
    a.href = link;
    a.textContent = link;
    const copy = document.createElement("button");
    copy.className = "btn qr-copy";
    copy.innerHTML = icon("copy") + " Copy";
    copy.onclick = () => {
      if (navigator.clipboard) navigator.clipboard.writeText(link);
      setStatus("Profile link copied.");
    };
    pill.append(a, copy);
    card.appendChild(pill);
    // --- Download + Share only: the pill already has Copy, so the
    // third "Copy link" button was a duplicate (expert note, Dec 11).
    const acts = document.createElement("div");
    acts.className = "qr-actions";
    const dl = document.createElement("button");
    dl.className = "btn";
    dl.id = boxId === "qr-box" ? "qr-download" : "settings-qr-download";
    dl.innerHTML = icon("download") + " Download";
    dl.onclick = () => downloadQr(dl, qrUrl);
    const sh = document.createElement("button");
    sh.className = "btn";
    sh.innerHTML = icon("send") + " Share";
    sh.onclick = () => shareQrLink(link);
    const inv = document.createElement("button");
    inv.className = "btn qr-invite";
    inv.innerHTML = icon("send") + " Invite friends";
    inv.onclick = () => inviteFriends346();
    acts.append(dl, sh, inv);
    card.appendChild(acts);
    const note = document.createElement("p");
    note.className = "hint qr-note";
    note.textContent = "Scan this with any phone camera or Telegram — " +
      "it opens your profile in Nexora Social.";
    card.appendChild(note);
    box.appendChild(card);
    api("/users/" + me.telegram_id).then((prof) => {
      if (!prof) return;
      if (prof.followers != null)
        statNums.followers.textContent = String(prof.followers);
      if (prof.posts != null)
        statNums.posts.textContent = String(prof.posts);
      const fol = prof.following_count == null
        ? prof.following : prof.following_count;
      if (fol != null) statNums.following.textContent = String(fol);
      if (prof.first_name) nmText.textContent = prof.first_name;
      if (prof.username) handle.textContent = "@" + prof.username;
      if (prof.is_verified && !badgeEl) {
        badgeEl = verifiedBadge();
        nm.appendChild(badgeEl);
      } else if (!prof.is_verified && badgeEl) {
        badgeEl.remove();
        badgeEl = null;
      }
    }).catch(() => {});
  } catch (e) { box.textContent = "Could not load your QR code."; }
}
async function downloadQr(btn, qrUrl) {
  // Phase 284: Download exports the FULL profile card (avatar + name
  // + QR + NEXORA SOCIAL branding) as one image, not the bare QR.
  if (/Downloading/.test(btn.textContent)) return; // double-tap guard
  btn.innerHTML = icon("download") + " Downloading…";
  try {
    const cardUrl = qrUrl.replace("/me/qr?", "/me/qr-card?");
    const fileName = "nexora-profile-card-" +
      String(me.first_name || "profile").toLowerCase()
        .replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") + ".png";
    const fullUrl = location.origin + cardUrl;
    if (window.Telegram && tg && tg.downloadFile) {
      try {
        await tg.downloadFile({ url: fullUrl, file_name: fileName });
        btn.textContent = "Downloaded ✓";
        setStatus("Profile card downloaded ✓ — check your gallery / Downloads.");
        setTimeout(() => { btn.innerHTML = icon("download") + " Download"; }, 4000);
        return;
      } catch (e) { /* fall through to openLink below */ }
    }
    if (window.Telegram && tg && tg.openLink) {
      tg.openLink(fullUrl);
      setStatus("Opened in your browser — save the image from there.");
    } else {
      const a = document.createElement("a");
      a.href = fullUrl;
      a.download = fileName;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setStatus("Profile card downloaded.");
    }
  } catch (e) { setStatus("Could not download the profile card."); }
  btn.innerHTML = icon("download") + " Download";
}

// Phase 346: Daily Challenge + Invite (lazy daily.js).
async function _daily346() {
  const ok = await loadVendor("daily.js?v=357");
  return ok && window.nxDaily346 ? window.nxDaily346 : null;
}
async function loadDaily346() {
  const m = await _daily346();
  if (m) m.render($("daily346-box"));
}
async function inviteFriends346() {
  const m = await _daily346();
  if (m) m.invite();
  else setStatus("Invite could not load \u2014 tap again.");
}
function shareQrLink(link) {
  // Phase 284: Share opens Telegram's share sheet with the profile
  // link (same t.me/share pattern as shareViaTelegram).
  const url = "https://t.me/share/url?url=" + encodeURIComponent(link) +
    "&text=" + encodeURIComponent("Find me on Nexora Social");
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank");
}
// ----------------------------------------------------------------- init ---
// ---
// Phase 19: heartbeat every 30s.
// server measure real time-in-app and "active now" for the dashboard.
// ---
let heartbeatTimer = null;
let mediaTimer = null;
function sendHeartbeat() {
  // Phase 315: no beats while hidden (the visibility handler
  // beats immediately on return to foreground).
  if (document.hidden) return;
  api("/me/heartbeat", { method: "POST" }).catch(() => {});
}
function startHeartbeat() {
  if (heartbeatTimer) return;
  sendHeartbeat();
  heartbeatTimer = setInterval(sendHeartbeat, 30000);
  // Phase 164: the media token lives 1 hour — refresh it while the
  // app stays open so long sessions keep their images.
  if (!mediaTimer) mediaTimer = setInterval(refreshMediaToken, 2700000);
  // Phase 170 rider: Telegram's WebView suspends timers in
  // background, so the 45-min token refresh never fires there —
  // refresh the 1-hour media token the moment the app comes back
  // to the foreground, or every image 401s until the next tick.
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) { sendHeartbeat(); refreshMediaToken(); }
  });
}
// Phase 164: re-issue the media token (1-hour, user-bound) without
// disturbing the open app — /auth answers with the act-as identity
// when the admin is acting as a managed user, same as loadMe.
let mediaTokenRefresh = null;
async function refreshMediaToken() {
  // Phase 170 rider: a gallery of stale images can fire many
  // refreshes at once — share one in-flight /auth call.
  if (mediaTokenRefresh) return mediaTokenRefresh;
  mediaTokenRefresh = (async () => {
    try {
      // Phase 190: same 25s bound as loadMe — a hung refresh must
      // not leave mediaTokenRefresh pending forever (its catch
      // already swallows errors; a timeout just retries next time).
      const r = await api("/auth", { method: "POST",
        body: JSON.stringify({ initData, pinToken }), timeoutMs: 25000 });
    } catch (e) {
      // Phase 229: a 401 here means the initData itself is stale
      // (1-hour window) — no retry can fix it; the member must
      // reopen the app for fresh initData. Anything else is a
      // network/server hiccup — next refresh retries, images
      // retry meanwhile.
      if (e && e.status === 401) sessionExpired();
    }
  })();
  try { await mediaTokenRefresh; } finally { mediaTokenRefresh = null; }
}
// Phase 229 (audit #12b): initData now lives 1 hour — a member
let __nxSessionExpiredShown = false;
function sessionExpired() {
  if (__nxSessionExpiredShown) return;
  __nxSessionExpiredShown = true;
  const d = document.createElement("div");
  d.id = "nx-session-expired";
  d.style.cssText = "position:fixed;inset:0;z-index:200;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.45);padding:20px;";
  d.innerHTML = "<div style=\"background:var(--t-card,#FFFBFC);color:var(--t-ink,#1F2937);border-radius:16px;padding:22px;max-width:340px;text-align:center;box-shadow:0 8px 30px rgba(0,0,0,.25);\"><div style=\"font-weight:700;font-size:17px;margin-bottom:8px;\">Your session expired</div><div style=\"font-size:14px;line-height:1.5;opacity:.85;\">Telegram signs you in for 1 hour at a time. Tap below to sign in again — your posts and chats are safe.</div><button id=\"nx-session-retry\" style=\"margin-top:16px;padding:10px 22px;border:0;border-radius:12px;background:var(--t-ink,#1F2937);color:var(--t-card,#FFFBFC);font-weight:600;font-size:15px;\">Sign in again</button></div>";
  document.body.appendChild(d);
  d.querySelector("#nx-session-retry").onclick = () => location.reload();
}
// --- Phase 210: app PIN
let pinLockEl = null;
let pinLockBodyEl = null;
let pinDots = [];
let pinHandleRose = null;
let pinTitleEl = null;
let pinMsgEl = null;
let pinForgotEl = null;
let pinCloseEl = null;
let currentPin = "";
let pinMode = "unlock";   // unlock | set | change | remove
let pinStep = "entry";    // entry | new | confirm
let pinFirst = "";
let pinCurrent = "";
let pinBusy = false;
function pinEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}
function buildPinLock() {
  if (pinLockEl) return pinLockEl;
  const ov = pinEl("div", "pin-lock");
  ov.id = "pin-lock";
  ov.hidden = true;
  const close = pinEl("button", "pin-close", "✕");
  close.type = "button";
  close.id = "pin-close";
  close.setAttribute("aria-label", "Close");
  close.onclick = () => hidePinLock();
  const door = pinEl("div", "pin-door");
  const body = pinEl("div", "pin-lockbody");
  body.id = "pin-lockbody";
  const disp = pinEl("div", "pin-display");
  const status = pinEl("div", "pin-status");
  status.id = "pin-status";
  const dots = pinEl("div", "pin-dots");
  dots.id = "pin-dots";
  pinDots = [];
  for (let i = 0; i < 4; i++) {
    const d = pinEl("span", "pin-dot");
    pinDots.push(d);
    dots.appendChild(d);
  }
  disp.append(status, dots);
  const rose = pinEl("div", "pin-rose");
  rose.id = "pin-rose";
  rose.appendChild(pinEl("div", "pin-handle"));
  const slot = pinEl("div", "pin-slot");
  // Phase 217: the brand moves INTO the door card (owner report
  // Nov 29: the old brand sat below the keypad, off-screen on his
  // phone, and the door showed only the small slot dash).
  // Rendered uppercase by CSS, same as the old .pin-brand.
  const doorBrand = pinEl("div", "pin-doorbrand", "Nexora Social");
  body.append(disp, rose, slot, doorBrand);
  const title = pinEl("div", "pin-title", "Enter your PIN");
  title.id = "pin-title";
  const msg = pinEl("div", "pin-msg");
  msg.id = "pin-msg";
  const keys = pinEl("div", "pin-keys");
  keys.id = "pin-keys";
  ["1", "2", "3", "4", "5", "6", "7", "8", "9", "", "0", "⌫"].forEach(k => {
    const b = pinEl("button", "pin-key" + (k === "" ? " pin-key-blank" : ""), k);
    b.type = "button";
    if (k === "⌫") b.setAttribute("aria-label", "Backspace");
    if (k === "") { b.disabled = true; b.tabIndex = -1; }
    b.onclick = () => { if (k === "⌫") pinBackspace(); else if (k) pinKey(k); };
    keys.appendChild(b);
  });
  const forgot = pinEl("button", "pin-forgot", "Forgot PIN?");
  forgot.type = "button";
  forgot.id = "pin-forgot";
  forgot.onclick = () => pinForgot();
  door.append(body, title, msg, keys, forgot);
  ov.append(close, door);
  document.body.appendChild(ov);
  pinLockEl = ov;
  pinLockBodyEl = body;
  pinHandleRose = rose;
  pinTitleEl = title;
  pinMsgEl = msg;
  pinForgotEl = forgot;
  pinCloseEl = close;
  return ov;
}
// The video's own updatePinDots, kept verbatim in shape: grey
// idle, blue filled, red error, green success.
function updatePinDots(state = "normal") {
  pinDots.forEach((dot, idx) => {
    dot.className = "pin-dot";
    if (state === "success") {
      dot.classList.add("success");
    } else if (state === "error") {
      dot.classList.add("error");
    } else if (idx < currentPin.length) {
      dot.classList.add("filled");
    }
  });
}
function pinLockSetMsg(text, isErr) {
  if (!pinMsgEl) return;
  pinMsgEl.textContent = text || "";
  pinMsgEl.classList.toggle("pin-msg-err", !!isErr);
}
function pinLockTitle() {
  const t = { unlock: "Enter your PIN",
    set: pinStep === "confirm" ? "Confirm your PIN" : "Choose a 4-digit PIN",
    change: pinStep === "entry" ? "Enter your current PIN"
      : pinStep === "new" ? "Choose a new PIN" : "Confirm your new PIN",
    remove: "Enter your current PIN" }[pinMode] || "Enter your PIN";
  if (pinTitleEl) pinTitleEl.textContent = t;
}
// Phase 210 follow-up: the detail is built once in loadSettings,
// so after a set/change/remove in the same Settings session the
// state text, Set/Change label and Remove visibility would stay at
// their build-time values. Re-sync them from settingsPinSet.
function refreshPinDetail() {
  const st = document.getElementById("settings-pin-state");
  if (st) st.textContent = settingsPinSet
    ? "App PIN is On — the app asks for your 4-digit PIN every time it opens."
    : "App PIN is Off — set a 4-digit PIN and the app will ask for it every time it opens.";
  const sb = document.getElementById("settings-pin-set");
  if (sb) sb.textContent = settingsPinSet ? "Change PIN" : "Set PIN";
  const rb = document.getElementById("settings-pin-remove");
  if (rb) rb.hidden = !settingsPinSet;
}
function showPinLock(mode) {
  buildPinLock();
  pinMode = mode || "unlock";
  pinStep = "entry";
  pinFirst = "";
  pinCurrent = "";
  currentPin = "";
  pinBusy = false;
  pinLockEl.hidden = false;
  if (pinHandleRose) pinHandleRose.classList.remove("pressed");
  // The lock screen blocks the app (no close); the Settings
  // flows close back to Settings.
  pinCloseEl.hidden = pinMode === "unlock";
  pinForgotEl.hidden = pinMode !== "unlock";
  pinLockTitle();
  pinLockSetMsg("");
  updatePinDots();
}
function hidePinLock() {
  if (pinLockEl) pinLockEl.hidden = true;
  currentPin = "";
}
function pinBackspace() {
  if (pinBusy || !currentPin) return;
  currentPin = currentPin.slice(0, -1);
  updatePinDots();
}
function pinKey(d) {
  if (pinBusy || currentPin.length >= 4) return;
  currentPin += d;
  updatePinDots();
  if (currentPin.length === 4) pinSubmit();
}
function pinShake() {
  if (!pinLockBodyEl) return;
  pinLockBodyEl.classList.remove("pin-shake");
  void pinLockBodyEl.offsetWidth;
  pinLockBodyEl.classList.add("pin-shake");
}
async function pinSubmit() {
  if (pinBusy) return;
  const entered = currentPin;
  // Set / change collect the digits first, then call the API
  // once the whole PIN is known.
  if (pinMode === "set" && pinStep === "entry") {
    pinFirst = entered; pinStep = "confirm"; currentPin = "";
    pinLockTitle(); updatePinDots(); return;
  }
  if (pinMode === "set" && pinStep === "confirm") {
    if (entered !== pinFirst) {
      pinBusy = true;
      updatePinDots("error"); pinShake();
      pinLockSetMsg("PINs do not match — try again.", true);
      setTimeout(() => { pinStep = "entry"; pinFirst = ""; currentPin = "";
        pinBusy = false; pinLockTitle(); pinLockSetMsg(""); updatePinDots(); }, 900);
      return;
    }
    pinBusy = true;
    try {
      await api("/me/pin/set", { method: "POST",
        body: JSON.stringify({ pin: entered }) });
      settingsPinSet = true; settingsCacheWrite();
      updatePinDots("success");
      if (pinHandleRose) pinHandleRose.classList.add("pressed");
      pinLockSetMsg("PIN set — the app will ask for it every time it opens.");
      setTimeout(() => { pinBusy = false; hidePinLock(); renderSettingsHub(); refreshPinDetail(); }, 900);
    } catch (e) {
      pinBusy = false;
      updatePinDots("error"); pinShake();
      pinLockSetMsg(e.message || "Could not set the PIN.", true);
      setTimeout(() => { pinStep = "entry"; pinFirst = ""; currentPin = "";
        pinLockTitle(); pinLockSetMsg(""); updatePinDots(); }, 1200);
    }
    return;
  }
  if (pinMode === "change" && pinStep === "entry") {
    pinCurrent = entered; pinStep = "new"; currentPin = "";
    pinLockTitle(); updatePinDots(); return;
  }
  if (pinMode === "change" && pinStep === "new") {
    pinFirst = entered; pinStep = "confirm"; currentPin = "";
    pinLockTitle(); updatePinDots(); return;
  }
  if (pinMode === "change" && pinStep === "confirm") {
    if (entered !== pinFirst) {
      pinBusy = true;
      updatePinDots("error"); pinShake();
      pinLockSetMsg("PINs do not match — try again.", true);
      setTimeout(() => { pinStep = "new"; pinFirst = ""; currentPin = "";
        pinBusy = false; pinLockTitle(); pinLockSetMsg(""); updatePinDots(); }, 900);
      return;
    }
    pinBusy = true;
    try {
      await api("/me/pin/set", { method: "POST",
        body: JSON.stringify({ pin: entered, current_pin: pinCurrent }) });
      settingsPinSet = true; settingsCacheWrite();
      updatePinDots("success");
      if (pinHandleRose) pinHandleRose.classList.add("pressed");
      pinLockSetMsg("PIN changed.");
      setTimeout(() => { pinBusy = false; hidePinLock(); renderSettingsHub(); refreshPinDetail(); }, 900);
    } catch (e) {
      pinBusy = false;
      updatePinDots("error"); pinShake();
      pinLockSetMsg(e.message || "Could not change the PIN.", true);
      setTimeout(() => { pinStep = "entry"; pinCurrent = ""; pinFirst = "";
        currentPin = ""; pinLockTitle(); pinLockSetMsg(""); updatePinDots(); }, 1200);
    }
    return;
  }
  if (pinMode === "remove") {
    pinBusy = true;
    try {
      await api("/me/pin/remove", { method: "POST",
        body: JSON.stringify({ current_pin: entered }) });
      settingsPinSet = false; settingsCacheWrite();
      updatePinDots("success");
      if (pinHandleRose) pinHandleRose.classList.add("pressed");
      pinLockSetMsg("PIN removed.");
      setTimeout(() => { pinBusy = false; hidePinLock(); renderSettingsHub(); refreshPinDetail(); }, 900);
    } catch (e) {
      pinBusy = false;
      updatePinDots("error"); pinShake();
      pinLockSetMsg(e.message || "Could not remove the PIN.", true);
      setTimeout(() => { currentPin = ""; pinLockTitle(); pinLockSetMsg(""); updatePinDots(); }, 1200);
    }
    return;
  }
  // unlock: verify with the server, then boot the app.
  pinBusy = true;
  try {
    const r = await api("/me/pin/unlock", { method: "POST",
      body: JSON.stringify({ pin: entered }) });
    if (r && r.pin_token) {
      pinToken = r.pin_token;
      try { sessionStorage.setItem("nx_pin_token", pinToken); } catch (e) {}
    }
    updatePinDots("success");
    if (pinHandleRose) pinHandleRose.classList.add("pressed");
    pinLockSetMsg("Unlocked.");
    setTimeout(async () => {
      pinBusy = false;
      hidePinLock();
      try { await loadMe(); bootOk(); }
      catch (e) { if (!e.pinLocked) bootFailed(e); }
    }, 800);
  } catch (e) {
    pinBusy = false;
    updatePinDots("error"); pinShake();
    pinLockSetMsg(e.message || "Wrong PIN.", true);
    setTimeout(() => { currentPin = ""; pinLockSetMsg(""); updatePinDots(); }, 900);
  }
}
async function pinForgot() {
  if (pinBusy) return;
  pinBusy = true;
  pinLockSetMsg("Verifying your Telegram identity…");
  try {
    await api("/me/pin/forgot", { method: "POST" });
    try { sessionStorage.removeItem("nx_pin_token"); } catch (e) {}
    pinToken = "";
    settingsPinSet = false; settingsCacheWrite();
    updatePinDots("success");
    pinLockSetMsg("PIN cleared — opening the app.");
    setTimeout(async () => {
      pinBusy = false;
      hidePinLock(); refreshPinDetail();
      try { await loadMe(); bootOk(); }
      catch (e) { if (!e.pinLocked) bootFailed(e); }
    }, 800);
  } catch (e) {
    pinBusy = false;
    pinLockSetMsg(e.message || "Could not clear the PIN.", true);
  }
}
async function loadMe() {
  // Phase 190: bounded /auth — without timeoutMs a wedged server
  // (Nov 26 pool outage) hangs this fetch forever and the app
  // sits on "Loading…" with no way out. Warm /auth answers in
  // <1s; 25s + 2s Phase 76 retry + 25s = 52s, inside the 60s
  // shell watchdog, so bootFailed's server message normally wins.
  me = await api("/auth", { method: "POST",
    body: JSON.stringify({ initData, pinToken }), timeoutMs: 25000 });
  // Phase 210: the PIN card gates the whole app — with a PIN set
  // and no valid token, /auth answers pin_required with no user
  // data. Show the lock and stop the boot here (a pinLocked
  // error, swallowed by the boot chain — never bootFailed).
  if (me.pin_required) {
    showPinLock("unlock");
    const e = new Error("PIN locked");
    e.pinLocked = true;
    throw e;
  }
  loadAccountTheme();
  startHeartbeat();
  // Phase 53 (owner): the hero identity strip (name, counts,
  // points chip) is gone — it sat on every user's screen and
  // looked cluttered; all of it still lives on the profile
  // and in Tasks.
  $("entry-name").textContent = me.first_name || "Full name";
  $("entry-user").textContent = me.username ? "@" + me.username : "Username";
  entryMode = me.is_new ? "signup" : "login";
  paintEntry();
  applyAdminVisibility();
  adminDetach(); // Phase 271: admin out of the DOM at boot
  maybeOpenAdmin();
  refreshBell();
  refreshMsgBadge();
  paintGlassFoot();
  if (!me.photo_file_id) {
    api("/me/photo/sync", { method: "POST" }).then(r => {
      if (r && r.photo_file_id) me.photo_file_id = r.photo_file_id;
    }).catch(() => {});
  }
}
function composerStatus(msg) {
  const el = $("composer-status");
  if (el) el.textContent = msg || "";
}
// Phase 342 (owner): progress bar until the upload is done —
// percent + stage, retry keeps it, error keeps it visible.
function upBar(pct, label, cls) {
  const fill = $("composer-progress-fill");
  $("composer-progress").hidden = false;
  fill.className = cls || "";
  fill.style.width = (pct !== null ? pct : cls ? 100 : 0) + "%";
  $("composer-progress-label").textContent = label;
}
let composerFile = null;
let composerFiles = [];  // Phase 171: multi-pick album staging
let composerUploadId = null;
function paintAttach() {
  const chip = $("composer-attach");
  if (!composerFile) { chip.hidden = true; chip.textContent = ""; return; }
  chip.hidden = false;
  chip.textContent = "";
  const ic = document.createElement("span");
  ic.className = "ic";
  ic.innerHTML = icon(composerFiles.length > 1
    ? "image"
    : composerFile.type.startsWith("video") ? "film" : "image");
  const nm = document.createElement("span");
  nm.className = "attach-name";
  nm.textContent = composerFiles.length > 1
    ? " " + composerFiles.length + " photos "
    : " " + composerFile.name + " ";
  chip.append(ic, nm);
  if (!composerFile.type.startsWith("video")) {
    const ed = document.createElement("button");
    ed.className = "attach-edit"; ed.textContent = "✏️ Edit";
    ed.onclick = () => openStudio();
    chip.appendChild(ed);
  }
  const x = document.createElement("button");
  x.className = "attach-x";
  x.textContent = "✕";
  x.title = "Remove";
  x.onclick = () => { composerFile = null; composerFiles = []; composerUploadId = null; $("composer-file").value = ""; paintAttach(); if (window.nxWizard348) window.nxWizard348.reset(); };
  chip.appendChild(x);
}
// Phase 344: Photo Studio (lazy studio.js, ceiling-safe).
async function openStudio(after) {
  const ok = await loadVendor("studio.js?v=357");
  if (!ok || !window.openPhotoStudio)
    return composerStatus("Photo Studio could not load — tap Edit to retry.");
  window.openPhotoStudio(composerFile, (f) => {
    composerFile = f; composerFiles = [f];
    composerUploadId = newUploadId();
    paintAttach();
    composerStatus("Edited ✓ — now tap Post.");
    if (typeof after === "function") after();
  });
}
// Phase 348: posting wizard (lazy wizard.js); load failure
// keeps the old one-tap Post flow.
async function openWizard348() {
  if (!composerFiles.length) return;
  if (await loadVendor("wizard.js?v=357") && window.nxWizard348)
    window.nxWizard348.open();
  else composerStatus("Attached ✓ — now tap Post.");
}
$("composer-media").onclick = () => $("composer-file").click();
$("composer-file").onchange = () => {
  // Phase 171: multi-pick — up to 10 photos in one album. A video
  // among photos is dropped (albums hold photos only; a video
  // still posts on its own). A single pick keeps the old flow.
  const picked = [...($("composer-file").files || [])];
  composerFiles = [];
  composerFile = null;
  composerStatus("");
  let droppedVideo = false, droppedOver = false;
  for (const f of picked) {
    const t = (f.type || "").toLowerCase();
    const ext = (f.name || "").split(".").pop().toLowerCase();
    const isVideo = t.startsWith("video") ||
      ["mp4", "mov", "webm", "mkv", "3gp", "avi", "m4v"].includes(ext);
    if (isVideo && picked.length > 1) { droppedVideo = true; continue; }
    if (composerFiles.length >= 10) { droppedOver = true; continue; }
    const cap = (isVideo ? 60 : 20) * 1024 * 1024;
    if (f.size > cap) {
      composerStatus(isVideo
        ? "That video is over 60 MB — please trim it or record at a lower resolution."
        : "That file is over 20 MB — please pick a smaller one.");
      composerFiles = [];
      composerFile = null;
      $("composer-file").value = "";
      paintAttach();
      return;
    }
    composerFiles.push(f);
  }
  if (composerFiles.length === 1) composerFile = composerFiles[0];
  if (composerFiles.length) composerUploadId = newUploadId();
  if (droppedVideo) composerStatus("Videos can't join an album — the video was left out.");
  else if (droppedOver) composerStatus("Up to 10 photos in one album — the rest were left out.");
  else if (composerFiles.length > 1) composerStatus(composerFiles.length + " photos attached ✓ — now tap Post.");
  else if (composerFile) composerStatus("Attached ✓ — now tap Post.");
  paintAttach();
  if (composerFiles.length) openWizard348();
  return;
};
// Phase 123: creator tools in the composer — an optional poll
// (question + 2–4 options, hidden until the poll button is tapped) and
// Draft, which keeps the text for later.
let composerPollOn = false;
$("composer-poll-toggle").onclick = () => {
  composerPollOn = !composerPollOn;
  $("composer-poll").hidden = !composerPollOn;
  $("composer-poll-toggle").classList.toggle("on", composerPollOn);
};
function composerPoll() {
  if (!composerPollOn) return null;
  const q = $("composer-poll-q").value.trim();
  const opts = [...document.querySelectorAll(".composer-poll-opt")]
    .map(i => i.value.trim()).filter(Boolean);
  if (!q && !opts.length) return null;
  return { question: q, options: opts };
}
function clearComposerPoll() {
  composerPollOn = false;
  $("composer-poll").hidden = true;
  $("composer-poll-toggle").classList.remove("on");
  $("composer-poll-q").value = "";
  document.querySelectorAll(".composer-poll-opt")
    .forEach(i => { i.value = ""; });
}
$("composer-draft").onclick = async () => {
  const text = $("composer-text").value.trim();
  if (!text) {
    composerStatus("Write something first, then save it as a draft");
    return;
  }
  try {
    await api("/drafts", { method: "POST",
      body: JSON.stringify({ text }) });
    composerStatus("Draft saved ✓ — find it under My drafts in Settings.");
    setStatus("Draft saved.");
  } catch (e) { composerStatus("Could not save the draft."); }
};
// Phase 135: schedule this post — pick a date + time and the
// server posts it then. Text only from the composer: a photo or
// video attached here is posted right away instead (the composer
// has no media-only upload), and a poll cannot be scheduled —
// both are refused here with a plain message, never silently
// dropped. The API itself accepts media_file_id.
let composerSchedOn = false;
function schedLocalInput(d) {
  const p = n => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) +
    "T" + p(d.getHours()) + ":" + p(d.getMinutes());
}
$("composer-schedule-toggle").onclick = () => {
  composerSchedOn = !composerSchedOn;
  $("composer-schedule").hidden = !composerSchedOn;
  $("composer-schedule-toggle").classList.toggle("on", composerSchedOn);
  if (composerSchedOn) {
    const inp = $("composer-sched-datetime");
    inp.min = schedLocalInput(new Date(Date.now() + 5 * 60000));
    if (!inp.value) {
      inp.value = schedLocalInput(new Date(Date.now() + 3600000));
    }
  }
};
$("composer-sched-send").onclick = async () => {
  const text = $("composer-text").value.trim();
  if (!text && !composerFile) {
    composerStatus("Write something or attach a photo/video first");
    return;
  }
  if (composerFile) {
    composerStatus("Scheduling with a photo/video isn't supported yet — post it now, or remove the attachment to schedule the text");
    return;
  }
  if (composerPoll()) {
    composerStatus("Polls can't be scheduled — post it now, or clear the poll");
    return;
  }
  const val = $("composer-sched-datetime").value;
  if (!val) {
    composerStatus("Pick a date and time first");
    return;
  }
  const at = new Date(val);
  if (isNaN(at.getTime()) || at.getTime() <= Date.now() + 5 * 60000) {
    composerStatus("Pick a time at least 5 minutes from now");
    return;
  }
  try {
    const row = await api("/scheduled-posts", { method: "POST",
      body: JSON.stringify({ text, scheduled_at: at.toISOString() }) });
    composerStatus("Scheduled ✓ — it will post on " +
      new Date(row.scheduled_at).toLocaleString() +
      ". See Scheduled in Settings.");
    setStatus("Post scheduled.");
    $("composer-text").value = "";
    composerSchedOn = false;
    $("composer-schedule").hidden = true;
    $("composer-schedule-toggle").classList.remove("on");
  } catch (e) { composerStatus("Could not schedule the post."); }
};
$("composer-post").onclick = async () => {
  // Phase 348: media posts go through the wizard steps.
  if (composerFiles.length) { openWizard348(); return; }
  const text = $("composer-text").value.trim();
  if (!text && !composerFiles.length) {
    // Phase 26: never a silent no-op — say what is missing, right
    // under the button where the member is looking.
    composerStatus("Write something or attach a photo/video first");
    return;
  }
  // Phase 123: a poll needs a question and at least 2 options.
  const poll = composerPoll();
  if (poll && (!poll.question || poll.options.length < 2)) {
    composerStatus("A poll needs a question and at least 2 options");
    return;
  }
  const btn = $("composer-post");
  btn.disabled = true;
  setBtnState(btn, "loading");
  composerStatus("");
  try {
    if (composerFiles.length > 1) {
      // Phase 171: album — stage each photo (Phase 287: no
      // screening, no post yet), then create one album post.
      btn.textContent = "Uploading…";
      upBar(0, "Preparing…", "busy");
      const ids = [];
      for (let i = 0; i < composerFiles.length; i++) {
        const n = composerFiles.length;
        upBar(Math.round(i / n * 100),
              "Preparing photo " + (i + 1) + "/" + n + "…", "busy");
        const form = new FormData();
        form.append("file", await shrinkForUpload(composerFiles[i]));
        const r = await apiFormProgress("/posts/upload-media", form,
          (pct, stage) => {
            if (stage === "retry")
              upBar(null, "Connection cut — retrying…", "busy");
            else if (stage === "posting")
              upBar(null, "Posting…", "busy");
            else if (pct === null)
              upBar(null, "Posting photo " + (i + 1) + "/" + n + "…", "busy");
            else {
              const all = Math.round((i + pct / 100) / n * 100);
              upBar(all, "Uploading photo " + (i + 1) + "/" + n +
                    "… " + all + "%");
              btn.textContent = "Uploading… " + all + "%";
            }
          }, newUploadId());
        ids.push(r.file_id);
      }
      upBar(100, "Posting…", "busy");
      btn.textContent = "Sending… keep the app open";
      await api("/posts", { method: "POST",
        body: JSON.stringify({ type: "photo", caption: text,
                               media_file_ids: ids }) });
      upBar(100, "Posted ✓", "done");
      setTimeout(() => { $("composer-progress").hidden = true; }, 3000);
      composerFiles = [];
      composerFile = null;
      composerUploadId = null;
      $("composer-file").value = "";
      paintAttach();
      // Phase 123: polls only go with text posts.
      if (composerPollOn) {
        composerStatus("Posted without the poll — polls only go with text posts");
        clearComposerPoll();
      }
    } else if (composerFile) {
      btn.textContent = "Uploading…";
      upBar(0, "Preparing…", "busy");
      const form = new FormData();
      form.append("file", await shrinkForUpload(composerFile));
      form.append("caption", text);
      upBar(0, "Uploading… 0%");
      const res = await apiFormProgress("/posts/upload", form,
        (pct, stage) => {
        if (stage === "retry") {
          upBar(null, "Connection cut — retrying…", "busy");
          btn.textContent = "Retrying… keep the app open";
        } else if (stage === "posting") {
          upBar(null, "Posting…", "busy");
          btn.textContent = "Posting… keep the app open";
        } else if (pct === null) {
          upBar(100, "Posting…", "busy");
          btn.textContent = "Sending… keep the app open";
        } else {
          upBar(pct, "Uploading… " + pct + "%");
          btn.textContent = "Uploading… " + pct + "%";
        }
      }, composerUploadId);
      // Phase 347: photo and video both land directly — the
      // upload call only resolves with the posted post (a slow
      // video job is polled inside apiFormProgress, bar showing
      // Posting… until done), so this is always Posted ✓.
      upBar(100, "Posted ✓", "done");
      setTimeout(() => { $("composer-progress").hidden = true; }, 3000);
      composerFile = null;
      composerFiles = [];
      composerUploadId = null;
      $("composer-file").value = "";
      paintAttach();
      // Phase 123: polls only go with text posts.
      if (composerPollOn) {
        composerStatus("Posted without the poll — polls only go with text posts");
        clearComposerPoll();
      }
    } else {
      // Phase 123: the poll rides on text posts only.
      const body = { type: "text", caption: text };
      if (poll) body.poll = poll;
      upBar(null, "Posting…", "busy");
      await api("/posts", { method: "POST",
        body: JSON.stringify(body) });
      upBar(100, "Posted ✓", "done");
      setTimeout(() => { $("composer-progress").hidden = true; }, 3000);
      clearComposerPoll();
    }
    $("composer-text").value = "";
    setTab("explore");
    loadMe().catch(() => {});
    setBtnState(btn, "success");
  } catch (e) {
    upBar(null, "Not posted — tap Post to try again", "err");
    // Phase 236: a network death is never the member's internet —
    // say so and point at the retry (Post, attachment kept);
    // a 401 shows the sign-in overlay instead of the bare error.
    if (e && e.status === 401) {
      sessionExpired();
      composerStatus("Your session expired — sign in again to post.");
      setStatus("Your session expired — sign in again to post.");
    } else if (e && e.kind === "network") {
      composerStatus("Couldn't reach the server — tap Post to try again." +
                     (e.diagText || ""));
      setStatus("Couldn't reach the server — tap Post to try again.");
    } else {
      composerStatus(e.message || "Could not post.");
      setStatus(e.message || "Could not post.");
    }
    setBtnState(btn, "error");
  }
  btn.disabled = false;
  btn.textContent = "Post";
};
// Phase 204: profile photo goes through the shared hardened
// upload path (progress + once-only fetch retry + upload-id
// dedupe), like the composer.
$("profile-file").onchange = async () => {
  const f = $("profile-file").files[0];
  $("profile-file").value = "";
  if (!f) return;
  const form = new FormData();
  form.append("file", await shrinkForUpload(f));
  const upId = newUploadId();
  const attempt = async () => {
    setStatus("Uploading photo…");
    const r = await apiFormProgress("/me/photo/upload", form,
      pct => { if (pct !== null) setStatus("Uploading photo… " + pct + "%"); },
      upId);
    if (me) me.photo_file_id = r.photo_file_id;
    setStatus("Profile photo updated.");
    if (me) openProfile(me.telegram_id);
  };
  try { await attempt(); }
  catch (e) { showUploadError($("status"), e, attempt, "Could not update the photo."); }
};
// Phase 204: cover photo goes through the shared hardened
// upload path (progress + once-only fetch retry + upload-id
// dedupe), like the composer.
$("cover-file").onchange = async () => {
  const f = $("cover-file").files[0];
  $("cover-file").value = "";
  if (!f) return;
  const form = new FormData();
  form.append("file", await shrinkForUpload(f));
  const upId = newUploadId();
  const attempt = async () => {
    setStatus("Uploading cover…");
    await apiFormProgress("/me/cover/upload", form,
      pct => { if (pct !== null) setStatus("Uploading cover… " + pct + "%"); },
      upId);
    setStatus("Cover photo updated.");
    if (me) openProfile(me.telegram_id);
  };
  try { await attempt(); }
  catch (e) { showUploadError($("status"), e, attempt, "Could not update the cover."); }
};
$("tab-explore").onclick = () => setTab("explore");
$("tab-following").onclick = () => setTab("following");
$("tab-hashtags").onclick = () => setTab("hashtags");
$("feed-more").onclick = () => loadFeed(false);
$("profile-more").onclick = () => loadProfilePosts(false);
$("search-go").onclick = () => runSearch($("search-input").value.trim());
// Phase 63 (owner): pressing Enter in the search bar must search
// too — the button was the only trigger, and the input sits in no
// form, so Enter did nothing at all.
$("search-input").addEventListener("keydown", e => {
  if (e.key === "Enter") {
    e.preventDefault();
    runSearch($("search-input").value.trim());
    $("search-input").blur();
  }
});
$("nav-feed").onclick = () => showView("feed");
$("nav-videos").onclick = () => showView("videos");
$("nav-design").onclick = () => showView("designs");
$("nav-games").onclick = () => showView("games");
$("nav-tasks").onclick = () => showView("tasks");
$("nav-ranks").onclick = () => showView("leaderboard");
$("nav-me").onclick = () => { if (me) openProfile(me.telegram_id); };
// Phase 339: desktop rails. Buttons reuse bottom-nav actions;
// right rail loads real suggestions + trending tags once,
// only on wide screens (CSS hides rails below 1024px).
let deskLoaded = false;
function loadDeskRails() {
  if (deskLoaded || window.innerWidth < 1024) return;
  deskLoaded = true;
  api("/suggested-users?limit=5").then(d => {
    const box = $("desk-suggest"); if (!box) return;
    box.innerHTML = "";
    (d.users || []).forEach(u => {
      u.verified = u.is_verified;
      const sub = (u.username ? "@" + String(u.username)
        .replace(/^@+/, "") + " · " : "") +
        (u.reason || (u.followers + " followers"));
      box.appendChild(personRow(u, sub,
        () => openProfile(u.telegram_id)));
    });
    if (!(d.users || []).length)
      box.innerHTML = "<p class=\"hint\">No suggestions yet.</p>";
  }).catch(() => { const b = $("desk-suggest");
    if (b) b.innerHTML = "<p class=\"hint\">Could not load.</p>"; });
  api("/trending/hashtags").then(d => {
    const box = $("desk-tags"); if (!box) return;
    (d.hashtags || []).slice(0, 8).forEach(h => {
      const chip = document.createElement("button");
      chip.className = "chip trend-tag";
      chip.textContent = "#" + h.tag + " · " + h.count;
      chip.onclick = () => searchTag(h.tag);
      box.appendChild(chip);
    });
    if (!(d.hashtags || []).length)
      box.innerHTML = "<p class=\"hint\">No trending tags yet.</p>";
  }).catch(() => {});
}
document.querySelectorAll("[data-nav]").forEach(b =>
  b.onclick = () => $(b.dataset.nav).click());
$("desk-search").onclick = () => showView("search");
$("desk-trend").onclick = () => showView("trending");
window.addEventListener("resize", loadDeskRails);
loadDeskRails();
  $("hero-search").onclick = () => showView("search");
  $("trend-refresh").onclick = () => loadTrending();
$("vtab-explore").onclick = () => setVTab("explore");
$("vtab-following").onclick = () => setVTab("following");
$("video-more").onclick = () => loadVideos(false);
$("reel-sheet-backdrop").onclick = () => closeReelMenu();
$("saved-back").onclick = () => { if (me) openProfile(me.telegram_id); };
$("shared-back").onclick = () => { if (me) openProfile(me.telegram_id); };
// Phase 114: a scanned profile QR opens the app with a start
// parameter (t.me startapp link, or the WebApp URL's ?startapp=).
// After login, jump straight to that member's profile; a bad id
// just shows the profile view's usual load error.
let startParamRouted = false;
function routeStartParam() {
  if (startParamRouted) return;
  startParamRouted = true;
  let p = "";
  try {
    p = (tg.initDataUnsafe && tg.initDataUnsafe.start_param) || "";
  } catch (e) {}
  if (!p) {
    try { p = new URLSearchParams(location.search).get("startapp") || ""; }
    catch (e) {}
  }
  if (p && p.indexOf("profile_") === 0) {
    const id = parseInt(p.slice(8), 10);
    if (id) { openProfile(id); return true; }
  }
  return false;
}
function bootOk() {
  // Phase 190: disarm watchdog, clear stale #status.
  window.__nxBootDone = true;
  setStatus("");
  loadAnnouncementBar();
  loadFeed(true);
  flushUploadFailures();
  // Phase 146: a deep link (start param) wins; otherwise a
  // reload re-opens the profile the member was viewing.
  if (!routeStartParam()) restoreProfile();
  // Phase 309: Nexa first (short idle) so the mascot appears.
  if (window.requestIdleCallback)
    requestIdleCallback(() => { ensureThree(); }, { timeout: 800 });
  else setTimeout(() => { ensureThree(); }, 800);
  // Phase 340: idle-preload Games assets + Videos page 1
  // after Feed, so both tabs open instantly on tap.
  const idlePreload = () => {
    ensureGamesAssets();
    if (!vidPreload) vidPreload =
      api("/feed?type=video&tab=explore").catch(() => null);
  };
  if (window.requestIdleCallback)
    requestIdleCallback(idlePreload, { timeout: 4000 });
  else setTimeout(idlePreload, 3000);
}
function bootFailed(err) {
  // Phase 190: disarm watchdog.
  window.__nxBootDone = true;
  // Phase 188: Telegram script missing — RETRY reload.
  if (!window.Telegram || !window.Telegram.WebApp) {
    $("status").textContent =
      "Could not reach Telegram. Check your connection, then tap RETRY.";
    $("entry-note").textContent =
      "Telegram did not load, so the app cannot sign you in. If you opened this inside Telegram, tap RETRY to reload; if you opened it in a browser, open Nexora Social from inside Telegram instead.";
    const go = $("entry-go");
    go.disabled = false;
    go.textContent = "↻ RETRY";
    go.onclick = () => location.reload();
    return;
  }
  // Phase 190: server unreachable — RETRY, not Telegram line.
  if (err && (err.name === "AbortError" || err instanceof TypeError ||
              (err.status && err.status >= 500) ||
              /^API 5/.test(err.message || ""))) {
    $("status").textContent =
      "Could not reach the server. Check your connection, then tap RETRY.";
    $("entry-note").textContent =
      "The server did not answer. Tap RETRY to reload — if it keeps happening, the service may be down, so try again in a few minutes.";
    const go = $("entry-go");
    go.disabled = false;
    go.textContent = "\u21bb RETRY";
    go.onclick = () => location.reload();
    return;
  }
  // Phase 229: stale initData 401 — RETRY reload.
  if (err && err.status === 401) {
    $("status").textContent = "Your session expired — please sign in again.";
    $("entry-note").textContent =
      "Telegram signs you in for 1 hour at a time. Tap RETRY to reload — the app will sign you in again.";
    const go = $("entry-go");
    go.disabled = false;
    go.textContent = "\u21bb RETRY";
    go.onclick = () => location.reload();
    return;
  }
  $("status").textContent = "Please open this app from inside Telegram.";
  $("entry-go").disabled = true;
  $("entry-note").textContent =
    "Please open Nexora Social from inside Telegram to continue.";
}
loadMe().then(bootOk).catch((err) => {
  // Phase 210: a pinLocked error means the PIN card is showing —
  // the unlock flow resumes the boot itself, so there is nothing
  // to retry and no failure screen to show.
  if (err && err.pinLocked) return;
  // Phase 76: the first attempt can fail while the free server
  // wakes up — retry once before showing the fallback above.
  setTimeout(() => {
    loadMe().then(bootOk).catch((err2) => {
      if (err2 && err2.pinLocked) return;
      bootFailed(err2);
    });
  }, 2000);
});
// Phase 76 (owner screenshot: every image on the site broken
function markDesignImgFailed(t) {
  const media = t.closest ? t.closest(".design-media") : null;
  if (media) media.classList.add("design-img-failed");
}
// Retry one design image from scratch: clear the once-only
// guards, re-issue the token, rebuild the URL. Used by the
// card's retry button and the sheet's retry button.
async function retryDesignImg(img) {
  if (!img) return;
  const media = img.closest ? img.closest(".design-media") : null;
  if (media) media.classList.remove("design-img-failed");
  delete img.dataset.mtok; delete img.dataset.mr;
  await refreshMediaToken();
  const m = (img.getAttribute("src") || "").match(/\/media\/([^?]+)/);
  // Phase 229: the rebuild carries a cache-buster — the URL no
  // longer changes on refresh, so a bare rebuild may be a no-op.
  if (m) img.src = mediaUrl(decodeURIComponent(m[1]),
      {thumb: (img.getAttribute("src") || "").includes("w=480"), bust: true});
}
document.addEventListener("error", async (e) => {
  const t = e.target;
  if (!t || (t.tagName !== "IMG" && t.tagName !== "VIDEO")) return;
  const src = t.getAttribute("src") || "";
  if (!src.includes("/media/")) return;
  // Phase 229 (audit #19): the token no longer rides in the URL
  const m = src.match(/\/media\/([^?]+)/);
  if (m && !t.dataset.mtok) {
    t.dataset.mtok = "1";
    await refreshMediaToken();
    t.dataset.mr = 1;
    t.src = mediaUrl(decodeURIComponent(m[1]),
                     {thumb: src.includes("w=480"), bust: true});
    return;
  }
  const tries = Number(t.dataset.mr || 0);
  if (tries >= 3) { markDesignImgFailed(t); return; }
  t.dataset.mr = tries + 1;
  const bust = (src.includes("?") ? "&r=" : "?r=") + (tries + 1);
  setTimeout(() => { t.src = src + bust; }, 800 * (tries + 1));
}, true);
// ---------------------------------------------------- entry (Sign Up/Login) ---
// Neumorphic entry screens in the owner's chosen design (Oct 31).
// Inside Telegram there is no password: Telegram itself is the secure
// sign-in, so the fields show the member's real name/username and the
// button simply enters the app. "Remember me" skips this screen on
// future opens; without it, the screen greets every fresh open.
let entryMode = "login";
function paintEntry() {
  const signup = entryMode === "signup";
  $("entry-title").textContent = signup ? "Sign Up" : "Login";
  $("entry-sub").textContent = signup
    ? "Create your account" : "Sign in to your account";
  $("entry-go").textContent = signup ? "CREATE ACCOUNT" : "SIGN IN";
  $("entry-switch-text").textContent = signup
    ? "Already have an account?" : "Don't have an account?";
  $("entry-toggle").textContent = signup ? "Login" : "Sign up";
  $("entry-field-name").hidden = !signup;
  $("entry-remember-row").hidden = signup;
}
$("entry-toggle").onclick = e => {
  e.preventDefault();
  entryMode = entryMode === "signup" ? "login" : "signup";
  paintEntry();
};
$("entry-forgot").onclick = e => {
  e.preventDefault();
  $("entry-note").textContent =
    "No password to reset — your Telegram account is your key. 🔐";
};
$("entry-go").onclick = () => {
  if ($("entry-remember").checked) localStorage.setItem("nx_remember", "1");
  else localStorage.removeItem("nx_remember");
  sessionStorage.setItem("nx_entered", "1");
  $("entry-screen").hidden = true;
};
if (localStorage.getItem("nx_remember") === "1" ||
    sessionStorage.getItem("nx_entered") === "1") {
  $("entry-screen").hidden = true;
}
paintEntry();
// --- glassy sidebar (P39) --
function openSidebar() {
  $("glassbar").classList.add("open");
  updateBackButton();
  // Phase 48: the inline top belongs to the dragged pill spot;
  // the open panel always docks to the top of its side.
  $("glassbar").style.top = "";
  $("gb-backdrop").hidden = false;
  $("app-scroll").classList.add("sidebar-open");  // Phase 246: lock the feed scroll
  syncSidebarActive();
  api("/me/saved").then(list => {
    const b = $("badge-saved");
    b.textContent = list.length;
    b.hidden = !list.length;
  }).catch(() => {});
  api("/me/shared").then(list => {
    const b = $("badge-shared");
    b.textContent = list.length;
    b.hidden = !list.length;
  }).catch(() => {});
}
function closeSidebar() {
  $("glassbar").classList.remove("open");
  updateBackButton();
  $("gb-backdrop").hidden = true;
  $("app-scroll").classList.remove("sidebar-open");  // Phase 246: unlock the feed scroll
  gbRestorePos();  // Phase 48: the pill returns to its dragged spot
}
function toggleSidebar() {
  if ($("glassbar").classList.contains("open")) closeSidebar();
  else openSidebar();
}
function syncSidebarActive() {
  // Phase 184 (audit L22): admin / chat / assistant / settings /
  // blood / skills / habits all have sidebar entries (data-go)
  // but were
  // missing here, so the sidebar wrongly highlighted Feed.
  const current = ["feed", "videos", "designs", "search", "tasks",
    "leaderboard", "profile", "saved", "shared", "games", "game",
    "nearby", "messages", "notifications", "qr", "trending",
    "admin", "chat", "assistant", "settings", "blood", "skills",
    "habits", "services", "challenge90"]
    .find(v => { const el = $("view-" + v); return el && !el.hidden; }) || "feed";
  // Phase 184 (audit L22): "chat" has no sidebar entry of its
  // own — it opens from Messages — so Messages stays highlighted
  // while chatting (same idea as "game" -> "games" above).
  const key = current === "game" ? "games"
    : current === "chat" ? "messages" : current;
  document.querySelectorAll(".gb-item[data-go]").forEach(b =>
    b.classList.toggle("active", b.dataset.go === key));
}
function paintGlassFoot() {
  if (!me) return;
  const av = $("gb-foot-avatar");
  av.innerHTML = "";
  av.appendChild(avatarEl(me.first_name, me.telegram_id, false,
                          me.photo_file_id));
  $("gb-foot-name").textContent = me.first_name || "Member";
}
$("gb-toggle").onclick = toggleSidebar;
$("gb-backdrop").onclick = closeSidebar;
// --- draggable sidebar (P48) --
// Owner: the sidebar must be movable — drag it wherever is
// convenient. The COLLAPSED pill can be dragged anywhere on
// screen; on release it snaps to the nearer edge (left/right)
// and keeps its height, and the open panel grows from that
// same side. The spot persists in localStorage (nx_gb_pos).
const gbBar = $("glassbar");
let gbDrag = null, gbSuppressClick = false;
function gbClampY(y, h) {
  // Phase 311 (owner: sidebar must drag anywhere like before):
  // free drag restored — only screen-edge safety so the pill
  // cannot be lost off-screen (original Phase 48 clamp).
  return Math.max(44, Math.min((h || 88) - 44, y));
}
function gbApplyPos(side, y) {
  gbBar.classList.toggle("gb-right", side === "right");
  gbBar.style.top = y + "px";
}
function gbRestorePos() {
  try {
    const p = JSON.parse(localStorage.getItem("nx_gb_pos") || "null");
    if (p && (p.side === "left" || p.side === "right") &&
        isFinite(p.y)) {
      gbApplyPos(p.side, gbClampY(p.y, window.innerHeight));
    }
  } catch (e) {}
}
gbRestorePos();
gbBar.addEventListener("pointerdown", e => {
  if (gbBar.classList.contains("open")) return;
  const r = gbBar.getBoundingClientRect();
  gbDrag = { id: e.pointerId, sx: e.clientX, sy: e.clientY,
             cx: r.left + r.width / 2, cy: r.top + r.height / 2,
             nx: null, ny: null, moved: false,
             onItem: !!e.target.closest(".gb-item, #gb-foot") };
});
window.addEventListener("pointermove", e => {
  if (!gbDrag || e.pointerId !== gbDrag.id) return;
  const dx = e.clientX - gbDrag.sx, dy = e.clientY - gbDrag.sy;
  if (!gbDrag.moved && Math.hypot(dx, dy) < 12) return;
  gbDrag.moved = true;
  gbBar.classList.add("gb-drag");
  gbDrag.nx = gbDrag.cx + dx;
  gbDrag.ny = gbDrag.cy + dy;
  gbBar.style.left = (gbDrag.nx - gbBar.offsetWidth / 2) + "px";
  gbBar.style.top = (gbDrag.ny - gbBar.offsetHeight / 2) + "px";
  gbBar.style.transform = "none";
});
function gbEndDrag(e) {
  if (!gbDrag || e.pointerId !== gbDrag.id) return;
  const d = gbDrag;
  gbDrag = null;
  gbBar.classList.remove("gb-drag");
  if (!d.moved) {
    // Phase 62 (owner: the sidebar often ignores the first tap):
    // a tap anywhere on the collapsed pill now opens it — before,
    // only the small chevron button did, and a slightly wobbly tap
    // counted as a drag and ate the click. Taps that land on rail
    // items keep their own click actions (navigation).
    if (e.type === "pointerup" && !d.onItem) {
      gbSuppressClick = true;
      toggleSidebar();
    }
    return;
  }
  gbSuppressClick = true;
  const side = d.nx < window.innerWidth / 2 ? "left" : "right";
  const y = gbClampY(d.ny, window.innerHeight);
  gbBar.style.left = "";
  gbBar.style.transform = "";
  gbApplyPos(side, y);
  try {
    localStorage.setItem("nx_gb_pos",
                         JSON.stringify({ side, y }));
  } catch (err) {}
}
window.addEventListener("pointerup", gbEndDrag);
window.addEventListener("pointercancel", gbEndDrag);
gbBar.addEventListener("click", e => {
  if (gbSuppressClick) {
    gbSuppressClick = false;
    e.stopPropagation();
    e.preventDefault();
  }
}, true);
document.querySelectorAll(".gb-item[data-go]").forEach(b => {
  b.onclick = () => {
    const go = b.dataset.go;
    closeSidebar();
    // Phase 146: "My Profile" must open the viewer's own
    // profile — showView("profile") alone would keep showing
    // whichever profile was last rendered.
    if (go === "profile" && me) openProfile(me.telegram_id);
    else showView(go);
    if (go === "profile") loadMe();
  };
});
$("gb-foot").onclick = () => {
  closeSidebar();
  // Phase 146: same as the sidebar "My Profile" item — open
  // the viewer's own profile, not the last-rendered one.
  if (me) openProfile(me.telegram_id); else showView("profile");
  loadMe();
};
$("gb-official").onclick = () => {
  closeSidebar();
  startActAs(1, "Nexora Social (Official)");
};
$("gb-logout").onclick = () => {
  closeSidebar();
  localStorage.removeItem("nx_remember");
  sessionStorage.removeItem("nx_entered");
  // Phase 23: logging out FULLY returns to the owner's own ID — any
  // act-as session ends here, so the next login is purely his own
  // account (with the Admin Panel), never a leftover identity.
  sessionStorage.removeItem("nx_actas");
  sessionStorage.removeItem("nx_actas_name");
  entryMode = "login";
  paintEntry();
  $("entry-screen").hidden = false;
};
moveNavPill();
// --- admin --
// Owner-only panel (Phase 18). The sidebar item stays hidden unless /auth
// says this account is in ADMIN_IDS; every /admin/* endpoint re-checks
// that server-side, so the panel is a convenience, not the security.
function applyAdminVisibility() {
  const it = $("gb-admin");
  if (it) it.hidden = !(me && me.is_admin);
  const off = $("gb-official");
  if (off) off.hidden = !(me && me.is_admin);
  paintComposerAs();
}
function statCard(label, val) {
  const d = document.createElement("div");
  d.className = "stat-card";
  const n = document.createElement("div");
  n.className = "stat-num"; n.textContent = val;
  const l = document.createElement("div");
  l.className = "stat-label"; l.textContent = label;
  d.append(n, l);
  return d;
}
// --- Phase 20: bell --
// In-app notifications: badge in the hero, list in view-notifications.
function paintBell(count) {
  const b = $("bell-badge");
  if (b) {
    b.hidden = !count;
    b.textContent = count > 99 ? "99+" : String(count || "");
  }
  const g = $("gb-bell-badge");
  if (g) {
    g.hidden = !count;
    g.textContent = count > 99 ? "99+" : String(count || "");
  }
  gbBellCount = count || 0;
  paintGbDot();
}
async function refreshBell() {
  try {
    const r = await api("/me/notifications?limit=1");
    paintBell(r.unread_count);
  } catch (e) { /* badge just stays as-is */ }
}
let notifCursor = null;
let notifFilter = "all";
// Phase 231: notification type -> line-icon name. Blood + Skills keep
// their emoji by the owner's Phase 220 carve-out; everything else uses
// the icon() set (the 🩸/🤝 tiles keep textContent, the rest get an
// inline SVG - see the tile branch in notifSingleRow).
const NOTIF_ICONS = {
  like: "heart", comment: "message-circle", follow: "users",
  follow_request: "users", share: "send", post_live: "film",
  announcement: "megaphone", verification: "shield", repost: "repeat",
  reply: "reply", tip: "star", mention: "user", message: "message-circle",
  payout: "coins",
};
const NOTIF_EMOJI = { blood_request: "🩸", blood_respond: "🩸", skill_connect: "🤝" };
// Phase 286: count detail under a grouped row ("5 likes").
const NOTIF_COUNT_LABEL = { like: "likes", comment: "comments",
  reply: "replies", repost: "reposts", share: "shares",
  mention: "mentions", tip: "tips" };
const NOTIF_EMPTY = {
  all: ["No notifications yet",
        "Likes, comments, follows and announcements will show here."],
  likes: ["No likes yet", "When someone likes your post, it shows here."],
  comments: ["No comments yet",
             "Comments and replies on your posts show here."],
  follows: ["No follows yet", "New followers show here."],
  announcements: ["No announcements",
                  "Announcements from Nexora Social show here."],
};
function notifName(actor) {
  const nm = document.createElement("span");
  nm.className = "vname";
  const t = document.createElement("b");
  t.className = "vname-text";
  t.textContent = actor.name || "?";
  nm.appendChild(t);
  if (actor.verified) nm.appendChild(verifiedBadge());
  return nm;
}
function notifStack(actors) {
  const st = document.createElement("div");
  st.className = "notif-stack";
  actors.slice(0, 2).forEach(a =>
    st.appendChild(avatarEl(a.name || "?", a.id, false, a.photo)));
  return st;
}
function notifThumb(it) {
  if (!it.post_thumb) return null;
  const th = document.createElement("img");
  th.className = "notif-thumb";
  th.src = mediaUrl(it.post_thumb, {thumb: true});
  th.alt = "";
  th.loading = "lazy";
  th.draggable = false;
  th.onerror = () => th.remove();
  return th;
}
function notifDot() {
  const d = document.createElement("span");
  d.className = "notif-dot";
  return d;
}
function notifAnnounceRow(it) {
  const card = document.createElement("div");
  card.className = "notif-announce" + (it.is_read ? "" : " unread");
  const ic = document.createElement("span");
  ic.className = "notif-announce-ic";
  ic.innerHTML = icon("megaphone");
  const info = document.createElement("div");
  info.className = "notif-info";
  const t = document.createElement("div");
  t.className = "notif-announce-title";
  t.textContent = it.title;
  const m = document.createElement("div");
  m.className = "notif-announce-msg";
  m.textContent = it.message;
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = "Nexora Social · Announcement · " +
    relTime(it.created_at);
  info.append(t, m, s);
  card.append(ic, info);
  if (it.action_label) {
    const b = document.createElement("span");
    b.className = "notif-announce-btn";
    b.textContent = it.action_label;
    card.appendChild(b);
  }
  if (!it.is_read) card.appendChild(notifDot());
  card.style.cursor = "pointer";
  card.onclick = () => {
    card.classList.remove("unread");
    const dot = card.querySelector(".notif-dot");
    if (dot) dot.remove();
    api("/me/announcements/" + it.id + "/read",
        { method: "POST" }).catch(() => {});
    if (it.action_target) showView(it.action_target);
  };
  return card;
}
function notifGroupRow(it) {
  const row = document.createElement("div");
  row.className = "notif-item" + (it.is_read ? "" : " unread");
  row.appendChild(notifStack(it.actors));
  const info = document.createElement("div");
  info.className = "notif-info";
  const t = document.createElement("div");
  t.className = "notif-text";
  it.actors.forEach((a, i) => {
    if (i) t.appendChild(document.createTextNode(", "));
    t.appendChild(notifName(a));
  });
  if (it.others > 0) {
    t.appendChild(document.createTextNode(
      (it.actors.length ? " and " : "") + it.others +
      (it.others === 1 ? " other" : " others")));
  }
  t.appendChild(document.createTextNode(" " + it.text));
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = relTime(it.created_at) + (it.count > 1
    ? " · " + it.count + " " +
      (NOTIF_COUNT_LABEL[it.type] || "notifications") : "");
  info.append(t, s);
  if (it.preview) {
    const p = document.createElement("div");
    p.className = "notif-preview";
    p.textContent = (it.preview_by ? it.preview_by + ": " : "") +
      "“" + it.preview + "”";
    info.appendChild(p);
  }
  row.appendChild(info);
  if (!it.is_read) row.appendChild(notifDot());
  const th = notifThumb(it);
  if (th) row.appendChild(th);
  row.style.cursor = "pointer";
  row.onclick = () => openTopPost(it.post_id);
  return row;
}
function notifSingleRow(it) {
  const row = document.createElement("div");
  row.className = "notif-item" + (it.is_read ? "" : " unread");
  if (it.actor) {
    row.appendChild(avatarEl(it.actor.name || "?", it.actor.id,
                             false, it.actor.photo));
  } else {
    const ic = document.createElement("div");
    ic.className = "avatar notif-ic";
    if (NOTIF_EMOJI[it.type]) ic.textContent = NOTIF_EMOJI[it.type];
    else ic.innerHTML = icon(NOTIF_ICONS[it.type] || "bell");
    row.appendChild(ic);
  }
  const info = document.createElement("div");
  info.className = "notif-info";
  const t = document.createElement("div");
  t.className = "notif-text";
  if (it.actor) {
    t.append(notifName(it.actor),
             document.createTextNode(" " + it.text));
  } else {
    t.textContent = it.text;
  }
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = relTime(it.created_at);
  info.append(t, s);
  row.appendChild(info);
  if (!it.is_read) row.appendChild(notifDot());
  const th = notifThumb(it);
  if (th) row.appendChild(th);
  // Phase 286: Follow back on follow rows (real follow state from
  // the server; a private account gets a follow request instead).
  if ((it.type === "follow" || it.type === "follow_request") &&
      it.actor && it.follow_state !== "following") {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "notif-follow";
    b.textContent = it.follow_state === "requested"
      ? "Requested" : "Follow back";
    b.disabled = it.follow_state === "requested";
    b.onclick = async e => {
      e.stopPropagation();
      b.disabled = true;
      try {
        await api("/users/" + it.actor.id + (it.actor.is_private
          ? "/follow-request" : "/follow"), { method: "POST" });
        b.textContent = it.actor.is_private
          ? "Requested" : "Following";
        setStatus(it.actor.is_private
          ? "Follow request sent." : "Following " +
            (it.actor.name || "them") + ".");
      } catch (err) {
        b.disabled = false;
        setStatus("Could not follow. Try again.");
      }
    };
    row.appendChild(b);
  }
  // Phase 206: a notification whose target is a post opens the
  // post, not the actor's profile.
  if (it.post_id) {
    row.style.cursor = "pointer";
    row.onclick = () => openTopPost(it.post_id);
  } else if (it.actor) {
    row.style.cursor = "pointer";
    row.onclick = () => openProfile(it.actor.id);
  }
  return row;
}
function paintNotifFilters() {
  document.querySelectorAll("#notif-filters [data-nfilter]")
    .forEach(b => b.classList.toggle(
      "active", b.dataset.nfilter === notifFilter));
}
function wireNotifFilters() {
  const box = $("notif-filters");
  if (!box || box.dataset.wired) return;
  box.dataset.wired = "1";
  box.querySelectorAll("[data-nfilter]").forEach(b => {
    b.onclick = () => {
      if (notifFilter === b.dataset.nfilter) return;
      notifFilter = b.dataset.nfilter;
      loadNotifications(true);
    };
  });
}
async function loadNotifications(reset) {
  wireNotifFilters();
  paintNotifFilters();
  const box = $("notif-list");
  if (reset) { box.innerHTML = ""; notifCursor = null; }
  try {
    const r = await api("/me/notifications?limit=50&filter=" +
      notifFilter + (notifCursor ? "&cursor=" + notifCursor : ""));
    notifCursor = r.next_cursor;
    $("notif-more").hidden = !notifCursor;
    (r.items || []).forEach(it => {
      box.appendChild(it.kind === "announcement"
        ? notifAnnounceRow(it)
        : it.kind === "group" ? notifGroupRow(it)
        : notifSingleRow(it));
    });
    const empty = NOTIF_EMPTY[notifFilter] || NOTIF_EMPTY.all;
    $("notif-empty-title").textContent = empty[0];
    $("notif-empty-sub").textContent = empty[1];
    $("notif-empty").hidden = box.children.length > 0;
    fitVerifiedNames(box);
    // Opening the list marks everything read.
    await api("/me/notifications/read", { method: "POST" });
    paintBell(0);
  } catch (e) {
    if (reset) box.textContent = "Could not load notifications.";
    else setStatus("Could not load notifications.");
  }
}
$("notif-more").onclick = () => loadNotifications(false);
$("hero-bell").onclick = () => showView("notifications");
// ------------------------------------------------- Phase 20: act-as mode --
function paintActAs() {
  const on = !!actAsId();
  $("actas-banner").hidden = !on;
  if (on) {
    const at = $("actas-text");
    at.innerHTML = icon("megaphone") + " ";
    at.appendChild(document.createTextNode("Acting as " +
      (sessionStorage.getItem("nx_actas_name") || "a managed user") +
      " — posts, likes, comments and follows are theirs."));
  }
  paintComposerAs();
}
$("actas-stop").onclick = () => stopActAs();
paintActAs();
// --- Phase 25: designs --
// Pinterest-style gallery. Posting is official-only (the server
// enforces it); admins on their own ID get a one-tap switch card,
// the official identity gets the upload card.
let designCursor = null;
let designShuffleSeed = 0;
let designLoading = false;
let designFile = null;
let designUploadId = null;
let currentDesign = null;
function paintDesignAccess() {
  // Phase 34 (owner directive): the upload card belongs to the
  // admin's OWN account only — never while acting as anyone
  // (not even Official). Members simply never see it; they can
  // browse, open, like and copy prompts like any other post.
  const canPost = !!(me && me.is_admin) && !actAsId();
  $("design-upload").hidden = !canPost;
}
function paintDesignLike(d) {
  document.querySelectorAll('[data-did="' + d.id + '"]')
    .forEach(b => {
      b.innerHTML = icon("heart") + " " + d.like_count;
      b.classList.toggle("liked", !!d.liked);
    });
  if (currentDesign && currentDesign.id === d.id) {
    $("ds-like").innerHTML = icon("heart") + " " + d.like_count;
    $("ds-like").classList.toggle("liked", !!d.liked);
  }
}
// Phase 223: the three design stats, unique members per action.
// One chip on the card (glass pill, bottom-right) and one row
// in the detail sheet — small plain text + the line-icon set.
function designStatsHtml(d) {
  return '<span class="ds-stat">' + icon("eye") + " " +
    (d.views || 0) + '</span><span class="ds-stat">' +
    icon("copy") + " " + (d.prompt_copies || 0) +
    '</span><span class="ds-stat">' + icon("download") + " " +
    (d.downloads || 0) + "</span>";
}
function paintDesignSheetStats(d) {
  $("ds-views").innerHTML = icon("eye") + " " +
    (d.views || 0) + " views";
  $("ds-copies").innerHTML = icon("copy") + " " +
    (d.prompt_copies || 0) + " copies";
  $("ds-downloads").innerHTML = icon("download") + " " +
    (d.downloads || 0) + " downloads";
}
function paintDesignStats(d) {
  document.querySelectorAll('[data-dviews="' + d.id + '"]')
    .forEach(el => { el.innerHTML = designStatsHtml(d); });
  if (currentDesign && currentDesign.id === d.id) {
    paintDesignSheetStats(d);
  }
}
// Phase 223: record a design stat event (prompt copy /
// download). Fire-and-forget — a failed record must never
// break the action itself, and the server dedupes per member,
// so a repeat tap never inflates the count.
function recordDesignEvent(d, action) {
  api("/designs/" + d.id + "/" + action, { method: "POST" })
    .then(r => {
      if (action === "copy-prompt") d.prompt_copies = r.prompt_copies;
      else if (action === "download") d.downloads = r.downloads;
      paintDesignStats(d);
    })
    .catch(() => {});
}
async function toggleDesignLike(d) {
  try {
    const r = await api("/designs/" + d.id + "/like",
                        { method: "POST" });
    d.liked = r.liked; d.like_count = r.like_count;
    paintDesignLike(d);
  } catch (e) { setStatus("Could not update the like."); }
}
// --- phase 66: the design
// long-press popup. HOLD a design (owner, Pinterest-style) and four
// round icon buttons float on its right side — every one working:
// 🔍 similar designs, 💬 WhatsApp share, 📤 in-app share, 📌 save.
let lpTimer = null, lpFired = false, lpSX = 0, lpSY = 0;
let popDesign = null, popAnchor = null;
let designSimilar = null;
// Phase 211 (owner: tapping a design opened a DIFFERENT
let designPressed = null;
// Phase 244: whether this press began on a design button.
let designPressOnBtn = false;
let dsFullSeq = 0;
function attachLongPress(el, fire) {
  el.addEventListener("pointerdown", e => {
    lpFired = false; lpSX = e.clientX; lpSY = e.clientY;
    clearTimeout(lpTimer);
    lpTimer = setTimeout(() => {
      lpFired = true; fire();
      setTimeout(() => { lpFired = false; }, 400);
    }, 450);
  });
  const cancel = e => {
    if (e && e.type === "pointermove" &&
        Math.hypot(e.clientX - lpSX, e.clientY - lpSY) < 10) return;
    clearTimeout(lpTimer);
  };
  el.addEventListener("pointermove", cancel);
  el.addEventListener("pointerup", cancel);
  el.addEventListener("pointercancel", cancel);
  el.addEventListener("contextmenu", e => e.preventDefault());
}
function showDesignPop(d, anchorEl) {
  popDesign = d; popAnchor = anchorEl;
  const pop = $("design-pop");
  const r = anchorEl.getBoundingClientRect();
  pop.hidden = false;
  $("design-pop-backdrop").hidden = false;
  updateBackButton();
  const railH = 222;
  let top = r.top + (r.height - railH) / 2;
  top = Math.max(10, Math.min(top, window.innerHeight - railH - 10));
  let left = r.right - 58;
  left = Math.max(8, Math.min(left, window.innerWidth - 56));
  pop.style.top = top + "px";
  pop.style.left = left + "px";
  $("dp-save").classList.toggle("on", !!d.saved);
  if (anchorEl.classList) anchorEl.classList.add("lp-on");
  if (navigator.vibrate) { try { navigator.vibrate(15); } catch (e) {} }
}
function hideDesignPop() {
  $("design-pop").hidden = true;
  $("design-pop-backdrop").hidden = true;
  updateBackButton();
  if (popAnchor && popAnchor.classList)
    popAnchor.classList.remove("lp-on");
  popAnchor = null; popDesign = null;
}
async function designPopSave() {
  const d = popDesign; if (!d) return;
  try {
    const r = await api("/designs/" + d.id + "/save",
                        { method: "POST" });
    d.saved = r.saved;
    $("dp-save").classList.toggle("on", r.saved);
    setStatus(r.saved ? "Design saved — find it in Saved."
                      : "Removed from Saved.");
  } catch (e) { setStatus("Could not save the design."); }
}
function designPopWhatsApp() {
  const d = popDesign; if (!d) return;
  const text = "🎨 " + (d.prompt || "Design").slice(0, 140) +
    "\n— via Nexora Social https://t.me/NexoraSocial_bot";
  const url = "https://wa.me/?text=" + encodeURIComponent(text);
  hideDesignPop();
  if (window.Telegram && tg && tg.openLink) tg.openLink(url);
  else window.open(url, "_blank");
}
function designPopShare() {
  const d = popDesign; if (!d) return;
  hideDesignPop();
  if (!$("design-sheet-wrap").hidden) closeDesignSheet();
  openDesignSharePicker(d);
}
function designPopSimilar() {
  const d = popDesign; if (!d) return;
  hideDesignPop();
  if (!$("design-sheet-wrap").hidden) closeDesignSheet();
  setSimilarMode(d);
  $("app-scroll").scrollTop = 0;
  loadDesigns(true);
}
function setSimilarMode(d) {
  designSimilar = d;
  $("design-similar-bar").hidden = !d;
  if (d) $("design-similar-text").textContent =
    (d.prompt || "this design").slice(0, 42);
}
async function openDesignSharePicker(d) {
  const sheet = $("reel-sheet");
  sheet.innerHTML = "";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.textContent = "Send design to…";
  const searchRow = document.createElement("div");
  searchRow.className = "sheet-search";
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = "Search people…";
  searchRow.appendChild(input);
  const list = document.createElement("div");
  sheet.append(title, searchRow, list);
  const render = users => {
    list.innerHTML = "";
    const visible = users.filter(u => !me || u.telegram_id !== me.telegram_id);
    if (!visible.length) {
      const e = document.createElement("p");
      e.className = "hint";
      e.textContent = "No people here yet. Follow someone, or search by name.";
      list.appendChild(e);
    }
    visible.forEach(u => {
      const r = document.createElement("div");
      r.className = "pick-row";
      const nm = document.createElement("span");
      nm.className = "pick-name";
      const line = document.createElement("span");
      line.className = "vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = u.first_name;
      line.appendChild(nmText);
      if (u.is_verified) line.appendChild(verifiedBadge());
      nm.appendChild(line);
      if (u.username) {
        const sm = document.createElement("small");
        sm.textContent = "@" + u.username;
        nm.appendChild(sm);
      }
      const send = document.createElement("button");
      send.className = "pick-send";
      send.textContent = "Send";
      send.onclick = async () => {
        send.disabled = true;
        try {
          await api("/designs/" + d.id + "/share", { method: "POST",
            body: JSON.stringify({ to_user_id: u.telegram_id }) });
          send.textContent = "Sent ✓";
          send.classList.add("sent");
          setStatus("Design shared with " + u.first_name + ".");
        } catch (e) {
          send.disabled = false;
          setStatus("Could not share the design.");
        }
      };
      r.append(avatarEl(u.first_name, u.telegram_id, false, u.photo_file_id), nm, send);
      list.appendChild(r);
    });
    const cancel = document.createElement("button");
    cancel.className = "sheet-row";
    const ic2 = document.createElement("span");
    ic2.className = "ic";
    ic2.textContent = "✕";
    cancel.append(ic2, document.createTextNode("Cancel"));
    cancel.onclick = () => closeReelMenu();
    list.appendChild(cancel);
    fitVerifiedNames(list);
  };
  try {
    const data = await api("/me/following");
    render(data.users);
  } catch (e) { render([]); }
  let timer = null;
  input.oninput = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = input.value.trim();
      try {
        const dd = q ? await api("/search?q=" + encodeURIComponent(q))
                     : await api("/me/following");
        render(dd.users);
      } catch (e) { /* keep the current list */ }
    }, 250);
  };
  showReelSheet();
}
$("dp-save").onclick = designPopSave;
$("dp-wa").onclick = designPopWhatsApp;
$("dp-share").onclick = designPopShare;
$("dp-similar").onclick = designPopSimilar;
$("design-pop-backdrop").onclick = hideDesignPop;
$("design-similar-clear").onclick = () => {
  setSimilarMode(null); loadDesigns(true);
};
$("app-scroll").addEventListener("scroll",
  () => clearTimeout(lpTimer), { passive: true });
// Phase 67: the sheet's hold target is the media WRAPPER (the
// shield over the image takes the touch, never the <img> itself).
attachLongPress($("ds-media"), () => {
  if (currentDesign) showDesignPop(currentDesign, $("ds-media"));
});
function designCard(d) {
  const el = document.createElement("div");
  el.className = "design-card";
  const img = document.createElement("img");
  img.src = mediaUrl(d.image_file_id, {thumb: true});
  // Phase 189: eager, not lazy — the design IS the card's
  // content, and lazy images inside the gallery's 2-column
  // masonry never fired at all on the owner's phone (Nov 24 +
  // Nov 26: every card text-only, zero-height media area). Feed
  // images keep lazy — they work; do not touch what works.
  img.loading = "eager";
  img.alt = "Design";
  img.draggable = false;
  // Phase 67: a transparent shield over the image takes the touch,
  // so Telegram's WebView never treats a hold as an IMAGE hold and
  // pops its own Open in…/Download/Copy Link menu (owner report).
  const media = document.createElement("div");
  media.className = "design-media";
  const shield = document.createElement("div");
  shield.className = "img-shield";
  // Phase 189: a loaded image clears any earlier failed state;
  // the retry button only shows when the media is marked failed
  // (CSS). It sits above the shield (z-index) so the tap reaches
  // it, and it swallows the tap + the long-press, like the like
  // button (Phase 99).
  img.onload = () => media.classList.remove("design-img-failed");
  const retry = document.createElement("button");
  retry.type = "button";
  retry.className = "design-retry";
  retry.textContent = "↻ Couldn't load — tap to retry";
  retry.onclick = e => { e.stopPropagation(); retryDesignImg(img); };
  retry.addEventListener("pointerdown", e => e.stopPropagation());
  retry.addEventListener("pointerup", e => e.stopPropagation());
  media.append(img, shield, retry);
  // Phase 202 (owner: card text + icons take too much space, the
  const like = document.createElement("button");
  like.className = "design-like design-ov-like" +
    (d.liked ? " liked" : "");
  like.dataset.did = d.id;
  like.innerHTML = icon("heart") + " " + d.like_count;
  like.onclick = e => { e.stopPropagation(); if (lpFired) return;
    toggleDesignLike(d); };
  // Phase 99 (owner): a tap that starts on the react button belongs
  // to the button alone — it must never arm the card's long-press
  // (a slow careful tap used to pop the whole-post menu instead of
  // liking) and never fall through to the card.
  like.addEventListener("pointerdown", e => e.stopPropagation());
  like.addEventListener("pointerup", e => e.stopPropagation());
  // Phase 223: the overlay chip shows all three stats — unique
  // views, prompt copies, downloads — as small line-icon groups.
  // Class + data hook stay the Phase 202 names so the sheet's
  // repaint and the 202 suite keep working unchanged.
  const views = document.createElement("span");
  views.className = "design-views design-ov-views";
  views.dataset.dviews = d.id;
  views.innerHTML = designStatsHtml(d);
  media.append(like, views);
  el.append(media);
  // Phase 66 (owner): HOLD a design and the icon popup appears
  // (Pinterest-style). A fired long-press swallows the tap that
  // would otherwise open the sheet.
  attachLongPress(el, () => showDesignPop(d, el));
  // Phase 211: remember the pressed design — see
  el.addEventListener("pointerdown", e => {
    designPressed = d;
    designPressOnBtn = !!(e.target && e.target.closest &&
      e.target.closest(".design-like, .design-retry"));
  }, true);
  el.onclick = e => { if (lpFired) return;
    if (designPressOnBtn) {
      designPressOnBtn = false; designPressed = null; return;
    }
    if (e.target && e.target.closest &&
        e.target.closest(".design-like")) return;
    openDesignSheet(designPressed || d); designPressed = null; };
  return el;
}
async function loadDesigns(reset) {
  paintDesignAccess();
  const grid = $("design-grid");
  if (reset) {
    // Phase 116: every fresh load mints a new shuffle seed, so a
    // refresh shows the designs in new positions; paging reuses
    // the seed, so one load never repeats or skips a design.
    designShuffleSeed = Math.floor(Math.random() * 1e9);
    designCursor = null; grid.innerHTML = "";
    // Phase 211: the grid is rebuilt — a press target from
    // the old grid is invalid now.
    designPressed = null;
  }
  if (designLoading) return;
  designLoading = true;
  try {
    const url = "/designs?limit=20" +
      (designSimilar ? "&similar_to=" + designSimilar.id : "") +
      "&shuffle=" + designShuffleSeed +
      (designCursor ? "&cursor=" + designCursor : "");
    const r = await api(url);
    r.designs.forEach(d => grid.appendChild(designCard(d)));
    designCursor = r.next_cursor;
    // Phase 116: no more Load More button — the gallery keeps
    // loading itself as you scroll, until every design is shown.
    // The button stays in the DOM (other code references it).
    $("design-more").hidden = true;
    $("design-empty").hidden = grid.children.length > 0;
    maybeLoadMoreDesigns();
  } catch (e) {
    if (reset) { const de = $("design-empty"); de.hidden = false;
      de.textContent = "Designs could not load — tap to retry.";
      de.onclick = () => loadDesigns(true); }
  } finally {
    designLoading = false;
  }
}
// Phase 116: infinite scroll — while the Design gallery is open,
// near the bottom (or when the page is not even scrollable yet)
// the next page loads itself. The guard keeps it to one load.
function maybeLoadMoreDesigns() {
  if ($("view-designs").hidden || designLoading || !designCursor) return;
  const sc = $("app-scroll");
  if (sc.scrollHeight <= sc.clientHeight + 100 ||
      sc.scrollTop + sc.clientHeight >= sc.scrollHeight - 600) {
    loadDesigns(false);
  }
}
$("app-scroll").addEventListener("scroll", maybeLoadMoreDesigns,
                                 { passive: true });
$("design-more").onclick = () => loadDesigns(false);
// Phase 61 (owner): pull-to-refresh on the Design gallery — pull
// down from the very top and the gallery reloads fresh; the server
// orders the fresh page by the member's interests (Phase 61 API).
(() => {
  const sc = $("app-scroll");
  const ind = $("design-ptr");
  if (!sc || !ind) return;
  let startY = null, pull = 0, busy = false;
  const THRESH = 70;
  sc.addEventListener("touchstart", e => {
    if (busy || $("view-designs").hidden || sc.scrollTop > 0) return;
    startY = e.touches[0].clientY;
    pull = 0;
  }, { passive: true });
  sc.addEventListener("touchmove", e => {
    if (startY === null || busy) return;
    const dy = e.touches[0].clientY - startY;
    if (dy <= 0 || sc.scrollTop > 0) {
      startY = null;
      ind.hidden = true;
      ind.style.height = "0px";
      return;
    }
    e.preventDefault();
    pull = dy;
    ind.hidden = false;
    ind.style.height = Math.min(dy * 0.6, 84) + "px";
    ind.textContent = dy >= THRESH ? "↑ Release to refresh"
                                   : "↓ Pull to refresh";
  }, { passive: false });
  const finish = async () => {
    if (startY === null) return;
    const go = pull >= THRESH && !busy;
    startY = null;
    pull = 0;
    if (!go) {
      ind.hidden = true;
      ind.style.height = "0px";
      return;
    }
    busy = true;
    ind.hidden = false;
    ind.style.height = "40px";
    ind.textContent = "⟳ Refreshing…";
    await loadDesigns(true);
    ind.hidden = true;
    ind.style.height = "0px";
    busy = false;
  };
  sc.addEventListener("touchend", finish);
  sc.addEventListener("touchcancel", finish);
})();
// Phase 72 (owner): pull-to-refresh on EVERY main page, just
// like Design's — pulling down from the top reloads whichever
// page is open with its own loader. Design keeps its own
// handler above; views without a loader (search, games, chat,
// assistant) are skipped.
(() => {
  const sc = $("app-scroll");
  const ind = $("ptr-global");
  if (!sc || !ind) return;
  const LOADERS = {
    feed: () => loadFeed(true),
    videos: () => loadVideos(true),
    tasks: () => loadTasks(),
    leaderboard: () => loadRanks(),
    saved: () => loadSaved(),
    shared: () => loadShared(),
    notifications: () => loadNotifications(true),
    messages: () => loadMessages(),
    // Phase 146 (owner): pull-to-refresh on a profile re-opens
    // the profile being viewed — the old code always opened
    // the viewer's own profile instead.
    profile: () => { if (profileId) openProfile(profileId);
                     else if (me) openProfile(me.telegram_id); },
    admin: () => loadAdmin(),
    services: () => loadServices(),
    challenge90: () => loadChallenge90(),
  };
  let startY = null, pull = 0, busy = false;
  const THRESH = 70;
  const current = () => Object.keys(LOADERS)
    .find(v => { const el = $("view-" + v); return el && !el.hidden; });
  // Phase 125: the Videos page scrolls inside its own fixed overlay
  // (#view-videos), so #app-scroll never moves there and the old
  // scrollTop guard never disarmed — every upward drag was eaten as
  // a pull-to-refresh. Guard on the scroller of the open view.
  const topScroller = () => current() === "videos"
    ? document.getElementById("view-videos") : sc;
  sc.addEventListener("touchstart", e => {
    if (busy || !current() || topScroller().scrollTop > 0) return;
    startY = e.touches[0].clientY;
    pull = 0;
  }, { passive: true });
  sc.addEventListener("touchmove", e => {
    if (startY === null || busy) return;
    const dy = e.touches[0].clientY - startY;
    if (dy <= 0 || topScroller().scrollTop > 0) {
      startY = null;
      ind.hidden = true;
      ind.style.height = "0px";
      return;
    }
    e.preventDefault();
    pull = dy;
    ind.hidden = false;
    ind.style.height = Math.min(dy * 0.6, 84) + "px";
    ind.textContent = dy >= THRESH ? "↑ Release to refresh"
                                   : "↓ Pull to refresh";
  }, { passive: false });
  const finish = async () => {
    if (startY === null) return;
    const go = pull >= THRESH && !busy;
    const view = current();
    startY = null;
    pull = 0;
    if (!go || !view) {
      ind.hidden = true;
      ind.style.height = "0px";
      return;
    }
    busy = true;
    ind.hidden = false;
    ind.style.height = "40px";
    ind.textContent = "⟳ Refreshing…";
    try { await LOADERS[view](); } catch (e) { /* keep the page */ }
    ind.hidden = true;
    ind.style.height = "0px";
    busy = false;
  };
  sc.addEventListener("touchend", finish);
  sc.addEventListener("touchcancel", finish);
})();
function openDesignSheet(d) {
  const isNew = !currentDesign || currentDesign.id !== d.id;
  currentDesign = d;
  // Phase 189: a new design starts clean — a failed state (or
  // spent retry guards) from the previous design must not linger.
  const dsMedia = $("ds-media");
  if (dsMedia) dsMedia.classList.remove("design-img-failed");
  const dsImg = $("ds-img");
  delete dsImg.dataset.mtok; delete dsImg.dataset.mr;
  // Phase 211: thumb first, then the full size. The 480px
  dsImg.src = mediaUrl(d.image_file_id, {thumb: true});
  const fullToken = ++dsFullSeq;
  const full = new Image();
  full.onload = () => {
    if (fullToken !== dsFullSeq || !currentDesign ||
        currentDesign.id !== d.id) return;
    delete dsImg.dataset.mtok; delete dsImg.dataset.mr;
    dsImg.src = mediaUrl(d.image_file_id);
  };
  full.src = mediaUrl(d.image_file_id);
  // Phase 31 (owner request): the caption opens PARTLY — a few
  // lines — and "See more" unfolds the rest, Pinterest-style.
  const promptEl = $("ds-prompt");
  promptEl.textContent = d.prompt || "(no prompt saved)";
  promptEl.classList.add("clamped");
  $("ds-more").textContent = "See more";
  paintDesignSheetStats(d);
  $("ds-like").innerHTML = icon("heart") + " " + d.like_count;
  $("ds-like").classList.toggle("liked", !!d.liked);
  $("ds-remove").hidden = !(me && (me.telegram_id === 1 || me.is_admin));
  // Phase 46: only the admin, on his own account (never while
  // acting as someone), may edit a design — the Phase 34 rule.
  $("ds-edit").hidden = !(me && me.is_admin && !actAsId());
  $("ds-edit-box").hidden = true;
  $("ds-edit-status").textContent = "";
  dsEditFile = null;
  $("ds-copy").innerHTML = icon("copy") + " Copy Prompt";
  $("ds-download").innerHTML = icon("download") + " Download";
  $("design-sheet-wrap").hidden = false;
  $("app-scroll").classList.add("sheet-open");
  updateBackButton();
  // "See more" only earns its place when the prompt truly overflows.
  requestAnimationFrame(() => {
    $("ds-more").hidden =
      promptEl.scrollHeight <= promptEl.clientHeight + 2;
  });
  // Phase 115: a new design starts at the top of the sheet and
  // earns its own related set below; a refresh of the SAME design
  // (like / edit save) keeps its scroll place and its set.
  if (isNew) {
    $("design-sheet").scrollTop = 0;
    loadRelatedDesigns(d);
  }
  // Opening the sheet is the design's view (unique per member).
  markViewed("designs", d.id, views => {
    d.views = views;
    paintDesignStats(d);
  });
}
function closeDesignSheet() {
  $("design-sheet-wrap").hidden = true;
  if ($("reel-sheet-wrap").hidden)
    $("app-scroll").classList.remove("sheet-open");
  updateBackButton();
  currentDesign = null;
  // Phase 211: clear the sheet image — the previous design
  // must not linger into the next open (see openDesignSheet
  // above). Also invalidates any full-size preload still
  // in flight.
  const dsImg = $("ds-img");
  if (dsImg) {
    dsImg.removeAttribute("src");
    delete dsImg.dataset.mtok; delete dsImg.dataset.mr;
  }
  dsFullSeq++;
}
// Phase 115 (owner: Pinterest-style related designs under an opened
// design): the sheet's "More like this" strip — the server's
// similar_to ranking (prompt-word overlap, the same engine as the
// 🔍 Similar button) — as image-only thumbnails; tapping one opens
// that design in the sheet, which then loads its own related set.
let dsRelatedSeq = 0;
async function loadRelatedDesigns(d) {
  const box = $("ds-related");
  const grid = $("ds-related-grid");
  const token = ++dsRelatedSeq;
  grid.innerHTML = "";
  // Phase 211: the strip is rebuilt — a press target from
  // the old strip is invalid now.
  designPressed = null;
  box.hidden = true;
  try {
    const r = await api("/designs?similar_to=" + d.id + "&limit=12");
    if (token !== dsRelatedSeq || !currentDesign ||
        currentDesign.id !== d.id) return;
    (r.designs || []).forEach(rel => {
      const card = document.createElement("div");
      card.className = "design-card";
      const media = document.createElement("div");
      media.className = "design-media";
      const img = document.createElement("img");
      img.src = mediaUrl(rel.image_file_id, {thumb: true});
      // Phase 189: eager, like the gallery card — same
      // never-load failure mode in the masonry strip.
      img.loading = "eager";
      img.alt = "Design";
      img.draggable = false;
      const shield = document.createElement("div");
      shield.className = "img-shield";
      img.onload = () => media.classList.remove("design-img-failed");
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "design-retry";
      retry.textContent = "↻ Couldn't load — tap to retry";
      retry.onclick = e => { e.stopPropagation(); retryDesignImg(img); };
      retry.addEventListener("pointerdown", e => e.stopPropagation());
      retry.addEventListener("pointerup", e => e.stopPropagation());
      media.append(img, shield, retry);
      card.append(media);
      // Phase 211: same pressed-design capture as the
      // gallery card — the strip is the same 2-column
      // masonry, so the same mis-target can happen here.
      // Phase 244: same capture-phase guard as the gallery
      // card (the retry button can retarget the same way).
      card.addEventListener("pointerdown", e => {
        designPressed = rel;
        designPressOnBtn = !!(e.target && e.target.closest &&
          e.target.closest(".design-retry"));
      }, true);
      card.onclick = () => {
        if (designPressOnBtn) {
          designPressOnBtn = false; designPressed = null; return;
        }
        openDesignSheet(designPressed || rel); designPressed = null;
      };
      grid.appendChild(card);
    });
    box.hidden = grid.children.length === 0;
  } catch (e) { /* related is a bonus, never the view itself */ }
}
$("design-sheet-backdrop").onclick = closeDesignSheet;
$("ds-close").onclick = closeDesignSheet;
// Phase 189: the sheet's retry button + load clearing,
// mirroring the gallery card. The sheet image is static HTML,
// so it is wired once here instead of per card.
$("ds-retry").onclick = () => retryDesignImg($("ds-img"));
$("ds-img").onload = () => {
  const m = $("ds-media");
  if (m) m.classList.remove("design-img-failed");
};
$("ds-more").onclick = () => {
  const el = $("ds-prompt");
  const clamped = el.classList.toggle("clamped");
  $("ds-more").textContent = clamped ? "See more" : "See less";
};
$("ds-like").onclick = () => {
  if (currentDesign) toggleDesignLike(currentDesign);
};
async function copyText(t) {
  try { await navigator.clipboard.writeText(t); return true; }
  catch (e) {
    const ta = document.createElement("textarea");
    ta.value = t;
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e2) {}
    ta.remove();
    return ok;
  }
}
$("ds-copy").onclick = async () => {
  if (!currentDesign) return;
  const d = currentDesign;
  const ok = await copyText(d.prompt || "");
  $("ds-copy").innerHTML = ok ? icon("check") + " Copied!"
    : icon("copy") + " Copy Prompt";
  if (ok) {
    setStatus("Prompt copied — paste it anywhere.");
    recordDesignEvent(d, "copy-prompt");
  }
};
// Phase 110 (owner: the anchor download silently does nothing
// in the Telegram WebView): use Telegram's native downloadFile
// (WebApp 8.0+) — the client shows its own download popup and
// reports back whether the download started — and show the
// outcome on the button. Fallbacks: openLink on old Telegram,
// the anchor on desktop browsers.
$("ds-download").onclick = async () => {
  if (!currentDesign) return;
  const d = currentDesign;
  const btn = $("ds-download");
  if (btn.dataset.busy) return;
  const url = location.origin + mediaUrl(currentDesign.image_file_id);
  const done = () => {
    // Phase 223: the download really started — count it once
    // per member (the server dedupes). The open-in-browser
    // fallback below cannot be observed, so it is not counted.
    delete btn.dataset.busy;
    btn.innerHTML = icon("check") + " Downloaded!";
    setStatus("Image downloaded — check your gallery / Downloads.");
    recordDesignEvent(d, "download");
    setTimeout(() => {
      btn.innerHTML = icon("download") + " Download";
    }, 4000);
  };
  const anchorDownload = () => {
    const a = document.createElement("a");
    a.href = url;
    a.download = "";
    document.body.appendChild(a);
    a.click();
    a.remove();
    done();
  };
  const openInBrowser = () => {
    if (window.Telegram && tg && tg.openLink) {
      tg.openLink(url);
      delete btn.dataset.busy;
      btn.innerHTML = icon("download") + " Download";
      setStatus("Opened in your browser — save the image from there.");
    } else anchorDownload();
  };
  btn.dataset.busy = "1";
  btn.innerHTML = icon("download") + " Downloading…";
  try {
    if (window.Telegram && tg && tg.downloadFile) {
      let ext = "jpg";
      try {
        const head = await fetch(url, { method: "HEAD" });
        const ct = (head.headers.get("content-type") || "").toLowerCase();
        if (ct.includes("png")) ext = "png";
        else if (ct.includes("webp")) ext = "webp";
        else if (ct.includes("gif")) ext = "gif";
      } catch (e) {}
      tg.downloadFile(
        { url, file_name: "nexora-design-" + currentDesign.id + "." + ext },
        (downloading) => {
          if (downloading) done();
          else {
            delete btn.dataset.busy;
            btn.innerHTML = icon("download") + " Download";
            setStatus("Download cancelled.");
          }
        });
    } else openInBrowser();
  } catch (e) {
    openInBrowser();
  }
};
$("ds-remove").onclick = async () => {
  if (!currentDesign) return;
  if (!confirm("Remove this design from the gallery?")) return;
  const id = currentDesign.id;
  try {
    if (me.telegram_id === 1) {
      await api("/designs/" + id, { method: "DELETE" });
    } else {
      await api("/admin/designs/" + id, { method: "DELETE" });
    }
    closeDesignSheet();
    loadDesigns(true);
  } catch (e) { setStatus("Could not remove the design."); }
};
// Phase 46: edit a posted design — prompt text and/or a
// replacement image, from the detail sheet (admin only).
let dsEditFile = null;
$("ds-edit").onclick = () => {
  if (!currentDesign) return;
  const box = $("ds-edit-box");
  box.hidden = !box.hidden;
  if (!box.hidden) {
    $("ds-edit-prompt").value = currentDesign.prompt || "";
    if (paintDsEditCount) paintDsEditCount();
    $("ds-edit-status").textContent = "";
  }
};
$("ds-edit-img").onclick = () => $("ds-edit-file").click();
$("ds-edit-file").onchange = () => {
  dsEditFile = $("ds-edit-file").files[0] || null;
  $("ds-edit-file").value = "";
  $("ds-edit-status").textContent = dsEditFile
    ? "New image picked: " + dsEditFile.name : "";
};
$("ds-edit-save").onclick = async () => {
  if (!currentDesign) return;
  const st = $("ds-edit-status");
  const form = new FormData();
  form.append("prompt", $("ds-edit-prompt").value);
  if (dsEditFile) {
    st.textContent = "Uploading…";
    form.append("file", await shrinkForUpload(dsEditFile));
  }
  const upId = newUploadId();
  const attempt = async () => {
    // Phase 204: design edit goes through the shared hardened
    // upload path (progress + once-only fetch retry + upload-id
    // dedupe), like the design post.
    const updated = await apiFormProgress(
      "/designs/" + currentDesign.id + "/edit", form,
      pct => { st.textContent = pct === null ? "Uploading…"
        : "Uploading… " + pct + "%"; }, upId);
    dsEditFile = null;
    setStatus("Design updated.");
    openDesignSheet(updated);
    loadDesigns(true);
  };
  try { await attempt(); }
  catch (e) { showUploadError(st, e, attempt, "Could not save the changes."); }
};
$("design-pick").onclick = () => $("design-file").click();
$("design-file").onchange = () => {
  designFile = $("design-file").files[0] || null;
  designUploadId = designFile ? newUploadId() : null;
  const chip = $("design-attach");
  chip.hidden = !designFile;
  chip.innerHTML = designFile ? icon("image") + " " : "";
  if (designFile) chip.appendChild(document.createTextNode(designFile.name));
  $("design-status").textContent = "";
};
// Phase 84 (owner): long prompts were silently cut at 2,000
// characters — the limit is now 10,000, and a live counter
// under each prompt box shows where you stand.
function wireCharCount(inputId, countId) {
  const ta = $(inputId), el = $(countId);
  if (!ta || !el) return;
  const paint = () => { el.textContent =
    ta.value.length + " / " + ta.maxLength; };
  ta.addEventListener("input", paint);
  paint();
  return paint;
}
const paintDesignCount = wireCharCount("design-prompt",
                                       "design-prompt-count");
const paintDsEditCount = wireCharCount("ds-edit-prompt",
                                       "ds-edit-count");
$("design-post").onclick = async () => {
  if (!designFile) {
    $("design-status").textContent = "Pick a design image first";
    return;
  }
  const btn = $("design-post");
  btn.disabled = true;
  setBtnState(btn, "loading");
  const fd = new FormData();
  fd.append("file", await shrinkForUpload(designFile));
  fd.append("prompt", $("design-prompt").value.trim());
  const attempt = async () => {
    await apiFormProgress("/designs/upload", fd,
      pct => { $("design-status").textContent = pct === null
        ? "Sending… keep the app open"
        : "Uploading… " + pct + "%"; }, designUploadId);
    designFile = null;
    designUploadId = null;
    $("design-file").value = "";
    $("design-attach").hidden = true;
    $("design-prompt").value = "";
    if (paintDesignCount) paintDesignCount();
    $("design-status").textContent = "Design posted";
    setBtnState(btn, "success"); // Phase 215: design posted
    loadDesigns(true);
  };
  try { await attempt(); }
  catch (e) {
    // Phase 236: the old catch hid every cause behind one fixed
    // line ("designs are images only") — a network death looked
    // like a wrong file type. Show the real cause + a retry.
    showUploadError($("design-status"), e, attempt,
      "Upload failed — designs are images only, up to 20 MB.");
    setBtnState(btn, "error");
  }
  btn.disabled = false;
};
// --- Phase 19: dashboard
function relTime(iso) {
  if (!iso) return "never";
  const then = new Date(iso + (iso.endsWith("Z") ? "" : "Z")).getTime();
  const diff = Math.max(0, Date.now() - then);
  if (diff < 60000) return "just now";
  if (diff < 3600000) return Math.floor(diff / 60000) + "m ago";
  if (diff < 86400000) return Math.floor(diff / 3600000) + "h ago";
  return Math.floor(diff / 86400000) + "d ago";
}
function barRows(box, rows, fmt) {
  box.innerHTML = "";
  if (!rows.length) {
    box.innerHTML = '<p class="hint">No data yet.</p>';
    return;
  }
  const max = Math.max(...rows.map(r => r.count), 1);
  rows.forEach(r => {
    const row = document.createElement("div");
    row.className = "bar-row";
    const lab = document.createElement("span");
    lab.className = "bar-label"; lab.textContent = r.label;
    const track = document.createElement("div");
    track.className = "bar-track";
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    fill.style.width = Math.max(3, r.count / max * 100) + "%";
    track.appendChild(fill);
    const val = document.createElement("span");
    val.className = "bar-val";
    val.textContent = fmt ? fmt(r.count) : r.count;
    row.append(lab, track, val);
    box.appendChild(row);
  });
}
async function loadDashboard() {
  const tiles = $("dash-tiles");
  try {
    const d = await api("/admin/dashboard");
    tiles.innerHTML = "";
    [["Total members", d.total_members], ["New today", d.new_today],
     ["Active now", d.active_now], ["Active (1h)", d.active_last_hour],
     ["Active today", d.active_today], ["Posts", d.posts],
     ["Managed", d.managed_members || 0],
     ["Ads today", d.ads_today], ["Ads total", d.ads_total],
     ["Time today", fmtDur(d.time_today_seconds)],
     ["Avg / member", fmtDur(d.avg_time_today_seconds)]
    ].forEach(([l, v]) => tiles.appendChild(statCard(l, v)));
    // Phase 43: the hero banner mirrors the headline numbers.
    const ahM = $("ah-members"); if (ahM) ahM.textContent = d.total_members;
    const ahA = $("ah-active"); if (ahA) ahA.textContent = d.active_now;
    const ahP = $("ah-posts"); if (ahP) ahP.textContent = d.posts;
    syncObsDial();
    const dayLabel = iso => {
      const dt = new Date(iso + "T00:00:00");
      return dt.toLocaleDateString(undefined, { day: "numeric", month: "short" });
    };
    barRows($("dash-signups"),
      d.signups_14d.map(r => ({ label: dayLabel(r.day), count: r.count })));
    barRows($("dash-active"),
      d.active_14d.map(r => ({ label: dayLabel(r.day), count: r.count })));
    barRows($("dash-countries"),
      d.countries.map(r => ({ label: r.name, count: r.count })));
    barRows($("dash-languages"),
      d.languages.map(r => ({ label: r.name, count: r.count })));
    const tt = $("dash-top-time");
    tt.innerHTML = "";
    if (!d.top_time_today.length) {
      tt.innerHTML = '<p class="hint">Nobody has spent time yet today.</p>';
    }
    d.top_time_today.forEach(u => {
      const row = document.createElement("div");
      row.className = "bar-row";
      const lab = document.createElement("span");
      lab.className = "bar-label";
      lab.textContent = u.first_name + (u.username ? " @" + u.username : "");
      const val = document.createElement("span");
      val.className = "bar-val";
      val.textContent = fmtDur(u.seconds) + " · " + u.sessions + " visits";
      row.append(lab, val);
      tt.appendChild(row);
    });
    paintAdminGrowth(d);
  } catch (e) { tiles.textContent = "Could not load the dashboard."; }
}
// Phase 224: the 7/30-day growth chart — one metric at a time
// (new members / active / posts) over 7 or 30 days, from the
// 30-day series /admin/dashboard now returns. Columns reuse the
// quiet bar shape of the dashboard; the pills switch metric and
// range without a new fetch.
const adminGrowth = { metric: "signups", days: 7, data: null };
function paintAdminGrowth(d) {
  adminGrowth.data = d;
  const pills = $("admin-growth-pills");
  if (pills && !pills.dataset.wired) {
    pills.dataset.wired = "1";
    pills.addEventListener("click", ev => {
      const b = ev.target.closest("button[data-metric], button[data-days]");
      if (!b) return;
      if (b.dataset.metric) adminGrowth.metric = b.dataset.metric;
      if (b.dataset.days) adminGrowth.days = parseInt(b.dataset.days, 10);
      pills.querySelectorAll("button[data-metric]").forEach(x =>
        x.classList.toggle("active", x.dataset.metric === adminGrowth.metric));
      pills.querySelectorAll("button[data-days]").forEach(x =>
        x.classList.toggle("active",
          parseInt(x.dataset.days, 10) === adminGrowth.days));
      paintAdminGrowth(adminGrowth.data);
    });
  }
  const box = $("dash-growth");
  if (!box || !d) return;
  const key = adminGrowth.metric === "signups" ? "signups_30d"
    : adminGrowth.metric === "active" ? "active_30d" : "posts_30d";
  const series = (d[key] || []).slice(-adminGrowth.days);
  box.innerHTML = "";
  if (!series.length) {
    box.innerHTML = '<p class="hint">No data yet.</p>';
    return;
  }
  const max = Math.max(...series.map(r => r.count), 1);
  series.forEach(r => {
    const col = document.createElement("div");
    col.className = "admin-growth-col";
    const v = document.createElement("div");
    v.className = "admin-growth-val";
    v.textContent = r.count || "";
    const bar = document.createElement("div");
    bar.className = "admin-growth-bar";
    bar.style.height = Math.max(3, r.count / max * 100) + "%";
    bar.title = r.day + ": " + r.count;
    const lab = document.createElement("div");
    lab.className = "admin-growth-lab";
    const dt = new Date(r.day + "T00:00:00");
    lab.textContent = dt.getDate() + "/" + (dt.getMonth() + 1);
    col.append(v, bar, lab);
    box.appendChild(col);
  });
}
// --- Phase 44: earnings --
// The Earning Panel (owner's spec, structured after his reference
// video — dark glass KPI cards, a column chart, ranked lists).
// Impressions and points are real platform data; money figures
// are impressions × the owner-set rate — an estimate, since the
// actual ad revenue lives in the AdsGram partner panel.
const fmtTk = n => "BDT " + Number(n || 0).toLocaleString(undefined,
  { minimumFractionDigits: 2, maximumFractionDigits: 2 });
function earnRows(boxId, rows, valText) {
  const box = $(boxId);
  box.innerHTML = "";
  if (!rows.length) {
    box.innerHTML = '<p class="earn-empty">No data yet.</p>';
    return;
  }
  rows.forEach((u, i) => {
    const row = document.createElement("div");
    row.className = "earn-row";
    const rank = document.createElement("span");
    rank.className = "earn-rank";
    rank.textContent = i + 1;
    const nm = document.createElement("span");
    nm.className = "earn-name";
    nm.textContent = u.first_name +
      (u.username ? " @" + u.username : "");
    const val = document.createElement("span");
    val.className = "earn-val";
    val.textContent = valText(u);
    row.append(rank, nm, val);
    box.appendChild(row);
  });
}
async function loadEarnings() {
  try {
    const e = await api("/admin/earnings");
    $("earn-ads-today").textContent = e.ads_today;
    $("earn-est-today").textContent = fmtTk(e.est_today);
    $("earn-ads-month").textContent = e.ads_month;
    $("earn-ads-total").textContent = e.ads_total + " all time";
    $("earn-est-month").textContent = fmtTk(e.est_month);
    $("earn-per-ad").textContent =
      "BDT " + parseFloat(e.rate_per_ad.toFixed(4));
    $("earn-per-1000").textContent = fmtTk(e.rate_per_1000);
    if (document.activeElement !== $("earn-rate-in"))
      $("earn-rate-in").value = e.rate_per_1000 || "";
    const chart = $("earn-chart");
    chart.innerHTML = "";
    const max = Math.max(...e.daily_14d.map(d => d.ads), 1);
    e.daily_14d.forEach(d => {
      const col = document.createElement("div");
      col.className = "earn-col";
      const v = document.createElement("div");
      v.className = "earn-col-val";
      v.textContent = d.ads || "";
      const bar = document.createElement("div");
      bar.className = "earn-col-bar";
      bar.style.height = Math.max(3, d.ads / max * 100) + "%";
      bar.title = d.day + ": " + d.ads + " ads";
      const lab = document.createElement("div");
      lab.className = "earn-col-lab";
      const dt = new Date(d.day + "T00:00:00");
      lab.textContent = dt.getDate() + "/" + (dt.getMonth() + 1);
      col.append(v, bar, lab);
      chart.appendChild(col);
    });
    earnRows("earn-top-points", e.top_points, u => u.points + " pts");
    earnRows("earn-top-today", e.top_earners_today,
             u => "+" + u.earned + " pts");
    // Phase 133: Stars tips in the Earning Panel.
    try {
      const t = await api("/admin/tips");
      $("earn-tips-total").textContent = String(t.total_stars);
      $("earn-tips-top").textContent = t.top.length
        ? ("Top: " + t.top[0].name + " — "
          + t.top[0].total_stars + " Stars") : "No tips yet";
    } catch (err) { /* the tips line keeps its dashes */ }
  } catch (err) { /* the panel keeps its dashes */ }
}
async function openUserDetail(telegramId) {
  const box = $("admin-user-detail");
  box.hidden = false;
  box.innerHTML = '<p class="hint">Loading member details…</p>';
  box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  try {
    const u = await api("/admin/users/" + telegramId);
    box.innerHTML = "";
    const card = document.createElement("div");
    card.className = "card detail-card";
    const head = document.createElement("div");
    head.className = "admin-row";
    const info = document.createElement("div");
    info.className = "admin-info";
    const t = document.createElement("div");
    t.className = "admin-title vname";
    const tText = document.createElement("span");
    tText.className = "vname-text";
    tText.textContent = u.first_name;
    t.appendChild(tText);
    if (u.is_verified) t.appendChild(verifiedBadge());
    if (u.is_banned) t.appendChild(document.createTextNode(" · banned"));
    const s = document.createElement("div");
    s.className = "admin-sub";
    s.textContent = (u.username ? "@" + u.username + " · " : "") +
      "ID " + u.telegram_id;
    info.append(t, s);
    const close = document.createElement("button");
    close.textContent = "✕ Close";
    close.onclick = () => { box.hidden = true; box.innerHTML = ""; };
    head.append(info, close);
    const grid = document.createElement("div");
    grid.className = "detail-grid";
    const joined = u.created_at ? u.created_at.slice(0, 10) : "—";
    [["Country", u.country || "Unknown"],
     ["Language", u.language_code || "—"],
     ["Joined", joined],
     ["Last seen", relTime(u.last_seen_at)],
     ["Posts", u.posts], ["Comments", u.comments],
     ["Followers", u.followers], ["Following", u.following],
     ["Points", u.points], ["Earned total", u.points_earned_total],
     ["Ads watched", u.ads_watched],
     ["Time in app (total)", fmtDur(u.seconds_total)],
     ["Time today", fmtDur(u.seconds_today)],
     ["Visits today", u.sessions_today],
     ["Active days", u.active_days],
     ["Invited by", u.referrer_id || "—"],
    ].forEach(([k, v]) => {
      const cell = document.createElement("div");
      cell.className = "detail-cell";
      const kk = document.createElement("div");
      kk.className = "detail-k"; kk.textContent = k;
      const vv = document.createElement("div");
      vv.className = "detail-v"; vv.textContent = v;
      cell.append(kk, vv);
      grid.appendChild(cell);
    });
    card.append(head, grid);
    if (u.bio) {
      const bio = document.createElement("p");
      bio.className = "hint"; bio.textContent = "“" + u.bio + "”";
      card.appendChild(bio);
    }
    // Phase 24: full-control tools on every member's detail card.
    const ctl = document.createElement("div");
    ctl.className = "detail-controls";
    const ctlHead = document.createElement("div");
    ctlHead.className = "admin-sub";
    ctlHead.textContent = "Admin controls";
    ctl.appendChild(ctlHead);
    const prow = document.createElement("div");
    prow.className = "ctl-row";
    const pin = document.createElement("input");
    pin.type = "number"; pin.value = "100"; pin.min = "1";
    pin.placeholder = "Points amount";
    const pAdd = document.createElement("button");
    pAdd.textContent = "Add";
    pAdd.onclick = () =>
      adjustPoints(u.telegram_id, Math.abs(parseInt(pin.value || "0", 10)));
    const pSub = document.createElement("button");
    pSub.textContent = "Deduct";
    pSub.onclick = () =>
      adjustPoints(u.telegram_id, -Math.abs(parseInt(pin.value || "0", 10)));
    prow.append(pin, pAdd, pSub);
    ctl.appendChild(prow);
    if (u.telegram_id !== 1) {
      const vBtn = document.createElement("button");
      vBtn.className = "wide";
      vBtn.textContent = u.is_verified
        ? "Remove blue tick" : "Grant blue tick";
      vBtn.onclick = () => toggleVerify(u.telegram_id, !u.is_verified);
      ctl.appendChild(vBtn);
    }
    const peName = document.createElement("input");
    peName.id = "pe-name"; peName.type = "text"; peName.maxLength = 128;
    peName.value = u.first_name; peName.placeholder = "Name";
    const peBio = document.createElement("textarea");
    peBio.id = "pe-bio"; peBio.rows = 2; peBio.maxLength = 1000;
    peBio.value = u.bio || ""; peBio.placeholder = "Bio";
    const peSave = document.createElement("button");
    peSave.className = "wide";
    peSave.textContent = "Save name & bio";
    peSave.onclick = () => saveMemberProfile(u.telegram_id);
    ctl.append(peName, peBio, peSave);
    if (u.telegram_id !== 1 && me && u.telegram_id !== me.telegram_id) {
      const del = document.createElement("button");
      del.className = "danger-btn wide";
      del.textContent = "Delete this member completely";
      del.onclick = () => deleteMember(u.telegram_id, u.first_name);
      ctl.appendChild(del);
    }
    card.appendChild(ctl);
    box.appendChild(card);
    fitVerifiedNames(box);
  } catch (e) { box.innerHTML = '<p class="hint">Could not load details.</p>'; }
}
// --- Phase 121: Obsidian dial --
// The hero dial shows active members as an accent arc of total
// members. syncObsDial() reads the two hero numbers (filled by
// loadDashboard) and drives the SVG arc; it never throws — a
// missing element just leaves the arc empty.
function syncObsDial() {
  const arc = $("obs-dial-arc");
  if (!arc) return;
  const members = parseInt(($("ah-members") || {}).textContent, 10) || 0;
  const active = parseInt(($("ah-active") || {}).textContent, 10) || 0;
  let ratio = members > 0 ? active / members : 0;
  ratio = Math.min(1, Math.max(0, ratio));
  arc.setAttribute("stroke-dasharray", "527.8");
  arc.setAttribute("stroke-dashoffset", (527.8 * (1 - ratio)).toFixed(1));
}
// Phase 121: quick-action buttons.
// the matching Control Panel action. Guarded by dataset on
// #view-admin so repeated loadAdmin() calls stay inert.
function wireObsQuickActions() {
  const root = $("view-admin");
  if (!root || root.dataset.obsWired) return;
  root.dataset.obsWired = "1";
  const qa = (id, fn) => { const b = $(id); if (b) b.onclick = fn; };
  qa("obs-qa-maint", () => {
    cpJumpTo("cp-sec-site");
    const t = $("maint-toggle");
    if (t) t.click();
  });
  qa("obs-qa-announce", () => {
    cpJumpTo("cp-sec-site");
    const a = document.querySelector("#announce-slots .nb-slot-title");
    if (a) a.focus();
  });
  qa("obs-qa-backup", () => cpJumpTo("cp-sec-backup"));
  qa("obs-qa-refresh", () => loadAdmin());
}
async function loadAdminStats() {
  const box = $("admin-stats");
  box.innerHTML = "";
  try {
    const s = await api("/admin/stats");
    [["Members", s.users], ["Posts", s.posts],
     ["Comments", s.comments], ["Reports", s.open_reports],
     ["Banned", s.banned_users], ["Points", s.total_points],
     ["Designs", s.designs],
     ["Verifications", s.pending_verifications]
    ].forEach(([l, v]) => box.appendChild(statCard(l, v)));
    const ahR = $("ah-reports");
    if (ahR) ahR.textContent = s.open_reports;
    // Phase 119: hero cells + Control Panel nav badges (live counts).
    const ahD = $("ah-designs"); if (ahD) ahD.textContent = s.designs;
    const ahV = $("ah-verifs");
    if (ahV) ahV.textContent = s.pending_verifications;
    const ahM = $("ah-members"); if (ahM) ahM.textContent = s.users;
    const ahA = $("ah-active"); if (ahA) ahA.textContent = s.active_now;
    const ahP = $("ah-posts"); if (ahP) ahP.textContent = s.posts;
    const cpR = $("cp-count-reports");
    if (cpR) cpR.textContent = s.open_reports;
    const cpM = $("cp-count-members");
    if (cpM) cpM.textContent = s.users;
    const cpV = $("cp-count-verifs");
    if (cpV) cpV.textContent = s.pending_verifications;
    const cpP = $("cp-count-payouts");
    if (cpP) cpP.textContent = s.pending_payouts;
    paintAdminAttention(s);
    paintAdminDbMeter(s);
    syncObsDial();
  } catch (e) { box.textContent = "Could not load stats."; }
}
// Phase 224: the Attention strip — the three things that need
// the admin, in one row at the top of the panel. Counts come from
// /admin/stats (already fetched by loadAdminStats); tapping an
// item jumps to its section. When everything is clear the strip
// says so quietly.
function paintAdminAttention(s) {
  const box = $("admin-attention");
  if (!box) return;
  box.innerHTML = "";
  const items = [
    { n: s.open_reports || 0, label: "Open reports",
      iconName: "flag", target: "cp-sec-reports" },
    { n: s.pending_verifications || 0, label: "Verifications",
      iconName: "shield", target: "cp-sec-verifs" },
    { n: s.pending_payouts || 0, label: "Payouts",
      iconName: "coins", target: "cp-sec-payouts" },
    { n: s.pending_services || 0, label: "Services",
      iconName: "tag", target: "cp-sec-services" },
  ];
  items.forEach(it => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "admin-att-item" + (it.n ? " admin-att-hot" : "");
    b.innerHTML = icon(it.iconName) + " ";
    const lab = document.createElement("span");
    lab.textContent = it.label + " · " + it.n;
    b.appendChild(lab);
    b.onclick = () => cpJumpTo(it.target);
    box.appendChild(b);
  });
  if (!items.some(it => it.n)) {
    const ok = document.createElement("span");
    ok.className = "admin-att-clear";
    ok.textContent = "All clear — nothing needs you right now.";
    box.appendChild(ok);
  }
}
// --- Phase 107: backup --
// Admin-only full-site backup: download / send-to-Telegram /
// restore-from-file. The file lives with the owner (phone or bot
// chat); the server keeps no copy. Restore is destructive by
// design, so the button stays inert until a file is picked AND
// RESTORE is typed — the server demands the same.
let backupPicked = null;
function wireBackupCard() {
  const dl = $("backup-download");
  if (!dl || dl.dataset.wired) return;
  dl.dataset.wired = "1";
  const st = $("backup-status");
  const say = t => { if (st) st.textContent = t; };
  dl.onclick = async () => {
    dl.disabled = true;
    say("Preparing the full backup…");
    try {
      // Phase 164: download with a plain fetch — an encrypted backup
      // arrives as bytes, not JSON, so api() cannot parse it.
      const res = await fetch("/admin/backup", { headers: {
        "X-Init-Data": initData,
        ...(pinToken ? { "X-Pin-Token": pinToken } : {}),
        ...actAsHdr("/admin/backup") } });
      if (!res.ok) throw new Error("API " + res.status);
      const ct = res.headers.get("content-type") || "";
      const today = new Date().toISOString().slice(0, 10);
      if (ct.includes("application/octet-stream")) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "nexora-full-backup-" + today + ".json.enc";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
        say("Backup downloaded (encrypted) ✓ — keep the file AND your key safe.");
      } else {
        const data = await res.json();
        const blob = new Blob([JSON.stringify(data, null, 1)],
                              { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = "nexora-full-backup-" + today + ".json";
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 4000);
        say("Backup downloaded ✓ — keep the file safe.");
      }
      loadBackupStatus();
    } catch (e) {
      say("Download did not work here — try “Send to my Telegram” instead.");
    }
    dl.disabled = false;
  };
  const send = $("backup-send");
  send.onclick = async () => {
    send.disabled = true;
    say("Sending the backup to your bot chat…");
    try {
      const r = await api("/admin/backup/send", { method: "POST" });
      if (r.sent) {
        say("Sent ✓ — check your chat with the bot for the backup file.");
        loadBackupStatus();
      }
      else say("The bot could not message you — use Download instead.");
    } catch (e) { say("Could not send the backup."); }
    send.disabled = false;
  };
  const fileIn = $("backup-file");
  $("backup-pick").onclick = () => fileIn.click();
  fileIn.onchange = () => {
    const f = fileIn.files && fileIn.files[0];
    if (!f) return;
    const rd = new FileReader();
    rd.onload = () => {
      try {
        const parsed = JSON.parse(rd.result);
        if (parsed.format !== "nexora-backup" || parsed.version !== 1) {
          say("That file is not a Nexora backup.");
          backupPicked = null;
          return;
        }
        backupPicked = parsed;
        const n = Object.values(parsed.tables || {})
          .reduce((a, rows) => a + rows.length, 0);
        say("Backup file ready: " + n + " rows from " +
            (parsed.exported_at || "an earlier backup") +
            ". Type RESTORE below, then tap Restore now.");
      } catch (e) {
        // Phase 164: not JSON — it may be an encrypted backup
        // (.json.enc, a Fernet token). Hand it to the server to
        // decrypt; the server rejects it when the key is wrong.
        const text = String(rd.result || "").trim();
        if (text.startsWith("gAAAAA")) {
          backupPicked = { __encrypted: text };
          say("Encrypted backup file ready — type RESTORE below, then tap Restore now.");
        } else {
          backupPicked = null;
          say("Could not read that file — pick a Nexora backup file.");
        }
      }
    };
    rd.readAsText(f);
  };
  $("backup-restore").onclick = async () => {
    if (!backupPicked) { say("Pick a backup file first."); return; }
    const typed = ($("backup-confirm").value || "").trim();
    if (typed !== "RESTORE") {
      say("Type RESTORE in the box above to confirm the restore.");
      return;
    }
    const btn = $("backup-restore");
    btn.disabled = true;
    say("Restoring the whole site — do not close the app…");
    try {
      const body = backupPicked.__encrypted
        ? { confirm: "RESTORE", backup_encrypted: backupPicked.__encrypted }
        : { confirm: "RESTORE", backup: backupPicked };
      const r = await api("/admin/restore", { method: "POST",
        body: JSON.stringify(body) });
      const total = Object.values(r.restored || {})
        .reduce((a, n) => a + n, 0);
      say("Restored ✓ — " + total + " rows back in place. Reloading…");
      backupPicked = null;
      $("backup-confirm").value = "";
      setTimeout(() => location.reload(), 1500);
    } catch (e) {
      say("Restore failed — nothing was changed. " + (e.message || ""));
    }
    btn.disabled = false;
  };
}
// Phase 132: backup reminder — when was the last backup / restore?
// Reads GET /admin/backup-status (derived from the audit log) and
// shows it under the Backup card; warns in amber when no backup
// exists yet or the last one is more than 7 days old.
async function loadBackupStatus() {
  const el = $("backup-reminder");
  if (!el) return;
  try {
    const s = await api("/admin/backup-status");
    const fmt = iso => iso ? new Date(iso).toLocaleString() : null;
    const lb = fmt(s.last_backup_at);
    const lr = fmt(s.last_restore_at);
    el.textContent = "Last backup: " +
      (lb ? lb + " (" + (s.last_backup_kind || "backup") + ")"
          : "never") +
      " · Last restore: " + (lr || "—");
    const warn = $("backup-warn");
    if (warn) {
      if (!s.last_backup_at) {
        warn.hidden = false;
        warn.textContent = "No backup taken yet — take one now.";
      } else {
        const days = Math.floor(
          (Date.now() - new Date(s.last_backup_at).getTime()) / 86400000);
        if (days > 7) {
          warn.hidden = false;
          warn.textContent = "No backup in " + days +
            " days — take one now.";
        } else {
          warn.hidden = true;
        }
      }
    }
    // Phase 184 (audit L6): a backup taken while the key is
    // absent/malformed is PLAINTEXT — say so on the panel,
    // not just in the server log.
    const pw = $("backup-plaintext-warn");
    if (pw) {
      if (s.plaintext_warning) {
        pw.hidden = false;
        pw.textContent = "Backups are currently plaintext — "
          + "BACKUP_ENCRYPTION_KEY is not set on the server. "
          + "Set it in Render before the next backup.";
      } else {
        pw.hidden = true;
      }
    }
  } catch (e) {
    el.textContent = "Last backup: unknown";
  }
}
// Phase 141: daily auto-backup — toggle + last auto-backup line
// on the admin Backup card. Reads GET /admin/auto-backup.
async function loadAutoBackup() {
  const line = $("auto-backup-line");
  const tog = $("auto-backup-toggle");
  if (!line || !tog) return;
  try {
    const s = await api("/admin/auto-backup");
    const fmt = iso => iso ? new Date(iso).toLocaleString() : null;
    const last = fmt(s.last_auto_backup_at);
    const next = fmt(s.next_due_at);
    line.textContent = "Auto-backup: " + (s.enabled ? "on (daily)" : "off") +
      " · Last auto-backup: " + (last || "never") +
      (s.enabled && next ? " · Next: " + next : "");
    tog.checked = !!s.enabled;
    tog.onchange = async () => {
      tog.disabled = true;
      try {
        const r = await api("/admin/auto-backup", { method: "POST",
          body: JSON.stringify({ enabled: tog.checked }) });
        tog.checked = !!r.enabled;
        loadAutoBackup();
      } catch (e) { tog.checked = !tog.checked; }
      tog.disabled = false;
    };
  } catch (e) { line.textContent = "Auto-backup: unknown"; }
}
// --- Phase 119: Control Panel --
// One home for everything admin: the section nav jumps to each part
// of the panel (counts on the nav come from loadAdminStats), Site
// Controls flips maintenance + the feed banner, the Audit Log shows
// every privileged action, and Content gains the design list.
function wireControlPanel() {
  const nav = $("cp-nav");
  if (!nav || nav.dataset.wired) return;
  nav.dataset.wired = "1";
  nav.querySelectorAll("button[data-target]").forEach(btn => {
    btn.onclick = () => cpJumpTo(btn.dataset.target);
  });
}
function wireCpButtons() {
  const mt = $("maint-toggle");
  if (mt && !mt.dataset.wired) {
    mt.dataset.wired = "1"; mt.onclick = toggleMaintenance;
  }
  const as = $("announce-save");
  if (as && !as.dataset.wired) {
    as.dataset.wired = "1"; as.onclick = () => saveAnnouncement(false);
  }
  const ac = $("announce-clear");
  if (ac && !ac.dataset.wired) {
    ac.dataset.wired = "1"; ac.onclick = () => saveAnnouncement(true);
  }
  const ar = $("audit-refresh");
  if (ar && !ar.dataset.wired) {
    ar.dataset.wired = "1"; ar.onclick = loadAuditLog;
  }
  const aa = $("audit-apply");
  if (aa && !aa.dataset.wired) {
    aa.dataset.wired = "1"; aa.onclick = applyAuditFilters;
  }
  const acl = $("audit-clear");
  if (acl && !acl.dataset.wired) {
    acl.dataset.wired = "1"; acl.onclick = clearAuditFilters;
  }
  const am = $("audit-more");
  if (am && !am.dataset.wired) {
    am.dataset.wired = "1"; am.onclick = loadAuditMore;
  }
  const cg = $("admin-content-go");
  if (cg && !cg.dataset.wired) {
    cg.dataset.wired = "1"; cg.onclick = searchAdminContent;
  }
  const cc = $("admin-content-clear");
  if (cc && !cc.dataset.wired) {
    cc.dataset.wired = "1"; cc.onclick = () => {
      const q = $("admin-content-q"); if (q) q.value = "";
      const st = $("admin-content-status");
      if (st) st.textContent = "";
      loadAdminPosts();
    };
  }
  const ba = $("bw-add");
  if (ba && !ba.dataset.wired) {
    ba.dataset.wired = "1"; ba.onclick = addBannedWord;
  }
  const sr = $("sec-refresh");
  if (sr && !sr.dataset.wired) {
    sr.dataset.wired = "1"; sr.onclick = loadSecurityLog;
  }
  const hr = $("health-refresh");
  if (hr && !hr.dataset.wired) {
    hr.dataset.wired = "1"; hr.onclick = loadHealth;
  }
}
async function loadSiteControls() {
  const st = $("maint-status"), tg = $("maint-toggle");
  if (!st || !tg) return;
  try {
    const m = await api("/admin/maintenance");
    st.textContent = m.maintenance
      ? (m.env_locked
        ? "Maintenance is ON (set by the server — the panel cannot switch it off)."
        : "Maintenance is ON — members see \u201cdown for maintenance\u201d.")
      : "Maintenance is OFF — the app is open to everyone.";
    tg.textContent = m.maintenance
      ? "Switch maintenance OFF" : "Switch maintenance ON";
    tg.disabled = !!m.env_locked;
    tg.dataset.maintOn = m.maintenance ? "1" : "0";
  } catch (e) { st.textContent = "Could not load maintenance state."; }
  const ann = $("announce-slots");
  if (ann && !ann.dataset.filled) {
    try {
      const a = await api("/announcement");
      nbSlots = (a.banners && a.banners.length) ? a.banners
        : (a.text || a.title || a.image)
          ? [{ title: a.title || "", text: a.text || "",
               link: a.link || "", image: a.image || "" }] : [];
      if ($("announce-on")) $("announce-on").checked = a.on !== false;
      renderBannerSlots();
      ann.dataset.filled = "1";
    } catch (e) { /* banner read is best-effort */ }
  }
}
async function toggleMaintenance() {
  const tg = $("maint-toggle"), st = $("maint-status");
  if (!tg) return;
  const wantOn = tg.dataset.maintOn !== "1";
  if (!confirm(wantOn
      ? "Switch maintenance ON? Members will see the app as down."
      : "Switch maintenance OFF? The app opens again.")) return;
  tg.disabled = true;
  try {
    await api("/admin/maintenance", { method: "POST",
      body: JSON.stringify({ on: wantOn }) });
    setStatus(wantOn ? "Maintenance ON." : "Maintenance OFF — app is open.");
    loadSiteControls();
  } catch (e) { setStatus("Could not change maintenance."); }
  tg.disabled = false;
}
// Phase 327: banner slot editor — 5 slots, add/replace/remove.
let nbSlots = [];
function collectBannerSlots() {
  const box = $("announce-slots"); if (!box) return nbSlots;
  const out = [];
  box.querySelectorAll(".nb-slot[data-filled]").forEach((card, i) => {
    const v = c => { const el = card.querySelector("." + c);
      return el ? el.value : ""; };
    out.push({ title: v("nb-slot-title"), text: v("nb-slot-text"),
      link: v("nb-slot-link"), image: (nbSlots[i] || {}).image || "" });
  });
  return out;
}
function renderBannerSlots() {
  const box = $("announce-slots"); if (!box) return;
  box.innerHTML = "";
  const mk = (tag, cls, text) => { const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text; return el; };
  for (let i = 0; i < 5; i++) {
    const card = mk("div", "nb-slot");
    if (i >= nbSlots.length) {
      card.append(mk("div", "nb-slot-head", "Banner " + (i + 1) + " — empty"));
      const add = mk("button", "tool-btn nb-slot-add", "Add banner");
      add.type = "button";
      add.onclick = () => { nbSlots = collectBannerSlots();
        nbSlots.push({ title: "", text: "", link: "", image: "" });
        renderBannerSlots(); };
      card.append(add); box.append(card); continue;
    }
    card.dataset.filled = "1";
    const b = nbSlots[i], head = mk("div", "nb-slot-head", "Banner " + (i + 1));
    const rm = mk("button", "tool-btn nb-slot-rm", "Remove"); rm.type = "button";
    rm.onclick = () => { nbSlots = collectBannerSlots();
      nbSlots.splice(i, 1); renderBannerSlots(); };
    head.append(rm); card.append(head);
    const inp = (tag, cls, max, val, ph) => { const el = mk(tag, cls);
      el.maxLength = max; el.value = val || ""; el.placeholder = ph;
      card.append(el); return el; };
    inp("input", "nb-slot-title", 80, b.title, "Banner title (optional)").type = "text";
    inp("textarea", "nb-slot-text", 256, b.text,
      "Notice text (optional — image only is fine)…").rows = 2;
    inp("input", "nb-slot-link", 256, b.link,
      "Link when tapped (optional, https://…)").type = "url";
    const row = mk("div", "composer-row");
    const imgBtn = mk("button", "tool-btn",
      b.image ? "Replace banner image" : "Add banner image");
    imgBtn.type = "button";
    const file = mk("input"); file.type = "file";
    file.accept = "image/*"; file.hidden = true;
    imgBtn.onclick = () => file.click();
    file.onchange = () => { if (file.files && file.files[0])
      uploadBannerImage(i, file.files[0]); };
    row.append(imgBtn, mk("span", "hint", b.image ? "Image set" : ""), file);
    card.append(row); box.append(card);
  }
}
function postBanners(banners) {
  return api("/admin/announcement", { method: "POST",
    body: JSON.stringify({ banners,
      on: !$("announce-on") || $("announce-on").checked,
      clear_image: !banners.length }) });
}
const nbErr = e => ((e && e.message) || "Banner failed.") +
  (e && e.status ? " (" + e.status + ")" : "");
async function uploadBannerImage(slot, file) {
  const st = $("announce-status");
  try {
    nbSlots = collectBannerSlots();
    await postBanners(nbSlots);  // save texts first, then image
    const r = await apiFormProgress("/admin/banner-image", () => {
      const fd = new FormData(); fd.append("file", file);
      fd.append("slot", String(slot)); return fd; });
    nbSlots = r.banners || nbSlots; renderBannerSlots();
    if (st) st.textContent = "Banner " + (slot + 1) + " image is live ✓";
    nbDismissed = ""; loadAnnouncementBar();
  } catch (e) { if (st) st.textContent = nbErr(e); }
}
async function saveAnnouncement(clearAll) {
  const st = $("announce-status");
  try {
    const r = await postBanners(clearAll ? [] : collectBannerSlots());
    nbSlots = r.banners || []; renderBannerSlots();
    if (st) st.textContent = nbSlots.length
      ? nbSlots.length + (nbSlots.length > 1
          ? " banners are live on Feed ✓" : " banner is live on Feed ✓")
      : "Banners cleared.";
    nbDismissed = "";
    try { localStorage.removeItem("nx_nb_seen"); } catch (e) {}
    loadAnnouncementBar();
  } catch (e) { if (st) st.textContent = nbErr(e); }
}
// --- Phase 142: Audit Log filter -------
// The Audit Log was a bare newest-50 list. It now filters by action,
// actor (id or username) and date range, with paging (Show more).
let auditFilter = { action: "", actor: "", from: "", to: "" };
let auditOffset = 0;
let auditTotal = 0;
let auditActions = [];
function auditQuery() {
  const p = new URLSearchParams({ limit: "50", offset: String(auditOffset) });
  if (auditFilter.action) p.set("action", auditFilter.action);
  if (auditFilter.actor) p.set("actor", auditFilter.actor);
  if (auditFilter.from) p.set("from", auditFilter.from);
  if (auditFilter.to) p.set("to", auditFilter.to);
  return "/admin/audit-log?" + p.toString();
}
function renderAuditRow(box, e) {
  const row = document.createElement("div");
  row.className = "audit-row";
  const t = document.createElement("div");
  t.className = "admin-title";
  t.textContent = e.action + (e.target_id ? " → " + e.target_id : "");
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = "admin " + e.admin_id + " · " +
    (e.detail || "") + " · " + relTime(e.created_at);
  row.append(t, s);
  box.appendChild(row);
}
function fillAuditActions() {
  const sel = $("audit-action");
  if (!sel) return;
  const cur = sel.value;
  sel.innerHTML = '<option value="">All actions</option>';
  auditActions.forEach(a => {
    const o = document.createElement("option");
    o.value = a; o.textContent = a;
    sel.appendChild(o);
  });
  if (auditActions.includes(cur)) sel.value = cur;
}
function updateAuditMore() {
  const btn = $("audit-more");
  if (btn) btn.hidden = !(auditTotal > auditOffset + 50);
}
async function loadAuditLog() {
  const box = $("admin-audit-log");
  if (!box) return;
  box.innerHTML = "";
  auditOffset = 0;
  try {
    const r = await api(auditQuery());
    auditTotal = r.total || 0;
    auditActions = [...new Set((r.entries || []).map(e => e.action))];
    fillAuditActions();
    if (!r.entries.length) {
      box.innerHTML = '<p class="hint">No admin actions match.</p>';
    } else {
      r.entries.forEach(e => renderAuditRow(box, e));
    }
    updateAuditMore();
  } catch (e) { box.textContent = "Could not load the audit log."; }
}
async function loadAuditMore() {
  const box = $("admin-audit-log");
  if (!box) return;
  auditOffset += 50;
  try {
    const r = await api(auditQuery());
    auditTotal = r.total || 0;
    (r.entries || []).forEach(e => renderAuditRow(box, e));
    updateAuditMore();
  } catch (e) { /* keep what is shown */ }
}
function applyAuditFilters() {
  auditFilter = {
    action: ($("audit-action") || {}).value || "",
    actor: (($("audit-actor") || {}).value || "").trim(),
    from: ($("audit-from") || {}).value || "",
    to: ($("audit-to") || {}).value || "",
  };
  loadAuditLog();
}
function clearAuditFilters() {
  auditFilter = { action: "", actor: "", from: "", to: "" };
  const set = (id, v) => { const el = $(id); if (el) el.value = v; };
  set("audit-action", ""); set("audit-actor", "");
  set("audit-from", ""); set("audit-to", "");
  loadAuditLog();
}
// --- Phase 131: broadcast history ------
// The Broadcast section used to be fire-and-forget. Past broadcasts
// now list here (newest first) with the target group and how many
// of the targeted members actually got the DM.
const BC_TARGET_LABELS = {
  all: "Everyone", verified: "Verified only",
  new_7d: "Joined in last 7 days", inactive_30d: "Inactive 30+ days",
};
async function loadBroadcasts() {
  const box = $("admin-bc-history");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/broadcasts?limit=20");
    if (!r.broadcasts.length) {
      box.innerHTML = '<p class="hint">No broadcasts sent yet.</p>';
      return;
    }
    r.broadcasts.forEach(b => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = (BC_TARGET_LABELS[b.target] || b.target) +
        " \u00b7 " + b.delivered_count + " of " + b.total_count +
        " delivered";
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = b.text.slice(0, 120) + " \u00b7 " + relTime(b.sent_at);
      row.append(t, s);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load broadcast history."; }
}
// Phase 286: admin-controlled announcements (Notifications page).
let annEditId = null;
function annFillForm(a) {
  annEditId = a ? a.id : null;
  $("ann-title").value = a ? a.title : "";
  $("ann-message").value = a ? a.message : "";
  $("ann-action-label").value = a ? (a.action_label || "") : "";
  $("ann-action-target").value = a ? (a.action_target || "") : "";
  $("ann-days").value = a ? a.show_days : 7;
  $("ann-active").checked = a ? !!a.is_active : true;
  $("ann-save").textContent = a
    ? "Save changes" : "Publish announcement";
  $("ann-cancel").hidden = !a;
  $("ann-status").textContent = a
    ? "Editing — saving restarts the show window from today."
    : "";
}
async function loadAnnouncements() {
  const box = $("admin-announcements");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/announcements");
    if (!r.announcements.length) {
      box.innerHTML = '<p class="hint">No announcements yet.</p>';
      return;
    }
    r.announcements.forEach(a => {
      const row = document.createElement("div");
      row.className = "audit-row ann-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = a.title;
      const m = document.createElement("div");
      m.className = "admin-sub";
      m.textContent = a.message;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (a.expired ? "Expired"
        : a.is_active ? "Active" : "Off") +
        " · shows " + a.show_days + " days" +
        (a.expired ? " — Edit and save to show it again"
          : a.days_remaining !== null
            ? " · " + a.days_remaining + " days left" : "") +
        (a.action_label ? " · button: " + a.action_label : "");
      const btns = document.createElement("div");
      btns.className = "ann-btns";
      const mk = (label, fn) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "ann-btn";
        b.textContent = label;
        b.onclick = fn;
        btns.appendChild(b);
      };
      mk("Edit", () => { annFillForm(a);
        $("cp-sec-announce").scrollIntoView({ behavior: "smooth" }); });
      mk(a.is_active ? "Turn off" : "Turn on", async () => {
        try {
          await api("/admin/announcements/" + a.id,
            { method: "POST",
              body: JSON.stringify({ is_active: !a.is_active }) });
          loadAnnouncements();
        } catch (e) { setStatus("Could not update announcement."); }
      });
      mk("Delete", async () => {
        if (!confirm("Delete this announcement?")) return;
        try {
          await api("/admin/announcements/" + a.id + "/delete",
            { method: "POST" });
          if (annEditId === a.id) annFillForm(null);
          loadAnnouncements();
          setStatus("Announcement deleted.");
        } catch (e) { setStatus("Could not delete announcement."); }
      });
      row.append(t, m, s, btns);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load announcements."; }
}
let secKind = "";
let secEntries = [];
async function loadSecurityLog() {
  const box = $("admin-security-log");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/security-log?limit=100");
    secEntries = r.entries || [];
    renderSecLog();
  } catch (e) { box.textContent = "Could not load the security log."; }
}
function renderSecLog() {
  const box = $("admin-security-log");
  if (!box) return;
  const chips = $("sec-chips");
  if (chips) {
    chips.innerHTML = "";
    const kinds = ["", ...new Set(secEntries.map(e => e.kind))];
    kinds.forEach(k => {
      const ch = document.createElement("button");
      ch.type = "button";
      ch.className = "ph-chip" + (secKind === k ? " active" : "");
      ch.textContent = k === "" ? "All" : k;
      ch.onclick = () => { secKind = k; renderSecLog(); };
      chips.appendChild(ch);
    });
  }
  box.innerHTML = "";
  const rows = secEntries.filter(e => !secKind || e.kind === secKind);
  if (!rows.length) {
    box.innerHTML = '<p class="hint">No security events yet.</p>';
    return;
  }
  rows.forEach(e => {
    const row = document.createElement("div");
    row.className = "audit-row";
    const t = document.createElement("div");
    t.className = "admin-title";
    t.textContent = e.kind + (e.actor_id ? " · " + e.actor_id : "");
    const s = document.createElement("div");
    s.className = "admin-sub";
    s.textContent = (e.detail || "") + " · " + relTime(e.created_at);
    row.append(t, s);
    box.appendChild(row);
  });
}
// --- Phase 130: System Health ---
// The Admin Panel had no in-app view of the platform's health — a
// failed deploy was only visible in the Render dashboard. The new
// System Health section shows the live version, commit, uptime,
// database size, row counts for the key tables, and recent server
// errors (from the Phase 128 security log).
function fmtUptime(sec) {
  sec = Math.max(0, Math.floor(sec || 0));
  const d = Math.floor(sec / 86400);
  const h = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60);
  if (d) return d + "d " + h + "h " + m + "m";
  if (h) return h + "h " + m + "m";
  return m + "m";
}
function fmtBytes(n) {
  if (n == null) return "—";
  if (n < 1024) return n + " B";
  if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
  return (n / 1048576).toFixed(1) + " MB";
}
// Phase 191 (pool leak): "checked out / size" for the DB pool.
function poolText(p) {
  if (!p || p.size == null || p.checkedout == null) return "—";
  return p.checkedout + " / " + p.size + " checked out";
}
async function loadHealth() {
  const box = $("admin-health");
  if (!box) return;
  box.innerHTML = "";
  try {
    const h = await api("/admin/health");
    const grid = document.createElement("div");
    grid.className = "admin-stats";
    grid.appendChild(statCard("Version",
      h.version == null ? "—" : "?v=" + h.version));
    grid.appendChild(statCard("Commit", h.commit || "—"));
    grid.appendChild(statCard("Uptime", fmtUptime(h.uptime_seconds)));
    grid.appendChild(statCard("Database", fmtBytes(h.db_size_bytes)));
    // Phase 191 (pool leak): live pool gauges on the System Health
    // card, so a future wedge is visible before it kills the site.
    grid.appendChild(statCard("DB pool", poolText(h.pool)));
    box.appendChild(grid);
    paintAdminDbMeter(h);
    // Phase 183 (audit M18): screening must never be silently
    // off — the Admin Panel says so when the Gemini key is absent.
    if (h.screening_active === false) {
      const warn = document.createElement("div");
      warn.className = "admin-title";
      warn.textContent = (h.screening_warning ||
        "Media screening is OFF — GEMINI_API_KEY is not set.");
      box.appendChild(warn);
    }
    const title = document.createElement("div");
    title.className = "admin-title";
    title.textContent = "Rows";
    box.appendChild(title);
    Object.entries(h.tables || {}).forEach(([name, n]) => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = name;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = String(n);
      row.append(t, s);
      box.appendChild(row);
    });
    const err = document.createElement("div");
    err.className = "admin-title";
    err.textContent = "Server errors (24h): " + h.errors_24h;
    box.appendChild(err);
    (h.recent_errors || []).forEach(e => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = "server_error #" + e.id;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (e.detail || "") + " · " + relTime(e.created_at);
      row.append(t, s);
      box.appendChild(row);
    });
    if (!h.recent_errors || !h.recent_errors.length) {
      const none = document.createElement("p");
      none.className = "hint";
      none.textContent = "No server errors recorded.";
      box.appendChild(none);
    }
    // Phase 236: upload failures the client reported (network
    // deaths the server never sees) — same shape as the server
    // errors, so the next "uploads broken" report has evidence.
    const uf = document.createElement("div");
    uf.className = "admin-title";
    uf.textContent = "Upload failures (24h): " + (h.upload_failures_24h || 0);
    box.appendChild(uf);
    (h.recent_upload_failures || []).forEach(e => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = "upload_fail #" + e.id;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (e.detail || "") + " · " + relTime(e.created_at);
      row.append(t, s);
      box.appendChild(row);
    });
    const ua = document.createElement("div");
    ua.className = "admin-title";
    ua.textContent = "Upload attempts (24h): " +
      (h.upload_attempts_24h || 0);
    box.appendChild(ua);
    (h.recent_upload_attempts || []).forEach(e => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = "upload_attempt #" + e.id;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (e.detail || "") + " · " +
        relTime(e.created_at);
      row.append(t, s);
      box.appendChild(row);
    });
    const chk = $("health-checked");
    if (chk) chk.textContent = "Last checked: " + new Date().toLocaleString();
  } catch (e) { box.textContent = "Could not load system health."; }
}
// Phase 224: the DB meter on top of the panel — live size from
// /admin/health against the 1 GB free tier, which expires
// Dec 27, 2026 (Render free PostgreSQL). The bar is quiet
// chrome: a theme track with an accent fill.
const ADMIN_DB_LIMIT_BYTES = 1073741824; // 1 GB free tier
const ADMIN_DB_EXPIRES = "Dec 27, 2026";
function paintAdminDbMeter(h) {
  const box = $("admin-db-meter");
  if (!box) return;
  box.innerHTML = "";
  const used = h.db_size_bytes || 0;
  const pct = Math.min(100, used / ADMIN_DB_LIMIT_BYTES * 100);
  const wrap = document.createElement("div");
  wrap.className = "admin-db-wrap";
  const line = document.createElement("div");
  line.className = "admin-db-line";
  const ic = document.createElement("span");
  ic.className = "admin-db-ic";
  ic.innerHTML = icon("database");
  const txt = document.createElement("span");
  txt.textContent = fmtBytes(used) + " of 1 GB · " +
    pct.toFixed(1) + "% used";
  line.append(ic, txt);
  const track = document.createElement("div");
  track.className = "admin-db-track";
  const fill = document.createElement("div");
  fill.className = "admin-db-fill";
  fill.style.width = Math.max(2, pct) + "%";
  track.appendChild(fill);
  const note = document.createElement("p");
  note.className = "hint";
  note.textContent = "Free tier · expires " + ADMIN_DB_EXPIRES +
    " — upgrade before then, or the database stops.";
  wrap.append(line, track, note);
  box.appendChild(wrap);
}
async function loadAdminDesigns() {
  const box = $("admin-designs");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/designs?limit=30");
    if (!r.designs.length) {
      box.innerHTML = '<p class="hint">No designs yet.</p>';
      return;
    }
    r.designs.forEach(d => {
      const row = document.createElement("div");
      row.className = "card admin-row";
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = "#" + d.id + " · " + d.like_count + " likes";
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = d.prompt || "(no prompt)";
      info.append(t, s);
      row.appendChild(info);
      const btn = document.createElement("button");
      btn.className = "danger-btn"; btn.textContent = "Remove";
      btn.onclick = async () => {
        if (!confirm("Remove design #" + d.id + "?")) return;
        await api("/admin/designs/" + d.id, { method: "DELETE" });
        loadAdminDesigns(); loadAdminStats();
      };
      row.appendChild(btn);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load designs."; }
}
// Phase 224: the Admin overview — this week's Top posts & Top
async function loadAdminOverview() {
  try {
    const o = await api("/admin/overview");
    paintAdminTopPosts(o.top_posts || []);
    paintAdminTopMembers(o.top_members || []);
    paintAdminScheduled(o.scheduled || []);
    paintAdminDesignTop(o.designs || {});
  } catch (e) {
    ["admin-top-posts", "admin-top-members", "admin-scheduled",
     "admin-designs-top"].forEach(id => {
      const b = $(id);
      if (b) b.innerHTML = '<p class="hint">Could not load.</p>';
    });
  }
}
function adminRankRow(rank, title, sub) {
  const row = document.createElement("div");
  row.className = "admin-mini-row";
  const r = document.createElement("span");
  r.className = "admin-mini-rank";
  r.textContent = rank;
  const info = document.createElement("div");
  info.className = "admin-info";
  const t = document.createElement("div");
  t.className = "admin-title";
  t.textContent = title;
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = sub;
  info.append(t, s);
  row.append(r, info);
  return row;
}
function paintAdminTopPosts(posts) {
  const box = $("admin-top-posts");
  if (!box) return;
  box.innerHTML = "";
  if (!posts.length) {
    box.innerHTML = '<p class="hint">No posts this week yet.</p>';
    return;
  }
  posts.forEach((p, i) => {
    const row = adminRankRow(i + 1,
      (p.first_name || "Member") +
        (p.username ? " @" + p.username : "") +
        (p.caption ? " — " + p.caption : ""),
      (p.like_count || 0) + " likes · " +
        (p.comment_count || 0) + " comments · " +
        relTime(p.created_at));
    row.style.cursor = "pointer";
    row.onclick = () => openTopPost(p.id);
    box.appendChild(row);
  });
}
function paintAdminTopMembers(members) {
  const box = $("admin-top-members");
  if (!box) return;
  box.innerHTML = "";
  if (!members.length) {
    box.innerHTML = '<p class="hint">No points earned this week yet.</p>';
    return;
  }
  members.forEach((m, i) => {
    const row = adminRankRow(i + 1,
      (m.first_name || "Member") +
        (m.username ? " @" + m.username : "") +
        (m.is_verified ? " ✓" : ""),
      "+" + (m.earned || 0) + " points this week");
    row.style.cursor = "pointer";
    row.onclick = () => openProfile(m.telegram_id);
    box.appendChild(row);
  });
}
function paintAdminScheduled(rows) {
  const box = $("admin-scheduled");
  if (!box) return;
  box.innerHTML = "";
  if (!rows.length) {
    box.innerHTML = '<p class="hint">Nothing scheduled.</p>';
    return;
  }
  rows.forEach(r => {
    const row = adminRankRow("",
      (r.first_name || "Member") +
        (r.username ? " @" + r.username : "") +
        (r.text ? " — " + r.text : ""),
      "goes out " + relTime(r.scheduled_at) +
        (r.media_type ? " · " + r.media_type : ""));
    box.appendChild(row);
  });
}
function paintAdminDesignTop(designs) {
  const box = $("admin-designs-top");
  if (!box) return;
  box.innerHTML = "";
  const groups = [
    { key: "top_views", label: "Most viewed", countKey: "views",
      iconName: "eye" },
    { key: "top_copies", label: "Most copied prompts",
      countKey: "prompt_copies", iconName: "copy" },
    { key: "top_downloads", label: "Most downloaded",
      countKey: "downloads", iconName: "download" },
  ];
  let any = false;
  groups.forEach(g => {
    const list = designs[g.key] || [];
    if (!list.length) return;
    any = true;
    const title = document.createElement("div");
    title.className = "admin-mini-title";
    title.innerHTML = icon(g.iconName) + " ";
    const tt = document.createElement("span");
    tt.textContent = g.label;
    title.appendChild(tt);
    box.appendChild(title);
    list.forEach((d, i) => {
      const row = adminRankRow(i + 1, "#" + d.id +
        (d.prompt ? " — " + d.prompt : ""),
        (d[g.countKey] || 0) + " members");
      box.appendChild(row);
    });
  });
  if (!any) box.innerHTML = '<p class="hint">No design stats yet.</p>';
}
// Phase 326: session-only dismiss; reopening shows it again.
// Phase 327/331: 2-5 banners = carousel, 3s auto-slide
// (left, next from right, loops), dots + swipe, pause on
// hold, hidden tab, or Feed not visible.
let nbDismissed = "";
async function loadAnnouncementBar() {
  const bar = $("announce-bar"); if (!bar) return;
  const comp = document.querySelector("#view-feed .composer");
  const show = v => { bar.hidden = !v;
    if (comp) comp.classList.toggle("composer-compact", v); };
  const stop = () => { if (bar._nbT) { clearInterval(bar._nbT);
    bar._nbT = null; } };
  stop();
  try {
    const a = await api("/announcement");
    try { localStorage.removeItem("nx_nb_seen"); } catch (e) {}
    let list = Array.isArray(a.banners) ? a.banners.filter(b => b
      && (b.text || b.title || b.image)) : [];
    if (!list.length && !(!a.text && !a.title && !a.image)) list = [a];
    if (!list.length || a.on === false
        || nbDismissed === String(a.version)) { show(false); return; }
    bar.innerHTML = "";
    const fill = (parent, b) => {
      const only = !!b.image && !b.text && !b.title;
      if (b.image) { const im = document.createElement("img");
        im.className = only ? "nb-img-full" : "nb-img"; im.alt = "";
        im.loading = "eager";
        im.src = "/media/" + encodeURIComponent(b.image); parent.append(im); }
      if (!only) {
        const tx = document.createElement("div"); tx.className = "nb-tx";
        const t = document.createElement("b");
        t.textContent = b.title || "Notice"; tx.append(t);
        const s = document.createElement("span");
        s.textContent = b.text; tx.append(s); parent.append(tx);
      }
      return only;
    };
    let idx = 0, paused = false, track = null; const dots = [];
    const paint = () => {
      if (track) track.style.transform = "translateX(" + (-idx * 100) + "%)";
      dots.forEach((d, i) => d.classList.toggle("on", i === idx % list.length));
      bar.classList.toggle("nb-link", !!list[idx % list.length].link);
    };
    if (list.length === 1) {
      bar.classList.toggle("nb-multi", false);
      bar.classList.toggle("nb-only", fill(bar, list[0]));
    } else {
      bar.classList.toggle("nb-only", false);
      bar.classList.toggle("nb-multi", true);
      track = document.createElement("div"); track.className = "nb-track";
      list.concat([list[0]]).forEach(b => {  // clone = seamless loop
        const slide = document.createElement("div");
        slide.className = "nb-slide";
        if (fill(slide, b)) slide.classList.toggle("nb-only", true);
        track.append(slide);
      });
      bar.append(track);
      const dotRow = document.createElement("div"); dotRow.className = "nb-pips";
      list.forEach((b, i) => {
        const d = document.createElement("button"); d.type = "button";
        d.className = "nb-pip"; d.setAttribute("aria-label", "Banner " + (i + 1));
        d.onclick = ev => { ev.stopPropagation(); idx = i; paint(); };
        dots.push(d); dotRow.append(d);
      });
      bar.append(dotRow);
      bar._nbT = setInterval(() => {
        if (paused || bar.hidden || document.hidden
            || (bar.isConnected && bar.offsetParent === null)) return;
        idx++; paint();
        if (idx === list.length) setTimeout(() => {
          if (!track) return;
          track.style.transition = "none"; idx = 0; paint();
          requestAnimationFrame(() => { if (track) track.style.transition = ""; });
        }, 460);
      }, 3000);
      let touchX = null;
      bar.ontouchstart = ev => { paused = true;
        touchX = ev.touches && ev.touches[0] ? ev.touches[0].clientX : null; };
      bar.ontouchend = ev => { paused = false;
        const endX = ev.changedTouches && ev.changedTouches[0]
          ? ev.changedTouches[0].clientX : null;
        if (touchX != null && endX != null && Math.abs(endX - touchX) > 40) {
          idx = (idx + (endX < touchX ? 1 : -1) + list.length) % list.length;
          paint();
        }
        touchX = null; };
      bar.onpointerdown = () => { paused = true; };
      bar.onpointerup = bar.onpointercancel =
        bar.onpointerleave = () => { paused = false; };
    }
    const x = document.createElement("button"); x.type = "button";
    x.className = "nb-x"; x.textContent = "✕";
    x.setAttribute("aria-label", "Dismiss notice");
    x.onclick = ev => { ev.stopPropagation(); stop(); show(false);
      nbDismissed = String(a.version); };
    bar.append(x);
    bar.onclick = () => { const a = list[idx % list.length];
      if (a && a.link) window.open(a.link, "_blank"); };
    paint(); show(true);
  } catch (e) { show(false); }
}
// Phase 164 (H1): authenticator gate for the Admin Panel. When a
// TOTP secret is configured, the panel stays hidden until the admin
// proves a fresh code; the server enforces the same rule on every
// admin call, so this is UX, not the security boundary.
async function totpGateAdmin() {
  let ts = null;
  try { ts = await api("/admin/totp/status"); } catch (e) { return false; }
  wireTotpCard(ts);
  if (!ts || !ts.configured || ts.verified) return false;
  const view = $("view-admin");
  if (!view) return false;
  if ($("totp-gate")) return true;
  // Phase 165: the setup card stays visible next to the gate.
  // Phase 166: the card carries no setup button any more — the
  // secret must never be visible on this screen, in any form.
  const priorHidden = new Map([...view.children].map(el => [el, el.hidden]));
  [...view.children].forEach(el => { if (el.id !== "totp-card") el.hidden = true; });
  const gate = document.createElement("div");
  gate.className = "card totp-glass";
  gate.id = "totp-gate";
  const title = document.createElement("b");
  title.textContent = "🔐 Admin verification";
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "Enter the 6-digit code from your authenticator app to open the Admin Panel.";
  const msg = document.createElement("p");
  msg.className = "hint";
  msg.id = "totp-msg";
  // Phase 194: glassy OTP — six digit boxes in the style of the
  // owner's "Glassy OTP V4" reference video (4 boxes there; TOTP
  // codes are 6 digits, so 6 boxes here). Typing auto-advances,
  // paste fills all boxes, a full code auto-verifies — no button.
  const row = document.createElement("div");
  row.className = "totp-otp-row";
  const boxes = [];
  let verifying = false;
  const readCode = () => boxes.map(b => b.value).join("");
  const clearBoxes = () => { boxes.forEach(b => { b.value = ""; }); };
  const verify = async () => {
    if (verifying) return;
    const code = readCode();
    if (code.length !== 6) return;
    verifying = true;
    msg.textContent = "Checking…";
    try {
      await api("/admin/totp/verify", { method: "POST",
        body: JSON.stringify({ code }) });
      // Success state (video): green check + "Verified" + a small
      // confetti burst, then the panel opens as before.
      row.hidden = true;
      msg.hidden = true;
      const ok = document.createElement("div");
      ok.className = "totp-success";
      const tick = document.createElement("span");
      tick.className = "totp-check";
      tick.textContent = "✓";
      const okText = document.createElement("b");
      okText.textContent = "Verified";
      const burst = document.createElement("div");
      burst.className = "totp-confetti";
      const colours = ["#34D399", "#60A5FA", "#FBBF24", "#F8FAFC", "#22D3EE"];
      for (let i = 0; i < 24; i++) {
        const piece = document.createElement("span");
        piece.className = "totp-confetti-piece";
        piece.style.background = colours[i % colours.length];
        piece.style.left = (8 + (i * 37) % 84) + "%";
        piece.style.setProperty("--dx", (((i * 53) % 120) - 60) + "px");
        piece.style.animationDelay = ((i % 8) * 40) + "ms";
        burst.appendChild(piece);
      }
      ok.append(tick, okText, burst);
      gate.appendChild(ok);
      setTimeout(() => {
        gate.remove();
        // Phase 271: unhide ALWAYS (a detached node cannot paint);
        // only the loadAdmin re-entry is skipped while disconnected.
        // Skipping the unhide would strand a blank panel on return
        // (Phase 266 lesson). 265 verify-expands-all is unchanged.
        [...view.children].forEach(el => { el.hidden = !!priorHidden.get(el); });
        if (view.isConnected) loadAdmin();
      }, 900);
    } catch (e) {
      verifying = false;
      msg.textContent = e.message || "Wrong code — try again.";
      row.classList.add("totp-shake");
      boxes.forEach(b => b.classList.add("totp-error"));
      clearBoxes();
      boxes[0].focus();
      setTimeout(() => { row.classList.remove("totp-shake"); }, 500);
    }
  };
  for (let i = 0; i < 6; i++) {
    const box = document.createElement("input");
    box.className = "totp-digit";
    box.type = "text";
    box.inputMode = "numeric";
    box.maxLength = 1;
    box.autocomplete = "one-time-code";
    box.setAttribute("aria-label", "Digit " + (i + 1));
    box.addEventListener("input", () => {
      box.value = box.value.replace(/\D/g, "").slice(0, 1);
      boxes.forEach(b => b.classList.remove("totp-error"));
      if (box.value && i < 5) boxes[i + 1].focus();
      if (readCode().length === 6) verify();
    });
    box.addEventListener("keydown", (ev) => {
      if (ev.key === "Backspace" && !box.value && i > 0) {
        ev.preventDefault();
        boxes[i - 1].value = "";
        boxes[i - 1].focus();
      }
    });
    box.addEventListener("paste", (ev) => {
      ev.preventDefault();
      const pasted = ev.clipboardData && ev.clipboardData.getData
        ? ev.clipboardData.getData("text") : "";
      const digits = pasted.replace(/\D/g, "").slice(0, 6);
      if (!digits) return;
      for (let j = 0; j < digits.length; j++) boxes[j].value = digits[j];
      boxes.forEach(b => b.classList.remove("totp-error"));
      boxes[Math.min(digits.length, 5)].focus();
      if (digits.length === 6) verify();
    });
    boxes.push(box);
    row.appendChild(box);
  }
  gate.append(title, hint, row, msg);
  view.prepend(gate);
  boxes[0].focus();
  return true;
}
function wireTotpCard(ts) {
  const view = $("view-admin");
  if (!view || $("totp-card")) return;
  const card = document.createElement("div");
  card.className = "card";
  card.id = "totp-card";
  const title = document.createElement("b");
  title.textContent = "🔐 Admin verification (TOTP)";
  const st = document.createElement("p");
  st.className = "hint";
  st.textContent = ts && ts.configured
    ? "Authenticator verification is ON for admins."
    : "Authenticator verification is OFF — set ADMIN_TOTP_SECRET in Render to turn it on.";
  card.append(title, st);
  view.prepend(card);
}
// --- Phase 258: Services ----
// Sidebar Services page — book app/site testing, Play Store 14
let svcCatalog = null;
let svcPicked = null;
let svcPayMethod = "stars";
async function loadServices() {
  const list = $("svc-list");
  const mine = $("svc-mine");
  const empty = $("svc-empty");
  if (!list) return;
  svcBindPayButtons();
  try {
    const cat = await api("/services");
    svcCatalog = cat;
    list.innerHTML = "";
    ["app_test", "play_testers", "bug_hunt", "uiux"].forEach(key => {
      const s = cat.services[key];
      if (s) list.appendChild(svcCard(key, s, null));
    });
    // Phase 281: promotion is ONE quiet row (tier picked in the form).
    const promo = cat.services.promotion;
    if (promo) list.appendChild(svcCard("promotion", promo, null));
    loadSvcMine();
  } catch (e) {
    list.innerHTML = "";
    const p = document.createElement("p");
    p.className = "hint";
    p.textContent = "Could not load services.";
    list.appendChild(p);
  }
}
// Phase 281: Price-First Minimal rows — one tappable row per service
// (icon, name + blurb, price largest right, "Book →"); promotion is
// the same builder as a quiet contact row (no price column).
function svcCard(key, s, tierKey) {
  const t = s;
  const promo = key === "promotion";
  const row = document.createElement("button");
  row.className = promo ? "svc-row svc-promo" : "svc-row svc-service";
  row.type = "button";
  const ic = document.createElement("span");
  ic.className = promo ? "svc-ic svc-ic-promo" : "svc-ic";
  ic.innerHTML = icon(promo ? "megaphone" :
    ({ app_test: "check", play_testers: "play",
       bug_hunt: "search", uiux: "palette" }[key] || "tag"));
  const mid = document.createElement("span");
  mid.className = "svc-mid";
  const title = document.createElement("b");
  title.className = "svc-name";
  title.textContent = promo ? "Contact for promotion" : s.name;
  const blurb = document.createElement("span");
  blurb.className = "svc-blurb";
  blurb.textContent = promo
    ? "A sponsored post in the Nexora feed."
    : (t.blurb || s.blurb || "");
  mid.append(title, blurb);
  if (promo) {
    row.append(ic, mid);
    row.onclick = () => svcPickPromo(s);
  } else {
    const price = document.createElement("span");
    price.className = "svc-price-col";
    const line = document.createElement("span");
    line.className = "svc-price-line";
    line.textContent = t.stars + " Stars · " + t.ton + " TON";
    const usd = document.createElement("span");
    usd.className = "svc-price-usd";
    usd.textContent = "~$" + t.usd;
    const book = document.createElement("span");
    book.className = "svc-book";
    book.textContent = "Book \u2192";
    price.append(line, usd, book);
    row.append(ic, mid, price);
    row.onclick = () => svcPick(key, tierKey, t);
  }
  return row;
}
// Phase 281: promotion tiers in form.
function svcPriceLine(t) {
  return "Fixed price: " + t.stars + " Stars · " + t.ton +
    " TON · ~$" + t.usd + " — the amount is set, not typed.";
}
function svcPickPromo(promo) {
  svcPick("promotion", "standard", promo.tiers.standard);
  const box = $("svc-tier-row");
  if (!box) return;
  box.innerHTML = "";
  Object.keys(promo.tiers || {}).forEach(tk => {
    const t = promo.tiers[tk];
    const b = document.createElement("button");
    b.className = "svc-tier-btn" + (tk === "standard" ? " active" : "");
    b.type = "button";
    b.dataset.tier = tk;
    b.textContent = t.name + " · " + t.stars + " Stars · " +
      t.ton + " TON";
    b.onclick = () => {
      svcPicked = { service: "promotion", tier: tk, price: t };
      $("svc-form-title").textContent = "Book: " + t.name;
      $("svc-form-price").textContent = svcPriceLine(t);
      box.querySelectorAll(".svc-tier-btn").forEach(x =>
        x.classList.toggle("active", x.dataset.tier === tk));
    };
    box.appendChild(b);
  });
  box.hidden = false;
}
function svcPick(key, tierKey, t) {
  svcPicked = { service: key, tier: tierKey || null, price: t };
  const form = $("svc-form");
  const title = $("svc-form-title");
  const priceEl = $("svc-form-price");
  const fields = $("svc-fields");
  const payBox = $("svc-pay-box");
  if (!form || !title || !priceEl || !fields) return;
  title.textContent = "Book: " + t.name;
  priceEl.textContent = svcPriceLine(t);
  fields.innerHTML = "";
  payBox.hidden = true;
  payBox.innerHTML = "";
  const tb = $("svc-tier-row");
  if (tb) { tb.hidden = true; tb.innerHTML = ""; }
  svcPayMethod = "stars";
  svcSyncPayButtons();
  // Step 2 fields: a link for test services, post text + link
  // for a promotion.
  if (key === "promotion") {
    fields.appendChild(svcField("svc-f-text", "textarea",
      "Post text — what the sponsored post should say"));
    fields.appendChild(svcField("svc-f-link", "text",
      "Link (optional) — where the post should point"));
  } else {
    fields.appendChild(svcField("svc-f-url", "text",
      "App or site link — Play Store link for 14 testers"));
    fields.appendChild(svcField("svc-f-notes", "textarea",
      "Notes (optional) — what to check, devices, focus areas"));
  }
  form.hidden = false;
  form.scrollIntoView({ behavior: "smooth", block: "start" });
}
function svcField(id, kind, ph) {
  let el;
  if (kind === "textarea") {
    el = document.createElement("textarea");
    el.rows = 3;
  } else {
    el = document.createElement("input");
    el.type = "text";
  }
  el.id = id;
  el.maxLength = 2000;
  el.placeholder = ph;
  return el;
}
function svcSyncPayButtons() {
  const s = $("svc-pay-stars"), t = $("svc-pay-ton");
  if (s) s.classList.toggle("active", svcPayMethod === "stars");
  if (t) t.classList.toggle("active", svcPayMethod === "ton");
}
// Bound when the Services page opens (not at script load): the
// Phase 164 slice extractors (165/166/194) run this block under a
// stub DOM with no svc-* elements, so unguarded top-level bindings
// crashed their harnesses with $("svc-pay-stars") null.
function svcBindPayButtons() {
  const ps = $("svc-pay-stars"), pt = $("svc-pay-ton"), sb = $("svc-submit");
  if (ps) ps.onclick = () => { svcPayMethod = "stars"; svcSyncPayButtons(); };
  if (pt) pt.onclick = () => { svcPayMethod = "ton"; svcSyncPayButtons(); };
  if (sb) sb.onclick = () => svcSubmitRequest();
}
async function svcSubmitRequest() {
  if (!svcPicked) { setStatus("Pick a service first."); return; }
  const details = {};
  if (svcPicked.service === "promotion") {
    details.promo_text = ($("svc-f-text") || {}).value || "";
    details.promo_link = ($("svc-f-link") || {}).value || "";
  } else {
    details.url = ($("svc-f-url") || {}).value || "";
    details.notes = ($("svc-f-notes") || {}).value || "";
  }
  const btn = $("svc-submit");
  if (btn) { btn.disabled = true; btn.textContent = "Booking…"; }
  try {
    const r = await api("/services/request", { method: "POST",
      body: JSON.stringify({ service: svcPicked.service,
        tier: svcPicked.tier, pay_method: svcPayMethod,
        details }) });
    setStatus("Request booked — now pay to finish it.");
    svcShowPay(r);
    loadSvcMine();
  } catch (e) {
    setStatus(e.message || "Could not book that service.");
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Book & pay"; }
  }
}
function svcShowPay(r) {
  const box = $("svc-pay-box");
  if (!box) return;
  $("svc-tier-row").hidden = true;
  box.hidden = false;
  box.innerHTML = "";
  const title = document.createElement("b");
  title.textContent = "Pay for request #" + r.id;
  box.appendChild(title);
  if (r.pay_method === "stars") {
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = "Pay " + r.amount_stars + " Stars in your bot "
      + "chat — the invoice arrives there. The request turns paid "
      + "once the payment lands.";
    const btn = document.createElement("button");
    btn.className = "btn wide";
    btn.type = "button";
    btn.textContent = "Send Stars invoice";
    btn.onclick = () => svcSendInvoice(r.id, btn);
    box.append(note, btn);
  } else {
    const wallet = (svcCatalog && svcCatalog.wallet) || "";
    const note = document.createElement("p");
    note.className = "hint";
    note.textContent = "Send exactly " + r.amount_ton + " TON to "
      + "Nexora's wallet with the comment " + (r.ton_memo || "")
      + " — the comment ties the payment to this request — then "
      + "paste the transaction hash below.";
    const addr = document.createElement("div");
    addr.className = "svc-wallet";
    addr.textContent = wallet;
    const copy = document.createElement("button");
    copy.className = "btn";
    copy.type = "button";
    copy.textContent = "Copy wallet address";
    copy.onclick = () => {
      if (navigator.clipboard) navigator.clipboard.writeText(wallet);
      setStatus("Wallet address copied.");
    };
    const hash = document.createElement("input");
    hash.id = "svc-ton-hash";
    hash.type = "text";
    hash.maxLength = 256;
    hash.placeholder = "TON transaction hash";
    const btn = document.createElement("button");
    btn.className = "btn wide";
    btn.type = "button";
    btn.textContent = "Submit transaction";
    btn.onclick = () => svcSubmitTon(r.id, btn);
    box.append(note, addr, copy, hash, btn);
  }
}
async function svcSendInvoice(id, btn) {
  if (btn) { btn.disabled = true; btn.textContent = "Sending…"; }
  try {
    await api("/services/" + id + "/invoice",
              { method: "POST", body: "{}" });
    setStatus("Invoice sent — pay in the bot chat.");
    svcPollPaid(id, 0);
  } catch (e) {
    setStatus(e.message || "Could not send the invoice.");
    if (btn) {
      btn.disabled = false; btn.textContent = "Send Stars invoice";
    }
  }
}
async function svcPollPaid(id, n) {
  // ~2 minutes, then stop quietly — the request turns paid
  // whenever the payment lands, and My requests shows it.
  if (n >= 24) return;
  await new Promise(r => setTimeout(r, 5000));
  try {
    const mine = await api("/me/services");
    const row = (mine.requests || []).find(x => x.id === id);
    if (row && row.status === "paid") {
      setStatus("Payment received — the admin will review it.");
      loadSvcMine();
      return;
    }
  } catch (e) {}
  svcPollPaid(id, n + 1);
}
async function svcSubmitTon(id, btn) {
  const hash = (($("svc-ton-hash") || {}).value || "").trim();
  if (!hash) {
    setStatus("Paste the TON transaction hash first."); return;
  }
  if (btn) { btn.disabled = true; btn.textContent = "Checking…"; }
  try {
    const r = await api("/services/" + id + "/ton-tx",
      { method: "POST", body: JSON.stringify({ tx_hash: hash }) });
    if (r.ton_note) setStatus(r.ton_note);
    else if (r.status === "paid") {
      setStatus("TON payment confirmed — the admin will review it.");
    }
    loadSvcMine();
  } catch (e) {
    setStatus(e.message || "Could not check that transaction.");
  } finally {
    if (btn) {
      btn.disabled = false; btn.textContent = "Submit transaction";
    }
  }
}
async function loadSvcMine() {
  const mine = $("svc-mine");
  const empty = $("svc-empty");
  if (!mine) return;
  try {
    const r = await api("/me/services");
    mine.innerHTML = "";
    if (!r.requests.length) {
      if (empty) empty.hidden = false;
      return;
    }
    if (empty) empty.hidden = true;
    r.requests.forEach(q => mine.appendChild(svcMineRow(q)));
  } catch (e) { if (empty) empty.hidden = false; }
}
function svcMineRow(q) {
  const row = document.createElement("div");
  row.className = "card svc-row";
  const t = document.createElement("b");
  t.textContent = svcName(q) + " · " + q.status.toUpperCase();
  const s = document.createElement("div");
  s.className = "hint";
  s.textContent = q.amount_stars + " Stars · " + q.amount_ton + " TON" +
    (q.pay_method === "ton" && q.ton_tx_hash
      ? " · tx " + q.ton_tx_hash.slice(0, 12) + "…" : "") +
    (q.tester_count ? " · " + q.tester_count + " testers" : "") +
    (q.published_post_id ? " · post #" + q.published_post_id : "");
  row.append(t, s);
  if (q.status === "awaiting_payment" || q.status === "tx_unverified") {
    const pay = document.createElement("button");
    pay.className = "btn";
    pay.type = "button";
    pay.textContent = "Pay";
    pay.onclick = () => {
      svcPicked = { service: q.service, tier: q.tier,
        price: { stars: q.amount_stars, ton: q.amount_ton, usd: 0 } };
      const form = $("svc-form");
      const title = $("svc-form-title");
      const priceEl = $("svc-form-price");
      if (title) title.textContent = "Pay: " + svcName(q);
      if (priceEl) priceEl.textContent = "Fixed price: " +
        q.amount_stars + " Stars · " + q.amount_ton + " TON.";
      if (form) form.hidden = false;
      svcShowPay(q);
    };
    row.appendChild(pay);
  }
  return row;
}
function svcName(q) {
  const cat = svcCatalog && svcCatalog.services;
  if (cat && cat[q.service]) {
    if (q.service === "promotion" && q.tier &&
        cat.promotion.tiers[q.tier]) {
      return cat.promotion.tiers[q.tier].name;
    }
    return cat[q.service].name;
  }
  return q.service;
}
// Phase 264: Weekly completions.
// The tick is granted automatically on claim (Phase 259 machinery);
// this list only shows who completed, when, and what tick they won.
async function loadAdminChallenge(week) {
  const box = $("admin-challenge");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/challenge/completions" +
      (week ? "?week=" + encodeURIComponent(week) : ""));
    const head = document.createElement("p");
    head.className = "hint";
    head.textContent = r.total + " member" + (r.total === 1 ? "" : "s") +
      " completed — week of " + chWeekLabel(r.week) + ".";
    box.appendChild(head);
    const sel = document.createElement("select");
    sel.setAttribute("aria-label", "Challenge week");
    r.weeks.forEach(w => {
      const o = document.createElement("option");
      o.value = w;
      o.textContent = "Week of " + chWeekLabel(w);
      if (w === r.week) o.selected = true;
      sel.appendChild(o);
    });
    sel.onchange = () => loadAdminChallenge(sel.value);
    box.appendChild(sel);
    if (!r.completions.length) {
      const p = document.createElement("p");
      p.className = "hint";
      p.textContent = "No completions this week yet.";
      box.appendChild(p);
      return;
    }
    r.completions.forEach(c => box.appendChild(chAdminRow(c)));
  } catch (e) { box.textContent = "Could not load challenge completions."; }
}
function chWeekLabel(key) {
  return new Date(key + "T00:00:00").toLocaleDateString(undefined,
    { month: "short", day: "numeric", year: "numeric" });
}
function chFmt(iso, dateOnly) {
  if (!iso) return "never";
  const d = new Date(iso + (iso.endsWith("Z") ? "" : "Z"));
  return dateOnly ? d.toLocaleDateString() : d.toLocaleString();
}
function chAdminRow(c) {
  const rowEl = document.createElement("div");
  rowEl.className = "card admin-row";
  const info = document.createElement("div");
  info.className = "admin-info";
  const t = document.createElement("div");
  t.className = "admin-title";
  t.textContent = "#" + c.rank + " " + (c.first_name || ("ID " + c.telegram_id)) +
    (c.username ? " (@" + c.username + ")" : "") +
    " — " + c.prize_months + "-month blue tick";
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = "Completed " + chFmt(c.completed_at) +
    " · tick until " + (c.prize_until ? chFmt(c.prize_until, true) : "permanent");
  info.append(t, s);
  rowEl.appendChild(info);
  return rowEl;
}
async function loadServicesAdmin() {
  const box = $("admin-services");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/services");
    if (!r.requests.length) {
      box.innerHTML = '<p class="hint">No service requests yet.</p>';
      return;
    }
    r.requests.forEach(q => box.appendChild(svcAdminRow(q)));
  } catch (e) {
    box.textContent = "Could not load service requests.";
  }
}
function svcAdminRow(q) {
  const rowEl = document.createElement("div");
  rowEl.className = "card admin-row";
  const info = document.createElement("div");
  info.className = "admin-info";
  const t = document.createElement("div");
  t.className = "admin-title";
  t.textContent = (q.first_name || ("ID " + q.user_id)) +
    (q.username ? " (@" + q.username + ")" : "") +
    " — " + svcAdminName(q) + " · " + q.status.toUpperCase();
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = q.amount_stars + " Stars · " + q.amount_ton +
    " TON via " + q.pay_method +
    (q.details && q.details.url ? " · " + q.details.url : "") +
    (q.details && q.details.promo_text
      ? " · " + q.details.promo_text.slice(0, 80) : "") +
    (q.ton_tx_hash ? " · tx " + q.ton_tx_hash.slice(0, 16) + "…" : "") +
    (q.ton_verified_by ? " · TON checked by " + q.ton_verified_by : "") +
    (q.tester_count
      ? " · " + q.tester_count + " testers, " +
        (q.tester_pay || "pay unset") : "") +
    (q.published_post_id ? " · post #" + q.published_post_id : "") +
    " · " + relTime(q.created_at);
  info.append(t, s);
  rowEl.appendChild(info);
  if (q.status === "paid") {
    const ok = document.createElement("button");
    ok.textContent = "Approve";
    ok.onclick = () => svcDecide(q.id, "approve");
    const no = document.createElement("button");
    no.className = "danger-btn";
    no.textContent = "Reject";
    no.onclick = () => svcDecide(q.id, "reject");
    rowEl.append(ok, no);
  } else if (q.status === "awaiting_payment") {
    const hint = document.createElement("span");
    hint.className = "hint";
    hint.textContent = "Waiting for payment.";
    rowEl.appendChild(hint);
  } else if (q.status === "tx_unverified") {
    const v = document.createElement("button");
    v.textContent = "Mark TON verified";
    v.onclick = () => svcTonVerify(q.id);
    const no = document.createElement("button");
    no.className = "danger-btn";
    no.textContent = "Reject";
    no.onclick = () => svcDecide(q.id, "reject");
    rowEl.append(v, no);
  }
  if (q.status === "approved" && q.service !== "promotion") {
    const pay = document.createElement("input");
    pay.id = "svc-assign-pay-" + q.id;
    pay.type = "text";
    pay.placeholder = "Tester pay";
    pay.style.width = "110px";
    const dur = document.createElement("input");
    dur.id = "svc-assign-dur-" + q.id;
    dur.type = "number";
    dur.placeholder = "Days";
    dur.style.width = "70px";
    const cnt = document.createElement("input");
    cnt.id = "svc-assign-cnt-" + q.id;
    cnt.type = "number";
    cnt.placeholder = "Testers";
    cnt.style.width = "80px";
    const ids = document.createElement("input");
    ids.id = "svc-assign-ids-" + q.id;
    ids.type = "text";
    ids.placeholder = "Tester IDs, comma-separated";
    const asg = document.createElement("button");
    asg.textContent = "Assign testers";
    asg.onclick = () => svcAssign(q.id);
    rowEl.append(pay, dur, cnt, ids, asg);
  }
  if (q.status === "approved" && q.service === "promotion") {
    const pid = document.createElement("input");
    pid.id = "svc-pub-post-" + q.id;
    pid.type = "number";
    pid.placeholder = "Published post ID";
    pid.style.width = "140px";
    const pub = document.createElement("button");
    pub.textContent = "Mark published";
    pub.onclick = () => svcPublish(q.id);
    rowEl.append(pid, pub);
  }
  return rowEl;
}
function svcAdminName(q) {
  if (q.service === "promotion" && q.tier === "pinned7") {
    return "Promotion · Pinned 7-day";
  }
  if (q.service === "promotion") return "Promotion · Standard";
  return { app_test: "App / site testing",
    play_testers: "Play Store 14 testers",
    bug_hunt: "Bug hunting",
    uiux: "UI/UX feedback" }[q.service] || q.service;
}
async function svcDecide(id, action) {
  try {
    await api("/admin/services/" + id + "/decide",
      { method: "POST", body: JSON.stringify({ action }) });
    setStatus(action === "approve" ? "Service request approved."
                                   : "Service request rejected.");
    loadServicesAdmin();
  } catch (e) {
    setStatus(e.message || "Could not decide that request.");
  }
}
async function svcTonVerify(id) {
  try {
    await api("/admin/services/" + id + "/ton-verify",
      { method: "POST", body: "{}" });
    setStatus("TON payment marked verified.");
    loadServicesAdmin();
  } catch (e) {
    setStatus(e.message || "Could not verify that payment.");
  }
}
async function svcAssign(id) {
  try {
    const ids = (($("svc-assign-ids-" + id) || {}).value || "")
      .split(",").map(x => x.trim()).filter(Boolean);
    const pay = (($("svc-assign-pay-" + id) || {}).value || "").trim();
    const dur = parseInt(
      (($("svc-assign-dur-" + id) || {}).value || ""), 10) || 0;
    const cnt = parseInt(
      (($("svc-assign-cnt-" + id) || {}).value || ""), 10) || 0;
    await api("/admin/services/" + id + "/assign",
      { method: "POST",
        body: JSON.stringify({ tester_ids: ids, pay,
          duration_days: dur, count: cnt }) });
    setStatus("Testers assigned.");
    loadServicesAdmin();
  } catch (e) {
    setStatus(e.message || "Could not assign testers.");
  }
}
async function svcPublish(id) {
  try {
    const pid = parseInt(
      (($("svc-pub-post-" + id) || {}).value || ""), 10) || 0;
    if (!pid) {
      setStatus("Enter the published post ID first."); return;
    }
    await api("/admin/services/" + id + "/publish",
      { method: "POST", body: JSON.stringify({ post_id: pid }) });
    setStatus("Promotion marked as published.");
    loadServicesAdmin();
  } catch (e) {
    setStatus(e.message || "Could not mark that promotion published.");
  }
}
// Phase 265: Admin Panel fold — every content section starts
// collapsed; tapping its header toggles it. A section's data loader
const CP_FOLD_LOADERS = {
  "cp-sec-site": [loadSiteControls],
  "cp-sec-backup": [loadBackupStatus, loadAutoBackup],
  "cp-sec-earnings": [loadEarnings],
  "cp-sec-payouts": [loadPayouts],
  "cp-sec-services": [loadServicesAdmin],
  "cp-sec-challenge": [loadAdminChallenge],
  "cp-sec-dash": [loadDashboard],
  "cp-sec-top": [loadAdminOverview],
  "cp-sec-scheduled": [loadAdminOverview],
  "cp-sec-reports": [loadAdminReports],
  "cp-sec-members": [refreshAdminMembers],
  "cp-sec-verifs": [loadVerifications],
  "cp-sec-official": [prefillOfficial],
  "cp-sec-managed": [loadManaged],
  "cp-sec-content": [loadAdminPosts],
  "cp-sec-comments": [loadAdminComments],
  "cp-sec-designs-top": [loadAdminOverview],
  "cp-sec-designs": [loadAdminDesigns],
  "cp-sec-broadcast": [loadBroadcasts],
  "cp-sec-announce": [loadAnnouncements],
  "cp-sec-audit": [loadAuditLog],
  "cp-sec-banned": [loadBannedWords],
  "cp-sec-security": [loadSecurityLog],
  "cp-sec-health": [loadHealth],
};
const cpLoadedFns = new Set();
function cpBody(secId) { return $("cp-body-" + secId.slice(7)); }
function cpSetOpen(secId, open) {
  const h = $(secId), b = cpBody(secId);
  if (b) b.hidden = !open;
  if (h) h.classList.toggle("cp-open", open);
}
function cpExpand(secId) {
  const b = cpBody(secId);
  if (!b || !b.hidden) return;
  cpSetOpen(secId, true);
  (CP_FOLD_LOADERS[secId] || []).forEach(fn => {
    if (!cpLoadedFns.has(fn)) { cpLoadedFns.add(fn); fn(); }
  });
}
function cpToggle(secId) {
  const b = cpBody(secId);
  if (!b) return;
  if (b.hidden) cpExpand(secId); else cpSetOpen(secId, false);
}
function cpJumpTo(targetId) {
  const foldId = targetId === "cp-sec-growth" ? "cp-sec-dash" : targetId;
  if (cpBody(foldId)) cpExpand(foldId);
  const el = $(targetId);
  if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
}
function wireCpFold() {
  const root = $("view-admin");
  if (!root || root.dataset.cpFoldWired) return;
  root.dataset.cpFoldWired = "1";
  document.querySelectorAll("h3.admin-sec").forEach(h => {
    if (!cpBody(h.id)) return;
    h.onclick = () => cpToggle(h.id);
  });
}
// Phase 321: Aurora admin (322 blended cards).
function auroraAdminTheme(){const r=$("view-admin");if(!r)return;
const p=Object.values(themeState.picks||{});
r.dataset.aur=p.includes("aurora-wine")?"wine":
p.includes("aurora-navy")?"navy":"";}
function auroraAdmin(){const r=$("view-admin");
if(!r||r.dataset.aur321)return;
r.dataset.aur321="1";r.classList.add("aurora-admin");
const mk=(c,t)=>{const d=document.createElement("div");d.className=c;
if(t){const h=document.createElement("div");h.className="aur-lab";
h.textContent=t;d.appendChild(h);}return d;};
const p1=mk("aur-p aur-p1"),p2=mk("aur-p aur-p2","DASHBOARD"),
p3=mk("aur-p aur-p3","ALL SECTIONS"),grid=mk("aur-grid"),
search=document.createElement("input"),icons={},
heads=[...document.querySelectorAll("h3.admin-sec")];
search.className="aur-search";search.type="search";
search.placeholder="Search sections\u2026";
search.setAttribute("aria-label","Search admin sections");
document.querySelectorAll("#cp-nav button").forEach(b=>{
const u=b.querySelector("use");
if(u)icons[b.dataset.target]=(u.getAttribute("href")||"").slice(4);});
const subs={"site":"Switches","backup":"Backup","earnings":"Earnings","payouts":"Payouts","services":"Review orders","challenge":"Winners","dash":"Growth","top":"Top this week","scheduled":"Posts queue","reports":"Attention","members":"Community","verifs":"Tick requests","verify":"Give blue tick","official":"Official account","managed":"Managed users","content":"Latest posts","comments":"Comments","designs-top":"Best designs","designs":"Gallery","broadcast":"Message all","announce":"Member news","audit":"Admin actions","banned":"Word filter","security":"Security events","health":"Status"};
heads.forEach(h=>{const sp=document.createElement("span");
sp.className="aur-ic";sp.innerHTML=icon(icons[h.id]||"star");
h.prepend(sp);const sb=document.createElement("span");
sb.className="aur-sub";sb.textContent=subs[h.id.slice(7)]||"";h.append(sb);});
const pill=document.createElement("span"),oh=r.querySelector(".obs-head");
pill.className="aur-pill";pill.textContent="\u2713 Admin";
if(oh)oh.appendChild(pill);
r.prepend(p3);r.prepend(p2);r.prepend(p1);
const mv=(q,...es)=>es.forEach(e=>{if(e){e.remove();q.append(e);}});
mv(p1,$("cp-sec-overview"),search);
["cp-sec-db","admin-attention"].forEach(id=>mv(p1,$(id)));
const hint=r.querySelector(":scope > p.hint");
mv(p1,hint);
mv(p2,$("cp-sec-dash"),cpBody("cp-sec-dash"));
heads.filter(h=>h.id!=="cp-sec-dash").forEach(h=>
mv(grid,h,cpBody(h.id)));
p3.appendChild(grid);
search.oninput=()=>{const q=search.value.trim().toLowerCase();
let any=false;
heads.forEach(h=>{const hit=!q||
h.textContent.toLowerCase().includes(q),b=cpBody(h.id);
h.style.display=hit?"":"none";
if(b)b.style.display=hit?"":"none";
if(hit&&h.id!=="cp-sec-dash")any=true;});
p2.style.display=(!q||"dashboard".includes(q))?"":"none";
p3.style.display=any?"":"none";};
auroraAdminTheme();}
async function loadAdmin() {
  if (!me || !me.is_admin) return;
  if (!$("view-admin")) return; // Phase 271: detached -> no-op
  auroraAdmin(); // Phase 321
  if (await totpGateAdmin()) return;
  // Phase 265: stats feed chrome; sections lazy-load.
  loadAdminStats();
  wireCpFold();
  wireControlPanel();
  wireCpButtons();
  wireVbu();
  wireBackupCard();
  wireObsQuickActions();
}
// Phase 127: admin payout queue — approve (set amount), reject,
// and mark paid with the transaction reference.
async function loadPayouts() {
  const box = $("admin-payouts");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/payouts");
    if (!r.requests.length) {
      box.innerHTML = '<p class="hint">No payout requests yet.</p>';
      return;
    }
    r.requests.forEach(q => {
      const rowEl = document.createElement("div");
      rowEl.className = "card admin-row";
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      // Phase 269: a challenge90 payout spends the USD balance, not
      // points — show the dollars so the admin approves the right thing.
      const qLabel = q.source === "challenge90"
        ? "90-Day Challenge · $" + (q.amount_usd || "0.000")
        : q.points + " points";
      t.textContent = (q.first_name || ("ID " + q.user_id)) +
        (q.username ? " (@" + q.username + ")" : "") +
        " — " + qLabel + " · " + q.status.toUpperCase();
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (q.wallet_network || "") + " " +
        (q.wallet_address || "") +
        (q.amount ? " · " + q.amount + " " + (q.currency || "") : "") +
        (q.tx_ref ? " · tx " + q.tx_ref : "") +
        " · requested " + relTime(q.requested_at);
      info.append(t, s);
      rowEl.appendChild(info);
      if (q.status === "pending") {
        const amt = document.createElement("input");
        amt.id = "payout-amount-" + q.id;
        amt.type = "text";
        amt.placeholder = "Amount";
        amt.style.width = "90px";
        const cur = document.createElement("select");
        cur.id = "payout-currency-" + q.id;
        ["TON", "Gram", "USDT"].forEach(n => {
          const o = document.createElement("option");
          o.value = n; o.textContent = n; cur.appendChild(o);
        });
        const ok = document.createElement("button");
        ok.textContent = "Approve";
        ok.onclick = () => decidePayout(q.id, "approve");
        const no = document.createElement("button");
        no.className = "danger-btn";
        no.textContent = "Reject";
        no.onclick = () => decidePayout(q.id, "reject");
        rowEl.append(amt, cur, ok, no);
      } else if (q.status === "approved") {
        const tx = document.createElement("input");
        tx.id = "payout-tx-" + q.id;
        tx.type = "text";
        tx.placeholder = "Transaction reference";
        const paid = document.createElement("button");
        paid.textContent = "Mark paid";
        paid.onclick = () => markPayoutPaid(q.id);
        rowEl.append(tx, paid);
      }
      box.appendChild(rowEl);
    });
  } catch (e) { box.textContent = "Could not load payout requests."; }
}
async function decidePayout(id, action) {
  try {
    const body = { action };
    if (action === "approve") {
      body.amount = ($("payout-amount-" + id) || {}).value || "";
      body.currency = ($("payout-currency-" + id) || {}).value || "";
    }
    await api("/admin/payouts/" + id + "/decide",
              { method: "POST", body: JSON.stringify(body) });
    setStatus(action === "approve" ? "Payout approved."
                                   : "Payout rejected.");
    loadPayouts();
  } catch (e) { setStatus(e.message || "Could not decide that payout."); }
}
async function markPayoutPaid(id) {
  try {
    const tx = (($("payout-tx-" + id) || {}).value || "").trim();
    if (!tx) { setStatus("Enter the transaction reference first."); return; }
    await api("/admin/payouts/" + id + "/paid",
              { method: "POST", body: JSON.stringify({ tx_ref: tx }) });
    setStatus("Payout marked as paid.");
    loadPayouts();
  } catch (e) { setStatus(e.message || "Could not mark the payout paid."); }
}
// Phase 127: crypto payout — wallet form, payout request and the
// member's own requests, inside the Monetization card on Me.
async function loadPayoutBox(card, mon) {
  const box = document.createElement("div");
  box.className = "payout-box";
  box.id = "payout-box";
  const title = document.createElement("b");
  title.textContent = "Payout (crypto)";
  box.appendChild(title);
  const hint = document.createElement("p");
  hint.className = "hint";
  hint.textContent = "Save your wallet, then request a payout in " +
    "points. The admin reviews it, sets the crypto amount and pays " +
    "it manually.";
  box.appendChild(hint);
  try {
    const w = await api("/me/wallet");
    const netSel = document.createElement("select");
    netSel.id = "payout-network";
    ["TON", "Gram", "USDT"].forEach(n => {
      const o = document.createElement("option");
      o.value = n;
      o.textContent = n;
      netSel.appendChild(o);
    });
    if (w.wallet_network) netSel.value = w.wallet_network;
    const addr = document.createElement("input");
    addr.id = "payout-address";
    addr.type = "text";
    addr.maxLength = 256;
    addr.placeholder = "Your wallet address";
    addr.value = w.wallet_address || "";
    const saveBtn = document.createElement("button");
    saveBtn.id = "payout-save-wallet";
    saveBtn.textContent = "Save wallet";
    saveBtn.onclick = async () => {
      try {
        await api("/me/wallet", { method: "POST",
          body: JSON.stringify({ network: netSel.value,
                                 address: addr.value.trim() }) });
        setStatus("Wallet saved.");
      } catch (e) { setStatus("Could not save the wallet."); }
    };
    box.append(netSel, addr, saveBtn);
    const pts = document.createElement("input");
    pts.id = "payout-points";
    pts.type = "number";
    pts.min = "1";
    pts.placeholder = "Points";
    const reqBtn = document.createElement("button");
    reqBtn.id = "payout-request";
    reqBtn.textContent = "Request payout";
    if (!mon.unlocked) {
      reqBtn.disabled = true;
      const lockNote = document.createElement("p");
      lockNote.className = "hint";
      lockNote.textContent = "Payout unlocks with monetization — " +
        "meet every target above first.";
      box.appendChild(lockNote);
    }
    reqBtn.onclick = async () => {
      const n = parseInt(pts.value, 10);
      if (!n || n <= 0) { setStatus("Enter the points to pay out."); return; }
      try {
        await api("/me/payout/request", { method: "POST",
          body: JSON.stringify({ points: n }) });
        setStatus("Payout requested — the admin will review it.");
        loadPayoutList();
      } catch (e) { setStatus(e.message || "Could not request the payout."); }
    };
    box.append(pts, reqBtn);
    const list = document.createElement("div");
    list.id = "payout-my-list";
    box.appendChild(list);
    loadPayoutList();
  } catch (e) {
    const err = document.createElement("p");
    err.className = "hint";
    err.textContent = "Could not load the payout section.";
    box.appendChild(err);
  }
  card.appendChild(box);
}
async function loadPayoutList() {
  const list = $("payout-my-list");
  if (!list) return;
  list.innerHTML = "";
  try {
    const r = await api("/me/payouts");
    if (!r.requests.length) {
      list.innerHTML = '<p class="hint">No payout requests yet.</p>';
      return;
    }
    r.requests.forEach(q => {
      const row = document.createElement("div");
      row.className = "mon-row";
      const left = document.createElement("span");
      left.textContent = (q.source === "challenge90"
        ? "90-Day Challenge · $" + (q.amount_usd || "0.000")
        : q.points + " points") + " · " +
        q.status.toUpperCase() +
        (q.amount ? " · " + q.amount + " " + (q.currency || "") : "") +
        (q.tx_ref ? " · tx " + q.tx_ref : "");
      row.appendChild(left);
      list.appendChild(row);
    });
  } catch (e) { list.textContent = "Could not load payout requests."; }
}
async function loadAdminReports() {
  const box = $("admin-reports");
  box.innerHTML = "";
  try {
    const r = await api("/admin/reports?status=open");
    if (!r.reports.length) {
      box.innerHTML = '<p class="hint">No open reports</p>';
      return;
    }
    r.reports.forEach(rep => {
      const card = document.createElement("div");
      card.className = "card admin-row";
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = "Post #" + rep.post_id + " — " + (rep.reason || "reported");
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = "by " + (rep.reporter_name || rep.reporter_id) +
        (rep.post_caption ? " · “" + rep.post_caption + "”" : "") +
        (rep.post_deleted ? " · post already removed" : "");
      info.append(t, s);
      const rm = document.createElement("button");
      rm.className = "danger-btn"; rm.textContent = "Remove post";
      rm.onclick = async () => {
        await api("/admin/reports/" + rep.id + "/resolve",
          { method: "POST", body: JSON.stringify({ action: "remove_post" }) });
        loadAdminReports(); loadAdminPosts();
      };
      const dis = document.createElement("button");
      dis.textContent = "Dismiss";
      dis.onclick = async () => {
        await api("/admin/reports/" + rep.id + "/resolve",
          { method: "POST", body: JSON.stringify({ action: "dismiss" }) });
        loadAdminReports();
      };
      card.append(info, rm, dis);
      box.appendChild(card);
    });
  } catch (e) { box.textContent = "Could not load reports."; }
}
// --- Phase 129: Members browse ------
// The Members section was search-only. It now also browses: a sort
// dropdown + All/Verified/Banned chips above the list, "All members"
// with a Show more button (offset paging). Searching still shows
// search results instead; clearing the search returns to browse.
const adminBrowse = { sort: "points", filter: "all", nextOffset: 0,
                      loading: false };
function adminBrowseOrder() {
  return adminBrowse.sort === "name" ? "asc" : "desc";
}
function adminMemberRow(u) {
  const row = document.createElement("div");
  row.className = "card admin-row";
  const info = document.createElement("div");
  info.className = "admin-info";
  const t = document.createElement("div");
  t.className = "admin-title vname";
  const tText = document.createElement("span");
  tText.className = "vname-text";
  tText.textContent = u.first_name;
  t.appendChild(tText);
  if (u.is_verified) t.appendChild(verifiedBadge());
  if (u.is_managed) t.appendChild(document.createTextNode(" · managed"));
  if (u.is_banned) t.appendChild(document.createTextNode(" · banned"));
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = (u.username ? "@" + u.username + " · " : "") +
    "ID " + u.telegram_id + " · " +
    (u.lifetime_points != null ? u.lifetime_points : u.points) +
    " points" +
    (u.followers != null ? " · " + u.followers + " followers" : "") +
    (u.country ? " · " + u.country : "") +
    " · seen " + relTime(u.last_seen_at);
  info.append(t, s);
  const details = document.createElement("button");
  details.textContent = "Details";
  details.onclick = () => openUserDetail(u.telegram_id);
  const btn = document.createElement("button");
  btn.textContent = u.is_banned ? "Unban" : "Ban";
  if (!u.is_banned) btn.className = "danger-btn";
  btn.onclick = async () => {
    if (!u.is_banned &&
        !confirm("Ban " + u.first_name + "? They will lose access.")) return;
    try {
      await api("/admin/ban", { method: "POST", body: JSON.stringify(
        { telegram_id: u.telegram_id, banned: !u.is_banned }) });
      refreshAdminMembers();
      loadAdminStats();
    } catch (e) { alert(e.message || "Action failed"); }
  };
  row.append(info, details, btn);
  fitVerifiedNamesSoon(row);
  return row;
}
async function loadAdminUsers(q) {
  const box = $("admin-users");
  box.innerHTML = "";
  try {
    const r = await api("/admin/users?q=" + encodeURIComponent(q || ""));
    if (!r.users.length) {
      box.innerHTML = '<p class="hint">No members found.</p>';
      return;
    }
    r.users.forEach(u => box.appendChild(adminMemberRow(u)));
  } catch (e) { box.textContent = "Could not load members."; }
}
async function loadAdminBrowse(reset) {
  if (adminBrowse.loading) return;
  if (!reset && adminBrowse.nextOffset == null) return;
  adminBrowse.loading = true;
  const box = $("admin-users");
  const more = $("admin-browse-more");
  if (reset) { adminBrowse.nextOffset = 0; box.innerHTML = ""; }
  try {
    const r = await api("/admin/users?sort=" + adminBrowse.sort +
      "&order=" + adminBrowseOrder() +
      "&filter=" + adminBrowse.filter +
      "&limit=20&offset=" + adminBrowse.nextOffset);
    if (!r.users.length && adminBrowse.nextOffset === 0) {
      box.innerHTML = '<p class="hint">No members found.</p>';
    }
    r.users.forEach(u => box.appendChild(adminMemberRow(u)));
    adminBrowse.nextOffset = r.next_offset;
    more.hidden = r.next_offset == null;
  } catch (e) {
    if (adminBrowse.nextOffset === 0) box.textContent = "Could not load members.";
  }
  adminBrowse.loading = false;
}
function refreshAdminMembers() {
  const q = ($("admin-user-q").value || "").trim();
  const browse = $("admin-browse");
  const more = $("admin-browse-more");
  if (q) {
    browse.hidden = true;
    more.hidden = true;
    loadAdminUsers(q);
  } else {
    browse.hidden = false;
    loadAdminBrowse(true);
  }
}
async function loadManaged() {
  const box = $("admin-managed");
  box.innerHTML = "";
  try {
    const r = await api("/admin/users?managed=1&limit=100");
    if (!r.users.length) {
      box.innerHTML = '<p class="hint">No managed users yet — create ' +
        'the first one above.</p>';
      return;
    }
    r.users.forEach(u => {
      const row = document.createElement("div");
      row.className = "card admin-row";
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = u.first_name + (u.is_banned ? " · banned" : "");
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = (u.username ? "@" + u.username + " · " : "") +
        "ID " + u.telegram_id + " · " + u.points + " points";
      info.append(t, s);
      const act = document.createElement("button");
      act.textContent = "Act as";
      act.onclick = () => {
        sessionStorage.setItem("nx_actas", String(u.telegram_id));
        sessionStorage.setItem("nx_actas_name", u.first_name);
        location.reload();
      };
      const del = document.createElement("button");
      del.className = "danger-btn";
      del.textContent = "Delete";
      del.onclick = async () => {
        if (!confirm("Delete managed user " + u.first_name +
            " completely, including all their posts?")) return;
        try {
          await api("/admin/fake-users/" + u.telegram_id,
                    { method: "DELETE" });
          loadManaged(); loadDashboard();
        } catch (e) {
          alert("Could not delete this managed user.");
        }
      };
      row.append(info, act, del);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load managed users."; }
}
// Phase 21/23: act-as entry points share one helper pair, so every
// door (Admin Panel button, drawer item, composer switch) behaves
// identically — and every exit fully returns to the owner's own ID.
function startActAs(id, name) {
  sessionStorage.setItem("nx_actas", String(id));
  sessionStorage.setItem("nx_actas_name", name);
  location.reload();
}
function stopActAs() {
  sessionStorage.removeItem("nx_actas");
  sessionStorage.removeItem("nx_actas_name");
  location.reload();
}
// The official system account (telegram id 1) — the owner posts and
// manages the platform's own page by acting as it.
$("official-actas").onclick = () =>
  startActAs(1, "Nexora Social (Official)");
// Phase 24: the act-as banner's Admin Panel button — one tap from
// any acting session back to the owner's own ID with the Admin
// Panel open (the flag survives the act-as reload).
$("actas-admin").onclick = () => {
  sessionStorage.setItem("nx_open_admin", "1");
  stopActAs();
};
function maybeOpenAdmin() {
  if (sessionStorage.getItem("nx_open_admin")) {
    sessionStorage.removeItem("nx_open_admin");
    if (me && me.is_admin) showView("admin");
  }
}
// Phase 24: edit the official account's public name/bio right from
// its Admin Panel section (photo is changed by acting as it).
async function prefillOfficial() {
  try {
    const off = await api("/users/1");
    $("off-name").value = off.first_name || "";
    $("off-bio").value = off.bio || "";
  } catch (e) { /* prefill is best-effort */ }
}
$("off-save").onclick = async () => {
  try {
    const r = await api("/admin/users/1/profile", { method: "POST",
      body: JSON.stringify({ first_name: $("off-name").value,
                             bio: $("off-bio").value }) });
    $("off-result").textContent = "Saved — the official profile now " +
      "shows as “" + r.first_name + "”.";
  } catch (e) {
    $("off-result").textContent = "Could not save (the name cannot " +
      "be empty).";
  }
};
// Phase 23: the composer shows who you are posting as. Admins get a
// one-tap switch to the Official account; while acting as anyone,
// the same row offers the way back to their own account.
function paintComposerAs() {
  const row = $("composer-as");
  if (!row) return;
  if (actAsId()) {
    row.hidden = false;
    $("composer-as-label").textContent = "Posting as " +
      (sessionStorage.getItem("nx_actas_name") || "another account");
    $("composer-as-btn").textContent = "Back to my account";
  } else if (me && me.is_admin) {
    row.hidden = false;
    $("composer-as-label").textContent = "Posting as you";
    $("composer-as-btn").innerHTML = icon("megaphone") + " Post as Official";
  } else {
    row.hidden = true;
  }
}
$("composer-as-btn").onclick = () => {
  if (actAsId()) stopActAs();
  else startActAs(1, "Nexora Social (Official)");
};
$("mu-create").onclick = async () => {
  const name = $("mu-name").value.trim();
  if (!name) { $("mu-result").textContent = "Give the user a name first."; return; }
  const btn = $("mu-create");
  btn.disabled = true;
  try {
    const r = await api("/admin/fake-users", { method: "POST",
      body: JSON.stringify({
        first_name: name,
        username: $("mu-username").value.trim() || null,
        count: parseInt($("mu-count").value || "1", 10) || 1 }) });
    $("mu-result").textContent = "Created " + r.created.length +
      " managed user(s): " +
      r.created.map(u => u.first_name).join(", ") +
      ". Use Act as to operate one.";
    $("mu-name").value = ""; $("mu-username").value = "";
    loadManaged(); loadDashboard(); loadAdminStats();
  } catch (e) { $("mu-result").textContent = "Could not create the user."; }
  btn.disabled = false;
};
async function loadVerifications() {
  const box = $("admin-verifications");
  box.innerHTML = "";
  try {
    const r = await api("/admin/verifications");
    if (!r.requests.length) {
      box.innerHTML = '<p class="hint">No verification applications ' +
        'yet. Members can apply from their Me page at 1,000 ' +
        'followers or 50 referrals.</p>';
      return;
    }
    r.requests.forEach(q => {
      const rowEl = document.createElement("div");
      rowEl.className = "card admin-row";
      rowEl.appendChild(avatarEl(q.first_name, q.telegram_id,
                                 false, q.photo_file_id));
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = q.first_name +
        (q.username ? " (@" + q.username + ")" : "");
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = q.followers + " followers · " +
        q.referrals + " referrals · " +
        q.posts + " posts · applied " + relTime(q.created_at) +
        " · " + q.status.toUpperCase();
      info.append(t, s);
      rowEl.appendChild(info);
      if (q.status === "pending") {
        const ok = document.createElement("button");
        ok.textContent = "Approve";
        ok.onclick = () => decideVerification(q.id, true);
        const no = document.createElement("button");
        no.className = "danger-btn";
        no.textContent = "Reject";
        no.onclick = () => decideVerification(q.id, false);
        rowEl.append(ok, no);
      }
      box.appendChild(rowEl);
    });
  } catch (e) { box.textContent = "Could not load applications."; }
}
async function decideVerification(id, approve) {
  try {
    await api("/admin/verifications/" + id + "/decide",
              { method: "POST", body: JSON.stringify({ approve }) });
    setStatus(approve ? "Application approved — blue tick granted."
                      : "Application rejected.");
    loadVerifications();
  } catch (e) { setStatus("Could not decide that application."); }
}
// --- Phase 24: full control --
// Comment moderation plus the member-detail power tools (points,
// verification, profile edit, full delete). Every action re-checks
// admin rights on the server; these buttons are only a front end.
async function loadAdminComments() {
  const box = $("admin-comments");
  box.innerHTML = "";
  try {
    const r = await api("/admin/comments");
    if (!r.comments.length) {
      box.innerHTML = '<p class="hint">No comments yet.</p>';
      return;
    }
    r.comments.forEach(cm => {
      const row = document.createElement("div");
      row.className = "card admin-row";
      row.appendChild(avatarEl(cm.author_name, cm.author_id,
                               false, cm.author_photo));
      const info = document.createElement("div");
      info.className = "admin-info";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = cm.text.length > 90
        ? cm.text.slice(0, 90) + "…" : cm.text;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = cm.author_name + " · post #" + cm.post_id +
        " · " + relTime(cm.created_at);
      info.append(t, s);
      const rm = document.createElement("button");
      rm.className = "danger-btn";
      rm.textContent = "Remove";
      rm.onclick = async () => {
        if (!confirm("Remove this comment?")) return;
        try {
          await api("/admin/comments/" + cm.id + "/remove",
                    { method: "POST" });
          loadAdminComments();
        } catch (e) { setStatus("Could not remove the comment."); }
      };
      row.append(info, rm);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load comments."; }
}
async function adjustPoints(tid, delta) {
  if (!delta) { setStatus("Enter a points amount first."); return; }
  try {
    const r = await api("/admin/users/" + tid + "/points",
      { method: "POST", body: JSON.stringify({ delta }) });
    setStatus("Points updated — balance is now " + r.points + " ⭐.");
    openUserDetail(tid);
  } catch (e) { setStatus("Could not adjust points."); }
}
async function toggleVerify(tid, verified) {
  try {
    await api("/admin/users/" + tid + "/verify",
      { method: "POST", body: JSON.stringify({ verified }) });
    setStatus(verified ? "Blue tick granted ✓." : "Blue tick removed.");
    openUserDetail(tid);
    refreshAdminMembers();
  } catch (e) { setStatus("Could not change verification."); }
}
async function saveMemberProfile(tid) {
  try {
    await api("/admin/users/" + tid + "/profile",
      { method: "POST",
        body: JSON.stringify({ first_name: $("pe-name").value,
                               bio: $("pe-bio").value }) });
    setStatus("Profile saved.");
    openUserDetail(tid);
    refreshAdminMembers();
  } catch (e) { setStatus("Could not save (name cannot be empty)."); }
}
async function deleteMember(tid, name) {
  if (!confirm("DELETE " + name + " completely?\n\nTheir posts, " +
      "comments, likes, points and the account itself will be gone. " +
      "This cannot be undone.")) return;
  try {
    await api("/admin/users/" + tid, { method: "DELETE" });
    setStatus(name + " has been deleted completely.");
    const box = $("admin-user-detail");
    box.hidden = true; box.innerHTML = "";
    refreshAdminMembers();
    loadDashboard(); loadAdminStats();
  } catch (e) { setStatus("Could not delete that member."); }
}
// --- Phase 120: Verify by Username --
// Control Panel section: the admin types a @username or a name,
function wireVbu() {
  const go = $("vbu-go");
  if (!go || go.dataset.wired) return;
  go.dataset.wired = "1";
  go.onclick = () => searchVbu();
  const q = $("vbu-q");
  if (q) q.addEventListener("keydown", e => {
    if (e.key === "Enter") searchVbu();
  });
}
const VBU_TIMEOUT_MS = 30000;
// Phase 259: duration options for a time-limited blue tick
// (owner-decided Dec 7). The key is what the server takes; the
// label is what the admin sees. Default 30 days.
const VBU_DURATIONS = [
  ["7d", "7 days"], ["15d", "15 days"], ["30d", "30 days"],
  ["2mo", "2 months"], ["3mo", "3 months"], ["6mo", "6 months"],
  ["1y", "1 year"], ["lifetime", "Lifetime"],
];
function vbuUntilText(u) {
  if (!u.is_verified) return "No blue tick";
  if (!u.verified_until) return "Blue tick ON · Lifetime";
  return "Blue tick ON · until " + new Date(u.verified_until)
    .toLocaleDateString("en-GB",
      { day: "numeric", month: "short", year: "numeric" });
}
function vbuCard(u) {
  const row = document.createElement("div");
  row.className = "card admin-row";
  row.appendChild(avatarEl(u.first_name, u.telegram_id,
                           false, u.photo_file_id));
  const info = document.createElement("div");
  info.className = "admin-info";
  const t = document.createElement("div");
  t.className = "admin-title";
  t.textContent = u.first_name + (u.is_verified ? " \u2713" : "");
  const s = document.createElement("div");
  s.className = "admin-sub";
  s.textContent = (u.username ? "@" + u.username + " \u00b7 " : "") +
    u.followers + " followers \u00b7 " + u.posts + " posts \u00b7 " +
    vbuUntilText(u);
  info.append(t, s);
  row.appendChild(info);
  const btn = document.createElement("button");
  if (u.is_verified) {
    btn.className = "danger-btn";
    btn.textContent = "Remove blue tick";
    btn.onclick = () => applyVbu("revoke", u);
  } else {
    const sel = document.createElement("select");
    sel.className = "vbu-duration";
    sel.setAttribute("aria-label", "Blue tick duration");
    VBU_DURATIONS.forEach(([v, label]) => {
      const o = document.createElement("option");
      o.value = v; o.textContent = label;
      if (v === "30d") o.selected = true;
      sel.appendChild(o);
    });
    row.appendChild(sel);
    btn.textContent = "Give blue tick";
    btn.onclick = () => applyVbu("grant", u, sel.value);
  }
  row.appendChild(btn);
  return row;
}
async function searchVbu(keepStatus) {
  const q = $("vbu-q"), box = $("vbu-result"), st = $("vbu-status");
  if (!q || !box) return;
  const name = (q.value || "").trim();
  if (!name) {
    if (st) st.textContent = "Type a name or @username first.";
    return;
  }
  box.innerHTML = "";
  if (st && !keepStatus) st.textContent = "Searching\u2026";
  let data;
  try {
    data = await api("/admin/users/search?q=" +
                     encodeURIComponent(name.replace(/^@/, "")),
                     { timeoutMs: VBU_TIMEOUT_MS });
  } catch (e) {
    if (e && e.name === "AbortError") {
      if (st && !keepStatus) st.textContent = "Server is waking up — try again.";
    } else {
      if (st && !keepStatus) st.textContent = "Could not search — try again.";
    }
    return;
  }
  const users = (data && data.users) || [];
  if (!users.length) {
    if (st && !keepStatus) st.textContent = "";
    box.innerHTML = '<p class="hint">No member with that username or name — '
      + "check the spelling and try again.</p>";
    return;
  }
  if (st && !keepStatus) st.textContent = "";
  users.forEach(u => box.appendChild(vbuCard(u)));
}
async function applyVbu(action, u, duration) {
  const st = $("vbu-status");
  if (!u) return;
  // Phase 259: the duration travels with a grant; a revoke
  // ignores it. The label in the confirm is what the admin
  // picked, so a mistap is visible before it lands.
  const durLabel = (VBU_DURATIONS.find(d => d[0] === duration) || [])[1]
    || "30 days";
  if (!confirm(action === "grant"
      ? "Give the blue tick to @" + u.username + " for " + durLabel + "?"
      : "Remove the blue tick from @" + u.username + "?")) return;
  try {
    const body = { username: u.username, action };
    if (action === "grant") body.duration = duration || "30d";
    const r = await api("/admin/verify-by-username", { method: "POST",
      body: JSON.stringify(body) });
    if (st) st.textContent = r.changed
      ? (r.is_verified ? "Blue tick granted for " + durLabel + " \u2713."
                       : "Blue tick removed.")
      : "Already " + (r.is_verified ? "verified." : "not verified.");
    searchVbu(true);
  } catch (e) { if (st) st.textContent = "Could not change verification."; }
}
function renderAdminPostRows(box, posts) {
  box.innerHTML = "";
  if (!posts.length) {
    box.innerHTML = '<p class="hint">No posts yet.</p>';
    return;
  }
  posts.forEach(p => {
    const row = document.createElement("div");
    row.className = "card admin-row";
    const info = document.createElement("div");
    info.className = "admin-info";
    const t = document.createElement("div");
    t.className = "admin-title";
    t.textContent = "#" + p.id + " · " + p.author_name;
    const s = document.createElement("div");
    s.className = "admin-sub";
    s.textContent = (p.caption || "(no caption)") +
      (p.is_deleted ? " · REMOVED" : "");
    info.append(t, s);
    row.appendChild(info);
    if (!p.is_deleted) {
      const btn = document.createElement("button");
      btn.className = "danger-btn"; btn.textContent = "Remove";
      btn.onclick = async () => {
        if (!confirm("Remove post #" + p.id + "?")) return;
        await api("/admin/posts/" + p.id + "/remove", { method: "POST" });
        refreshAdminPosts(); loadAdminStats();
      };
      row.appendChild(btn);
    }
    box.appendChild(row);
  });
}
async function loadAdminPosts() {
  const box = $("admin-posts");
  if (!box) return;
  try {
    const r = await api("/admin/posts?limit=30");
    renderAdminPostRows(box, r.posts || []);
  } catch (e) { box.textContent = "Could not load posts."; }
}
function refreshAdminPosts() {
  const q = $("admin-content-q");
  if (q && q.value.trim()) searchAdminContent();
  else loadAdminPosts();
}
async function searchAdminContent() {
  const box = $("admin-posts");
  const qEl = $("admin-content-q"), st = $("admin-content-status");
  if (!box || !qEl) return;
  const q = qEl.value.trim();
  if (!q) { if (st) st.textContent = "Type something to search."; return; }
  box.innerHTML = "";
  try {
    const r = await api("/admin/content/search?q=" +
      encodeURIComponent(q) + "&limit=30");
    renderAdminPostRows(box, r.posts || []);
    if (st) st.textContent = (r.total || 0) + " match" +
      ((r.total || 0) === 1 ? "" : "es") + " for \u201c" + q + "\u201d.";
  } catch (e) { box.textContent = "Could not search content."; }
}
// --- Phase 142: banned words ---
// Admin-managed word list. Posts and comments carrying a banned
// word are refused server-side (case-insensitive substring);
// DMs are private and are not checked.
async function loadBannedWords() {
  const box = $("admin-banned-words");
  if (!box) return;
  box.innerHTML = "";
  try {
    const r = await api("/admin/banned-words");
    if (!r.words.length) {
      box.innerHTML = '<p class="hint">No banned words yet.</p>';
      return;
    }
    r.words.forEach(w => {
      const row = document.createElement("div");
      row.className = "audit-row";
      const t = document.createElement("div");
      t.className = "admin-title";
      t.textContent = w.word;
      const s = document.createElement("div");
      s.className = "admin-sub";
      s.textContent = "banned " + relTime(w.created_at);
      row.append(t, s);
      const btn = document.createElement("button");
      btn.className = "danger-btn"; btn.textContent = "Remove";
      btn.onclick = async () => {
        if (!confirm("Unban the word \u201c" + w.word + "\u201d?")) return;
        await api("/admin/banned-words/" + w.id, { method: "DELETE" });
        loadBannedWords();
      };
      row.appendChild(btn);
      box.appendChild(row);
    });
  } catch (e) { box.textContent = "Could not load banned words."; }
}
async function addBannedWord() {
  const el = $("bw-word"), st = $("bw-status");
  if (!el) return;
  const word = el.value.trim();
  if (!word) { if (st) st.textContent = "Type a word first."; return; }
  try {
    await api("/admin/banned-words", { method: "POST",
      body: JSON.stringify({ word }) });
    el.value = "";
    if (st) st.textContent = "\u201c" + word.toLowerCase() + "\u201d is now banned.";
    loadBannedWords();
  } catch (e) {
    if (st) st.textContent = "Could not ban that word (already banned?).";
  }
}
$("admin-user-go").onclick = () => refreshAdminMembers();
$("admin-user-q").addEventListener("keydown", e => {
  if (e.key === "Enter") refreshAdminMembers();
});
$("admin-user-q").addEventListener("input", e => {
  if (!e.target.value.trim()) refreshAdminMembers();
});
$("admin-browse-sort").onchange = e => {
  adminBrowse.sort = e.target.value;
  loadAdminBrowse(true);
};
document.querySelectorAll("#admin-browse-chips .ph-chip").forEach(ch => {
  ch.onclick = () => {
    document.querySelectorAll("#admin-browse-chips .ph-chip")
      .forEach(c => c.classList.remove("active"));
    ch.classList.add("active");
    adminBrowse.filter = ch.dataset.filter;
    loadAdminBrowse(true);
  };
});
$("admin-browse-more").onclick = () => loadAdminBrowse(false);
$("earn-rate-save").onclick = async () => {
  const v = parseFloat($("earn-rate-in").value);
  if (isNaN(v) || v < 0) { setStatus("Enter a valid rate."); return; }
  try {
    await api("/admin/earnings/rate", { method: "POST",
      body: JSON.stringify({ rate_per_1000: v }) });
    setStatus("Earnings rate saved.");
    loadEarnings();
  } catch (e) { setStatus("Could not save the rate."); }
};
$("admin-bc-send").onclick = async () => {
  const text = $("admin-bc-text").value.trim();
  if (!text) return;
  const target = ($("admin-bc-target") || {}).value || "all";
  const label = BC_TARGET_LABELS[target] || "Everyone";
  if (!confirm("Send this announcement to " + label +
               " via the bot?")) return;
  $("admin-bc-send").disabled = true;
  try {
    const r = await api("/admin/broadcast",
      { method: "POST", body: JSON.stringify({ text, target }) });
    $("admin-bc-result").textContent =
      "Delivered " + r.sent + " of " + r.recipients + " members.";
    $("admin-bc-text").value = "";
    loadBroadcasts();
  } catch (e) { $("admin-bc-result").textContent = "Broadcast failed."; }
  $("admin-bc-send").disabled = false;
};
$("ann-save").onclick = async () => {
  const body = {
    title: $("ann-title").value.trim(),
    message: $("ann-message").value.trim(),
    action_label: $("ann-action-label").value.trim(),
    action_target: $("ann-action-target").value,
    show_days: parseInt($("ann-days").value, 10) || 0,
    is_active: $("ann-active").checked,
  };
  if (!body.title || !body.message) {
    $("ann-status").textContent = "Title and message are needed.";
    return;
  }
  if (body.show_days < 1 || body.show_days > 365) {
    $("ann-status").textContent = "Show for 1 to 365 days.";
    return;
  }
  $("ann-save").disabled = true;
  try {
    await api("/admin/announcements" +
      (annEditId ? "/" + annEditId : ""),
      { method: "POST", body: JSON.stringify(body) });
    setStatus(annEditId ? "Announcement updated."
                        : "Announcement published.");
    annFillForm(null);
    loadAnnouncements();
  } catch (e) {
    $("ann-status").textContent =
      "Could not save the announcement.";
  }
  $("ann-save").disabled = false;
};
$("ann-cancel").onclick = () => annFillForm(null);
// --- ads --
// Phase 298 (owner, Dec 14): AdsGram ad removed from the Videos page.
let adController = null;
// Phase 113 (owner): the ad task's explicit "Watch ad" button. Unlike
// the once-per-session auto ad above, this is user-initiated, so it
// shows on demand; a completed show reports /ads/shown (awaited, so
// the task list refreshes only after the report lands) and that is
// the progress the task counts. No fill means no report, no points.
async function showTaskAd(btn) {
  if (!adController) {
    setStatus("Ads are not available right now.");
    return;
  }
  btn.disabled = true;
  btn.textContent = "Loading ad…";
  try {
    const p = adController.show();
    if (p && p.then) {
      await p;
      await api("/ads/shown", { method: "POST" }).catch(() => {});
      setStatus("Ad finished — you can claim the task now.");
    } else {
      setStatus("No ad available right now — try again later.");
    }
  } catch (e) {
    setStatus("No ad available right now — try again later.");
  }
  loadTasks();
}
// --- Phase 36: messages + stories --
// Owner: a Facebook-style messenger in the top corner (💬 in the
// hero) — stories strip on top, conversation list, chat threads,
// and a start-a-chat list of the people you follow.
// Phase 41: while the sidebar is collapsed to its small pill,
// one pink dot on the logo stands in for both unread badges.
let gbBellCount = 0;
let gbMsgCount = 0;
function paintGbDot() {
  const d = $("gb-dot");
  if (d) d.hidden = !(gbBellCount > 0 || gbMsgCount > 0);
}
function paintMsgBadge(count) {
  const label = count > 99 ? "99+" : String(count || "");
  const b = $("msg-badge");
  if (b) { b.hidden = !count; b.textContent = label; }
  const d = $("gb-msg-badge");
  if (d) { d.hidden = !count; d.textContent = label; }
  gbMsgCount = count || 0;
  paintGbDot();
}
async function refreshMsgBadge() {
  try {
    const r = await api("/messages/unread");
    paintMsgBadge(r.count);
  } catch (e) { /* badge just stays as-is */ }
}
$("hero-msg").onclick = () => showView("messages");
function loadMessages() {
  // Phase 254: fresh list state on every open — filter back to All,
  // search cleared, the People sheet closed.
  msgFilter = "all";
  msgQuery = "";
  const q = $("msg-search");
  if (q) q.value = "";
  document.querySelectorAll("#msg-filters .msg-pill").forEach(p =>
    p.classList.toggle("msg-pill-on", p.dataset.filter === "all"));
  const sheet = $("msg-people-sheet");
  if (sheet) sheet.hidden = true;
  loadStories();
  loadConversations();
  loadPeople();
  wireMsgList();
  loadMsgCover();
}
function personRow(u, subText, onClick) {
  const row = document.createElement("div");
  row.className = "card conv-row";
  row.appendChild(avatarEl(u.first_name, u.telegram_id, false,
                           u.photo_file_id));
  const info = document.createElement("div");
  info.className = "admin-info";
  const nm = document.createElement("div");
  nm.className = "conv-name vname";
  const nmText = document.createElement("span");
  nmText.className = "vname-text";
  nmText.textContent = u.first_name;
  nm.appendChild(nmText);
  if (u.verified) nm.appendChild(verifiedBadge());
  const pv = document.createElement("div");
  pv.className = "admin-sub conv-prev";
  pv.textContent = subText || "";
  info.append(nm, pv);
  row.appendChild(info);
  row.style.cursor = "pointer";
  row.onclick = onClick;
  fitVerifiedNamesSoon(row);
  return row;
}
async function loadConversations() {
  const box = $("conv-list");
  box.innerHTML = "";
  try {
    const r = await api("/messages");
    msgConvs = r.conversations || [];
    updateMsgUnread();
    renderConversations();
  } catch (e) { box.textContent = "Could not load chats."; }
}
// --- Phase 254: Messages list redesign --
// The list follows the owner's Dec 6 screenshot (big header + unread
// subtitle, search pill, All/Unread pills, chat rows) in Nexora's own
// cream + sky-blue theme — no dark background, no green badge, no
// Meta AI. Row building still goes through personRow(); the thread
// view (#view-chat) and the DMs backend are untouched.
let msgConvs = [];
let msgFilter = "all";
let msgQuery = "";
function wireMsgList() {
  const q = $("msg-search");
  if (q && !q.dataset.wired) {
    q.dataset.wired = "1";
    q.addEventListener("input", () => {
      msgQuery = q.value.trim().toLowerCase();
      renderConversations();
    });
  }
  const pills = document.querySelectorAll("#msg-filters .msg-pill");
  pills.forEach(p => {
    if (p.dataset.wired) return;
    p.dataset.wired = "1";
    p.onclick = () => {
      msgFilter = p.dataset.filter;
      pills.forEach(x => x.classList.toggle("msg-pill-on", x === p));
      renderConversations();
    };
  });
  const nb = $("msg-new");
  if (nb && !nb.dataset.wired) {
    nb.dataset.wired = "1";
    nb.onclick = () => {
      const s = $("msg-people-sheet");
      if (s) { s.hidden = false; s.scrollIntoView(); }
    };
  }
  const cb = $("msg-people-close");
  if (cb && !cb.dataset.wired) {
    cb.dataset.wired = "1";
    cb.onclick = () => {
      const s = $("msg-people-sheet");
      if (s) s.hidden = true;
    };
  }
}
// Phase 254: the hero shows the viewer's own cover photo when set;
// otherwise it stays a plain theme surface. /auth carries no
// cover_file_id, so the own profile is fetched (fails silently).
async function loadMsgCover() {
  const hero = $("msg-hero");
  if (!hero || !me) return;
  try {
    const u = await api("/users/" + me.telegram_id);
    let im = hero.querySelector("img.msg-hero-img");
    if (u.cover_file_id) {
      if (!im) {
        im = document.createElement("img");
        im.className = "msg-hero-img";
        im.alt = "";
        hero.prepend(im);
      }
      im.src = mediaUrl(u.cover_file_id);
      hero.classList.add("msg-hero-photo");
    } else if (im) {
      im.remove();
      hero.classList.remove("msg-hero-photo");
    }
  } catch (e) { /* plain theme surface on failure */ }
}
function updateMsgUnread() {
  const unread = msgConvs.filter(cv => cv.unread);
  const total = unread.reduce((n, cv) => n + (cv.unread || 0), 0);
  const sub = $("msg-unread-sub");
  if (sub) {
    if (!total) { sub.hidden = true; sub.textContent = ""; }
    else {
      sub.hidden = false;
      sub.textContent = total === 1
        ? "1 unread from " + unread[0].user.first_name
        : total + " unread messages";
    }
  }
  const cnt = $("msg-unread-count");
  if (cnt) {
    cnt.hidden = !unread.length;
    cnt.textContent = unread.length;
  }
}
function renderConversations() {
  const box = $("conv-list");
  if (!box) return;
  box.innerHTML = "";
  const q = msgQuery;
  const list = msgConvs.filter(cv => {
    if (msgFilter === "unread" && !cv.unread) return false;
    if (!q) return true;
    const name = (cv.user.first_name || "").toLowerCase();
    const un = (cv.user.username || "").toLowerCase();
    const last = ((cv.last && cv.last.text) || "").toLowerCase();
    return name.includes(q) || un.includes(q) || last.includes(q);
  });
  $("conv-empty").hidden = msgConvs.length > 0;
  const nomatch = $("conv-nomatch");
  if (nomatch) nomatch.hidden = !(msgConvs.length > 0 && !list.length);
  list.forEach(cv => {
    const row = personRow(cv.user,
      (cv.last.mine ? "You: " : "") +
        (cv.last.text ||
          (cv.last.media_type === "voice" ? "Voice message"
            : cv.last.media_file_id ? "Photo" : "")),
      () => openChat(cv.user.telegram_id));
    const right = document.createElement("div");
    right.className = "conv-right";
    const tm = document.createElement("div");
    tm.className = "admin-sub";
    tm.textContent = relTime(cv.last.created_at);
    right.appendChild(tm);
    if (cv.unread) {
      const pill = document.createElement("span");
      pill.className = "conv-unread";
      pill.textContent = cv.unread;
      right.appendChild(pill);
    }
    row.appendChild(right);
    box.appendChild(row);
  });
}
async function loadPeople() {
  const box = $("people-list");
  box.innerHTML = "";
  try {
    const r = await api("/me/following");
    const people = r.users.filter(u =>
      !me || u.telegram_id !== me.telegram_id);
    $("people-empty").hidden = people.length > 0;
    people.forEach(u => box.appendChild(personRow(u,
      u.username ? "@" + u.username : "Tap to chat",
      () => openChat(u.telegram_id))));
  } catch (e) { /* the section just stays empty */ }
}
// --- chat thread --
let chatWith = null;
// Phase 183 (audit L12): the oldest id on the loaded thread
// page, or null when the whole history is loaded.
let threadCursor = null;
let voicePlaying = null; // Phase 173: the audio now playing
let chatTimer = null;
let chatLastId = 0; // Phase 315: delta-poll cursor
function stopChatPoll() {
  if (chatTimer) { clearInterval(chatTimer); chatTimer = null; }
}
async function openChat(uid) {
  chatWith = uid;
  showView("chat");
  $("chat-thread").innerHTML = "";
  await loadThread(true);
  stopChatPoll();
  chatTimer = setInterval(() => {
    // Phase 315: delta poll, and never while hidden/playing.
    if (chatWith === uid && !voicePlaying && !document.hidden)
      pollThread();
  }, 8000);
}
// Phase 183 (audit L12): one chat bubble, shared by the
// thread load and the older-pages load below.
function buildChatBubble(m) {
      const b = document.createElement("div");
      b.className = "bubble " + (m.mine ? "mine" : "theirs");
      b.dataset.mid = m.id; // Phase 315: delta updates find it
      if (m.media_file_id && m.media_type === "voice") {
        b.appendChild(voiceBubble(m));
      } else if (m.media_file_id) {
        const img = document.createElement("img");
        img.className = "bubble-photo";
        img.src = mediaUrl(m.media_file_id, {thumb: true});
        img.alt = "Photo";
        img.onclick = e => { e.stopPropagation();
          openPhotoViewer(m.media_file_id, "Photo"); };
        b.appendChild(img);
      }
      // Phase 139: a story reply carries its story preview —
      // tap it to open the story while it is still live.
      if (m.story) {
        const chip = document.createElement("div");
        chip.className = "story-reply-chip";
        if (m.story.live && m.story.media_file_id) {
          const th = document.createElement("img");
          th.className = "story-reply-thumb";
          th.src = mediaUrl(m.story.media_file_id, {thumb: true});
          th.alt = "Story";
          chip.appendChild(th);
        }
        const lb = document.createElement("span");
        lb.textContent = m.story.live
          ? "Replied to " + (m.mine ? (m.story.author || "their") +
                             "’s story" : "your story")
          : "Replied to a story (expired)";
        chip.appendChild(lb);
        chip.onclick = e => {
          e.stopPropagation();
          if (m.story.live) openStoryById(m.story.id);
          else setStatus("That story has expired.");
        };
        b.appendChild(chip);
      }
      if (m.text) b.appendChild(document.createTextNode(m.text));
      // Phase 138: reactions under the bubble (tappable chips) +
      // a tap-to-open emoji picker. The 8 s poll rebuilds the
      // thread, so an open picker closes on the next refresh.
      const counts = m.reactions || {};
      if (Object.keys(counts).length) {
        const rx = document.createElement("div");
        rx.className = "bubble-reactions";
        Object.keys(counts).forEach(em => {
          if (!counts[em]) return;
          const chip = document.createElement("button");
          chip.className = "react-chip" +
            (m.my_reaction === em ? " mine" : "");
          chip.textContent = em + " " + counts[em];
          chip.onclick = e => { e.stopPropagation();
            reactToMessage(m.id, em); };
          rx.appendChild(chip);
        });
        b.appendChild(rx);
      }
      const pk = document.createElement("div");
      pk.className = "react-picker";
      pk.hidden = true;
      DM_REACTIONS.forEach(em => {
        const eb = document.createElement("button");
        eb.textContent = em;
        eb.onclick = e => { e.stopPropagation();
          reactToMessage(m.id, em); };
        pk.appendChild(eb);
      });
      b.appendChild(pk);
      b.onclick = () => { pk.hidden = !pk.hidden; };
      const t = document.createElement("div");
      t.className = "bubble-time";
      t.textContent = relTime(m.created_at) +
        (m.mine && m.read ? " · seen" : "");
      b.appendChild(t);
      return b;
}
async function loadThread(scroll) {
  if (!chatWith) return;
  try {
    const r = await api("/messages/" + chatWith);
    // Phase 183 (audit L12): the thread is cursor-paged —
    // next_cursor is the oldest id on this page, or null
    // when this is the whole history.
    threadCursor = r.next_cursor || null;
    const ct = $("chat-title");
    ct.classList.add("vname");
    ct.innerHTML = "";
    const ctText = document.createElement("span");
    ctText.className = "vname-text";
    ctText.textContent = r.user.first_name;
    ct.appendChild(ctText);
    if (r.user.verified) ct.appendChild(verifiedBadge());
    fitVerifiedNames(ct);
    const av = $("chat-avatar");
    av.innerHTML = "";
    av.appendChild(avatarEl(r.user.first_name, r.user.telegram_id,
                            false, r.user.photo_file_id));
    const box = $("chat-thread");
    box.innerHTML = "";
    if (threadCursor) {
      const older = document.createElement("button");
      older.className = "btn";
      older.id = "chat-load-older";
      older.textContent = "↑ Load older messages";
      older.onclick = () => loadOlderThread();
      box.appendChild(older);
    }
    $("chat-empty").hidden = r.messages.length > 0;
    r.messages.forEach(m => box.appendChild(buildChatBubble(m)));
    chatLastId = r.messages.length
      ? r.messages[r.messages.length - 1].id : 0;
    refreshMsgBadge();
    if (scroll) {
      const sc = $("app-scroll");
      if (sc) sc.scrollTop = sc.scrollHeight;
    }
  } catch (e) { setStatus("Could not load the chat."); }
}
// Phase 315 (audit perf): delta poll — append only new bubbles
// and patch reactions/seen on the tail in place; no 200-bubble
// refetch/rebuild every 8 s. Falls back to a full load if the
// cursor is unknown.
async function pollThread() {
  if (!chatWith) return;
  if (!chatLastId) return loadThread(false);
  const uid = chatWith;
  try {
    const r = await api("/messages/" + uid +
      "?after_id=" + chatLastId);
    if (chatWith !== uid) return;
    const box = $("chat-thread");
    (r.messages || []).forEach(m => {
      if (!box.querySelector('[data-mid="' + m.id + '"]'))
        box.appendChild(buildChatBubble(m));
      if (m.id > chatLastId) chatLastId = m.id;
    });
    if ((r.messages || []).length) {
      $("chat-empty").hidden = true;
      const sc = $("app-scroll");
      if (sc && sc.scrollHeight - sc.scrollTop -
          sc.clientHeight < 240)
        sc.scrollTop = sc.scrollHeight;
      refreshMsgBadge();
    }
    (r.updates || []).forEach(u => {
      const b = box.querySelector('[data-mid="' + u.id + '"]');
      if (!b) return;
      const t = b.querySelector(".bubble-time");
      if (t) t.textContent = relTime(u.created_at) +
        (u.mine && u.read ? " \u00b7 seen" : "");
      let rx = b.querySelector(".bubble-reactions");
      const counts = u.reactions || {};
      if (!Object.keys(counts).length) {
        if (rx) rx.remove();
        return;
      }
      if (!rx) {
        rx = document.createElement("div");
        rx.className = "bubble-reactions";
        b.insertBefore(rx, b.querySelector(".react-picker"));
      }
      rx.innerHTML = "";
      Object.keys(counts).forEach(em => {
        if (!counts[em]) return;
        const chip = document.createElement("button");
        chip.className = "react-chip" +
          (u.my_reaction === em ? " mine" : "");
        chip.textContent = em + " " + counts[em];
        chip.onclick = e => { e.stopPropagation();
          reactToMessage(u.id, em); };
        rx.appendChild(chip);
      });
    });
  } catch (e) { /* next poll retries; thread stays as-is */ }
}
// Phase 183 (audit L12): load the next older page (before_id
// = the oldest id on screen) and prepend it, keeping the
// scroll position so the view does not jump.
async function loadOlderThread() {
  if (!chatWith || !threadCursor) return;
  const btn = $("chat-load-older");
  if (btn) btn.disabled = true;
  try {
    const r = await api("/messages/" + chatWith +
      "?before_id=" + threadCursor);
    threadCursor = r.next_cursor || null;
    const box = $("chat-thread");
    const sc = $("app-scroll");
    const oldH = sc ? sc.scrollHeight : 0;
    const frag = document.createDocumentFragment();
    (r.messages || []).forEach(m => frag.appendChild(buildChatBubble(m)));
    if (btn) {
      if (threadCursor) {
        btn.disabled = false;
        box.insertBefore(frag, btn.nextSibling);
      } else {
        btn.remove();
        box.insertBefore(frag, box.firstChild);
      }
    } else {
      box.insertBefore(frag, box.firstChild);
    }
    if (sc) sc.scrollTop += sc.scrollHeight - oldH;
  } catch (e) {
    if (btn) btn.disabled = false;
    setStatus("Could not load older messages.");
  }
}
let chatSending = false;
async function sendChat() {
  const inp = $("chat-input");
  const text = inp.value.trim();
  // Phase 183 (audit L10): a send already in flight ignores
  // a second tap/Enter, and every attempt carries its own
  // X-Upload-Id — a retry of the same attempt replays the
  // first message instead of double-posting.
  if (!text || !chatWith || chatSending) return;
  chatSending = true;
  inp.value = "";
  try {
    await api("/messages/" + chatWith,
      { method: "POST",
        headers: { "X-Upload-Id": newUploadId() },
        body: JSON.stringify({ text }) });
    loadThread(true);
  } catch (e) {
    inp.value = text;
    setStatus("Message could not be sent.");
  } finally {
    chatSending = false;
  }
}
$("chat-send").onclick = sendChat;
$("chat-input").addEventListener("keydown", e => {
  if (e.key === "Enter") sendChat();
});
// Phase 138: DM photos + message reactions.
const DM_REACTIONS = ["❤️", "👍", "😂", "😮", "😢", "🔥"];
async function reactToMessage(mid, emoji) {
  try {
    await api("/dm/messages/" + mid + "/react",
      { method: "POST", body: JSON.stringify({ emoji }) });
    loadThread(false);
  } catch (e) { setStatus("Reaction failed."); }
}
$("chat-photo").onclick = () => $("chat-file").click();
$("chat-file").addEventListener("change", async () => {
  const f = $("chat-file").files[0];
  $("chat-file").value = "";
  if (!f || !chatWith) return;
  const caption = $("chat-input").value.trim();
  const form = new FormData();
  form.append("file", await shrinkForUpload(f));
  if (caption) form.append("text", caption);
  const upId = newUploadId();
  const attempt = async () => {
    setStatus("Sending photo…");
    await apiFormProgress("/messages/" + chatWith + "/upload", form,
      pct => { setStatus(pct === null ? "Sending photo… finishing"
        : "Sending photo… " + pct + "%"); }, upId);
    $("chat-input").value = "";
    setStatus("");
    loadThread(true);
  };
  try { await attempt(); }
  catch (e) { showUploadError($("status"), e, attempt, "Photo could not be sent."); }
});
// Phase 173/351: DM voice — MediaRecorder, preview before send.
function fmtDur(sec) {
  sec = Math.max(0, Math.round(sec || 0));
  return Math.floor(sec / 60) + ":" +
    String(sec % 60).padStart(2, "0");
}
function voiceBubble(m) {
  const wrap = document.createElement("div");
  wrap.className = "bubble-voice";
  const btn = document.createElement("button");
  btn.className = "voice-play";
  btn.type = "button";
  btn.textContent = "▶";
  btn.title = "Play voice message";
  const audio = document.createElement("audio");
  audio.src = mediaUrl(m.media_file_id);
  audio.preload = "metadata";
  const track = document.createElement("div");
  track.className = "voice-track";
  const fill = document.createElement("div");
  fill.className = "voice-fill";
  track.appendChild(fill);
  const dur = document.createElement("span");
  dur.className = "voice-dur";
  dur.textContent = fmtDur(m.media_duration);
  btn.onclick = e => {
    e.stopPropagation();
    if (audio.paused) {
      document.querySelectorAll("#chat-thread audio").forEach(a => {
        if (a !== audio) a.pause();
      });
      audio.play().catch(() =>
        setStatus("Could not play this voice message."));
    } else audio.pause();
  };
  audio.addEventListener("play", () => {
    btn.textContent = "⏸"; voicePlaying = audio;
  });
  audio.addEventListener("pause", () => {
    btn.textContent = "▶";
    if (voicePlaying === audio) voicePlaying = null;
  });
  audio.addEventListener("ended", () => {
    btn.textContent = "▶"; voicePlaying = null;
  });
  audio.addEventListener("timeupdate", () => {
    if (audio.duration)
      fill.style.width =
        (audio.currentTime / audio.duration * 100) + "%";
  });
  audio.addEventListener("loadedmetadata", () => {
    if (audio.duration && !m.media_duration)
      dur.textContent = fmtDur(audio.duration);
  });
  wrap.append(btn, track, dur);
  return wrap;
}
let voiceRec = null;
let voiceRecTimer = null;
function setVoiceRecUI(on, secs) {
  const btn = $("chat-mic");
  if (!btn) return;
  btn.classList.toggle("recording", !!on);
  btn.innerHTML = icon("mic");
  if (on) setStatus("● Recording " + fmtDur(secs) +
    " — tap the mic button again to stop (max 2:00).");
}
async function toggleVoiceRec() {
  if (voiceRec) { stopVoiceRec(); return; }
  if (!chatWith) return;
  if (!navigator.mediaDevices || !window.MediaRecorder) {
    setStatus("Voice recording isn't available on this device — " +
      "type your message instead.");
    return;
  }
  let stream;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (e) {
    setStatus("Microphone access was denied — allow it to record " +
      "voice messages.");
    return;
  }
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4",
    "audio/ogg"].find(t => {
      try { return MediaRecorder.isTypeSupported(t); }
      catch (e) { return false; }
    }) || "";
  let rec;
  try {
    rec = mime ? new MediaRecorder(stream, { mimeType: mime })
      : new MediaRecorder(stream);
  } catch (e) {
    stream.getTracks().forEach(t => t.stop());
    setStatus("Voice recording isn't available on this device — " +
      "type your message instead.");
    return;
  }
  const chunks = [];
  const startedAt = Date.now();
  rec.ondataavailable = e => {
    if (e.data && e.data.size) chunks.push(e.data);
  };
  rec.onstop = () => {
    stream.getTracks().forEach(t => t.stop());
    clearInterval(voiceRecTimer);
    voiceRec = null;
    setVoiceRecUI(false, 0);
    setStatus("");
    const secs = Math.round((Date.now() - startedAt) / 1000);
    if (!chunks.length || secs < 1) {
      setStatus("That recording was too short.");
      return;
    }
    previewVoice351(chunks, rec.mimeType || mime, Math.min(secs, 120));
  };
  rec.start(250);
  voiceRec = { rec, chunks, startedAt };
  setVoiceRecUI(true, 0);
  voiceRecTimer = setInterval(() => {
    const secs = Math.floor((Date.now() - startedAt) / 1000);
    setVoiceRecUI(true, secs);
    if (secs >= 120) stopVoiceRec();
  }, 1000);
}
async function previewVoice351(chunks, mime, secs) { // 351
  if (await loadVendor("voice.js?v=357") && window.nxVoice351)
    window.nxVoice351.preview(chunks, mime, secs);
  else sendVoiceNote(chunks, mime, secs);
}
function stopVoiceRec() {
  if (voiceRec && voiceRec.rec.state !== "inactive")
    voiceRec.rec.stop();
}
async function sendVoiceNote(chunks, mime, secs) {
  if (!chatWith) return;
  const ext = mime.includes("ogg") ? "ogg"
    : mime.includes("mp4") ? "m4a" : "webm";
  const file = new Blob(chunks, { type: mime || "audio/webm" });
  const form = new FormData();
  form.append("file", file, "voice." + ext);
  form.append("duration", String(secs));
  const upId = newUploadId();
  const attempt = async () => {
    setStatus("Sending voice message…");
    await apiFormProgress("/messages/" + chatWith + "/upload-voice", form,
      pct => { setStatus(pct === null ? "Sending voice message… finishing"
        : "Sending voice message… " + pct + "%"); }, upId);
    setStatus("");
    loadThread(true);
  };
  try { await attempt(); }
  catch (e) { showUploadError($("status"), e, attempt, "Voice message could not be sent."); }
}
$("chat-mic").onclick = toggleVoiceRec;
$("chat-back").onclick = () => showView("messages");
// --- stories --
let storyGroups = [];
let storyPos = null;
let storyTimer = null;
let ownStoryGroup = null;
let hlMode = false;  // Phase 172: replaying a highlight
async function loadStories() {
  const strip = $("stories-strip");
  strip.innerHTML = "";
  ownStoryGroup = null;
  // Your own circle is always first (Facebook-style): tap it to
  // view your story, tap the + to add one.
  const own = document.createElement("div");
  own.className = "story-item";
  const oWrap = document.createElement("div");
  oWrap.className = "story-ring own-ring";
  if (me) oWrap.appendChild(avatarEl(me.first_name, me.telegram_id,
                                     true, me.photo_file_id));
  const plus = document.createElement("span");
  plus.className = "story-plus";
  plus.textContent = "+";
  plus.onclick = e => { e.stopPropagation(); $("story-file").click(); };
  oWrap.appendChild(plus);
  const oLabel = document.createElement("div");
  oLabel.className = "story-label";
  oLabel.textContent = "Your story";
  own.append(oWrap, oLabel);
  own.onclick = () => {
    if (ownStoryGroup) {
      const gi = storyGroups.indexOf(ownStoryGroup);
      if (gi >= 0) openStory(gi, 0);
    } else {
      $("story-file").click();
    }
  };
  strip.appendChild(own);
  try {
    const r = await api("/stories");
    storyGroups = r.groups;
    storyGroups.forEach((g, gi) => {
      if (me && g.author.telegram_id === me.telegram_id) {
        ownStoryGroup = g;
        return;
      }
      const item = document.createElement("div");
      item.className = "story-item";
      const ring = document.createElement("div");
      ring.className = "story-ring" + (g.has_unviewed ? " unviewed" : "");
      ring.appendChild(avatarEl(g.author.first_name,
                                g.author.telegram_id, true,
                                g.author.photo_file_id));
      const label = document.createElement("div");
      label.className = "story-label";
      label.textContent = g.author.first_name.split(" ")[0];
      item.append(ring, label);
      item.onclick = () => openStory(gi, 0);
      strip.appendChild(item);
    });
  } catch (e) { /* strip keeps just your own circle */ }
}
$("story-file").addEventListener("change", async () => {
  const f = $("story-file").files[0];
  $("story-file").value = "";
  if (!f) return;
  const form = new FormData();
  form.append("file", await shrinkForUpload(f));
  // Phase 204: a story upload carries its own upload id now
  // (was null) — a network-level retry replays the first
  // attempt instead of posting the story twice.
  const upId = newUploadId();
  const attempt = async () => {
    setStatus("Posting your story…");
    await apiFormProgress("/stories/upload", form, pct => {
      setStatus(pct === null ? "Posting your story… finishing"
                             : "Posting your story… " + pct + "%");
    }, upId);
    setStatus("Story posted — it stays up for 24 hours.");
    loadStories();
  };
  try { await attempt(); }
  catch (e) { showUploadError($("status"), e, attempt, "Story upload failed."); }
});
function stopStoryTimer() {
  if (storyTimer) { clearTimeout(storyTimer); storyTimer = null; }
}
function openStory(gi, si) {
  storyPos = { g: gi, s: si || 0 };
  $("story-wrap").hidden = false;
  paintStory();
}
function paintStory() {
  stopStoryTimer();
  const g = storyGroups[storyPos.g];
  if (!g) { closeStory(); return; }
  const s = g.stories[storyPos.s];
  if (!s) { nextStory(); return; }
  $("story-img").src = mediaUrl(s.media_file_id);
  const sa = $("story-author");
  sa.classList.add("vname");
  sa.innerHTML = "";
  const saText = document.createElement("span");
  saText.className = "vname-text";
  saText.textContent = g.author.first_name;
  sa.appendChild(saText);
  if (g.author.verified) sa.appendChild(verifiedBadge());
  fitVerifiedNames(sa);
  $("story-time").textContent = relTime(s.created_at);
  // Phase 139: the owner sees the viewer count (tap to list
  // viewers); everyone else gets a reply box instead.
  const viewsEl = $("story-views");
  const vc = (s.viewer_count === null || s.viewer_count === undefined)
    ? s.views : s.viewer_count;
  viewsEl.textContent = s.mine ? "👁 " + vc + " viewers" : "";
  viewsEl.style.cursor = s.mine ? "pointer" : "";
  viewsEl.onclick = s.mine ? () => openStoryViewers(s.id) : null;
  const replyRow = $("story-reply");
  replyRow.hidden = hlMode || !!s.mine;
  if (!s.mine) {
    const inp = $("story-reply-input");
    if (document.activeElement !== inp) inp.value = "";
  }
  $("story-del").hidden = hlMode || (!s.mine && !(me && me.is_admin));
  const fill = $("story-progress-fill");
  fill.style.transition = "none";
  fill.style.width = "0%";
  requestAnimationFrame(() => {
    fill.style.transition = "width 6s linear";
    fill.style.width = "100%";
  });
  if (!hlMode && !s.mine && !s.viewed) {
    api("/stories/" + s.id + "/view", { method: "POST" })
      .then(r => { s.views = r.views; s.viewed = true; })
      .catch(() => {});
  }
  storyTimer = setTimeout(nextStory, 6000);
}
function nextStory() {
  if (!storyPos) return;
  const g = storyGroups[storyPos.g];
  if (g && storyPos.s + 1 < g.stories.length) {
    storyPos = { g: storyPos.g, s: storyPos.s + 1 };
    paintStory();
  } else if (storyPos.g + 1 < storyGroups.length) {
    storyPos = { g: storyPos.g + 1, s: 0 };
    paintStory();
  } else {
    closeStory();
  }
}
function prevStory() {
  if (!storyPos) return;
  if (storyPos.s > 0) {
    storyPos = { g: storyPos.g, s: storyPos.s - 1 };
  } else if (storyPos.g > 0) {
    const pg = storyGroups[storyPos.g - 1];
    storyPos = { g: storyPos.g - 1, s: pg.stories.length - 1 };
  }
  paintStory();
}
function closeStory() {
  stopStoryTimer();
  hlMode = false;
  storyPos = null;
  $("story-wrap").hidden = true;
  loadStories();
}
// Phase 139: open a story from a DM reply's preview chip.
async function openStoryById(sid) {
  try {
    const r = await api("/stories");
    storyGroups = r.groups;
    for (let gi = 0; gi < storyGroups.length; gi++) {
      const si = storyGroups[gi].stories.findIndex(s => s.id === sid);
      if (si >= 0) { openStory(gi, si); return; }
    }
    setStatus("That story has expired.");
  } catch (e) { setStatus("Could not open the story."); }
}
$("story-close").onclick = closeStory;
$("story-backdrop").onclick = closeStory;
$("story-next").onclick = nextStory;
$("story-prev").onclick = prevStory;
$("story-del").onclick = async () => {
  const g = storyGroups[storyPos.g];
  const s = g && g.stories[storyPos.s];
  if (!s) return;
  try {
    await api("/stories/" + s.id, { method: "DELETE" });
    setStatus("Story deleted.");
  } catch (e) { setStatus("Could not delete the story."); }
  closeStory();
};
// Phase 139: who viewed a story — the owner only. The list
// opens as a panel inside the story viewer (the reel sheet
// sits below it, z-index 70 vs 90, so it cannot be reused).
async function openStoryViewers(sid) {
  const panel = $("story-viewers");
  const list = $("story-viewers-list");
  list.innerHTML = "";
  const load = document.createElement("div");
  load.className = "hint";
  load.textContent = "Loading viewers…";
  list.appendChild(load);
  panel.hidden = false;
  stopStoryTimer();
  try {
    const r = await api("/stories/" + sid + "/viewers");
    load.remove();
    if (!r.viewers.length) {
      const none = document.createElement("div");
      none.className = "hint";
      none.textContent = "No one has viewed this story yet.";
      list.appendChild(none);
    }
    r.viewers.forEach(v => {
      const row = document.createElement("div");
      row.className = "story-viewer-row";
      row.appendChild(avatarEl(v.user.first_name, v.user.telegram_id,
                               false, v.user.photo_file_id));
      const tx = document.createElement("div");
      tx.className = "person-lines";
      const nm = document.createElement("div");
      nm.className = "story-viewer-name person-name vname";
      const nmText = document.createElement("span");
      nmText.className = "vname-text";
      nmText.textContent = v.user.first_name;
      nm.appendChild(nmText);
      if (v.user.verified) nm.appendChild(verifiedBadge());
      const tm = document.createElement("div");
      tm.className = "story-viewer-time person-user";
      tm.textContent = (v.user.username
        ? "@" + String(v.user.username).replace(/^@+/, "") + " \u00b7 "
        : "") + relTime(v.viewed_at);
      tx.append(nm, tm);
      row.appendChild(tx);
      list.appendChild(row);
    });
    fitVerifiedNames(list);
  } catch (e) { load.textContent = "Could not load viewers."; }
}
function closeStoryViewers() {
  $("story-viewers").hidden = true;
  if (storyPos) {
    stopStoryTimer();
    storyTimer = setTimeout(nextStory, 6000);
  }
}
// Phase 139: a text reply to a story lands as a DM to the
// story owner. The 6 s auto-advance pauses while typing.
async function sendStoryReply() {
  if (!storyPos) return;
  const g = storyGroups[storyPos.g];
  const s = g && g.stories[storyPos.s];
  const inp = $("story-reply-input");
  const text = inp.value.trim();
  if (!s || !text) return;
  inp.value = "";
  try {
    await api("/stories/" + s.id + "/reply",
      { method: "POST", body: JSON.stringify({ text }) });
    setStatus("Reply sent ✉️");
  } catch (e) { setStatus("Reply could not be sent."); }
  if (storyPos) {
    stopStoryTimer();
    storyTimer = setTimeout(nextStory, 6000);
  }
}
$("story-reply-send").onclick = sendStoryReply;
$("story-reply-input").addEventListener("keydown", e => {
  if (e.key === "Enter") sendStoryReply();
});
$("story-reply-input").addEventListener("focus", stopStoryTimer);
$("story-reply-input").addEventListener("blur", () => {
  if (storyPos) {
    stopStoryTimer();
    storyTimer = setTimeout(nextStory, 6000);
  }
});
$("story-viewers-close").onclick = closeStoryViewers;
// ---------- Phase 69: Nexa, the AI assistant ---
// She lives behind the sidebar: her chat opens only from her
// sidebar card. Replies are TEXT ONLY (Phase 183: the voice
// routes are gone) while her picture switches to the talking
// pose.
let nexaHist = [];
let nexaGreeted = false;
let nexaBusy = false;
let nexaPairShown = false;
function nexaPose(p) {
  const im = $("nexa-img");
  if (im) im.src = "nexa/" + p + ".webp";
}
// Phase 73 (owner): Nexa lives her own little life — when she
// is not answering, she is always busy doing something, and the
// stage rotates through her day. And the chat is ephemeral:
// asking a new question clears the previous question + answer.
const NEXA_LIFE = [
  { img: "life-work", label: "Nexa is working" },
  { img: "life-cooking", label: "Nexa is cooking" },
  { img: "life-study", label: "Nexa is studying" },
  { img: "life-gym", label: "Nexa is at the gym" },
  { img: "life-cleaning", label: "Nexa is cleaning her room" },
  { img: "life-run", label: "Nexa is out running" },
  { img: "life-garden", label: "Nexa is watering her plants" },
  { img: "life-painting", label: "Nexa is painting" },
  { img: "life-guitar", label: "Nexa is playing guitar" },
  { img: "life-yoga", label: "Nexa is doing yoga" },
];
let nexaLifeIdx = 0;
let nexaLifeTimer = null;
function nexaLifeTick() {
  if (nexaBusy) return;
  const view = $("view-assistant");
  if (!view || view.hidden) return;
  const step = NEXA_LIFE[nexaLifeIdx % NEXA_LIFE.length];
  nexaLifeIdx += 1;
  nexaPose(step.img);
  const st = $("nexa-status");
  if (st) st.textContent = step.label;
}
function nexaLifeStart() {
  if (nexaLifeTimer) return;
  nexaLifeTimer = setInterval(nexaLifeTick, 6000);
}
function nexaLifeStop() {
  if (nexaLifeTimer) clearInterval(nexaLifeTimer);
  nexaLifeTimer = null;
}
function nexaBubble(text, who) {
  const log = $("nexa-log");
  if (!log) return null;
  const b = document.createElement("div");
  b.className = "nexa-msg " + who;
  b.textContent = text;
  log.appendChild(b);
  const sc = $("app-scroll");
  if (sc) sc.scrollTop = sc.scrollHeight;
  return b;
}
function openAssistant() {
  nexaLifeStart();
  nexaPose(nexaGreeted ? "idle" : "wave");
  if (!nexaGreeted) {
    nexaGreeted = true;
    const hello = "Ask me about posts, points, tasks or designs "
      + "— or just chat.";
    nexaBubble(hello, "bot");
    nexaHist.push({ role: "nexa", text: hello });
  }
}
function nexaStop() {
  nexaLifeStop();
  nexaBusy = false;
}
async function sendNexa(prefill) {
  const inp = $("nexa-input");
  const text = (prefill || (inp ? inp.value : "") || "").trim();
  if (!text) return;
  if (!prefill && inp) inp.value = "";
  if (nexaPairShown) $("nexa-log").innerHTML = "";
  nexaBusy = true;
  nexaBubble(text, "me");
  nexaHist.push({ role: "user", text: text });
  nexaPose("think");
  const st = $("nexa-status");
  if (st) st.textContent = "Nexa is thinking…";
  const typing = nexaBubble("…", "bot typing");
  try {
    // Phase 183 (audit M17): 30 s client budget (the server
    // caps the whole Gemini chain at 25 s) — a slow Gemini
    // fails fast into an honest "slow" state instead of
    // hanging on "thinking…" for a minute or more.
    const r = await api("/assistant/chat", {
      method: "POST",
      timeoutMs: 30000,
      body: JSON.stringify({ message: text,
                             history: nexaHist.slice(0, -1) }) });
    if (typing) typing.remove();
    const reply = (r && r.reply)
      || "Sorry, I missed that — could you say it again?";
    if (st) st.textContent = (r && r.ai)
      ? "AI mode · Gemini" : "Guide mode";
    nexaBubble(reply, "bot");
    nexaHist.push({ role: "nexa", text: reply });
    if (nexaHist.length > 12) nexaHist = nexaHist.slice(-12);
    nexaPairShown = true;
    nexaBusy = false;
    nexaPose("idle");
  } catch (e) {
    if (typing) typing.remove();
    // Phase 183 (audit M17): an aborted fetch is Nexa being
    // slow, not a dead chat — say so honestly instead of
    // the generic line.
    const slow = e && e.name === "AbortError";
    if (st) st.textContent = slow
      ? "Nexa is slow right now — please try again in a moment."
      : "Your AI friend — ask me anything!";
    nexaBubble(slow
      ? "Nexa is slow right now — please try again in a moment."
      : "Hmm, I can't think right now. Please try again "
        + "in a moment!", "bot");
    nexaPairShown = true;
    nexaBusy = false;
    nexaPose("idle");
  }
}
$("nexa-send").onclick = () => sendNexa();
$("nexa-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    sendNexa();
    $("nexa-input").blur();
  }
});
document.querySelectorAll(".nexa-chip").forEach(c =>
  c.onclick = () => sendNexa(c.dataset.q));
// ---------- Phase 70: no long-press menus anywhere ---
// A long-press on anything (image, video, button, text) must
// never pop the WebView's native menu — it shows the hosting
// (Render) URL. Text fields keep their menu: paste must work.
document.addEventListener("contextmenu", (e) => {
  const t = e.target;
  if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) return;
  e.preventDefault();
}, true);
document.addEventListener("dragstart", (e) => {
  if (e.target && e.target.tagName === "IMG") e.preventDefault();
}, true);
// ---------- Phase 156: real 3D mascot + context-aware tips ---
const MASCOT_TIPS_GENERAL = [
  "Check in every day on the Tasks page — each check-in earns you 20 points.",
  "Keep your check-in streak going — 30 days in a row is one of the keys to unlock monetisation.",
  "You can become a blood donor from Settings → Profile — pick your group and turn the donor switch on.",
  "To post a photo, use the composer at the top of Feed — or send it to @NexoraSocial_bot in chat with a caption.",
  "Nearby shows members within 500 m of you — turn sharing on to appear on the map.",
  "Tap Tip on any post to tip its author with Stars — tips start at 10 Stars.",
  "You can schedule a post from the composer — pick a time and it goes live by itself.",
];
const MASCOT_TIPS_BY_VIEW = {
  feed: [
    "To post a photo or video, use the composer at the top of Feed — or send it to @NexoraSocial_bot in chat with a caption.",
    "You can schedule a post from the composer — any time from 5 minutes to 90 days ahead.",
    "Tap Tip on any post to tip its author with Stars — tips start at 10 Stars.",
    "Stories disappear after 24 hours — tap a circle at the top to watch one.",
  ],
  videos: [
    "Reels play full-screen — swipe up for the next one.",
    "The rail on the right is for liking and commenting — tap the heart or comment button.",
    "From the ⋮ menu you can share a reel with someone you follow, or via Telegram.",
  ],
  designs: [
    "Designs are official Nexora posts — tap one to see it big.",
    "The gallery keeps loading more as you scroll down.",
    "Related designs appear under each design you open.",
  ],
  search: [
    "Search finds members by name or username.",
    "Start your search with # to find posts by hashtag.",
  ],
  tasks: [
    "Check in every day — each check-in earns you 20 points.",
    "Follow 3 people (10 points), write 5 comments (5 points), react to 6 posts (10 points) — each task pays once a day.",
    "A 30-day unbroken check-in streak is one of the keys to unlock monetisation.",
  ],
  leaderboard: [
    "Ranks shows the top 50 members, plus your own rank.",
    "Your level comes from lifetime points — 5,000 points makes you a Star.",
    "The blue tick needs 1,000 followers or 50 qualified referrals.",
  ],
  profile: [
    "Your level and badges live in Settings — open “My level”.",
    "Change your look in Settings → Theme — 35 shades to pick from.",
    "Your QR code is in Settings → My QR — others can scan it to find you.",
  ],
  saved: [
    "Posts you saved live here — tap the bookmark on any post to save it.",
    "Tap a saved post to open it again.",
  ],
  shared: [
    "Posts and designs other members shared with you live here.",
    "Share a post from its ⋮ menu to send it to someone you follow.",
  ],
  games: [
    "6 games are built in — Archery, Forest Drive, Runner Rush, Island Plane Landing, Highway Drive and Nexora Hole.",
    "Tap a game card to play it right inside the app.",
  ],
  game: [
    "You are playing inside the app — no download needed.",
    "Use the back button to return to the games list.",
  ],
  admin: [
    "Admin Panel: backups, broadcast, payout requests and the audit log.",
    "If no backup was made in the last 7 days, an amber reminder shows here.",
  ],
  notifications: [
    "Likes, comments, follows, tips and blood requests all land here.",
    "Turn any kind off in Settings → Notification prefs — 10 switches.",
  ],
  messages: [
    "Tap the photo button in a chat to send a photo DM.",
    "Tap a message to open the emoji picker — 6 reactions to pick from.",
    "Photo DMs show as “Photo” in this list.",
  ],
  chat: [
    "Tap the photo button to send a photo in this chat.",
    "Tap a message to open the emoji picker — 6 reactions to pick from.",
    "Tap a photo message to see it full-screen.",
  ],
  nearby: [
    "Nearby shows members within 500 m of you.",
    "Turn sharing on to appear on the map — you can turn it off anytime.",
    "Tap a pin, then Street View, to see the street photo of that spot.",
    "The map is a flat 2D map — light on battery, no 3D.",
  ],
  qr: [
    "This is your profile QR — let someone scan it to find you.",
    "Your QR is also in Settings, next to your profile.",
  ],
  trending: [
    "Trending ranks the 20 hottest posts from the last 7 days.",
    "Only posts with likes, comments or views in the last 7 days can trend.",
  ],
  settings: [
    "Theme: pick one of 35 shades — the whole app follows it.",
    "Notification prefs has 10 switches — likes, comments, follows, tips, messages, system, follow requests, blood, skills and mentions.",
    "Payout wallet: save a TON, Gram or USDT address, then request a payout in points.",
    "App PIN in Settings locks the app — every open asks for your 4-digit PIN.",
  ],
  blood: [
    "Become a donor in Settings → Profile — pick your group and switch the donor toggle on.",
    "Tap “I'll donate” on a request — the requester gets notified and a DM opens.",
    "Requests ask for 1 to 10 units — filter donors by any of the 8 blood groups.",
  ],
  skills: [
    "List what you can teach and what you want to learn — no money, just time.",
    "Tap 🤝 Connect on a card — the member is notified and a DM opens to arrange the swap.",
    "Use the search box to find someone who teaches the skill you want.",
  ],
  habits: [
    "Tick a habit the day you do it — the streak counts consecutive days, and one missed day resets it.",
    "Habits are private by default — flip 'Show on profile' on a habit to share its streak.",
    "Tap a habit's Calendar to see the whole month of ticks.",
  ],
  services: [
    "Book a service from the catalog — app/site testing, Play Store 14 testers, bug hunting, or UI/UX feedback.",
    "You pay first, in Stars or TON — the amount is fixed per service, and the admin approves after the payment lands.",
    "Want a sponsored post? Pick a promotion tier on this page — standard, or pinned for 7 days.",
  ],
};
let mascotTipIdx = 0;
let mascotLastView = "";
function mascotTipsFor(view) {
  return MASCOT_TIPS_BY_VIEW[view] || MASCOT_TIPS_GENERAL;
}
function mascotOnView(name) {
  if (name !== mascotLastView) {
    mascotLastView = name;
    mascotTipIdx = 0;
  }
  mascotHideTip();
}
function mascotShowTip() {
  const b = $("mascot-bubble"); if (!b) return;
  const tips = mascotTipsFor(currentView);
  $("mascot-tip").textContent =
    tips[mascotTipIdx % tips.length];
  mascotTipIdx++;
  b.hidden = false;
}
function mascotHideTip() {
  const b = $("mascot-bubble"); if (b) b.hidden = true;
}
$("mascot-btn").onclick = (e) => { e.stopPropagation(); mascotShowTip(); };
$("mascot-close").onclick = (e) => { e.stopPropagation(); mascotHideTip(); };
document.addEventListener("click", (e) => {
  const w = $("mascot-wrap");
  if (w && !w.contains(e.target)) mascotHideTip();
});
// ---- The 3D head (Three.js r149, vendored, no CDN) ----
// Phase 246 (owner: phone heats up): the mascot loop runs
let mascotRAF = null;    // rAF id while the mascot loop runs
let mascotTickFn = null; // set by mascotInit3D when WebGL is ready
function mascotStart() {
  if (mascotRAF !== null || !mascotTickFn) return;
  mascotRAF = requestAnimationFrame(mascotTickFn);
}
function mascotStop() {
  if (mascotRAF !== null) { cancelAnimationFrame(mascotRAF); mascotRAF = null; }
}
// True while the floating mascot button is actually on screen:
// the wrap is displayed, the app is visible, and no game hides it.
// (The wrap is position:fixed, so offsetParent is always null —
// computed display is the reliable check.)
function mascotVisible() {
  if (document.hidden) return false;
  if (document.body && document.body.classList.contains("game-open")) return false;
  const w = $("mascot-wrap");
  if (!w) return false;
  if (typeof window === "undefined" ||
      typeof window.getComputedStyle !== "function") return true;
  return window.getComputedStyle(w).display !== "none";
}
// Start the loop when the button is on screen, stop it the moment
// it is not. Idempotent: the Start/Stop guards on mascotRAF.
function mascotSync() {
  if (mascotVisible()) mascotStart();
  else mascotStop();
}
function mascotInit3D() {
  const canvas = $("mascot-canvas");
  const fallback = $("mascot-fallback");
  if (!canvas) return;
  function showFallback() {
    canvas.hidden = true;
    if (fallback) fallback.hidden = false;
  }
  try {
    // Phase 311: original mascot restored; Phase 309
    // loading fix kept — Three not loaded yet is a waiting
    // state, only genuine WebGL failure earns the fallback.
    if (typeof THREE === "undefined") return;
    if (!window.WebGLRenderingContext) return showFallback();
    const renderer = new THREE.WebGLRenderer({
      canvas: canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(80, 80, false);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 20);
    camera.position.set(0, 0.25, 4.2);
    camera.lookAt(0, 0.25, 0);
    scene.add(new THREE.AmbientLight(0xffffff, 1.0));
    const key = new THREE.DirectionalLight(0xffffff, 0.9);
    key.position.set(2, 3, 4);
    scene.add(key);
    const SKY = 0x8ED4F7, CREAM = 0xF6F1E7, INK = 0x3A2E33;
    const fur = new THREE.MeshStandardMaterial({
      color: SKY, roughness: 0.9, metalness: 0 });
    const head = new THREE.Group();
    const skull = new THREE.Mesh(
      new THREE.SphereGeometry(1, 28, 20), fur);
    skull.scale.y = 0.92;
    head.add(skull);
    // Fluffy tufts: small fur spheres dotted over the top and sides.
    const TUFTS = [
      [0.35, 0.4], [0.7, 1.2], [0.5, 2.2], [0.9, 2.9],
      [1.1, 0.2], [1.3, 1.6], [1.2, 3.0], [0.6, 1.8],
      [1.6, 0.3], [1.4, 2.5]
    ];
    TUFTS.forEach(tp => {
      const th = tp[0], ph = tp[1], r = 0.98;
      const tuft = new THREE.Mesh(
        new THREE.SphereGeometry(0.17, 12, 10), fur);
      tuft.position.set(
        r * Math.sin(th) * Math.cos(ph),
        r * Math.cos(th) * 0.92,
        r * Math.sin(th) * Math.sin(ph));
      head.add(tuft);
    });
    // Curved antenna + cream pom-pom on top.
    const antCurve = new THREE.CatmullRomCurve3([
      new THREE.Vector3(0, 0.82, 0.05),
      new THREE.Vector3(0.12, 1.18, 0.05),
      new THREE.Vector3(0.42, 1.36, 0.05)
    ]);
    head.add(new THREE.Mesh(
      new THREE.TubeGeometry(antCurve, 12, 0.045, 8), fur));
    const pom = new THREE.Mesh(
      new THREE.SphereGeometry(0.17, 16, 12),
      new THREE.MeshStandardMaterial({
        color: CREAM, roughness: 0.9, metalness: 0 }));
    pom.position.set(0.42, 1.36, 0.05);
    head.add(pom);
    // Big black button eyes (+ tiny glints) and the stitched smile.
    const eyeMat = new THREE.MeshStandardMaterial({
      color: 0x1a1a1a, roughness: 0.35, metalness: 0 });
    [-0.36, 0.36].forEach(x => {
      const eye = new THREE.Mesh(
        new THREE.SphereGeometry(0.13, 16, 12), eyeMat);
      eye.position.set(x, 0.15, 0.95);
      eye.scale.z = 0.6;
      head.add(eye);
      const glint = new THREE.Mesh(
        new THREE.SphereGeometry(0.045, 8, 8),
        new THREE.MeshBasicMaterial({ color: 0xffffff }));
      glint.position.set(x - 0.04, 0.21, 1.0);
      head.add(glint);
    });
    const smile = new THREE.Mesh(
      new THREE.TorusGeometry(0.2, 0.032, 8, 20, Math.PI),
      new THREE.MeshStandardMaterial({
        color: INK, roughness: 0.6, metalness: 0 }));
    smile.position.set(0, -0.3, 0.96);
    smile.rotation.set(-0.15, 0, Math.PI);
    head.add(smile);
    head.scale.set(0.9, 0.9, 0.9);
    head.position.y = -0.05;
    scene.add(head);
    // Gentle idle sway + bob. The loop only runs while the button
    // is on screen (mascotSync gates it); rAF already pauses in
    // background tabs, and document.hidden skips a stray frame.
    function mascotTick(t) {
      mascotRAF = requestAnimationFrame(mascotTick);
      if (document.hidden) return;
      const s = t * 0.001;
      head.rotation.y = Math.sin(s * 0.7) * 0.16;
      head.rotation.x = Math.sin(s * 0.5) * 0.05;
      head.position.y = -0.05 + Math.sin(s * 1.4) * 0.05;
      renderer.render(scene, camera);
    }
    canvas.hidden = false;
    if (fallback) fallback.hidden = true;
    mascotTickFn = mascotTick;
    // Phase 246 (corrected): start only if the button is on
    // screen right now; mascotSync keeps it in step afterwards.
    mascotSync();
  } catch (e) { showFallback(); }
}
mascotInit3D();
// Keep the loop in step with real visibility: tab hidden/shown.
document.addEventListener("visibilitychange", mascotSync);
// Phase 172: Story Highlights — named collections of the member's
// own stories (active + expired) shown as circles under the bio.
// A highlight replays its stories in the story viewer (hlMode:
// view-only, no view-count, no reply, no delete).
function hlCircle(h) {
  const item = document.createElement("div");
  item.className = "hl-item";
  const ring = document.createElement("div");
  ring.className = "hl-ring";
  if (h.cover_media_file_id) {
    const img = document.createElement("img");
    img.src = mediaUrl(h.cover_media_file_id, {thumb: true});
    img.alt = h.title || "Highlight";
    img.loading = "lazy";
    ring.appendChild(img);
  } else {
    const init = document.createElement("span");
    init.className = "hl-initial";
    init.textContent = (h.title || "?").trim().charAt(0).toUpperCase();
    ring.appendChild(init);
  }
  const label = document.createElement("div");
  label.className = "hl-label";
  label.textContent = h.title || "";
  item.append(ring, label);
  item.onclick = () => openHighlight(h.id);
  return item;
}
async function loadHighlights(userId, box) {
  const row = document.createElement("div");
  row.className = "hl-row";
  row.id = "profile-highlights";
  try {
    const r = await api("/highlights/user/" + userId);
    (r.highlights || []).forEach(h => row.appendChild(hlCircle(h)));
  } catch (e) { /* no highlights — row stays empty */ }
  if (me && userId === me.telegram_id) {
    const add = document.createElement("div");
    add.className = "hl-item hl-new";
    const ring = document.createElement("div");
    ring.className = "hl-ring";
    const plus = document.createElement("span");
    plus.className = "hl-plus";
    plus.textContent = "+";
    ring.appendChild(plus);
    const label = document.createElement("div");
    label.className = "hl-label";
    label.textContent = "New";
    add.append(ring, label);
    add.onclick = () => openHighlightPicker();
    row.appendChild(add);
  }
  if (row.children.length) box.appendChild(row);
}
async function openHighlight(hid) {
  try {
    const r = await api("/highlights/" + hid);
    const stories = r.stories || [];
    if (!stories.length) { setStatus("This highlight is empty."); return; }
    hlMode = true;
    storyGroups = [{ author: r.owner || { first_name: "Highlights" },
                     stories, has_unviewed: false }];
    openStory(0, 0);
  } catch (e) { setStatus("Could not open this highlight."); }
}
let hlPickerSel = new Set();
async function openHighlightPicker() {
  closeHighlightPicker();
  hlPickerSel = new Set();
  const overlay = document.createElement("div");
  overlay.className = "hl-picker-overlay";
  overlay.id = "hl-picker";
  const sheet = document.createElement("div");
  sheet.className = "hl-sheet";
  const title = document.createElement("div");
  title.className = "sheet-title";
  title.textContent = "✨ Story Highlights";
  sheet.appendChild(title);
  const formTitle = document.createElement("div");
  formTitle.className = "hl-form-title";
  formTitle.textContent = "New highlight";
  sheet.appendChild(formTitle);
  const input = document.createElement("input");
  input.type = "text";
  input.maxLength = 50;
  input.placeholder = "Highlight title";
  input.className = "hl-title-input";
  sheet.appendChild(input);
  const grid = document.createElement("div");
  grid.className = "hl-pick-grid";
  sheet.appendChild(grid);
  const createBtn = document.createElement("button");
  createBtn.className = "wide btn";
  createBtn.textContent = "Create highlight";
  createBtn.disabled = true;
  sheet.appendChild(createBtn);
  const refreshCreate = () => {
    createBtn.disabled = !input.value.trim() || !hlPickerSel.size;
  };
  input.oninput = refreshCreate;
  try {
    const r = await api("/stories/mine");
    (r.stories || []).forEach(s => {
      const cell = document.createElement("div");
      cell.className = "hl-pick-item";
      const img = document.createElement("img");
      img.src = mediaUrl(s.media_file_id);
      img.alt = "";
      img.loading = "lazy";
      cell.appendChild(img);
      if (s.expired) {
        const tag = document.createElement("span");
        tag.className = "hl-expired-tag";
        tag.textContent = "expired";
        cell.appendChild(tag);
      }
      cell.onclick = () => {
        if (hlPickerSel.has(s.id)) {
          hlPickerSel.delete(s.id);
          cell.classList.remove("selected");
        } else {
          hlPickerSel.add(s.id);
          cell.classList.add("selected");
        }
        refreshCreate();
      };
      grid.appendChild(cell);
    });
    if (!grid.children.length) {
      const none = document.createElement("p");
      none.className = "hint";
      none.textContent = "No stories yet — post a story first.";
      grid.appendChild(none);
    }
  } catch (e) {
    const err = document.createElement("p");
    err.className = "hint";
    err.textContent = "Could not load your stories.";
    grid.appendChild(err);
  }
  createBtn.onclick = async () => {
    const t = input.value.trim();
    if (!t || !hlPickerSel.size) return;
    createBtn.disabled = true;
    try {
      await api("/highlights", { method: "POST",
        body: JSON.stringify({ title: t, story_ids: [...hlPickerSel] }) });
      closeHighlightPicker();
      setStatus("✨ Highlight created.");
      if (me) openProfile(me.telegram_id);
    } catch (e) {
      setStatus("Could not create the highlight.");
      createBtn.disabled = false;
    }
  };
  const mgTitle = document.createElement("div");
  mgTitle.className = "hl-form-title";
  mgTitle.textContent = "Your highlights";
  sheet.appendChild(mgTitle);
  const mgList = document.createElement("div");
  mgList.className = "hl-manage-list";
  sheet.appendChild(mgList);
  try {
    const r = await api("/highlights/user/" + (me ? me.telegram_id : 0));
    (r.highlights || []).forEach(h => {
      const row = document.createElement("div");
      row.className = "hl-manage-row";
      const inp = document.createElement("input");
      inp.type = "text";
      inp.maxLength = 50;
      inp.value = h.title;
      row.appendChild(inp);
      const save = document.createElement("button");
      save.className = "tool-btn";
      save.textContent = "Rename";
      save.onclick = async () => {
        const t = inp.value.trim();
        if (!t) { setStatus("A highlight needs a title."); return; }
        try {
          await api("/highlights/" + h.id + "/rename", { method: "POST",
            body: JSON.stringify({ title: t }) });
          setStatus("Highlight renamed.");
        } catch (e) { setStatus("Could not rename."); }
      };
      const del = document.createElement("button");
      del.className = "tool-btn";
      del.textContent = "Delete";
      del.onclick = async () => {
        if (!confirm("Delete this highlight? Your stories stay."))
          return;
        try {
          await api("/highlights/" + h.id, { method: "DELETE" });
          closeHighlightPicker();
          setStatus("Highlight deleted.");
          if (me) openProfile(me.telegram_id);
        } catch (e) { setStatus("Could not delete."); }
      };
      row.append(save, del);
      mgList.appendChild(row);
    });
    if (!mgList.children.length) {
      const none = document.createElement("p");
      none.className = "hint";
      none.textContent = "No highlights yet.";
      mgList.appendChild(none);
    }
  } catch (e) { /* manage list stays empty */ }
  const closeBtn = document.createElement("button");
  closeBtn.className = "wide";
  closeBtn.textContent = "✕ Close";
  closeBtn.onclick = closeHighlightPicker;
  sheet.appendChild(closeBtn);
  overlay.appendChild(sheet);
  overlay.onclick = e => {
    if (e.target === overlay) closeHighlightPicker();
  };
  document.body.appendChild(overlay);
}
function closeHighlightPicker() {
  const el = document.getElementById("hl-picker");
  if (el) el.remove();
}
