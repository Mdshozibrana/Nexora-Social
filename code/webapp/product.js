// Phase 412: Product Card — upload any product photo, the
// background is removed automatically on the phone, and a
// premium 3D-style design card (owner reference: cream
// sidebar + white card + hero product + soft shadows) is
// rendered for download/share.
// Research (Jan 2, 2027): server rembg/u2net peaks ~1.5GB
// RAM (free Render is 512MB -> OOM); browser AI
// (@imgly/background-removal, AGPL) downloads ~44MB model +
// ~12MB wasm to the phone. So removal here is a free,
// instant, on-device edge flood-fill: background colour is
// sampled from the photo borders and only background
// connected to the edge is cleared, with a feathered edge.
// Best on plain-background product photos (the normal
// shop-photo case); tolerance slider + keep-original
// toggle cover the rest. No upload, no cost, no download.
(function () {
  "use strict";
  var THEMES412 = {
    cream: { side: "#F3DFA7", sideInk: "#5A4310",
             accent: "#0B3C8C", chip: "#EAF4FD" },
    sky:   { side: "#BFE6FA", sideInk: "#0B3C8C",
             accent: "#0B3C8C", chip: "#FFF3D6" },
    navy:  { side: "#0B3C8C", sideInk: "#FFFFFF",
             accent: "#E8A13A", chip: "#EAF4FD" },
    mint:  { side: "#CDEEDB", sideInk: "#14532D",
             accent: "#0B3C8C", chip: "#FFF3D6" }
  };
  // Pure bg removal on raw RGBA pixels (testable in node).
  // Returns {removed: n} and mutates data alpha.
  function removeBgData412(data, w, h, tol) {
    tol = tol || 42;
    // Sample border colours (corners + edge midpoints).
    var pts = [[0, 0], [w - 1, 0], [0, h - 1], [w - 1, h - 1],
      [w >> 1, 0], [w >> 1, h - 1], [0, h >> 1], [w - 1, h >> 1]];
    var samples = pts.map(function (p) {
      var i = (p[1] * w + p[0]) * 4;
      return [data[i], data[i + 1], data[i + 2]];
    });
    function dist(i) {
      var best = 1e9;
      for (var s = 0; s < samples.length; s++) {
        var dr = data[i] - samples[s][0],
            dg = data[i + 1] - samples[s][1],
            db = data[i + 2] - samples[s][2];
        var d = Math.sqrt(dr * dr + dg * dg + db * db);
        if (d < best) best = d;
      }
      return best;
    }
    var seen = new Uint8Array(w * h);
    var stack = [];
    for (var x = 0; x < w; x++) { stack.push(x, (h - 1) * w + x); }
    for (var y = 0; y < h; y++) { stack.push(y * w, y * w + w - 1); }
    var removed = 0;
    while (stack.length) {
      var p = stack.pop();
      if (seen[p]) continue;
      seen[p] = 1;
      var i = p * 4;
      var d = dist(i);
      if (d > tol * 1.9) continue;  // solid foreground, stop
      // Feather: near-threshold pixels keep partial alpha.
      var a = d <= tol ? 0
        : Math.round(255 * (d - tol) / (tol * 0.9));
      if (a < data[i + 3]) { data[i + 3] = a; removed++; }
      var px = p % w, py = (p / w) | 0;
      if (px > 0) stack.push(p - 1);
      if (px < w - 1) stack.push(p + 1);
      if (py > 0) stack.push(p - w);
      if (py < h - 1) stack.push(p + w);
    }
    return { removed: removed };
  }
  window.__nxProduct412 = { THEMES: THEMES412,
    removeBgData: removeBgData412 };

  var root = null, canvas = null, cutout = null, orig = null;
  var state = { name: "Your Product", price: "৳ 499",
    tag: "Premium quality", theme: "cream", tol: 42,
    remove: true, rating: 5 };
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function rr(x, a, b, w, h, r) {
    x.beginPath();
    x.moveTo(a + r, b);
    x.arcTo(a + w, b, a + w, b + h, r);
    x.arcTo(a + w, b + h, a, b + h, r);
    x.arcTo(a, b + h, a, b, r);
    x.arcTo(a, b, a + w, b, r);
    x.closePath();
  }
  function makeCutout() {
    if (!orig) { cutout = null; return; }
    var scale = Math.min(1, 1024 / Math.max(orig.width, orig.height));
    var c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(orig.width * scale));
    c.height = Math.max(1, Math.round(orig.height * scale));
    var x = c.getContext("2d");
    x.drawImage(orig, 0, 0, c.width, c.height);
    if (state.remove) {
      var im = x.getImageData(0, 0, c.width, c.height);
      removeBgData412(im.data, c.width, c.height, state.tol);
      x.putImageData(im, 0, 0);
      // Trim transparent border so the product fills its box.
      var d = im.data, minX = c.width, minY = c.height,
          maxX = -1, maxY = -1;
      for (var yy = 0; yy < c.height; yy++)
        for (var xx = 0; xx < c.width; xx++)
          if (d[(yy * c.width + xx) * 4 + 3] > 12) {
            if (xx < minX) minX = xx;
            if (xx > maxX) maxX = xx;
            if (yy < minY) minY = yy;
            if (yy > maxY) maxY = yy;
          }
      if (maxX > minX && maxY > minY &&
          (minX > 2 || minY > 2 || maxX < c.width - 3 ||
           maxY < c.height - 3)) {
        var t = document.createElement("canvas");
        t.width = maxX - minX + 1; t.height = maxY - minY + 1;
        t.getContext("2d").drawImage(c, minX, minY,
          t.width, t.height, 0, 0, t.width, t.height);
        c = t;
      }
    }
    cutout = c;
  }
  function drawProduct(x, cx, cy, box) {
    if (!cutout) return;
    var s = Math.min(box / cutout.width, box / cutout.height);
    var w = cutout.width * s, h = cutout.height * s;
    // Soft ground shadow (the 3D float look).
    x.save();
    x.fillStyle = "rgba(11,60,140,.18)";
    x.beginPath();
    x.ellipse(cx, cy + h / 2 - 6, w * 0.38, Math.max(10, h * 0.045),
      0, 0, Math.PI * 2);
    x.fill();
    x.shadowColor = "rgba(11,60,140,.35)";
    x.shadowBlur = 42; x.shadowOffsetY = 26;
    x.drawImage(cutout, cx - w / 2, cy - h / 2, w, h);
    x.restore();
  }
  function render() {
    if (!canvas) return;
    var S = 1080;
    canvas.width = S; canvas.height = S;
    var x = canvas.getContext("2d");
    var th = THEMES412[state.theme];
    // Backdrop + floating card with big soft shadow.
    var g = x.createLinearGradient(0, 0, S, S);
    g.addColorStop(0, "#EFE9DC"); g.addColorStop(1, "#E3DCCB");
    x.fillStyle = g; x.fillRect(0, 0, S, S);
    x.save();
    x.shadowColor = "rgba(60,50,30,.35)";
    x.shadowBlur = 60; x.shadowOffsetY = 30;
    x.fillStyle = "#FFFDF8";
    rr(x, 56, 86, S - 112, S - 172, 44); x.fill();
    x.restore();
    // Left sidebar (reference layout), bot-theme colours.
    x.save();
    rr(x, 56, 86, S - 112, S - 172, 44); x.clip();
    x.fillStyle = th.side; x.fillRect(56, 86, 232, S - 172);
    x.fillStyle = th.sideInk;
    x.font = "600 25px sans-serif"; x.textAlign = "left";
    x.fillText("Price", 92, 196);
    x.font = "800 52px sans-serif";
    x.fillText(state.price || "—", 92, 256, 180);
    x.font = "600 25px sans-serif";
    x.fillText("Rating", 92, 356);
    x.font = "34px sans-serif";
    x.fillText("★★★★★".slice(0, state.rating) +
      "☆☆☆☆☆".slice(0, 5 - state.rating), 92, 404);
    x.font = "600 25px sans-serif";
    x.fillText("Quality", 92, 504);
    [["Quality", .92], ["Design", .84], ["Value", .78]]
      .forEach(function (b, i) {
        var by = 540 + i * 92;
        x.font = "600 23px sans-serif";
        x.fillText(b[0], 92, by);
        x.fillStyle = "rgba(255,255,255,.55)";
        rr(x, 92, by + 16, 160, 12, 6); x.fill();
        x.fillStyle = th.accent;
        rr(x, 92, by + 16, 160 * b[1], 12, 6); x.fill();
        x.fillStyle = th.sideInk;
      });
    x.font = "700 24px sans-serif";
    x.fillText("Nexora", 92, S - 150);
    x.font = "400 20px sans-serif";
    x.fillText("Social", 92, S - 118);
    x.restore();
    // Main area: name, tag, chips, hero product.
    x.fillStyle = "#0B3C8C"; x.textAlign = "left";
    x.font = "800 58px sans-serif";
    x.fillText(state.name || "Your Product", 336, 196, 640);
    x.fillStyle = "#6B7A8D"; x.font = "400 28px sans-serif";
    x.fillText(state.tag || "", 336, 244, 640);
    x.fillStyle = th.chip; rr(x, 336, 282, 210, 84, 20); x.fill();
    x.fillStyle = "#0B3C8C"; x.font = "800 40px sans-serif";
    x.fillText(state.price || "—", 362, 338, 170);
    x.fillStyle = "#2E9E5B"; rr(x, 572, 282, 150, 84, 20); x.fill();
    x.fillStyle = "#FFFFFF"; x.font = "800 40px sans-serif";
    x.fillText(state.rating + ".0 ★", 596, 338);
    // Decorative floating accents.
    x.fillStyle = "rgba(127,200,248,.5)";
    [[950, 180, 16], [905, 640, 11], [372, 660, 9]]
      .forEach(function (c) {
        x.beginPath(); x.arc(c[0], c[1], c[2], 0, Math.PI * 2);
        x.fill();
      });
    if (cutout) {
      drawProduct(x, 700, 560, 470);
      // Small row like the reference (same product, 3 views).
      [420, 620, 820].forEach(function (cx) {
        x.save();
        x.fillStyle = "#FFF6E9";
        x.beginPath(); x.arc(cx, 856, 74, 0, Math.PI * 2);
        x.fill(); x.clip();
        drawProduct(x, cx, 856, 128);
        x.restore();
      });
    } else {
      x.fillStyle = "#9AA7B8"; x.font = "600 34px sans-serif";
      x.textAlign = "center";
      x.fillText("Upload a product photo", 660, 540);
      x.font = "400 26px sans-serif";
      x.fillText("background removes automatically", 660, 588);
      x.textAlign = "left";
    }
  }
  function status(msg) {
    var s = root && root.querySelector(".nxpc-status");
    if (s) s.textContent = msg;
  }
  function download() {
    canvas.toBlob(function (blob) {
      if (!blob) return;
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "nexora-product-card.png";
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
      status("Downloaded ✓");
    }, "image/png");
  }
  function share() {
    canvas.toBlob(function (blob) {
      if (!blob) return;
      var f = new File([blob], "nexora-product-card.png",
        { type: "image/png" });
      if (navigator.canShare && navigator.canShare({ files: [f] })) {
        navigator.share({ files: [f],
          title: state.name || "Product" })
          .catch(function () { download(); });
      } else {
        status("Share not available here — downloading instead.");
        download();
      }
    }, "image/png");
  }
  function close() {
    if (root) root.remove();
    root = null; canvas = null; cutout = null; orig = null;
  }
  function build() {
    root = el("div", "nxst nxpc412");
    var head = el("div", "nxst-head");
    var cancel = el("button", "nxst-btn", "Cancel");
    cancel.type = "button";
    cancel.addEventListener("click", close);
    var dl = el("button", "nxst-btn nxst-apply", "Download");
    dl.type = "button";
    dl.addEventListener("click", download);
    head.append(cancel, el("strong", "", "Product Card"), dl);
    var stage = el("div", "nxst-stage");
    canvas = document.createElement("canvas");
    canvas.className = "nxst-canvas";
    stage.appendChild(canvas);
    var panel = el("div", "nxst-panels nxpc-panel412");
    var file = document.createElement("input");
    file.type = "file"; file.accept = "image/*"; file.hidden = true;
    var up = el("button", "nxst-chip on", "📷 Upload product photo");
    up.type = "button";
    up.addEventListener("click", function () { file.click(); });
    file.addEventListener("change", function () {
      var f = file.files[0]; file.value = "";
      if (!f) return;
      status("Removing background…");
      var url = URL.createObjectURL(f);
      var im = new Image();
      im.onload = function () {
        URL.revokeObjectURL(url);
        orig = im; makeCutout(); render();
        status(state.remove
          ? "Background removed ✓ adjust tolerance if needed."
          : "Photo added ✓");
      };
      im.onerror = function () {
        URL.revokeObjectURL(url);
        status("That photo could not be read.");
      };
      im.src = url;
    });
    function textIn(ph, key) {
      var inp = document.createElement("input");
      inp.type = "text"; inp.maxLength = 40;
      inp.placeholder = ph; inp.className = "nxst-text";
      inp.value = state[key];
      inp.addEventListener("input", function () {
        state[key] = inp.value; render();
      });
      return inp;
    }
    var themeRow = el("div", "nxst-row");
    Object.keys(THEMES412).forEach(function (k) {
      var b = el("button", "nxst-chip" +
        (state.theme === k ? " on" : ""),
        k[0].toUpperCase() + k.slice(1));
      b.type = "button";
      b.addEventListener("click", function () {
        state.theme = k;
        themeRow.querySelectorAll(".nxst-chip").forEach(
          function (c) { c.classList.remove("on"); });
        b.classList.add("on"); render();
      });
      themeRow.appendChild(b);
    });
    var tolWrap = el("label", "nxst-slider");
    tolWrap.appendChild(el("span", "", "BG removal"));
    var tol = document.createElement("input");
    tol.type = "range"; tol.min = "10"; tol.max = "90";
    tol.value = String(state.tol);
    tol.addEventListener("input", function () {
      state.tol = Number(tol.value);
      if (orig) { makeCutout(); render(); }
    });
    tolWrap.appendChild(tol);
    var tog = el("button", "nxst-chip on", "Remove background: ON");
    tog.type = "button";
    tog.addEventListener("click", function () {
      state.remove = !state.remove;
      tog.textContent = "Remove background: " +
        (state.remove ? "ON" : "OFF");
      tog.classList.toggle("on", state.remove);
      if (orig) { makeCutout(); render(); }
    });
    var shareBtn = el("button", "nxst-chip", "Share");
    shareBtn.type = "button";
    shareBtn.addEventListener("click", share);
    var row2 = el("div", "nxst-row");
    row2.append(up, tog, shareBtn);
    panel.append(row2, file,
      textIn("Product name", "name"),
      textIn("Price (e.g. ৳ 499)", "price"),
      textIn("Tagline", "tag"),
      themeRow, tolWrap,
      el("p", "nxst-hint nxpc-status",
        "Plain-background product photos remove cleanest."));
    root.append(head, stage, panel);
    document.body.appendChild(root);
    render();
  }
  window.openProductCard412 = function () {
    if (root) return;
    build();
  };
})();
