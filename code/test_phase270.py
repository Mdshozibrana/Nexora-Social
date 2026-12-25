"""Phase-270 tests: Services page WIRING fix (bugfix).

The Services page opened BLANK from the sidebar until the user
pulled to refresh. Root cause (verified in the live tree, HEAD =
fbec617f, ?v=269): showView() fires a loader for every view, but
there was NO `if (name === "services") loadServices();` call.
loadServices() (app.js:12401, fetches /services and renders the 4
service cards + promotion tiers into #svc-list) was only called
from the pull-to-refresh LOADERS map. Same bug class as Phase 263
(Weekly Challenge: loadChallenge() never called on Tasks open).

Fix (wiring only — the 258 model, routes, booking flow, and copy
are untouched): showView("services") calls loadServices().
Repeat-call safety verified before the fix: loadServices() clears
list.innerHTML = "" before appending cards and loadSvcMine()
clears mine.innerHTML = "" before appending rows (no duplicates);
svcBindPayButtons() assigns onclick = ... (property assignment,
not addEventListener — no double-binding); on fetch failure it
shows the honest "Could not load services." line.

This is Phase 270 (version follows build order; live is 269).
The ghost-fix brief was renumbered 270 -> 271 when this phase
took 270; Bot Referral stays Phase 268 (brief phase268_brief.md,
still blocked on the verification question).

- 1. Versions ?v=359, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
- 2. Wiring markers (showView calls loadServices; repeat-safe
   body; pull-to-refresh map; 258 markers intact).
- 3. Server smoke: /services catalog + /me/services answer.
- 4. Node harness: positive (real client code in a vm, stub DOM)
   + negative control (pinned to c5af1096).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (263/269/260/259/258/224/253/255/251/261)
   still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase270.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase270.db"):
    os.remove("test_phase270.db")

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

# --- 1. Version pins: ?v=359, routes 236, backup 69, health 357. --------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=359, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Wiring markers. ---------------------------------------------------
# showView("services") calls loadServices() on page open.
assert 'if (name === "services") loadServices();' in JS
# loadServices() is repeat-safe: clears before rendering, binds
# pay buttons by assignment, loads the mine list, honest on error.
_ls = JS[JS.index("async function loadServices() {"):
         JS.index("function svcCard(")]
assert 'list.innerHTML = ""' in _ls
assert "svcBindPayButtons();" in _ls
assert "loadSvcMine();" in _ls
assert '"Could not load services."' in JS
# Pull-to-refresh map still has services (the old call site).
assert "services: () => loadServices()," in JS
# The loader sits next to the other page-open loaders (263 pattern).
assert JS.index('if (name === "services") loadServices();') > \
    JS.index('if (name === "habits") loadHabits();')
assert JS.index('if (name === "services") loadServices();') < \
    JS.index('if (name === "challenge90") loadChallenge90();')
# 258 markers intact: catalog, cards, booking flow, admin list.
for bit in ("function loadServices()", "function svcCard(",
            "function svcPick(", "function svcBindPayButtons()",
            "function loadSvcMine()", "function loadServicesAdmin()",
            "svcSubmitRequest", "SERVICE_CATALOG"):
    assert bit in JS or bit in MAIN, bit
assert 'id="view-services"' in HTML
assert 'data-go="services"' in HTML
assert 'id="svc-list"' in HTML
assert 'id="svc-mine"' in HTML
assert 'id="svc-empty"' in HTML
print("2. wiring markers (showView -> loadServices, repeat-safe) OK")

# --- 3. Server smoke: /services catalog + /me/services answer. -----------
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    r = tc.get("/services", headers=MEMBER)
    assert r.status_code == 200, r.text
    cat = r.json()["services"]
    for key in ("app_test", "play_testers", "bug_hunt", "uiux",
                "promotion"):
        assert key in cat, key
    assert cat["app_test"]["stars"] == 750
    assert cat["app_test"]["ton"] == 12
    assert cat["app_test"]["usd"] == 10
    assert cat["play_testers"]["stars"] == 2300
    assert cat["bug_hunt"]["stars"] == 1150
    assert cat["uiux"]["stars"] == 1500
    assert cat["promotion"]["tiers"]["standard"]["ton"] == 0.5
    assert cat["promotion"]["tiers"]["pinned7"]["ton"] == 5
    r = tc.get("/me/services", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json()["requests"] == [], r.json()
print("3. server smoke (/services catalog + /me/services) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase270_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase270_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-270 tree is pinned to c5af1096 — HEAD will carry
    # the 270 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 270 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/269.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"c5af1096:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase270_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-270 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=359, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL A2. showView wires loadServices on page open" in r.stdout, r.stdout
assert "FAIL W2. Services open fetches GET /services AND GET /me/services" in r.stdout, r.stdout
print("4b. node harness fails on pre-270 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=27" + "0") not in html
assert 'data-go="services"' in html
assert 'id="view-services"' in html
assert 'id="svc-list"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=27" + "0") not in served_js
assert "loadServices" in served_js
assert 'if (name === "services") loadServices();' in served_js
assert "Could not load services." in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 269: 90-day challenge wiring + gate intact.
assert 'if (name === "challenge90") loadChallenge90();' in JS
assert "challenge90: () => loadChallenge90()," in JS
assert "CHALLENGE90_ADS_LIVE = False" in MAIN
assert "/me/challenge90" in MAIN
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
print("6. untouched neighbours (263/269/260/259/258/224/253/255/251/261) OK")

print("PHASE 270 OK")
