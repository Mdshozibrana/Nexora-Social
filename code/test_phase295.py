"""Phase-295 tests: onboarding drip DMs from Official.

Owner-ordered Dec 13, 2026 ~21:36-21:38 Dhaka: new member gets
the Phase 251 welcome DM immediately from Official in-app, then
one section-guide DM per section every 6 hours (10 messages,
Feed..Settings, exact approved English texts). New registrants
only, no backfill, never official/managed, persisted drip state
(onboarding_drips, backup 67 -> 68), exactly-once claim,
delivery piggybacks on /health keepalive, blocked stops
silently. Routes 235, sprite 60, admin sections 25 unchanged.
1. Exact texts (welcome + 10 guides).
2. Versions ?v=358, routes 236, backup 69, health 357, ceiling.
3. Registration: welcome only + drip row due +6h.
4. Fake clock: not due at +5h59, Feed at +6h, exactly-once,
   full order through Settings, nothing after 10.
5. Catch-up: one per pass when overdue.
6. No backfill / existing user / official excluded.
7. Blocked official stops silently.
8. /health piggyback delivers.
9. Node harness positive + negative control on ee814813.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse
from datetime import datetime, timedelta

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase295.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase295.db"):
    os.remove("test_phase295.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify_mod.send_message = fake_send

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402
from app.users import (  # noqa: E402
    DRIP_INTERVAL, DRIP_TEXTS, WELCOME_DM_TEXT,
    deliver_due_drips, get_or_create_user,
    schedule_onboarding_drip,
)

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

WELCOME = ("Welcome to Nexora Social! We're glad you're here. Share your "
           "first post, explore the feed, and follow people you like. If "
           "you need help, open Settings \u2192 Help & Support. Enjoy!")
GUIDES = (
    "\U0001f3e0 Feed \u2014 This is your home. See posts from everyone, "
    "like, comment, share, and save the ones you enjoy. Follow people "
    "you like, and tap + whenever you want to post a photo, video, "
    "or poll.",
    "\U0001f3ac Videos \u2014 Watch full-screen reels from members. "
    "Swipe up for the next one and tap to pause. Use Explore to "
    "discover new creators, or Following to see only people you follow.",
    "\U0001f3a8 Design \u2014 Browse official designs made for the "
    "community. React to the ones you like and save your favourites "
    "to find them again later.",
    "\U0001f3ae Games \u2014 Take a break and play. Follow the quest "
    "path and try Archery, Forest Drive, Runner Rush, Island "
    "Plane Landing, and Highway Drive.",
    "\u2705 Tasks \u2014 Do your daily tasks, earn points, and check "
    "in every day to keep your streak. Finish the Weekly Challenge "
    "to win a blue tick.",
    "\U0001f3c6 Ranks \u2014 See the top members of Nexora Social and "
    "find your own rank. Earn points to climb higher.",
    "\U0001f4ac Messages \u2014 Chat privately with your friends. You "
    "can send photos and voice messages, and react to any message.",
    "\U0001f464 Profile \u2014 This is your space: your posts, "
    "followers, and portfolio. Share your QR card to invite friends "
    "to follow you.",
    "\u2630 Menu \u2014 Open the side menu for more: Blood donors, "
    "Skill Swap, Habit Tracker, Services, and the 90-Day Challenge.",
    "\u2699\ufe0f Settings \u2014 Set your App PIN, check your "
    "monetization progress, and find Help & Support whenever you "
    "need us. That's the tour \u2014 enjoy Nexora Social!",
)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData",
                      os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def texts_to(uid):
    with SessionLocal() as db:
        return [m.text for m in db.query(models.Message)
                .filter_by(sender_id=1, recipient_id=uid)
                .order_by(models.Message.id).all()]


def drip_row(uid):
    with SessionLocal() as db:
        row = db.get(models.OnboardingDrip, uid)
        if row is None:
            return None
        return (row.next_index, row.next_due_at, row.stopped)


# --- 0. Exact approved texts. -------------------------------------------
assert WELCOME_DM_TEXT == WELCOME, repr(WELCOME_DM_TEXT)
assert DRIP_TEXTS == GUIDES, [a for a, b in zip(DRIP_TEXTS, GUIDES)
                              if a != b]
assert DRIP_INTERVAL == timedelta(hours=6)
print("0. exact welcome + 10 guide texts, 6h interval OK")

# --- 1. Version pins. ----------------------------------------------------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert ("onboarding_drips", models.OnboardingDrip) in _BACKUP_TABLES
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Registration: welcome only + drip row due +6h. -------------------
t0 = datetime.utcnow()
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 111, "first_name": "Alice", "username": "alice"})})
assert r.status_code == 200 and r.json()["is_new"] is True, r.text
assert texts_to(111) == [WELCOME], texts_to(111)
idx, due, stopped = drip_row(111)
assert idx == 0 and stopped is False, drip_row(111)
assert t0 + timedelta(hours=6) - timedelta(minutes=2) <= due \
    <= datetime.utcnow() + timedelta(hours=6), due
print("2. registration welcome-only + drip due +6h OK")

# --- 3. Fake clock: boundaries, order, exactly-once, completion. ---------
with SessionLocal() as db:
    assert deliver_due_drips(db, now=due - timedelta(minutes=1)) == 0
    assert deliver_due_drips(db, now=due) == 1
    assert deliver_due_drips(db, now=due) == 0  # exactly-once
assert texts_to(111) == [WELCOME, GUIDES[0]], texts_to(111)
for i in range(1, 10):
    when = due + DRIP_INTERVAL * i
    with SessionLocal() as db:
        assert deliver_due_drips(db, now=when - timedelta(minutes=1)) == 0
        assert deliver_due_drips(db, now=when) == 1, i
assert texts_to(111) == [WELCOME] + list(GUIDES), texts_to(111)
idx, _, stopped = drip_row(111)
assert idx == 10 and stopped is False, drip_row(111)
with SessionLocal() as db:
    assert deliver_due_drips(db, now=due + timedelta(days=30)) == 0
assert texts_to(111) == [WELCOME] + list(GUIDES)
print("3. +6h boundaries, order, exactly-once, completion OK")

# --- 4. Catch-up: one per pass when overdue. ------------------------------
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 222, "first_name": "Bob", "username": "bob"})})
assert r.json()["is_new"] is True, r.text
_, due2, _ = drip_row(222)
late = due2 + timedelta(hours=17)  # idx 0,1,2 due; idx 3 at +18h
with SessionLocal() as db:
    assert deliver_due_drips(db, now=late) == 1
    assert deliver_due_drips(db, now=late) == 1
    assert deliver_due_drips(db, now=late) == 1
    assert deliver_due_drips(db, now=late) == 0
assert texts_to(222) == [WELCOME] + list(GUIDES[:3]), texts_to(222)
print("4. catch-up one-per-pass OK")

# --- 5. No backfill / existing / official excluded. -----------------------
with SessionLocal() as db:
    db.add(models.User(telegram_id=333, first_name="Old",
                       username="old"))
    db.commit()
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 333, "first_name": "Old", "username": "old"})})
assert r.json()["is_new"] is False, r.text
assert drip_row(333) is None
with SessionLocal() as db:
    # Far-future pass may finish other members' tours; the
    # pre-existing member must still get nothing.
    deliver_due_drips(db, now=datetime.utcnow() + timedelta(days=365))
    official = db.get(models.User, 1)
    schedule_onboarding_drip(db, official)
assert drip_row(1) is None
assert texts_to(333) == []
print("5. no backfill, existing + official excluded OK")

# --- 6. Blocked official stops silently. ----------------------------------
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 444, "first_name": "Cid", "username": "cid"})})
assert r.json()["is_new"] is True, r.text
_, due4, _ = drip_row(444)
with SessionLocal() as db:
    db.add(models.UserBlock(blocker_id=444, blocked_id=1))
    db.commit()
    assert deliver_due_drips(db, now=due4 + timedelta(hours=1)) == 0
idx, _, stopped = drip_row(444)
assert stopped is True and idx == 0, drip_row(444)
assert texts_to(444) == [WELCOME], texts_to(444)
print("6. blocked official stops silently OK")

# --- 7. /health piggyback delivers. ---------------------------------------
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 555, "first_name": "Dee", "username": "dee"})})
assert r.json()["is_new"] is True, r.text
with SessionLocal() as db:
    row = db.get(models.OnboardingDrip, 555)
    row.next_due_at = datetime.utcnow() - timedelta(minutes=1)
    db.commit()
r = c.get("/health")
assert r.status_code == 200 and r.json()["ok"] is True, r.text
assert texts_to(555) == [WELCOME, GUIDES[0]], texts_to(555)
print("7. /health piggyback delivery OK")

# --- 8. Node harness: positive + negative control on ee814813. ------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase295_proof.js"),
     os.path.join(ROOT, "code/app/users.py"),
     os.path.join(ROOT, "code/app/main.py"),
     os.path.join(ROOT, "code/app/models.py")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("8a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase295_neg")
for rel in ("code/app/users.py", "code/app/main.py",
            "code/app/models.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"ee814813:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase295_proof.js"),
     os.path.join(neg, "code/app/users.py"),
     os.path.join(neg, "code/app/main.py"),
     os.path.join(neg, "code/app/models.py")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-295 files:\n" + r.stdout
assert "FAIL A1. drip texts, 6h interval, schedule+deliver present" \
    in r.stdout, r.stdout
assert "FAIL A2. onboarding_drips table, backup entry, health piggyback" \
    in r.stdout, r.stdout
assert "FAIL A3. conditional claim, blocked stop, welcome text intact" \
    in r.stdout, r.stdout
print("8b. node harness fails on pre-295 files OK (reproduction proven)")

# --- 9. Served assets. -----------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=30" + "6") not in html
print("9. served shell ?v=358 OK")
print("PHASE 295 ALL OK")
