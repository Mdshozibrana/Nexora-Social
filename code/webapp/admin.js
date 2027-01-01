// Phase 358: Admin Panel (lazy module, app.js ceiling-safe).
// Loaded by loadAdmin() in app.js only when an admin opens
// the panel; never for members. Uses app.js globals (api, me,
// $, setStatus, icon, themeState, relTime, statCard, ...).
// Top-level wiring below runs on first load, when showView
// has re-attached #view-admin to the DOM (Phase 271).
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
  "cp-sec-memberview": [wireMemberView373],
  "cp-sec-sidebarbuilder": [loadSidebarBuilder375],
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
const subs={"site":"Switches","backup":"Backup","earnings":"Earnings","payouts":"Payouts","services":"Review orders","challenge":"Winners","dash":"Growth","top":"Top this week","scheduled":"Posts queue","reports":"Attention","members":"Community","memberview":"Profile + activity","verifs":"Tick requests","verify":"Give blue tick","official":"Official account","managed":"Managed users","content":"Latest posts","comments":"Comments","designs-top":"Best designs","designs":"Gallery","broadcast":"Message all","announce":"Member news","audit":"Admin actions","banned":"Word filter","security":"Security events","health":"Status"};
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
  row.className = "card admin-row vbu-row372";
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
  // Phase 372: members found by name may have no @username.
  const who372 = u.username ? "@" + u.username : u.first_name;
  if (!confirm(action === "grant"
      ? "Give the blue tick to " + who372 + " for " + durLabel + "?"
      : "Remove the blue tick from " + who372 + "?")) return;
  try {
    const body = { telegram_id: u.telegram_id, action };
    if (u.username) body.username = u.username;
    if (action === "grant") body.duration = duration || "30d";
    const r = await api("/admin/verify-by-username", { method: "POST",
      body: JSON.stringify(body) });
    if (st) st.textContent = r.changed
      ? (r.is_verified ? "Blue tick granted for " + durLabel + " \u2713."
                       : "Blue tick removed.")
      : "Already " + (r.is_verified ? "verified." : "not verified.");
    searchVbu(true);
  } catch (e) {
    if (st) st.textContent = (e && typeof e.message === "string" &&
        e.message && !/^API \d+$/.test(e.message))
      ? e.message : "Could not change verification.";
  }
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

window.nxAdmin358 = { loadAdmin, auroraAdminTheme };

// Phase 373: Member view — profile as the member sees it +
// activity, read-only; optional labelled act-as (30 min,
// audit-logged, TOTP-gated start, one-tap exit in banner).
function wireMemberView373() {
  const go = $("mv373-go"), q = $("mv373-q");
  if (!go || go.dataset.wired) return;
  go.dataset.wired = "1";
  const search = async () => {
    const box = $("mv373-results"), st = $("mv373-status");
    box.innerHTML = ""; st.textContent = "Searching…";
    try {
      const r = await api("/admin/users?q="
        + encodeURIComponent(q.value.trim()) + "&limit=20");
      st.textContent = r.users.length ? "" : "No member found.";
      r.users.forEach(u => {
        const row = document.createElement("div");
        row.className = "card admin-row mv373-row";
        const info = document.createElement("div");
        info.className = "admin-info";
        const t = document.createElement("div");
        t.className = "admin-title";
        t.textContent = u.first_name
          + (u.username ? " (@" + u.username + ")" : "")
          + " · ID " + u.telegram_id;
        const sub = document.createElement("div");
        sub.className = "admin-sub";
        sub.textContent = u.points + " points · seen "
          + relTime(u.last_seen_at);
        info.append(t, sub);
        const btn = document.createElement("button");
        btn.type = "button"; btn.textContent = "View";
        btn.onclick = () => loadMemberView373(u.telegram_id);
        row.append(info, btn); box.appendChild(row);
      });
    } catch (e) { st.textContent = "Could not search members."; }
  };
  go.onclick = search;
  q.onkeydown = e => { if (e.key === "Enter") search(); };
}
async function loadMemberView373(id) {
  const box = $("mv373-detail"), st = $("mv373-status");
  box.innerHTML = ""; st.textContent = "Loading…";
  try {
    const d = await api("/admin/users/" + id + "/preview373");
    st.textContent = "";
    const pr = d.profile, ac = d.activity, pe = pr.personal || {};
    const card = document.createElement("div");
    card.className = "card mv373-card";
    const lab = document.createElement("div");
    lab.className = "mv373-label";
    lab.textContent = d.label373
      + " · read-only · audit-logged";
    const name = document.createElement("div");
    name.className = "admin-title";
    name.textContent = pr.first_name
      + (pr.username ? " (@" + pr.username + ")" : "")
      + (pr.is_verified ? " ✓" : "")
      + (pr.is_private ? " · private" : "")
      + (pr.is_banned ? " · banned" : "");
    const bio = document.createElement("p");
    bio.className = "hint"; bio.textContent = pr.bio || "No bio.";
    const lines = [
      ["Posts / followers / following",
       pr.posts + " / " + pr.followers + " / " + pr.following],
      ["Points", pr.points],
      ["Profile completion",
       (pe.completion ? pe.completion.percent + "% (" +
        pe.completion.done + " of " + pe.completion.total + ")"
        : "—")],
      ["Profession", pe.profession || "—"],
      ["Location", (pe.location || "—")
       + (pe.location ? (pe.show_location ? " (shown)"
                                          : " (private)") : "")],
      ["Phone", (pe.phone || "—")
       + (pe.phone ? (pe.show_phone ? " (shown)"
                                    : " (private)") : "")],
      ["Gmail", (pe.email || "—")
       + (pe.email ? (pe.show_email ? " (shown)"
                                    : " (private)") : "")],
      ["Date of birth", (pe.date_of_birth || "—")
       + (pe.date_of_birth ? (pe.show_dob ? " (shown)"
                                          : " (private)") : "")],
      ["Website", pe.website || "—"],
      ["Interests", pe.interests || "—"],
      ["Language", pe.language || "—"],
      ["Joined", relTime(ac.joined)],
      ["Last seen", relTime(ac.last_seen)],
      ["Country", ac.country || "—"],
      ["Comments / likes given / stories",
       ac.comments + " / " + ac.likes_given + " / " + ac.stories],
      ["Messages sent (count only)", ac.messages_sent],
      ["Time in app", Math.round(ac.seconds_total / 60)
       + " min total · " + Math.round(ac.seconds_today / 60)
       + " min today · " + ac.active_days + " active days"],
    ];
    card.append(lab, name, bio);
    lines.forEach(([k, v]) => {
      const row = document.createElement("div");
      row.className = "mv373-line";
      const kk = document.createElement("span");
      kk.className = "mv373-k"; kk.textContent = k;
      const vv = document.createElement("span");
      vv.textContent = String(v);
      row.append(kk, vv); card.appendChild(row);
    });
    const recent = (title, items, fmt) => {
      if (!items.length) return;
      const h = document.createElement("div");
      h.className = "admin-title"; h.textContent = title;
      card.appendChild(h);
      items.forEach(it => {
        const r = document.createElement("p");
        r.className = "hint"; r.textContent = fmt(it);
        card.appendChild(r);
      });
    };
    recent("Recent posts", ac.recent_posts,
      r => "· " + (r.caption || r.type) + " — "
        + relTime(r.created_at));
    recent("Recent comments", ac.recent_comments,
      r => "· " + r.text + " — " + relTime(r.created_at));
    recent("Recent points", ac.recent_points,
      r => "· " + (r.amount > 0 ? "+" : "") + r.amount + " "
        + r.reason + " — " + relTime(r.created_at));
    const act = document.createElement("button");
    act.type = "button"; act.className = "wide mv373-act";
    act.textContent = "Act as " + pr.first_name
      + " (30 min, audit-logged)";
    act.onclick = async () => {
      if (!confirm("Act in " + pr.first_name + "'s account? "
        + "Everything you do is theirs, labelled on screen "
        + "and audit-logged. It ends in 30 minutes or when "
        + "you tap Stop.")) return;
      act.disabled = true;
      try {
        const r = await api("/admin/users/" + id
          + "/act-as373/start", { method: "POST", body: "{}" });
        startActAs(id, pr.first_name, r.token);
      } catch (e) {
        act.disabled = false;
        st.textContent = (e && e.message)
          || "Could not start act-as.";
      }
    };
    card.appendChild(act);
    box.appendChild(card);
  } catch (e) {
    st.textContent = (e && e.message) || "Could not load member.";
  }
}

// Phase 375: Sidebar Builder admin (safe no-code).
let sb375Items = [], sb375Pages = [], sb375Icons = [];
async function loadCodeUpload402(){
  const sec=$("cp-sec-sidebarbuilder"); if(!sec||$("code402-box"))return;
  const box=document.createElement("div");box.id="code402-box";
  box.innerHTML="<h4>Code Upload (safe, staged)</h4>"+
   "<p>Upload code zip/file inside the bot. Validated + hashed + audit-logged. "+
   "Never executed automatically — deploy stays GitHub to Render.</p>"+
   '<input type="file" id="code402-file" accept=".py,.js,.css,.html,.json,.md,.txt,.zip">'+
   '<button type="button" id="code402-up">Upload code</button>'+
   '<div id="code402-status"></div><div id="code402-list"></div>';
  sec.appendChild(box);
  const render=async()=>{try{const r=await api("/admin/code-upload");
    $("code402-list").innerHTML=(r.uploads||[]).map(u=>
     "<div>"+esc375(u.filename)+" · "+u.size+"B · "+esc375(u.status)+
     " · "+esc375(u.report)+"</div>").join("");}catch(e){}};
  $("code402-up").onclick=async()=>{
    const f=$("code402-file").files[0];const st=$("code402-status");
    if(!f){st.textContent="Pick a file first.";return;}
    const fd=new FormData();fd.append("file",f);
    try{const r=await apiFormProgress("/admin/code-upload",fd);
      st.textContent="Staged: "+r.filename+" — "+r.report;render();}
    catch(e){st.textContent="Refused: "+(e.message||e);}};
  render();
}
async function loadSidebarBuilder375() {
  loadCodeUpload402();
  const st = $("sb375-status");
  try {
    const r = await api("/admin/sidebar-items");
    sb375Items = r.items || []; sb375Pages = r.pages || [];
    sb375Icons = r.icons || [];
    renderSb375();
    if (st) st.textContent = sb375Items.length + " item(s).";
  } catch (e) { if (st) st.textContent = "Could not load."; }
}
function renderSb375() {
  const box = $("sb375-list"); if (!box) return;
  box.innerHTML = "";
  sb375Items.forEach((it, i) => {
    const row = document.createElement("div");
    row.className = "sb375-row";
    const opts = (list, val) => list.map(v =>
      '<option value="' + esc375(v) + '"'
      + (v === val ? " selected" : "") + ">" + esc375(v)
      + "</option>").join("");
    row.innerHTML =
      '<input data-f="name" placeholder="Name" value="'
      + esc375(it.name) + '">'
      + '<input data-f="group" placeholder="Group (optional)" value="'
      + esc375(it.group || "") + '">'
      + '<select data-f="icon">' + opts(sb375Icons, it.icon)
      + "</select>"
      + '<select data-f="kind"><option value="page"'
      + (it.kind === "page" ? " selected" : "")
      + '>Page</option><option value="link"'
      + (it.kind === "link" ? " selected" : "")
      + ">Link</option></select>"
      + '<input data-f="target" placeholder="page name or https://…" value="'
      + esc375(it.target) + '">'
      + '<input data-f="order" type="number" value="'
      + (it.order || 0) + '">'
      + '<label><input data-f="enabled" type="checkbox"'
      + (it.enabled ? " checked" : "") + "> On</label>"
      + '<button type="button" data-del="1">Remove</button>';
    row.querySelectorAll("[data-f]").forEach(el => {
      el.onchange = () => {
        const f = el.dataset.f;
        sb375Items[i][f] = f === "enabled" ? el.checked
          : f === "order" ? Number(el.value) : el.value;
      };
    });
    row.querySelector("[data-del]").onclick = () => {
      sb375Items.splice(i, 1); renderSb375();
    };
    box.appendChild(row);
  });
  const add = $("sb375-add"), save = $("sb375-save");
  if (add) add.onclick = () => {
    sb375Items.push({ name: "New item", group: "",
      icon: "star", kind: "page", target: "feed",
      order: sb375Items.length + 1, enabled: true });
    renderSb375();
  };
  if (save) save.onclick = async () => {
    const st = $("sb375-status");
    try {
      const r = await api("/admin/sidebar-items",
        { method: "POST", body: { items: sb375Items } });
      sb375Items = r.items || [];
      renderSb375();
      if (st) st.textContent =
        "Saved — live in the user sidebar now.";
      if (typeof loadSidebar375 === "function")
        loadSidebar375();
    } catch (e) {
      if (st) st.textContent =
        "Could not save: " + (e.message || e);
    }
  };
}

function esc375(v){return String(v==null?"":v).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");}
