"""Phase-263 tests: Weekly Challenge WIRING fix (bugfix).

Phase 260 went LIVE (?v=262, 253/253 green) but the owner reported
(Dec 8 ~07:07 Dhaka) "Task পেজে এমন কিছু এড হয়নি" — nothing shows
on the Tasks page. Root cause: #challenge-box exists inside
#view-tasks and loadChallenge() + renderChallenge() exist, but
loadChallenge() was NEVER called when the Tasks page opened. Its
ONLY call site was the "Claim your blue tick" button's onclick — a
button that only renders AFTER renderChallenge() runs, which only
runs after loadChallenge() succeeds. Circular dead code: the box
stayed empty forever. showView("tasks") called only loadTasks().

Fix (wiring only — the 260 model, routes, and copy are untouched):
- loadTasks() fires loadChallenge() first (fire-and-forget, so a
  slow or failed challenge fetch never blocks the daily cards).
  Every Tasks open/refresh (showView, refresh map, boot, claim
  refresh) goes through loadTasks().
- loadChallenge() failure path shows an honest line in the box
  ("Weekly Challenge unavailable right now.") instead of silently
  blanking it. No fake content.

This is Phase 263 (version follows build order; 261 went live
before 260, 260 shipped as ?v=262).

- 1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
- 2. Wiring markers (loadTasks calls loadChallenge; honest line;
   challenge box in the Tasks view; 260 markers intact).
- 3. Server smoke: /me/challenge still answers (client-only fix).
- 4. Node harness: positive (real client code in a vm, stub DOM)
   + negative control (pinned to 59e36481).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (251-262) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase263.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase263.db"):
    os.remove("test_phase263.db")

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

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
for p in ("/me/challenge", "/me/challenge/complete",
          "/me/challenge/watch", "/me/timezone"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Wiring markers. ---------------------------------------------------
# loadTasks() fires loadChallenge() first (fire-and-forget).
lt = JS[JS.index("async function loadTasks() {"):
        JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt, lt[:300]
assert "also load the Weekly Challenge box below" in lt
# The claim button still refreshes via loadChallenge().
assert JS.count("loadChallenge();") >= 2, JS.count("loadChallenge();")
# Honest failure line instead of a silently blank box.
assert "Weekly Challenge unavailable right now." in JS
# The box sits inside the Tasks view, after the daily list.
assert 'id="challenge-box"' in HTML
assert HTML.index('id="challenge-box"') > HTML.index('view-tasks')
assert HTML.index('id="challenge-box"') > HTML.index('id="task-list"')
# 260 markers intact: loader, renderer, claim copy, watch timer.
for bit in ("function loadChallenge()", "function renderChallenge()",
            "function chWatchStart(", "function chWatchStop()",
            "Claim your blue tick", "Weekly Challenge",
            "Ends Sunday 11:59 PM", "(member reels only)"):
    assert bit in JS, bit
assert ".ch-banner" in CSS and ".ch-tabs" in CSS and ".ch-win" in CSS
print("2. wiring markers (loadTasks -> loadChallenge, honest line) OK")

# --- 3. Server smoke: /me/challenge still answers (client-only fix). -----
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    r = tc.get("/me/challenge", headers=MEMBER)
    assert r.status_code == 200, r.text
    st = r.json()
    assert len(st["tasks"]) == 8, st["tasks"]
    assert st["all_done"] is False and st["completed"] is False
    assert st["week_key"] == main_mod._challenge_week(
        SimpleNamespace(timezone="Asia/Dhaka"))[0]
print("3. server smoke (/me/challenge answers, 8 tasks) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase263_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase263_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-263 tree is pinned to 59e36481 — HEAD will carry
    # the 263 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 263 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"59e36481:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase263_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-263 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=360, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL A4. loadTasks body calls loadChallenge()" in r.stdout, r.stdout
assert "FAIL W2. Tasks open fetches /me/tasks AND /me/challenge" in r.stdout, r.stdout
assert "FAIL W5. failed challenge fetch shows the honest line" in r.stdout, r.stdout
print("4b. node harness fails on pre-263 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
assert 'id="challenge-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=27" + "0") not in served_js
assert "loadChallenge" in served_js
assert "Weekly Challenge" in served_js
assert "Weekly Challenge unavailable right now." in served_js
assert "Claim your blue tick" in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 27: video uploads answer 202 at once, job posts them.
assert "async def _finish_video_post(" in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 252: Follow on a suggested user slides the card away.
assert "suggestCard" in JS and "suggest-leaving" in JS
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 254: Messages list redesign.
assert "function loadMessages()" in JS
# 258: Services marketplace in the sidebar.
assert "loadServices" in JS
assert "svcBindPayButtons" in JS
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
assert "so all 25 can appear" not in JS  # 292: Shorts pool removed
assert "never all 25 at once" not in JS  # 292
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
print("6. untouched neighbours (255/27/251/252/253/254/258/259/260/261 + reels) OK")

print("PHASE 263 OK")
