// Phase 410 cache-bust fix (was Phase 379): the shell
// (navigation / index.html) is NETWORK-FIRST so a deploy is
// picked up on the next open; the cached shell is only an
// offline fallback. Versioned (?v=N) assets stay cache-first
// (immutable URLs), other static GETs stale-while-revalidate.
// NEVER caches API/auth/private media (only /webapp/ static
// GETs are handled). V and the SHELL ?v= MUST bump every
// phase — a byte-identical sw.js never re-installs, which is
// how phones stayed stuck on an old shell (v400 cache serving
// a v408 shell while v409 was live).
const V = "nexora-v411";
const SHELL = ["./", "index.html", "app.js?v=411",
  "style.css?v=411", "og-image.png"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(SHELL))
    .then(() => self.skipWaiting()).catch(() => {}));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(
    ks.filter(k => k !== V).map(k => caches.delete(k))))
    .then(() => self.clients.claim())
    // Phase 410: a page still running the OLD shell has no
    // update listener, so the new worker reloads open windows
    // itself — one reload, only when a new version activates.
    .then(() => self.clients.matchAll({ type: "window" }))
    .then(cs => Promise.all(cs.map(c =>
      c.url.includes("/webapp/")
        ? c.navigate(c.url).catch(() => {}) : null)))
    .catch(() => {}));
});
self.addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET") return;
  const u = new URL(r.url);
  if (u.origin !== location.origin) return;
  if (!u.pathname.startsWith("/webapp/")) return;
  if (u.pathname.includes("/media") ||
      u.pathname.includes("/auth")) return;
  const isShell = r.mode === "navigate" ||
    u.pathname.endsWith("/webapp/") ||
    u.pathname.endsWith("index.html");
  if (isShell) {
    // Network-first: fresh shell wins; cache is offline-only.
    // Put under a plain URL key — Cache.put rejects navigate
    // requests, which silently froze the old cached shell.
    e.respondWith(fetch(r, { cache: "no-cache" }).then(res => {
      if (res && res.ok) {
        const copy = res.clone();
        caches.open(V).then(c => c.put("index.html", copy))
          .catch(() => {});
      }
      return res;
    }).catch(() => caches.open(V)
      .then(c => c.match("index.html"))));
    return;
  }
  e.respondWith(caches.open(V).then(async c => {
    const hit = await c.match(r);
    const net = fetch(r).then(res => {
      if (res && res.ok) c.put(r.url, res.clone()).catch(() => {});
      return res;
    }).catch(() => hit);
    return hit || net;
  }));
});
