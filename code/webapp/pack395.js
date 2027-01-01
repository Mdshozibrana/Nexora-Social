// Pack A (395): Lazy images + Pagination guards + Optimistic UI.
// No resolution change, no deferred-src: original src stays, only
// loading/decoding hints. Design/banner/viewer/QR/cover stay eager.
(function () {
  var EAGER = ".design-card,.banner,.photo-viewer,#pv-img,.qr-img," +
    ".cover-img,.pf-cover,.design-img";
  function nxImg(img, mode) {
    if (!img) return img;
    img.decoding = "async";
    if (mode === "eager") {
      img.loading = "eager";
      try { img.fetchPriority = "high"; } catch (e) {}
      img.dataset.nxEager = "1";
    } else if (!img.dataset.nxEager) img.loading = "lazy";
    return img;
  }
  window.nxImg = nxImg;
  function scan(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll("img").forEach(function (img) {
      if (img.dataset.nxEager || img.closest(EAGER)) {
        img.decoding = "async"; return;
      }
      if (!img.loading) img.loading = "lazy";
      img.decoding = "async";
    });
  }
  if (window.MutationObserver && document.body) {
    new MutationObserver(function (ms) {
      ms.forEach(function (m) {
        m.addedNodes.forEach(function (n) {
          if (n.nodeType === 1) scan(n);
        });
      });
    }).observe(document.body, { childList: true, subtree: true });
  }
  // Optimistic runner: in-flight guard per key, apply now,
  // rollback on failure. No auto-retry (toggles not idempotent).
  var inflight = {};
  window.optRun395 = function (key, apply, request, rollback) {
    if (inflight[key]) return Promise.resolve(null);
    inflight[key] = 1;
    var undo = null;
    try { undo = apply && apply(); } catch (e) {}
    return Promise.resolve().then(request).then(function (r) {
      delete inflight[key]; return r;
    }, function (e) {
      delete inflight[key];
      try { if (rollback) rollback(undo); else if (undo) undo(); }
      catch (x) {}
      throw e;
    });
  };
  // Pagination in-flight guard for load-more buttons.
  window.nxPage395 = function (btn, fn) {
    if (!btn || btn.dataset.nxBusy) return Promise.resolve(null);
    btn.dataset.nxBusy = "1"; btn.disabled = true;
    return Promise.resolve().then(fn).then(function (r) {
      delete btn.dataset.nxBusy; btn.disabled = false; return r;
    }, function (e) {
      delete btn.dataset.nxBusy; btn.disabled = false; throw e;
    });
  };
})();
// Pack B 396 empty state: preserves element id, real action only.
window.nxEmpty = function (el, title, sub, label, fn) {
  if (!el) return el;
  el.classList.add("nx-empty"); el.innerHTML = "";
  var f = document.createElement("div");
  f.className = "nx-empty-face"; f.textContent = "N";
  var b = document.createElement("b"); b.textContent = title || "";
  var s = document.createElement("span"); s.textContent = sub || "";
  el.append(f, b, s);
  if (label && fn) {
    var btn = document.createElement("button");
    btn.type = "button"; btn.textContent = label; btn.onclick = fn;
    el.appendChild(btn);
  }
  return el;
};
