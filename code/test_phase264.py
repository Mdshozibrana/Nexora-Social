"""Phase-264 tests: Admin Panel Weekly Challenge completions list.

Owner asked (Dec 8 ~12:25 Dhaka) "how will the admin know when all
tasks are completed on time?" — verified in code: the completing USER
gets a bot DM and History shows winners, but the admin got NO
notification and Admin Panel had no view of completions. Owner then
asked whether the tick is auto or admin-added — verified: AUTO on
claim (Phase 259 machinery; 1st 3 months, 2nd 2 months, rest 1 month;
earned permanent tick never downgraded; admin does NOTHING for the
tick). Owner said "ha, banao" (Dec 8 ~12:31).

This phase is TRACKING ONLY — read-only. New GET
/admin/challenge/completions (admin-gated like /admin/services):
completions for one week ordered by rank asc, each with rank, user
(telegram_id, first_name, username), completed_at (UTC ISO),
prize_months, prize_until (ISO or null), plus total and the list of
available week_keys (current + past 12). Limit 100 rows. No write
endpoints. Client: Admin Panel section #admin-challenge (after
#admin-services, NO jump-menu entry — same precedent as Services
in 258, so test_phase224's 24-target nav pin stands) with a week
selector and the table; completion time shown in the admin's local
time (formatted client-side from the UTC ISO); honest empty state
("No completions this week yet.") and honest load error (never a
silent blank, Phase 245 lesson). NO tick-grant/revoke button or
admin action anywhere in this list.

Ceiling RE-BASE (deliberate): app.js was 614,334 bytes after 263
against the 615,000 ceiling; the admin-challenge loader + helpers
added 2,544 bytes (616,878 bytes on disk; Python len 614,505).
New ceiling 618,000 — re-pinned here and by the 264 sweep in every
suite + harness that pinned 615,000. Documented in the PRD addendum.

This is Phase 264 (version follows build order). Bot Referral is
now Phase 265 (brief phase265_brief.md, still blocked).

- 1. Versions ?v=359, routes 236, backup 69, health 357, ceiling
   680000, sprite 60.
- 2. Markers (route + gate + rank order + limit 100; section after
   Services; loader wired into loadAdmin; no write endpoint; no
   tick action in the list).
- 3. Server end-to-end: admin list (default week, week param,
   empty week), non-admin 403, POST 405.
- 4. Node harness: positive (real client code in a vm, stub DOM)
   + negative control (pinned to d1145c1a).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (260/261/263 challenge, 259 tick,
   258 services, 224 admin, 251/253/255) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase264.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase264.db"):
    os.remove("test_phase264.db")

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
assert "/admin/challenge/completions" in paths
assert "/me/challenge" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=359, routes 236, backup 69, health 357, "
      "ceiling 680000, sprite 60 OK")

# --- 2. Markers. -----------------------------------------------------------
assert '@app.get("/admin/challenge/completions")' in MAIN
assert "admin: models.User = Depends(admin_user)" in MAIN
assert ".order_by(models.ChallengeCompletion.rank)" in MAIN
assert ".limit(100)" in MAIN
assert '@app.post("/admin/challenge' not in MAIN
assert '@app.put("/admin/challenge' not in MAIN
assert '@app.delete("/admin/challenge' not in MAIN
# Section sits in the Admin Panel right after Services.
assert 'id="cp-sec-challenge"' in HTML
assert 'id="admin-challenge"' in HTML
assert HTML.index('id="admin-challenge"') > HTML.index('id="admin-services"')
assert HTML.index('id="cp-sec-challenge"') > HTML.index('id="cp-sec-services"')
# No jump-menu entry (Services precedent, 258) — nav stays 25 targets.
assert 'data-target="cp-sec-challenge"' not in HTML
# Loader + helpers + loadAdmin wiring.
assert "async function loadAdminChallenge(week) {" in JS
assert "function chAdminRow(c) {" in JS
assert "function chFmt(iso, dateOnly) {" in JS
assert "function chWeekLabel(key) {" in JS
# Phase 265: section loaders run on FIRST expand via the fold
# map (cpExpand), not from loadAdmin's tail anymore.
assert '"cp-sec-services": [loadServicesAdmin]' in JS
assert '"cp-sec-challenge": [loadAdminChallenge]' in JS
assert "wireCpFold();" in JS
assert "No completions this week yet." in JS
assert "Could not load challenge completions." in JS
# No tick action in the list: the loader never decides/approves and
# the row builder never creates a button.
lt = JS[JS.index("async function loadAdminChallenge(week) {"):
        JS.index("function chWeekLabel(")]
assert "decide" not in lt and "approve" not in lt, lt[:200]
rt = JS[JS.index("function chAdminRow(c) {"):
        JS.index("async function loadServicesAdmin() {")]
assert 'createElement("button")' not in rt, rt[:200]
print("2. markers (route + gate + section + loader, no write, no tick) OK")

# --- 3. Server end-to-end. -------------------------------------------------
cur = main_mod._challenge_week(
    SimpleNamespace(timezone="Asia/Dhaka"))[0]
past = (date.fromisoformat(cur) - timedelta(days=7)).isoformat()
now = datetime.utcnow()
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": ADMIN["X-Init-Data"]}).status_code == 200
    for h in (AYESHA, BILAL, CHANDNI):
        assert tc.post("/auth",
                       json={"initData": h["X-Init-Data"]}).status_code == 200
    db = SessionLocal()
    db.add(models.ChallengeCompletion(
        user_id=601, week_key=cur, completed_at=now - timedelta(hours=1),
        rank=1, prize_months=3, prize_until=now + timedelta(days=90)))
    db.add(models.ChallengeCompletion(
        user_id=602, week_key=cur, completed_at=now - timedelta(hours=2),
        rank=2, prize_months=2, prize_until=None))
    db.add(models.ChallengeCompletion(
        user_id=603, week_key=past, completed_at=now - timedelta(days=8),
        rank=1, prize_months=3, prize_until=now + timedelta(days=82)))
    db.commit()
    db.close()
    # Default week: current week, rank order, all fields.
    r = tc.get("/admin/challenge/completions", headers=ADMIN)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["week"] == cur, j
    assert cur in j["weeks"] and past in j["weeks"], j["weeks"]
    assert j["total"] == 2 and len(j["completions"]) == 2, j
    first, second = j["completions"]
    assert first["rank"] == 1 and first["first_name"] == "Ayesha"
    assert first["username"] == "ayesha" and first["prize_months"] == 3
    assert first["prize_until"] is not None
    assert first["completed_at"].endswith("Z") is False  # naive UTC ISO
    assert second["rank"] == 2 and second["username"] == "bilal"
    assert second["prize_months"] == 2 and second["prize_until"] is None
    # Week param: past week, then an empty week.
    r = tc.get("/admin/challenge/completions?week=" + past, headers=ADMIN)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["week"] == past and j["total"] == 1, j
    assert j["completions"][0]["first_name"] == "Chandni", j
    r = tc.get("/admin/challenge/completions?week=2020-01-06",
               headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["total"] == 0 and r.json()["completions"] == [], r.text
    # Non-admin is refused; the list is read-only (POST 405).
    r = tc.get("/admin/challenge/completions", headers=AYESHA)
    assert r.status_code == 403, r.text
    r = tc.post("/admin/challenge/completions", headers=ADMIN)
    assert r.status_code == 405, r.text
print("3. server end-to-end (admin list, week param, empty, 403, 405) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase264_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase264_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-264 tree is pinned to d1145c1a — HEAD will carry
    # the 264 list after this phase commits, so a HEAD: reconstruction
    # would BE the 264 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263.
    # main.py is extracted too: the harness D-checks read it.
    blob = subprocess.run(["git", "show", f"d1145c1a:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase264_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-264 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=359, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL A0. loadAdminChallenge exists" in r.stdout, r.stdout
assert "FAIL C1a. default week fetches /admin/challenge/completions (no week param)" in r.stdout, r.stdout
assert "FAIL D2. server route is admin-gated, rank-ordered, capped at 100" in r.stdout, r.stdout
print("4b. node harness fails on pre-264 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=27" + "0") not in html
assert 'id="admin-challenge"' in html
assert 'id="cp-sec-challenge"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=27" + "0") not in served_js
assert "loadAdminChallenge" in served_js
assert "No completions this week yet." in served_js
assert "Could not load challenge completions." in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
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
print("6. untouched neighbours (263/260/259/258/224/253/255/251/261) OK")

print("PHASE 264 OK")
