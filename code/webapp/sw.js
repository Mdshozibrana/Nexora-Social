// Phase 379 browser caching: static assets + public
// images, stale-while-revalidate, version invalidation,
// offline shell fallback. NEVER caches API/auth/private
// media (only /webapp/ static GETs are handled).
const V = "nexora-v387";
const SHELL = ["./", "index.html", "app.js?v=387",
  "style.css?v=387", "og-image.png"];
self.addEventListener("install", e => {
  e.waitUntil(caches.open(V).then(c => c.addAll(SHELL))
    .then(() => self.skipWaiting()).catch(() => {}));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(
    ks.filter(k => k !== V).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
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
  e.respondWith(caches.open(V).then(async c => {
    const hit = await c.match(r, { ignoreSearch: isShell });
    const net = fetch(r).then(res => {
      if (res && res.ok) c.put(r, res.clone());
      return res;
    }).catch(() => hit || (isShell
      ? c.match("index.html") : undefined));
    return hit || net;
  }));
});
