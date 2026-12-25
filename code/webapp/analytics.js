// Phase 359: Creator Analytics dashboard (lazy-loaded).
// Real data only, from GET /me/insights?days=7|30 — totals,
// period vs previous period, daily views chart, follower
// growth, top posts. No chart library; plain divs like the
// Phase 134 per-post insights.
(function () {
  let days = 30;
  const fmt = n => (n || 0).toLocaleString("en-US");
  const delta = (now, prev) => {
    if (!prev && !now) return "no change";
    if (!prev) return "new";
    const pct = Math.round((now - prev) * 100 / prev);
    return (pct > 0 ? "+" : "") + pct + "% vs previous";
  };
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function stat(ic, n, label, sub) {
    const c = el("div", "ca-stat");
    const v = el("div", "ca-num");
    v.innerHTML = icon(ic) + " " + fmt(n);
    c.append(v, el("div", "ca-label", label));
    if (sub) c.appendChild(el("div", "ca-sub", sub));
    return c;
  }
  function chart(daily, key, cls) {
    const max = Math.max(1, ...daily.map(d => d[key]));
    const wrap = el("div", "ca-chart");
    daily.forEach(d => {
      const col = el("div", "ca-col");
      const bw = el("div", "ca-barwrap");
      const bar = el("div", "ca-bar " + cls);
      bar.style.height =
        Math.max(2, Math.round(d[key] / max * 100)) + "%";
      bar.title = d.date + ": " + d[key];
      bw.appendChild(bar);
      col.append(bw, el("div", "ca-day",
        Number(d.date.slice(8, 10))));
      wrap.appendChild(col);
    });
    return wrap;
  }
  async function render(box) {
    box.textContent = "";
    box.appendChild(el("div", "hint", "Loading analytics…"));
    let ins;
    try {
      ins = await api("/me/insights?days=" + days);
    } catch (e) {
      box.textContent = "";
      box.appendChild(el("div", "hint",
        "Could not load analytics."));
      const rb = el("button", "wide", "Retry");
      rb.onclick = () => render(box);
      box.appendChild(rb);
      return;
    }
    box.textContent = "";
    const t = ins.totals, p = ins.period, pv = ins.previous;
    const seg = el("div", "ca-seg");
    [7, 30].forEach(d => {
      const b = el("button", "ca-seg-btn" +
        (d === days ? " active" : ""), d + " days");
      b.type = "button";
      b.onclick = () => { days = d; render(box); };
      seg.appendChild(b);
    });
    box.appendChild(seg);
    const grid = el("div", "ca-grid");
    grid.append(
      stat("eye", t.views, "Total views",
        delta(p.views, pv.views)),
      stat("users", t.followers, "Followers",
        "+" + fmt(p.followers) + " in " + days + " days"),
      stat("heart", t.likes, "Likes",
        delta(p.likes, pv.likes)),
      stat("message-circle", t.comments, "Comments",
        delta(p.comments, pv.comments)),
      stat("send", t.shares, "Shares"),
      stat("bookmark", t.saves, "Saves"),
      stat("eye", t.profile_views, "Profile views",
        delta(p.profile_views, pv.profile_views)),
      stat("chart-bar", t.engagement_rate + "%",
        "Engagement rate"));
    box.appendChild(grid);
    box.appendChild(el("div", "ca-head",
      "Views · last " + days + " days"));
    box.appendChild(chart(ins.daily, "views", "ca-bar-views"));
    if (ins.best_day) box.appendChild(el("div", "hint",
      "Best day: " + ins.best_day.date + " · " +
      fmt(ins.best_day.views) + " views"));
    box.appendChild(el("div", "ca-head",
      "Followers gained · last " + days + " days"));
    box.appendChild(chart(ins.daily, "followers",
      "ca-bar-followers"));
    box.appendChild(el("div", "ca-head", "Top posts"));
    if (!ins.top_posts.length)
      box.appendChild(el("div", "hint",
        "No posts yet — publish your first post to see " +
        "analytics here."));
    ins.top_posts.forEach(tp => {
      const r = el("button", "sheet-row ca-top");
      r.type = "button";
      const line = el("span", "ca-top-cap",
        tp.caption_excerpt || "(no caption)");
      const meta = el("span", "ca-top-meta",
        fmt(tp.views) + " views · " + fmt(tp.likes) +
        " likes · " + fmt(tp.comments) + " comments");
      r.append(line, meta);
      r.onclick = () => openTopPost(tp.id);
      box.appendChild(r);
    });
    box.appendChild(el("div", "hint ca-note",
      "Views count each member once. Follower growth counts " +
      "follows still active today."));
  }
  window.openCreatorAnalytics = function () {
    const sheet = $("reel-sheet");
    sheet.innerHTML = "";
    const title = el("div", "sheet-title");
    title.innerHTML = icon("chart-bar") + " Creator Analytics";
    sheet.appendChild(title);
    const box = el("div", "ca-box");
    sheet.appendChild(box);
    const close = el("button", "sheet-row", "✕ Close");
    close.onclick = () => closeReelMenu();
    sheet.appendChild(close);
    showReelSheet();
    render(box);
  };
})();
