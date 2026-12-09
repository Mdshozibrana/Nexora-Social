"""Phase-267 tests: Admin Panel detach fix — #view-admin leaves
the DOM when it is not the current view.

Owner report (Dec 9 ~12:00 Dhaka): "এখনো ঠিক হয়নি" — the 266
fold fix did not fix it. A fresh screenshot at 12:43 shows the
SAME ghosting as 08:25: folded Admin Panel headers ("> Site
Backup", "> Earnings", "> This week — top posts & members",
"> Open reports", plus ">" marks down the whole left edge)
painting behind the Feed (composer open, pills, Zakir post).
The fold itself is intact (headers only, no bodies visible).
The owner confirmed at 13:09 that his phone runs V266
(Settings -> About reads the loaded app.js tag), so the
ghosting is a proven bug in the current live build, not a
stale cache.

Verified findings (Dec 9, before the 267 brief): no code path
unhides #view-admin outside showView("admin"); no .hidden=false
targets a view; the only !important display rules are the two
[hidden] rules; no cloneNode anywhere; nothing moves the
h3.admin-sec headers. The ghost headers show NO pill background
and sit ~10px left of normal flow with ~120px pitch (vs ~67px
for folded h3s in flow) — this is NOT a live layout of the admin
view; it is a stale/composited layer of it that the phone's
WebView keeps painting. The 266 hardening (visibility /
content-visibility on hidden views) did not stop it, so the fix
must be structural, not another paint hint.

Fix: DETACH #view-admin from the DOM whenever it is not the
current view (re-insert at its original position, last child of
#app-scroll, on showView("admin")). A node that is not in the
document cannot paint — no compositor layer, no stale tile, no
race, no CSS override can render it. Scope: ONLY #view-admin
(Videos is a fixed overlay with reel observers, Games hold
canvases — both must stay in the DOM; no other view ever
ghosted). Listeners live on the nodes and survive remove();
the fold wiring flag (root.dataset.cpFoldWired) and cpLoadedFns
stay as-is; the fold state is untouched by the move. Detach
sets hidden FIRST (the Phase 266 TOTP timer guard reads
view.hidden). Boot detaches in loadMe() before maybeOpenAdmin()
(boot never calls showView, so without this the admin subtree
would sit hidden-but-in-the-DOM from the first load).

CORRECTION found while writing the 267 harness (documented,
deliberate): the attach before showView's hide loop MUST be
unconditional. A conditional `if (name === "admin") adminAttach()`
leaves a detached admin in place on feed -> services (or any
non-admin) navigation, and the loop throws on $("view-admin")
=== null partway, leaving later views visible. adminAttach()
no-ops when nothing is detached, and the node stays hidden
throughout, so the transient re-attach cannot paint. The hide
loop text itself is byte-identical (test_phase266.py pins it),
and the 266 TOTP timer guard (`if (view.hidden) return;`) still
works: detach sets hidden first, so a mid-verify navigate-away
skips the loadAdmin() re-entry exactly as before.

Guards (all null hazards the detach creates): loadAdmin no-ops
while detached (`if (!$("view-admin")) return;` — every caller
is provably attached-only, but loadAdminStats has no null guard
of its own); pull-to-refresh current() and syncSidebarActive()
both scan views including the detached admin, so both finds are
null-guarded (`el && !el.hidden`). The TOTP gate lives INSIDE
#view-admin: navigating away mid-verify detaches the view WITH
the gate inside it; the 266 timer restores the recorded states
on the detached nodes and skips loadAdmin(); returning to admin
re-attaches with the recorded states intact — no dead gate, no
blank panel (harness H3 drives exactly this sequence through
the REAL showView).

Ceiling: NO re-base. app.js was 619,705 bytes on disk after 266
against the 621,000 ceiling; the detach + guards added 1,254
bytes (620,959 bytes on disk; Python len 618,572). Ceiling stays
621,000 — re-pinned nowhere, because it did not move.

Harness lesson (266, re-learned here): the stub's getElementById
AUTO-CREATES missing ids, but the app's $() uses it for existence
checks — the 266 harness fences 'totp-gate'/'totp-card' to
real-DOM semantics. Phase 267 adds the same fence for
'view-admin' itself (null while detached); without it the stub
hands back a phantom empty view and the B1b2 check throws on
children[1].id. The 267 harness also drives the REAL showView
for the B preamble (adminAttach alone would leave hidden=true
from the boot detach, and the 266 timer guard reads view.hidden
— showView's loop is what clears it). And the B preamble must
run AFTER the B0b setup check: showView fires loadAdmin ->
totpGateAdmin, and the gate hiding the children early would fail
it. The 267 harness builds the real shell (#app-scroll with all
24 view sections, admin last) so the structural assertions
(document.contains) are meaningful.

- 1. Versions ?v=267, routes 226, backup 63, health 267, ceiling
   621000, sprite 60.
- 2. Markers (detach/attach helpers, unconditional re-attach,
   detach after hiding, boot detach, loadAdmin guard, PTR +
   sidebar guards; 266 gate + loop + hidden-view CSS still stand;
   fold intact, loadAdmin chrome-only).
- 3. Server end-to-end: no new route; /health 200.
- 4. Node harness: positive (real showView + detach in a vm,
   stub DOM) + negative control (pinned to c7c807d7).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (266 gate, 265 fold, 264 challenge,
   263 wiring, 259 tick, 258 services, 224 nav, 253 VBU, 255
   photo, 251 DM, 261 Shorts, 165/194 gate) still stand.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import urllib.parse
from datetime import date, datetime, timedelta
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase267.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase267.db"):
    os.remove("test_phase267.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


ADMIN = H(777, "Owner")
AYESHA = H(601, "Ayesha", "ayesha")

# --- 1. Version pins: ?v=267, routes 226, backup 63, health 267. --------
assert HTML.count("?v=267") == 5, HTML.count("?v=267")
assert ("?v=26" + "6") not in HTML
assert JS.count("?v=267") == 4, JS.count("?v=267")
assert ("?v=26" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=267"' in BOT
assert ("/?v=26" + "6") not in BOT
assert "games.js?v=267" in HTML
assert "style.css?v=267" in HTML
assert _health_version() == 267, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 226, len(paths)
assert "/admin/stats" in paths
assert "/admin/challenge/completions" in paths
assert len(_BACKUP_TABLES) == 63, len(_BACKUP_TABLES)
assert len(JS) < 621000, len(JS)
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=267, routes 226, backup 63, health 267, "
      "ceiling 621000, sprite 60 OK")

# --- 2. Markers. -----------------------------------------------------------
# Detach (267): admin leaves the DOM when it is not current.
assert "let detachedAdmin = null;" in JS
assert "function adminDetach() {" in JS
assert "function adminAttach() {" in JS
assert "v.hidden = true; // Phase 267: hidden first" in JS
assert "detachedAdmin = v;" in JS
assert "v.remove();" in JS
assert "if (sc) sc.appendChild(detachedAdmin);" in JS
assert "detachedAdmin = null;" in JS
# Unconditional re-attach before the hide loop (a conditional would
# throw on feed -> services: the loop must find #view-admin).
assert "adminAttach();" in JS
assert 'if (name === "admin") adminAttach();' not in JS
assert 'if (name !== "admin") adminDetach();' in JS
# Boot detaches in loadMe before maybeOpenAdmin.
assert "adminDetach(); // Phase 267: admin out of the DOM at boot" in JS
# loadAdmin no-ops while detached.
assert 'if (!$("view-admin")) return;' in JS
# PTR current() + syncSidebarActive() null-guarded scans.
assert '.find(v => { const el = $("view-" + v); return el && !el.hidden; });' in JS
assert '.find(v => { const el = $("view-" + v); return el && !el.hidden; }) || "feed";' in JS
# #view-admin is still the last child of #app-scroll in the shell.
assert "</section>\n</div><!-- /#app-scroll -->" in HTML
assert HTML.index('id="view-settings"') < HTML.index('id="view-admin"')
# Gate records hidden states, restores them exactly, guards the timer.
assert "const gateHidden = new Map();" in JS
assert "gateHidden.set(el, el.hidden)" in JS
assert 'if (el.id !== "totp-card") el.hidden = true' in JS
assert "gateHidden.forEach((wasHidden, el) => { el.hidden = wasHidden; });" in JS
assert "if (view.hidden) return;" in JS
# The blind unhide is gone (split form: the old line must not appear).
assert "[...view.children].forEach(el => { el.hidden = false; });" not in JS
# Gate slice (165 extractor shape): no bare currentView — the guard
# uses view.hidden because the 165/166/194 stubs do not define it.
_gs = JS.index("// Phase 164 (H1): authenticator gate")
_ge0 = JS.index("async function loadAdmin()")
_gf = JS.find("// Phase 265: Admin Panel fold")
_ge = _gf if (_gf != -1 and _gf < _ge0) else _ge0
_gate_src = JS[_gs:_ge]
assert "currentView" not in _gate_src
# showView hide loop covers all 24 views incl. admin.
assert '["feed", "videos", "designs", "search", "tasks", "leaderboard", "profile", "saved", "shared", "games", "game", "admin", "notifications", "messages", "chat", "assistant", "nearby", "qr", "trending", "settings", "blood", "skills", "habits", "services"]' in JS
assert '$("view-" + v).hidden = v !== name;' in JS
# Hidden-view CSS hardening (and no weight/radius in the new rule).
assert 'section[id^="view-"][hidden]' in CSS
assert "content-visibility: hidden" in CSS
assert "visibility: hidden !important" in CSS
_view_rule = [ln for ln in CSS.split("\n")
              if 'section[id^="view-"][hidden]' in ln]
assert len(_view_rule) == 1, _view_rule
assert "font-weight" not in _view_rule[0]
assert "999px" not in _view_rule[0]
# Fold intact (265): 24 folded bodies, map, engine, chrome-only loadAdmin.
assert HTML.count('class="cp-body"') == 24, HTML.count('class="cp-body"')
assert HTML.count('class="cp-chev"') == 24, HTML.count('class="cp-chev"')
assert len(re.findall(r'<div class="cp-body"[^>]*hidden>', HTML)) == 24
assert "const CP_FOLD_LOADERS = {" in JS
assert "function cpExpand(secId) {" in JS
assert "function cpToggle(secId) {" in JS
assert "function cpJumpTo(targetId) {" in JS
assert "function wireCpFold() {" in JS
_la = JS.index("  if (!me || !me.is_admin) return;")
_la_end = JS.index("\n}\n", _la)
_la_tail = JS[_la:_la_end]
assert "loadAdminStats();" in _la_tail
assert "wireCpFold();" in _la_tail
for _call in ("loadEarnings();", "loadDashboard();",
              "loadAdminOverview();", "loadAdminReports();",
              "refreshAdminMembers();", "loadVerifications();",
              "loadPayouts();", "loadServicesAdmin();",
              "loadAdminChallenge();", "loadManaged();",
              "loadAdminComments();", "prefillOfficial();",
              "loadAdminPosts();", "loadSiteControls();",
              "loadAuditLog();", "loadBannedWords();",
              "loadSecurityLog();", "loadHealth();",
              "loadAdminDesigns();", "loadBackupStatus();",
              "loadAutoBackup();", "loadBroadcasts();"):
    assert _call not in _la_tail, _call
# No new route and no new table in this phase.
assert '@app.get("/admin/fold' not in MAIN
assert '@app.post("/admin/fold' not in MAIN
print("2. markers (detach/attach, unconditional re-attach, boot "
      "detach, loadAdmin guard, PTR + sidebar guards, gate "
      "record/restore/guard, no blind unhide, no currentView, "
      "showView loop, hidden-view CSS, fold intact) OK")

# --- 3. Server end-to-end: no new route; /health 200. ----------------------
r = c.get("/health")
assert r.status_code == 200, r.text
assert r.json().get("ok") is True, r.text
print("3. server end-to-end (routes 226, /health 200) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase267_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase267_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-267 tree is pinned to c7c807d7 — HEAD will carry
    # the 267 fix after this phase commits, so a HEAD:
    # reconstruction would BE the 267 files and the harness would
    # pass on them. Same durable shape as
    # 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/265.
    # main.py is extracted too: the harness D-checks read it.
    blob = subprocess.run(["git", "show", f"c7c807d7:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase267_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-267 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL H0. detach markers (helpers, showView, guards, boot)" in r.stdout, r.stdout
assert "FAIL H1. boot detaches #view-admin from the DOM" in r.stdout, r.stdout
assert "FAIL H2b. showView(\"feed\") detaches #view-admin (not in document)" in r.stdout, r.stdout
assert "FAIL H4. exactly ONE view in the document and visible after showView(\"feed\")" in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=267, 0x ?v=266" in r.stdout, r.stdout
print("4b. node harness fails on pre-267 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=267") == 5, html.count("?v=267")
assert ("?v=26" + "6") not in html
assert 'id="cp-body-payouts"' in html
assert 'id="cp-body-challenge"' in html
assert 'id="cp-body-health"' in html
assert '<span class="cp-chev">' in html
served_js = c.get("/webapp/app.js").text
assert served_js.count("?v=267") == 4, served_js.count("?v=267")
assert ("?v=26" + "6") not in served_js
assert "const gateHidden = new Map();" in served_js
assert "if (view.hidden) return;" in served_js
assert "[...view.children].forEach(el => { el.hidden = false; });" \
    not in served_js
assert "let detachedAdmin = null;" in served_js
assert "function adminDetach() {" in served_js
assert "function adminAttach() {" in served_js
assert 'if (!$("view-admin")) return;' in served_js
assert "return el && !el.hidden;" in served_js
assert "CP_FOLD_LOADERS" in served_js
assert "wireCpFold" in served_js
served_css = c.get("/webapp/style.css").text
assert 'section[id^="view-"][hidden]' in served_css
assert "content-visibility: hidden" in served_css
assert ".cp-chev" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 266: gate record/restore + timer guard intact (detach builds on it).
assert "const gateHidden = new Map();" in JS
assert "gateHidden.set(el, el.hidden)" in JS
assert "if (view.hidden) return;" in JS
# 265: fold engine + chrome-only loadAdmin + stats fields.
assert "const CP_FOLD_LOADERS = {" in JS
assert '"cp-sec-challenge": [loadAdminChallenge]' in JS
assert '"active_now": db.query(models.User).filter(' in MAIN
assert '"db_size_bytes": _health_db_size_bytes()' in MAIN
# 264: Admin Panel Weekly Challenge completions list (now folded).
assert "/admin/challenge/completions" in MAIN
assert "async function loadAdminChallenge(week) {" in JS
assert "No completions this week yet." in JS
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
assert "/me/challenge" in MAIN
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace in the sidebar + admin list.
assert "loadServices" in JS
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
# 224: Admin Panel jump menu still 24 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 24
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 255: photo uploads answer 202 at once, job posts them.
assert "async def _finish_photo_post(" in MAIN
assert '"status": "processing", "kind": "photo"' in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' in MAIN
# 165/194: gate hide line + glassy OTP boxes intact.
assert 'if (el.id !== "totp-card") el.hidden = true' in JS
assert "totp-digit" in JS
print("6. untouched neighbours (266/265/264/263/260/259/258/224/253/255/251/261/165/194) OK")
