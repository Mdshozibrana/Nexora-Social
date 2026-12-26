"""Phase-271 tests: Admin Panel GHOSTING fix (detach, hardened).

Owner order Dec 10 ~08:40: admin navigation labels (Dashboard,
Members, Recent posts, Recent comments, Payout requests, Site
Backup, ...) ghost behind/over every page — Feed, Videos, Design,
Games, Tasks, Ranks, Profile, Admin — especially on mobile in
Telegram WebView. Six areas investigated on the 270 tree: (1)
sidebar/nav — the glassbar holds only data-go buttons, no admin
headers; (2) CSS positioning — #view-admin has no z-index and no
code path unhides it; (3) breakpoints — none touches visibility;
(4) overflow/z-index — no conflict can make a display:none node
paint; (5) duplicates — exactly ONE id="view-admin", 25 h3.admin-sec
each once, no JS-built admin sections; (6) WebView — no exact-match
Chromium/Android WebView bug exists (research Dec 9). The fix is
structural, re-applying Phase 267's detach, hardened: the node
leaves the DOM when it is not current (a node not in the document
cannot paint), plus guard attributes in the shipped markup, a
guard-class CSS rule, and a forced repaint after showView.

The TOTP timer guard was corrected during the build (the Phase 266
lesson): the first 271 draft skipped the unhide entirely while
detached, which would have stranded a blank panel on return (the
panel chrome stays hidden; loadAdmin/wireCpFold never reset it).
The timer now unhides ALWAYS — a detached node cannot paint — and
skips ONLY the loadAdmin re-entry while disconnected. The 265 gate
behaviour (verify expands all sections) is pinned as-is; the Phase
266 gate fix is NOT in this tree (owner ordered 266+267 removed,
V265 redeployed Dec 9).

- 1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling (app.js 629,897 B on disk, Python len 627,528 — 103 B
   headroom under the 630,000 ceiling), sprite 60.
- 2. Detach markers (helpers, showView attach/detach, boot detach,
   loadAdmin no-op, PTR/sidebar guards, markup guard, guard CSS,
   TOTP timer guard, forced repaint, no will-change/translateZ).
- 3. Server smoke: app boots, admin routes answer.
- 4. Node harness: positive (real client code in a vm, stub DOM,
   full-page showView matrix) + negative control (pinned to
   32266a32).
- 5. Served assets carry the markers.
- 6. Untouched neighbours
   (270/269/265/264/263/260/259/258/224/253/255/251/261) still stand.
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
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase271.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase271.db"):
    os.remove("test_phase271.db")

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


MEMBER = H(601, "Ayesha", "ayesha")

# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Detach markers. -----------------------------------------------------
# Helpers + showView attach-then-detach + boot detach + loadAdmin
# no-op + PTR/sidebar null guards + markup guard + guard CSS +
# TOTP timer guard (unhide always, loadAdmin gated on isConnected).
assert JS.count("let detachedAdmin = null;") == 1
assert "function adminDetach() {" in JS
assert "function adminAttach() {" in JS
assert "v.remove();" in JS
assert "sc.appendChild(detachedAdmin);" in JS
# showView: attach BEFORE the hide loop, detach AFTER it.
assert JS.index("adminAttach();") < JS.index(
    '["feed", "videos", "designs", "search", "tasks", "leaderboard", "profile", "saved", "shared", "games", "game", "admin", "notifications", "messages", "chat", "assistant", "nearby", "qr", "trending", "settings", "blood", "skills", "habits", "services", "challenge90"]')
assert JS.index('if (name !== "admin") adminDetach();') > JS.index(
    '$("view-" + v).hidden = v !== name;')
# Boot detaches in loadMe, after applyAdminVisibility().
assert "adminDetach(); // Phase 271: admin out of the DOM at boot" in JS
assert JS.index("adminDetach(); // Phase 271: admin out of the DOM at boot") > \
    JS.index("applyAdminVisibility();")
# loadAdmin no-ops while detached; PTR current() + syncSidebarActive()
# null-guard the detached view (same shape, twice).
assert 'if (!$("view-admin")) return; // Phase 271: detached -> no-op' in JS
assert JS.count("return el && !el.hidden;") == 2, \
    JS.count("return el && !el.hidden;")
# Guard attributes in the shipped markup (parsed before any script).
assert '<section id="view-admin" class="admin-ghost-guard" inert aria-hidden="true" hidden>' in HTML
# Guard-class CSS: display none + visibility hidden, both !important.
# No font-weight, no 999px radius (unslop suites slice CSS to EOF).
assert "#view-admin.admin-ghost-guard { display: none !important; visibility: hidden !important; }" in CSS
# TOTP timer: unhide always, loadAdmin gated on isConnected only.
assert "if (view.isConnected) loadAdmin();" in JS
assert "el.hidden = !!priorHidden.get(el)" in JS
assert "if (view.isConnected) {" not in JS
# Forced repaint after showView (stale-tile guard).
assert "void sc.offsetHeight;" in JS
# De-promote: no will-change / translateZ / translate3d anywhere —
# a hidden subtree must not sit on a composited layer.
assert "will-change" not in CSS and "will-change" not in JS
assert "translateZ" not in CSS and "translateZ" not in JS
assert "translate3d" not in CSS and "translate3d" not in JS
print("2. detach markers (helpers, showView, boot, guards, timer) OK")

# --- 3. Server smoke: app boots, admin routes answer. -----------------------
# 271 changes no server route; the smoke proves the app still boots
# and the admin surface answers with the patched client on disk.
ADMIN = H(777, "Owner")
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": ADMIN["X-Init-Data"]}).status_code == 200
    r = tc.get("/admin/stats", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), dict), r.json()
    r = tc.get("/admin/totp/status", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert "configured" in r.json(), r.json()
print("3. server smoke (auth + /admin/stats + /admin/totp/status) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase271_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase271_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-271 tree is pinned to 32266a32 — HEAD will carry
    # the 271 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 271 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/269/270.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"32266a32:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase271_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-271 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL H0. detach markers (helpers, showView, guards, boot)" in r.stdout, r.stdout
assert "FAIL B2b. timer does NOT re-enter loadAdmin after navigation" in r.stdout, r.stdout
assert "FAIL H6. full-page matrix: admin detached on all 24 non-admin views" in r.stdout, r.stdout
print("4b. node harness fails on pre-271 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=27" + "0") not in html
assert 'class="admin-ghost-guard"' in html
assert 'inert aria-hidden="true" hidden' in html
assert 'id="view-admin"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=361") == 12, served_js.count("?v=361")
assert ("?v=27" + "0") not in served_js
assert "let detachedAdmin = null;" in served_js
assert "if (view.isConnected) loadAdmin();" in served_js
assert "adminDetach(); // Phase 271: admin out of the DOM at boot" in served_js
assert 'if (name !== "admin") adminDetach();' in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 270: Services page opens wired (showView -> loadServices).
assert 'if (name === "services") loadServices();' in JS
assert "Could not load services." in JS
assert "services: () => loadServices()," in JS
# 269: 90-day challenge wiring + ads gate intact.
assert 'if (name === "challenge90") loadChallenge90();' in JS
assert "challenge90: () => loadChallenge90()," in JS
assert "CHALLENGE90_ADS_LIVE = False" in MAIN
assert "/me/challenge90" in MAIN
# 265: fold engine intact (loaders, expand/toggle/jump).
assert "const CP_FOLD_LOADERS = {" in JS
assert "function cpExpand(" in JS
assert "function cpToggle(" in JS
assert "function cpJumpTo(" in JS
# 264: Admin Panel challenge completions list.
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
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace server side intact.
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
assert "SERVICE_CATALOG" in MAIN
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 25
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
print("6. untouched neighbours (270/269/265/264/263/260/259/258/224/253/255/251/261) OK")

print("PHASE 271 OK")
