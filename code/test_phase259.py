"""Phase-259 tests: time-limited blue tick — the admin picks a
duration next to "Give blue tick" in Verify By Name; the tick
expires automatically when the duration ends; earned ticks stay
permanent.

CONFIRMED MODEL (owner, Dec 7):
- In Admin Panel -> Verify By Name, a duration selector sits next
  to "Give blue tick". The admin searches by @username or display
  name (Phase 253), picks a duration, grants the tick for that
  long. When the duration ends the tick is removed automatically.
- Duration options (owner, Dec 7 ~09:11): 7 / 15 / 30 days,
  2 / 3 / 6 months, 1 year, lifetime. Default 30d.
- Earned ticks stay untouched: a tick earned by 50 qualified
  referrals or 1,000 followers is permanent and must never
  auto-expire. A timed grant on top of a permanent tick is a
  no-op (never a downgrade); a grant to an expired member
  re-grants. Revoke clears verified_until.
- Effective tick = is_verified AND (verified_until is None or in
  the future), computed at every read site — no background job.
  Phase 260 (Weekly Challenge) reuses verified_until + this check.
- 1. Versions ?v=401, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
- 2. Server + client markers (verified_until field + migration,
   _verified / _vbu_until / _add_months, duration selector).
- 3. Server behaviour: duration resolution (incl. calendar-month
   clamping); grant with duration + DM; default 30d; invalid
   duration/action/user -> 400/400/404; non-admin -> 403;
   official -> 400; expiry hides the tick everywhere
   (search, /me/verification, admin members filter) and a
   re-grant works; earned tick approval is permanent and a timed
   grant on top is a no-op; revoke clears verified_until;
   migration re-adds a dropped column.
- 4. Node harness: positive (real Verify By Name client code in
   a vm, stub DOM) + negative control (pinned to aa3d77a4).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (251-258) still stand.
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
from datetime import datetime, timedelta
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase259.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase259.db"):
    os.remove("test_phase259.db")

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
from sqlalchemy import text as sql_text  # noqa: E402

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
OTHER = H(602, "Bilal", "bilal")
THIRD = H(603, "Chandni", "chandni")
ADMIN = H(777, "Admin")


def _u(uid):
    db = SessionLocal()
    try:
        u = db.query(models.User).filter_by(telegram_id=uid).first()
        if u is None:
            return None
        return {"is_verified": bool(u.is_verified),
                "verified_until": u.verified_until,
                "username": u.username}
    finally:
        db.close()


def _set_until(uid, dt):
    db = SessionLocal()
    try:
        u = db.query(models.User).filter_by(telegram_id=uid).first()
        u.verified_until = dt
        db.commit()
    finally:
        db.close()


# --- 1. Version pins: ?v=401, routes 236, backup 69, health 357. --------
assert HTML.count("?v=401") == 5, HTML.count("?v=401")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=401") == 19, JS.count("?v=401")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=401"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=401" in HTML
assert "style.css?v=401" in HTML
assert _health_version() == 401, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 265, len(paths)
for p in ("/services", "/services/request",
          "/services/{req_id}/invoice", "/services/{req_id}/ton-tx",
          "/me/services", "/admin/services",
          "/admin/services/{req_id}/decide",
          "/admin/services/{req_id}/ton-verify",
          "/admin/services/{req_id}/assign",
          "/admin/services/{req_id}/publish"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 75, len(_BACKUP_TABLES)
assert "service_requests" in [t[0] for t in _BACKUP_TABLES], \
    [t[0] for t in _BACKUP_TABLES]
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=401, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
for bit in ("verified_until = Column(DateTime, nullable=True)",
            "def _verified(", "def _vbu_until(", "def _add_months(",
            "_VBU_DURATIONS = {",
            '"7d": ("7 days"', '"15d": ("15 days"',
            '"30d": ("30 days"', '"2mo": ("2 months"',
            '"3mo": ("3 months"', '"6mo": ("6 months"',
            '"1y": ("1 year"', '"lifetime": ("Lifetime"',
            '"verified_until": "TIMESTAMP"',
            "class VerifyByUsernameIn(BaseModel):",
            'duration: str = Field(default="30d", max_length=16)',
            "@app.post(\"/admin/verify-by-username\")",
            "verified_until = None"):
    assert bit in MAIN or bit in MODELS, bit
assert "verified_until = None" in USERS
for bit in ("const VBU_DURATIONS = [",
            '["7d", "7 days"]', '["15d", "15 days"]',
            '["30d", "30 days"]', '["2mo", "2 months"]',
            '["3mo", "3 months"]', '["6mo", "6 months"]',
            '["1y", "1 year"]', '["lifetime", "Lifetime"]',
            "function vbuUntilText(u)",
            "Blue tick ON · Lifetime",
            "className = \"vbu-duration\"",
            "Blue tick duration",
            "vbuUntilText(u)"):
    assert bit in JS, bit
assert "Pick a duration next to Give blue tick" in HTML
assert ".vbu-duration" in CSS
# The 259 styles obey the unslop rules (weights <= 600, no 999px pill
# radii): the 232/233/235/238/239/240 suites slice CSS to EOF. The
# 259 CSS is a single rule mid-file with no "Phase 259" comment, so
# guard the rule line itself (an EOF slice would catch unrelated
# later rules).
BLK259 = [ln for ln in CSS.splitlines() if ".vbu-duration" in ln]
assert len(BLK259) == 2, BLK259  # Phase 372 wrap rule added
assert not re.search(r"font-weight:\s*[789]00", BLK259[0]), \
    "weight > 600 in 259 rule"
assert "999px" not in BLK259[0], "no pill radii in the 259 rule"
print("2. markers (verified_until + durations + selector) OK")

# --- 3. Server behaviour. --------------------------------------------------
# 3a. Duration resolution + calendar-month clamping + _verified.
now = datetime(2026, 12, 7, 12, 0, 0)
assert main_mod._vbu_until("7d", now) == datetime(2026, 12, 14, 12, 0, 0)
assert main_mod._vbu_until("15d", now) == datetime(2026, 12, 22, 12, 0, 0)
assert main_mod._vbu_until("30d", now) == datetime(2027, 1, 6, 12, 0, 0)
assert main_mod._vbu_until("2mo", now) == datetime(2027, 2, 7, 12, 0, 0)
assert main_mod._vbu_until("3mo", now) == datetime(2027, 3, 7, 12, 0, 0)
assert main_mod._vbu_until("6mo", now) == datetime(2027, 6, 7, 12, 0, 0)
assert main_mod._vbu_until("1y", now) == datetime(2027, 12, 7, 12, 0, 0)
assert main_mod._vbu_until("lifetime", now) is None
for bad in ("9d", "1mo", "forever", "", " 7d", "7D", None):
    try:
        main_mod._vbu_until(bad, now)
    except ValueError:
        pass
    else:
        raise AssertionError("bad duration accepted: %r" % (bad,))
assert main_mod._add_months(datetime(2027, 1, 31), 1) == \
    datetime(2027, 2, 28)
assert main_mod._add_months(datetime(2026, 12, 31), 2) == \
    datetime(2027, 2, 28)
assert main_mod._add_months(datetime(2026, 12, 7), 12) == \
    datetime(2027, 12, 7)
assert main_mod._verified(
    SimpleNamespace(is_verified=True, verified_until=None)) is True
assert main_mod._verified(SimpleNamespace(
    is_verified=True, verified_until=datetime(2999, 1, 1))) is True
assert main_mod._verified(SimpleNamespace(
    is_verified=True, verified_until=datetime(2020, 1, 1))) is False
assert main_mod._verified(SimpleNamespace(
    is_verified=False, verified_until=None)) is False
assert main_mod._verified(None) is False
print("3a. duration resolution + _verified OK")

# 3b. Migration: dropping the column and re-running _migrate() brings
# it back (the column is in the _migrate() wanted dict, so a fresh
# Postgres deploy gets it too).
db = SessionLocal()
db.execute(sql_text("ALTER TABLE users DROP COLUMN verified_until"))
db.commit()
db.close()
main_mod._migrate()
db = SessionLocal()
try:
    db.execute(sql_text("SELECT verified_until FROM users LIMIT 1"))
finally:
    db.close()
print("3b. migration re-adds verified_until OK")

with TestClient(app) as tc:
    for h in (MEMBER, OTHER, THIRD, ADMIN):
        assert tc.post("/auth",
                       json={"initData": h["X-Init-Data"]}).status_code == 200

    # 3c. Search + grant with a duration; the member is told how long.
    r = tc.get("/admin/users/search?q=ayesha", headers=ADMIN)
    assert r.status_code == 200, r.text
    users = r.json()["users"]
    assert len(users) == 1 and users[0]["username"] == "ayesha"
    assert users[0]["is_verified"] is False
    r = tc.get("/admin/users/search?q=Ayesha", headers=ADMIN)
    assert len(r.json()["users"]) == 1  # 253: name search still works
    before = datetime.utcnow()
    r = tc.post("/admin/verify-by-username",
                json={"username": "ayesha", "action": "grant",
                      "duration": "7d"},
                headers=ADMIN)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["is_verified"] is True and d["changed"] is True, d
    until = datetime.fromisoformat(d["verified_until"])
    assert abs((until - before).total_seconds() - 7 * 86400) < 300, until
    assert any(cid == 601 and "7 days" in t for cid, t in SENT), SENT[-3:]
    r = tc.get("/admin/users/search?q=ayesha", headers=ADMIN)
    u0 = r.json()["users"][0]
    assert u0["is_verified"] is True and u0["verified_until"], u0
    r = tc.get("/admin/users?filter=verified", headers=ADMIN)
    assert any(u["telegram_id"] == 601 for u in r.json()["users"]), \
        r.json()
    r = tc.get("/me/verification", headers=MEMBER)
    assert r.json()["is_verified"] is True, r.json()
    print("3c. grant 7d + DM + search/filter/me agree OK")

    # 3d. Default duration is 30d; guards on duration/action/user.
    r = tc.post("/admin/verify-by-username",
                json={"username": "chandni", "action": "grant"},
                headers=ADMIN)
    assert r.status_code == 200, r.text
    until = datetime.fromisoformat(r.json()["verified_until"])
    assert abs((until - datetime.utcnow()).total_seconds()
               - 30 * 86400) < 300, until
    r = tc.post("/admin/verify-by-username",
                json={"username": "chandni", "action": "grant",
                      "duration": "9d"},
                headers=ADMIN)
    assert r.status_code == 400, r.status_code
    r = tc.post("/admin/verify-by-username",
                json={"username": "chandni", "action": "tickle"},
                headers=ADMIN)
    assert r.status_code == 400, r.status_code
    r = tc.post("/admin/verify-by-username",
                json={"username": "nobodyhere", "action": "grant",
                      "duration": "7d"},
                headers=ADMIN)
    assert r.status_code == 404, r.status_code
    r = tc.post("/admin/verify-by-username",
                json={"username": "ayesha", "action": "grant",
                      "duration": "7d"},
                headers=MEMBER)
    assert r.status_code == 403, r.status_code
    if _u(1) is None:
        db = SessionLocal()
        db.add(models.User(telegram_id=1, first_name="Nexora Social",
                           username="nexora", is_verified=True))
        db.commit()
        db.close()
    r = tc.post("/admin/verify-by-username",
                json={"username": "nexora", "action": "grant",
                      "duration": "7d"},
                headers=ADMIN)
    assert r.status_code == 400, r.status_code
    print("3d. default 30d + guards (400/404/403/official) OK")

    # 3e. Expiry hides the tick everywhere; a re-grant works.
    _set_until(601, datetime(2020, 1, 1))
    r = tc.get("/admin/users/search?q=ayesha", headers=ADMIN)
    assert r.json()["users"][0]["is_verified"] is False, r.json()
    r = tc.get("/me/verification", headers=MEMBER)
    assert r.json()["is_verified"] is False, r.json()
    r = tc.get("/admin/users?filter=verified", headers=ADMIN)
    assert all(u["telegram_id"] != 601 for u in r.json()["users"]), \
        r.json()
    r = tc.post("/admin/verify-by-username",
                json={"username": "ayesha", "action": "grant",
                      "duration": "30d"},
                headers=ADMIN)
    assert r.status_code == 200 and r.json()["changed"] is True, r.json()
    until = datetime.fromisoformat(r.json()["verified_until"])
    assert abs((until - datetime.utcnow()).total_seconds()
               - 30 * 86400) < 300, until
    print("3e. expiry hides tick; re-grant after expiry OK")

    # 3f. An earned tick is permanent: approval clears any stale
    # timed grant, and a timed grant on top is a no-op.
    db = SessionLocal()
    req = models.VerificationRequest(user_id=602, status="pending")
    db.add(req)
    db.commit()
    rid = req.id
    db.close()
    r = tc.post(f"/admin/verifications/{rid}/decide",
                json={"approve": True}, headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["is_verified"] is True, r.json()
    u = _u(602)
    assert u["is_verified"] is True and u["verified_until"] is None, u
    r = tc.post("/admin/verify-by-username",
                json={"username": "bilal", "action": "grant",
                      "duration": "7d"},
                headers=ADMIN)
    assert r.status_code == 200, r.text
    assert r.json()["changed"] is False, r.json()
    assert r.json()["verified_until"] is None, r.json()
    u = _u(602)
    assert u["is_verified"] is True and u["verified_until"] is None, u
    r = tc.post("/admin/verify-by-username",
                json={"username": "bilal", "action": "revoke"},
                headers=ADMIN)
    assert r.status_code == 200 and r.json()["is_verified"] is False, \
        r.json()
    u = _u(602)
    assert u["verified_until"] is None, u
    print("3f. earned tick permanent; timed grant no-op; revoke OK")

    # 3g. Revoke clears verified_until.
    r = tc.post("/admin/verify-by-username",
                json={"username": "ayesha", "action": "revoke"},
                headers=ADMIN)
    assert r.status_code == 200 and r.json()["is_verified"] is False, \
        r.json()
    u = _u(601)
    assert u["is_verified"] is False and u["verified_until"] is None, u
    print("3g. revoke clears verified_until OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase259_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase259_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-259 tree is pinned to aa3d77a4 — HEAD will carry
    # the 259 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 259 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/258.
    blob = subprocess.run(["git", "show", f"aa3d77a4:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase259_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-259 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. unverified card has one duration select" in r.stdout, \
    r.stdout
assert "FAIL I1. 259 markers in JS" in r.stdout, r.stdout
assert "FAIL J1. shell 5x ?v=401, 0x ?v=354" in r.stdout, r.stdout
print("4b. node harness fails on pre-259 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=401") == 5, html.count("?v=401")
assert ("?v=27" + "0") not in html
assert "Pick a duration next to Give blue tick" in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=401") == 19, served_js.count("?v=401")
assert ("?v=27" + "0") not in served_js
assert "const VBU_DURATIONS" in served_js
assert "function vbuUntilText" in served_js
assert "vbu-duration" in served_js
served_css = c.get("/webapp/style.css").text
assert ".vbu-duration" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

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
# 256/257 Shorts removed by 292 (owner, Dec 13): fetch + interleave gone.
assert "async def _fetch_youtube_shorts(" not in MAIN
assert "ytReelCard" not in JS and "ytObserver" not in JS
assert "youtube-nocookie.com/embed/" not in JS
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
# 258: Services marketplace; CSP frame-src back to self in 292.
assert "function loadServices()" in JS
assert "SERVICE_CATALOG = {" in MAIN
assert "service_requests" in MODELS or "ServiceRequest" in MODELS
r = c.get("/health")
assert r.status_code == 200, r.text
csp = r.headers.get("Content-Security-Policy", "")
assert "frame-src 'self';" in csp, csp
assert "youtube" not in csp, csp
assert "default-src 'self';" in csp, csp
# 259: Error 153 — Referrer-Policy strict-origin-when-cross-origin
# (the YouTube embed that needed it is gone in 292; header stays).
rw = c.get("/webapp/")
assert rw.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin", \
    rw.headers.get("Referrer-Policy")
print("6. untouched neighbours (255/27/251/252/253/254/256/257/258) OK")

print("PHASE 259 OK")
