// Phase 344: Photo Studio — lazy in-app photo editor.
// Loaded on first Edit tap via loadVendor (app.js ceiling).
// Research core (Snapseed/Picsart/VSCO): filters, tune
// sliders, crop/rotate, stickers, text, frames. Canvas
// based; original preserved until Apply; edited photo
// posts through the existing upload path.
(function () {
  "use strict";
  var FILTERS = {
    none: "", film: "sepia(.35) contrast(1.05)",
    vivid: "saturate(1.45) contrast(1.1)",
    warm: "sepia(.45) saturate(1.2) hue-rotate(-8deg)",
    cool: "saturate(1.1) hue-rotate(12deg) brightness(1.03)",
    mono: "grayscale(1) contrast(1.12)",
    fade: "brightness(1.12) contrast(.85) saturate(.75)"
  };
  var FRAMES = { none: "", white: "#FFFFFF", sky: "#7FC8F8",
    navy: "#0B3C8C", pink: "#F7A8C4" };
  var STICKERS = ["❤️", "🔥", "⭐", "😀", "😍",
    "🎉", "🌸", "🐱", "👍", "✨"];
  function filterCss(s) {
    var parts = [];
    if (FILTERS[s.filter]) parts.push(FILTERS[s.filter]);
    if (s.bright !== 100) parts.push("brightness(" + s.bright / 100 + ")");
    if (s.contrast !== 100) parts.push("contrast(" + s.contrast / 100 + ")");
    if (s.sat !== 100) parts.push("saturate(" + s.sat / 100 + ")");
    return parts.length ? parts.join(" ") : "none";
  }
  // Centre-crop rect for ratio (w/h) inside a w x h image.
  function cropRect(w, h, ratio) {
    if (!ratio) return { x: 0, y: 0, w: w, h: h };
    var r = w / h;
    if (r > ratio) { var cw = Math.round(h * ratio);
      return { x: Math.round((w - cw) / 2), y: 0, w: cw, h: h }; }
    var ch = Math.round(w / ratio);
    return { x: 0, y: Math.round((h - ch) / 2), w: w, h: ch };
  }
  function freshState() {
    return { filter: "none", bright: 100, contrast: 100,
      sat: 100, ratio: 0, rot: 0, frame: "none",
      stickers: [], text: "", textColor: "#FFFFFF" };
  }
  window.__nxStudio = { FILTERS: FILTERS, FRAMES: FRAMES,
    STICKERS: STICKERS, filterCss: filterCss,
    cropRect: cropRect, freshState: freshState };

  var img = null, state = freshState(), onApply = null;
  var root = null, canvas = null, drag = null, mascotImg = null;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function rotated() {
    var c = document.createElement("canvas");
    var swap = state.rot % 180 !== 0;
    c.width = swap ? img.naturalHeight : img.naturalWidth;
    c.height = swap ? img.naturalWidth : img.naturalHeight;
    var x = c.getContext("2d");
    x.translate(c.width / 2, c.height / 2);
    x.rotate(state.rot * Math.PI / 180);
    x.drawImage(img, -img.naturalWidth / 2, -img.naturalHeight / 2);
    return c;
  }
  function render(target, cap) {
    var src = rotated();
    var cr = cropRect(src.width, src.height, state.ratio);
    var scale = Math.min(1, cap / Math.max(cr.w, cr.h));
    target.width = Math.max(1, Math.round(cr.w * scale));
    target.height = Math.max(1, Math.round(cr.h * scale));
    var x = target.getContext("2d");
    x.filter = filterCss(state);
    x.drawImage(src, cr.x, cr.y, cr.w, cr.h,
      0, 0, target.width, target.height);
    x.filter = "none";
    var fc = FRAMES[state.frame];
    if (fc) {
      var bw = Math.max(6, Math.round(target.width * 0.035));
      x.strokeStyle = fc; x.lineWidth = bw;
      x.strokeRect(bw / 2, bw / 2,
        target.width - bw, target.height - bw);
    }
    state.stickers.forEach(function (st) {
      var px = st.x * target.width, py = st.y * target.height;
      var size = Math.round(target.width * 0.16);
      if (st.mascot && mascotImg) {
        x.drawImage(mascotImg, px - size / 2, py - size / 2, size, size);
      } else {
        x.font = size + "px sans-serif";
        x.textAlign = "center"; x.textBaseline = "middle";
        x.fillText(st.emoji, px, py);
      }
    });
    if (state.text) {
      var fs = Math.max(18, Math.round(target.width * 0.07));
      x.font = "600 " + fs + "px sans-serif";
      x.textAlign = "center"; x.textBaseline = "middle";
      x.shadowColor = "rgba(0,0,0,.55)"; x.shadowBlur = fs / 6;
      x.fillStyle = state.textColor;
      x.fillText(state.text, target.width / 2,
        target.height - fs * 0.95, target.width * 0.92);
      x.shadowBlur = 0;
    }
  }
  function preview() { if (img && canvas) render(canvas, 900); }

  function chipRow(items, get, set) {
    var row = el("div", "nxst-row");
    items.forEach(function (it) {
      var b = el("button", "nxst-chip", it.label);
      b.type = "button";
      if (get() === it.value) b.classList.add("on");
      b.addEventListener("click", function () {
        set(it.value);
        row.querySelectorAll(".nxst-chip").forEach(function (c) {
          c.classList.remove("on"); });
        b.classList.add("on");
        preview();
      });
      row.appendChild(b);
    });
    return row;
  }
  function slider(label, key) {
    var wrap = el("label", "nxst-slider");
    wrap.appendChild(el("span", "", label));
    var inp = document.createElement("input");
    inp.type = "range"; inp.min = "50"; inp.max = "150";
    inp.value = String(state[key]);
    inp.addEventListener("input", function () {
      state[key] = Number(inp.value); preview();
    });
    wrap.appendChild(inp);
    return wrap;
  }
  function build() {
    root = el("div", "nxst");
    root.id = "nx-studio";
    var head = el("div", "nxst-head");
    var cancel = el("button", "nxst-btn", "Cancel");
    cancel.type = "button";
    cancel.addEventListener("click", close);
    var apply = el("button", "nxst-btn nxst-apply", "Apply ✓");
    apply.type = "button";
    apply.addEventListener("click", doApply);
    head.append(cancel, el("strong", "", "Photo Studio"), apply);
    var stage = el("div", "nxst-stage");
    canvas = document.createElement("canvas");
    canvas.className = "nxst-canvas";
    stage.appendChild(canvas);
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", function () { drag = null; });
    canvas.addEventListener("dblclick", function (ev) {
      var i = hitSticker(relPos(ev));
      if (i >= 0) { state.stickers.splice(i, 1); preview(); }
    });
    var tabs = el("div", "nxst-tabs");
    var panels = el("div", "nxst-panels");
    var defs = [
      ["Filters", function () {
        return chipRow(Object.keys(FILTERS).map(function (k) {
          return { label: k === "none" ? "Original"
            : k[0].toUpperCase() + k.slice(1), value: k };
        }), function () { return state.filter; },
          function (v) { state.filter = v; });
      }],
      ["Tune", function () {
        var d = el("div", "");
        d.append(slider("Brightness", "bright"),
          slider("Contrast", "contrast"),
          slider("Saturation", "sat"));
        return d;
      }],
      ["Crop", function () {
        var d = el("div", "");
        d.appendChild(chipRow([
          { label: "Original", value: 0 },
          { label: "1:1", value: 1 },
          { label: "4:5", value: 0.8 },
          { label: "16:9", value: 16 / 9 },
          { label: "9:16", value: 9 / 16 }
        ], function () { return state.ratio; },
          function (v) { state.ratio = v; }));
        var rot = el("button", "nxst-chip", "↻ Rotate");
        rot.type = "button";
        rot.addEventListener("click", function () {
          state.rot = (state.rot + 90) % 360; preview();
        });
        var row = el("div", "nxst-row"); row.appendChild(rot);
        d.appendChild(row);
        return d;
      }],
      ["Stickers", function () {
        var row = el("div", "nxst-row");
        STICKERS.forEach(function (e) {
          var b = el("button", "nxst-chip nxst-emoji", e);
          b.type = "button";
          b.addEventListener("click", function () {
            state.stickers.push({ emoji: e, x: 0.5, y: 0.4 });
            preview();
          });
          row.appendChild(b);
        });
        var m = el("button", "nxst-chip", "Nexa");
        m.type = "button";
        m.addEventListener("click", function () {
          state.stickers.push({ mascot: true, x: 0.5, y: 0.4 });
          preview();
        });
        row.appendChild(m);
        var hint = el("p", "nxst-hint",
          "Tap to add, drag to move, double-tap a sticker to remove it.");
        var d = el("div", ""); d.append(row, hint);
        return d;
      }],
      ["Text", function () {
        var d = el("div", "");
        var inp = document.createElement("input");
        inp.type = "text"; inp.maxLength = 60;
        inp.placeholder = "Write on the photo…";
        inp.className = "nxst-text";
        inp.value = state.text;
        inp.addEventListener("input", function () {
          state.text = inp.value; preview();
        });
        d.appendChild(inp);
        d.appendChild(chipRow(
          ["#FFFFFF", "#0B3C8C", "#7FC8F8", "#F7A8C4", "#FFD93D"]
            .map(function (c) { return { label: "●", value: c }; }),
          function () { return state.textColor; },
          function (v) { state.textColor = v; }));
        return d;
      }],
      ["Frame", function () {
        return chipRow(Object.keys(FRAMES).map(function (k) {
          return { label: k === "none" ? "No frame"
            : k[0].toUpperCase() + k.slice(1), value: k };
        }), function () { return state.frame; },
          function (v) { state.frame = v; });
      }]
    ];
    defs.forEach(function (def, i) {
      var t = el("button", "nxst-tab" + (i === 0 ? " on" : ""), def[0]);
      t.type = "button";
      var panel = el("div", "nxst-panel");
      panel.hidden = i !== 0;
      panel.appendChild(def[1]());
      t.addEventListener("click", function () {
        tabs.querySelectorAll(".nxst-tab").forEach(function (c) {
          c.classList.remove("on"); });
        panels.querySelectorAll(".nxst-panel").forEach(function (p) {
          p.hidden = true; });
        t.classList.add("on"); panel.hidden = false;
      });
      tabs.appendChild(t);
      panels.appendChild(panel);
    });
    root.append(head, stage, tabs, panels);
    document.body.appendChild(root);
  }
  function relPos(ev) {
    var r = canvas.getBoundingClientRect();
    return { x: (ev.clientX - r.left) / r.width,
      y: (ev.clientY - r.top) / r.height };
  }
  function hitSticker(p) {
    for (var i = state.stickers.length - 1; i >= 0; i--) {
      var st = state.stickers[i];
      if (Math.abs(st.x - p.x) < 0.11 &&
          Math.abs(st.y - p.y) < 0.11) return i;
    }
    return -1;
  }
  function onDown(ev) {
    var i = hitSticker(relPos(ev));
    if (i >= 0) { drag = state.stickers[i];
      canvas.setPointerCapture(ev.pointerId); }
  }
  function onMove(ev) {
    if (!drag) return;
    var p = relPos(ev);
    drag.x = Math.min(0.97, Math.max(0.03, p.x));
    drag.y = Math.min(0.97, Math.max(0.03, p.y));
    preview();
  }
  function close() {
    if (root) root.remove();
    root = null; canvas = null; img = null; onApply = null;
  }
  function doApply() {
    if (!img) return;
    var out = document.createElement("canvas");
    render(out, 2048);  // quality clear, original size kept
    out.toBlob(function (blob) {
      if (!blob) return;
      var f = new File([blob], "nexora-studio.jpg",
        { type: "image/jpeg" });
      var cb = onApply;
      close();
      if (cb) cb(f);
    }, "image/jpeg", 0.92);
  }
  window.openPhotoStudio = function (file, cb) {
    if (!file) return;
    state = freshState();
    onApply = cb;
    if (!mascotImg) {
      mascotImg = new Image();
      mascotImg.src = "nexa/idle.webp";
      mascotImg.onload = preview;
    }
    var url = URL.createObjectURL(file);
    img = new Image();
    img.onload = function () {
      URL.revokeObjectURL(url);
      build();
      preview();
    };
    img.onerror = function () {
      URL.revokeObjectURL(url);
      if (cb) cb(file);  // unreadable image: keep original
    };
    img.src = url;
  };
})();
