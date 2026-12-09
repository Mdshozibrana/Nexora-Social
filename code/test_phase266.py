"""Phase-266 tests: Admin Panel fold fix — TOTP gate restores fold
state; hidden views cannot paint.

Owner bug report (Dec 9 ~08:25 Dhaka, 1 screenshot, no text):
the Feed shows (composer open, Explore/Following/Hashtags pills,
Zakir post) but the Admin Panel's folded section headers
("> Earnings", "> Payout requests", "> Open reports", "> Members",
plus ">" marks down the whole left edge) ghost behind/around the
feed content. This is the Phase 265 phone check — and it is a bug,
not a pass.

Root cause 1 — VERIFIED in code: totpGateAdmin() in webapp/app.js
(~line 12050) blind-unhides every direct child of #view-admin on
verify success (after a 900 ms timer):
`[...view.children].forEach(el => { el.hidden = false; });`
That forces all 24 .cp-body divs open at once — the exact
"shob eksathe show kore" mess Phase 265 was ordered to fix,
recreated on every TOTP-gated admin open. The owner verifies TOTP
constantly (Audit Log: totp_verified 1m / 7h / 1d ago; the
in-memory verified flag resets on every redeploy/restart, so the
gate fires often).

Root cause 2 — the ghosting: static checks found the view
machinery sound (all 24 view-* sections exist, none nested,
showView() hides every other view, `[hidden] { display: none
!important; }` is bulletproof in CSS). No code path unhides
#view-admin outside showView("admin"), and no code moves the
h3.admin-sec headers out of #view-admin. So the ghosting is a
stale-paint / race class: the prime suspect is the 900 ms TOTP
timer firing after the user navigated away, plus composited
chevron layers (transition: transform on .cp-chev) surviving
inside a hidden subtree on the phone's WebView. Fixed by
hardening, not by guessing.

Fix: (1) the gate records each child's hidden state before hiding
it (gateHidden Map) and restores EXACTLY that state on verify —
chrome visible, folded bodies still folded, a pre-expanded section
stays expanded. The pinned hide line
`if (el.id !== "totp-card") el.hidden = true` is kept VERBATIM
(165/166/194 assert that exact substring). (2) The 900 ms timer
guards the loadAdmin() re-entry with `if (view.hidden) return;`
(showView sets view-admin hidden on every navigation). The guard
uses view.hidden, NOT the brief's named currentView: the
165/166/194 gate harnesses eval the gate slice in a stub that does
NOT define currentView, so a bare reference would throw in their
verify path. (3) Hidden view-* sections also get
visibility:hidden + content-visibility:hidden, so a hidden view's
subtree cannot paint through onto another view; the rule stops
applying the moment showView removes [hidden].

DEVIATION from the brief's letter (documented, deliberate): the
brief says the timer should "skip the restore + loadAdmin()
entirely" after navigation. A strict no-op would strand a dead
"Verified" gate in the DOM (digit boxes already hidden, no way
forward) and leave every child hidden — a return to admin would
show a BLANK panel (loadAdmin never unhides children). The timer
therefore cleans up its own gate + restores the recorded states
(invisible work inside the hidden view-admin subtree) and skips
ONLY the loadAdmin() re-entry. The meaningful properties hold: no
re-entry, no resurrected section, no dead gate, no blank panel.

Ceiling: NO re-base. app.js was 619,089 bytes on disk after 265
against the 621,000 ceiling; the gate record/restore + timer guard
added 616 bytes (619,705 bytes on disk; Python len 617,378).
Ceiling stays 621,000 — re-pinned nowhere, because it did not move.

Version-bump lesson: phase266_patch.py initially did NOT bump
?v= in the source files (the 265 patch did the bump in-patch).
The harness F-checks caught it (F1/F2/F3 failed on ?v=265
sources after the sweep had already re-pinned tests+harnesses
to 266). Fixed by ~/workspace/nexora_designs/phase266_version.py
(index.html 5x, app.js 4x, bot.py menu URL 1x; _health_version()
reads index.html on disk, so no main.py change).

Harness lesson: the 265 stub's getElementById AUTO-CREATES
missing ids, but the app's $() uses it for existence checks
($("totp-gate") / $("totp-card")) — the first call creates a
phantom gate and totpGateAdmin returns early doing nothing.
phase266_proof.js fences exactly those two ids to real-DOM
semantics (null unless inside #view-admin); everything else
passes through.

- 1. Versions ?v=266, routes 226, backup 63, health 266, ceiling
   621000, sprite 60.
- 2. Markers (gate record/restore/guard, no blind unhide, no
   currentView in gate slice, showView loop, hidden-view CSS,
   fold intact, loadAdmin chrome-only).
- 3. Server end-to-end: no new route; /health 200.
- 4. Node harness: positive (real gate in a vm, stub DOM) +
   negative control (pinned to e5b63b1b).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (265 fold, 264 challenge, 263 wiring,
   259 tick, 258 services, 224 nav, 253 VBU, 255 photo, 251 DM,
   261 Shorts, 165/194 gate) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase266.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase266.db"):
    os.remove("test_phase266.db")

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

# --- 1. Version pins: ?v=266, routes 226, backup 63, health 266. --------
assert HTML.count("?v=266") == 5, HTML.count("?v=266")
assert ("?v=26" + "5") not in HTML
assert JS.count("?v=266") == 4, JS.count("?v=266")
assert ("?v=26" + "5") not in JS
assert 'menu_url.rstrip("/") + "/?v=266"' in BOT
assert ("/?v=26" + "5") not in BOT
assert "games.js?v=266" in HTML
assert "style.css?v=266" in HTML
assert _health_version() == 266, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 226, len(paths)
assert "/admin/stats" in paths
assert "/admin/challenge/completions" in paths
assert len(_BACKUP_TABLES) == 63, len(_BACKUP_TABLES)
assert len(JS) < 621000, len(JS)
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=266, routes 226, backup 63, health 266, "
      "ceiling 621000, sprite 60 OK")

# --- 2. Markers. -----------------------------------------------------------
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
print("2. markers (gate record/restore/guard, no blind unhide, no "
      "currentView, showView loop, hidden-view CSS, fold intact) OK")

# --- 3. Server end-to-end: no new route; /health 200. ----------------------
r = c.get("/health")
assert r.status_code == 200, r.text
assert r.json().get("ok") is True, r.text
print("3. server end-to-end (routes 226, /health 200) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase266_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase266_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-266 tree is pinned to e5b63b1b — HEAD will carry
    # the 266 fix after this phase commits, so a HEAD:
    # reconstruction would BE the 266 files and the harness would
    # pass on them. Same durable shape as
    # 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/265.
    # main.py is extracted too: the harness D-checks read it.
    blob = subprocess.run(["git", "show", f"e5b63b1b:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase266_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-266 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A0. gate records hidden states" in r.stdout, r.stdout
assert "FAIL B1e. folded bodies STILL folded after verify" in r.stdout, \
    r.stdout
assert "FAIL B2b. timer does NOT re-enter loadAdmin after navigation" \
    in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=266, 0x ?v=265" in r.stdout, r.stdout
print("4b. node harness fails on pre-266 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=266") == 5, html.count("?v=266")
assert ("?v=26" + "5") not in html
assert 'id="cp-body-payouts"' in html
assert 'id="cp-body-challenge"' in html
assert 'id="cp-body-health"' in html
assert '<span class="cp-chev">' in html
served_js = c.get("/webapp/app.js").text
assert served_js.count("?v=266") == 4, served_js.count("?v=266")
assert ("?v=26" + "5") not in served_js
assert "const gateHidden = new Map();" in served_js
assert "if (view.hidden) return;" in served_js
assert "[...view.children].forEach(el => { el.hidden = false; });" \
    not in served_js
assert "CP_FOLD_LOADERS" in served_js
assert "wireCpFold" in served_js
served_css = c.get("/webapp/style.css").text
assert 'section[id^="view-"][hidden]' in served_css
assert "content-visibility: hidden" in served_css
assert ".cp-chev" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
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
print("6. untouched neighbours (265/264/263/260/259/258/224/253/255/251/261/165/194) OK")
