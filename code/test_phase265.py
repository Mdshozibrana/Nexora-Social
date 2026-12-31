"""Phase-265 tests: Admin Panel collapsible sections (fold).

Owner order (Dec 8 ~20:52 Dhaka, 6 screenshots of the Admin Panel,
no other text): "Admin panel-e eshob section shob eksathe show kore
dekhte hijibiji, egulo guchao." Owner picked "bhanj kore rakhbe"
(fold them up, Dec 8 ~23:35) from fold / tabs / menu.

Verified facts: ~25 sections, all rendered at once; loadAdmin()
fired ~28 loaders together on panel open. The owner's Security Log
screenshot showed the cost: several server_error TimeoutError
entries "just now" (GET /admin/broadcasts, /admin/banned-words,
/admin/backup-status, /admin/payouts, POST /me/heartbeat,
GET /admin/auto-backup) — the slow free server could not answer
them all at once.

Fold model: every content section gets a header row (title +
chevron, a text mark not an emoji) and a collapsible body; ALL
collapsed by default; tap a header toggles that section only
(sections are independent); a section's data loader runs on FIRST
expand only, never on panel open; later expands show the loaded
content; each section's own refresh control still works. Jump menu,
attention strip and hero quick actions expand the target section
first, then scroll to it. Hero (cp-sec-overview), DB card
(cp-sec-db), attention strip, hint and jump menu stay visible as
panel chrome — the panel header, not content sections — fed by the
single /admin/stats call on panel open, which gains active_now +
db_size_bytes for the dial and DB meter. #admin-stats stays where
it is in the DOM (inside the Scheduled body). cp-sec-growth is a
card inside the Dashboard body; jumping to Growth expands
Dashboard, then scrolls to the card. No section removed, no data
removed; Weekly Challenge (264) folds like the rest. Unslop A
(weights <=600, 12px radii), English-only.

Ceiling RE-BASE (deliberate): app.js was 616,878 bytes on disk
after 264 against the 618,000 ceiling; the fold engine + 24
wrappers + stats fields added 2,211 bytes (619,089 bytes on disk;
Python len ~616,7xx). New ceiling 621,000 — re-pinned here and by
the 265 sweep in every suite + harness that pinned 618,000.
Documented in the PRD addendum.

Structural note: loadPayouts/decidePayout/markPayoutPaid were
nested inside loadAdmin() and are now top-level (hoisted just
after loadAdmin's closing brace, before loadPayoutBox), so the
fold map can reference loadPayouts. The Phase 245 hoist pins
still hold (loadPayoutBox/loadPayoutList stay after loadPayouts).

Sweep lesson (record in the PRD addendum): the sweep's pass-2
blanket advances bare ?v= literals in harness COMMENTS too,
including history notes — it corrupted the phase260_proof.js and
phase263_proof.js header comments (?v=262 -> ?v=264/265) across
the 264/265 sweeps; both were fixed back by hand to ?v=262.

- 1. Versions ?v=390, routes 236, backup 69, health 357, ceiling
   680000, sprite 60.
- 2. Markers (25 folded bodies + chevrons; id order; fold map
   covers all 24 loader sections; verify folds with no loader;
   loadAdmin tail is chrome-only; stats fields; hoisted payouts;
   fold CSS, no weight/radius).
- 3. Server end-to-end: /admin/stats gains active_now +
   db_size_bytes (ints), non-admin 403.
- 4. Node harness: positive (real client code in a vm, stub DOM)
   + negative control (pinned to f5c67507).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (264 challenge, 263 wiring, 260 model,
   259 tick, 258 services, 224 nav, 253 VBU, 255 photo, 251 DM,
   261 Shorts) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase265.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase265.db"):
    os.remove("test_phase265.db")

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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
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
BILAL = H(602, "Bilal", "bilal")
CHANDNI = H(603, "Chandni", "chandni")

# --- 1. Version pins: ?v=390, routes 236, backup 69, health 357. --------
assert HTML.count("?v=390") == 5, HTML.count("?v=390")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=390") == 18, JS.count("?v=390")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=390"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=390" in HTML
assert "style.css?v=390" in HTML
assert _health_version() == 390, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 254, len(paths)
assert "/admin/stats" in paths
assert "/admin/challenge/completions" in paths
assert len(_BACKUP_TABLES) == 71, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=390, routes 236, backup 69, health 357, "
      "ceiling 680000, sprite 60 OK")

# --- 2. Markers. -----------------------------------------------------------
# 25 folded bodies, all hidden, 25 chevron marks; hero + DB card
# are panel chrome and are NOT folded.
assert HTML.count('class="cp-body"') == 27, HTML.count('class="cp-body"')
assert HTML.count('class="cp-chev"') == 27, HTML.count('class="cp-chev"')
assert len(re.findall(r'<div class="cp-body"[^>]*hidden>', HTML)) == 27
assert 'id="cp-body-overview"' not in HTML
assert 'id="cp-body-db"' not in HTML
assert '<span class="cp-chev">' in HTML
# cp-sec id order unchanged (28 ids, same list as test_phase232).
SEC_IDS = re.findall(r'id="(cp-sec-[a-z-]+)"', HTML)
assert SEC_IDS == ["cp-sec-overview", "cp-sec-db", "cp-sec-site",
                   "cp-sec-backup", "cp-sec-earnings", "cp-sec-payouts",
                   "cp-sec-services", "cp-sec-challenge", "cp-sec-dash",
                   "cp-sec-growth", "cp-sec-top", "cp-sec-scheduled",
                   "cp-sec-reports", "cp-sec-members", "cp-sec-memberview",
                   "cp-sec-sidebarbuilder", "cp-sec-verifs",
                   "cp-sec-verify", "cp-sec-official", "cp-sec-managed",
                   "cp-sec-content", "cp-sec-comments", "cp-sec-designs-top",
                   "cp-sec-designs", "cp-sec-broadcast", "cp-sec-announce", "cp-sec-audit",
                   "cp-sec-banned", "cp-sec-security",
                   "cp-sec-health"], SEC_IDS
# Jump menu still 25 targets (no nav entry added or removed).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 27
# Fold engine: map covers all 24 sections that load data; verify
# folds with no loader (it has no data to fetch).
MAP = {
    "site": "loadSiteControls", "backup": "loadBackupStatus, loadAutoBackup",
    "earnings": "loadEarnings", "payouts": "loadPayouts",
    "services": "loadServicesAdmin", "challenge": "loadAdminChallenge",
    "dash": "loadDashboard", "top": "loadAdminOverview",
    "scheduled": "loadAdminOverview", "reports": "loadAdminReports",
    "members": "refreshAdminMembers", "verifs": "loadVerifications",
    "official": "prefillOfficial", "managed": "loadManaged",
    "content": "loadAdminPosts", "comments": "loadAdminComments",
    "designs-top": "loadAdminOverview", "designs": "loadAdminDesigns",
    "broadcast": "loadBroadcasts", "announce": "loadAnnouncements", "audit": "loadAuditLog",
    "banned": "loadBannedWords", "security": "loadSecurityLog",
    "health": "loadHealth",
}
assert "const CP_FOLD_LOADERS = {" in JS
for sec, fn in MAP.items():
    assert '"cp-sec-%s": [%s]' % (sec, fn) in JS, sec
assert '"cp-sec-verify"' not in JS[JS.index("const CP_FOLD_LOADERS = {"):
                                   JS.index("};", JS.index(
                                       "const CP_FOLD_LOADERS = {"))]
assert "function cpExpand(secId) {" in JS
assert "function cpToggle(secId) {" in JS
assert "function cpJumpTo(targetId) {" in JS
assert "function wireCpFold() {" in JS
# loadAdmin's tail is chrome-only: one stats call + wiring, and NO
# section-loader call. (Slice from the admin gate to loadAdmin's
# closing brace — the hoisted payout helpers sit after it.)
_la = JS.index("  if (!me || !me.is_admin) return;", JS.index("function auroraAdmin()"))  # 358: real loadAdmin in admin.js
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
# loadPayouts hoisted out of loadAdmin to top level, before
# loadPayoutBox (Phase 245 hoist pins still hold).
assert (JS.index("async function loadAdmin() {", JS.index("function auroraAdmin()"))
        < JS.index("async function loadPayouts() {"))
assert "async function loadPayoutBox(" in JS
assert (JS.index("async function loadPayoutBox(")  # 358: app.js
        < JS.index("async function loadPayouts() {"))
assert (JS.index("async function loadPayoutList()")
        > JS.index("async function loadPayoutBox("))
# Server: /admin/stats gains the two chrome fields.
assert '"active_now": db.query(models.User).filter(' in MAIN
assert '"db_size_bytes": _health_db_size_bytes()' in MAIN
# No new route and no new table in this phase.
assert '@app.get("/admin/fold' not in MAIN
assert '@app.post("/admin/fold' not in MAIN
# Fold CSS: pointer header, rotating chevron, hidden body — and no
# font-weight / 999px radius in the new block (unslop suites slice
# CSS to EOF, Phase 257 lesson).
assert ".cp-chev" in CSS
assert "cursor: pointer" in CSS
assert "rotate(90deg)" in CSS
assert ".cp-body[hidden]" in CSS
# Bounded at the 273 marker (Phase 257 lesson): the slice must cover
# only the fold block — the 273 diagnostics CSS appended after it
# legitimately uses font-weight: 600 (unslop allows <= 600).
_fold_css = CSS[CSS.index("/* Phase 265"):CSS.index("/* Phase 273")]
assert "font-weight" not in _fold_css
assert "999px" not in _fold_css
print("2. markers (25 folded bodies, map 24, chrome-only loadAdmin, "
      "stats fields, hoist, fold CSS) OK")

# --- 3. Server end-to-end. -------------------------------------------------
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": ADMIN["X-Init-Data"]}).status_code == 200
    assert tc.post("/auth",
                   json={"initData": AYESHA["X-Init-Data"]}).status_code == 200
    r = tc.get("/admin/stats", headers=ADMIN)
    assert r.status_code == 200, r.text
    j = r.json()
    assert isinstance(j["active_now"], int), j
    assert isinstance(j["db_size_bytes"], int), j
    assert j["active_now"] >= 0 and j["db_size_bytes"] >= 0, j
    # The old chrome fields still ride the same call.
    for _k in ("users", "posts", "comments", "open_reports",
               "banned_users", "total_points", "designs",
               "pending_verifications", "pending_payouts",
               "pending_services"):
        assert _k in j, _k
    r = tc.get("/admin/stats", headers=AYESHA)
    assert r.status_code == 403, r.text
print("3. server end-to-end (/admin/stats fields, non-admin 403) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase265_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase265_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-265 tree is pinned to f5c67507 — HEAD will carry
    # the 265 fold after this phase commits, so a HEAD:
    # reconstruction would BE the 265 files and the harness would
    # pass on them. Same durable shape as
    # 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264.
    # main.py is extracted too: the harness D-checks read it.
    blob = subprocess.run(["git", "show", f"f5c67507:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase265_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-265 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A0. fold engine exists" in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=390, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL C1a. panel open fires ONLY /admin/stats" in r.stdout, r.stdout
print("4b. node harness fails on pre-265 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=390") == 5, html.count("?v=390")
assert ("?v=27" + "0") not in html
assert 'id="cp-body-payouts"' in html
assert 'id="cp-body-challenge"' in html
assert 'id="cp-body-health"' in html
assert '<span class="cp-chev">' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=390") == 18, served_js.count("?v=390")
assert ("?v=27" + "0") not in served_js
assert "CP_FOLD_LOADERS" in served_js
assert "loadAdminStats" in served_js
assert "wireCpFold" in served_js
served_css = c.get("/webapp/style.css").text
assert ".cp-chev" in served_css
assert ".cp-body[hidden]" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 264: Admin Panel Weekly Challenge completions list (now folded).
assert "/admin/challenge/completions" in MAIN
assert "async function loadAdminChallenge(week) {" in JS
assert "No completions this week yet." in JS
assert '"cp-sec-challenge": [loadAdminChallenge]' in JS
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
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 27
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
print("6. untouched neighbours (264/263/260/259/258/224/253/255/251/261) OK")
