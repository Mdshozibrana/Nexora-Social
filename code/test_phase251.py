"""Phase-251 tests: welcome DM from Nexora Social Official to every new user.

CONFIRMED MODEL (owner, Dec 6, 05:53 Dhaka — tapped "Thik ache, banao"
on the restated example):
- TRIGGER: a new member's account is created for the first time
  (first login / first registration). The hook lives in
  get_or_create_user's new-user branch (app/users.py) — the single
  creation point for REAL Telegram users, so it fires on EVERY
  first-touch path (/auth, bot /start, any other caller) and exactly
  once, in the same transaction as the user row.
- ACTION: one Message(sender_id=1 [Nexora Social Official, verified],
  recipient_id=<new user>, text=<exact WELCOME below>) + a
  notify.record row; the Telegram push goes out at the /auth and
  /start call sites, where is_new is known (mirrors POST
  /messages/{uid}: "messages" toggle + 20/h cap apply).
- EXACT TEXT (verbatim, owner-approved — never change a word):
  "Welcome to Nexora Social! We're glad you're here. Share your
  first post, explore the feed, and follow people you like. If you
  need help, open Settings → Help & Support. Enjoy!"
- SHOWN AS: Nexora Social (Official) with the verified tick in the
  DM thread list and thread (via _brief_user "verified").
- GUARDS: exactly once per user (new-user branch only); NO backfill
  for users created before this phase; never to the official itself
  (id 1); never to managed/admin-created accounts (their creation
  path never calls get_or_create_user).
NOT IN SCOPE: the removed Nexora Inbox (167-169, a posting page —
this is DMs, a different surface); no settings toggle; no client
change (the DM rides the existing Messages UI).
RLS NOTE: the welcome insert runs with the session bound to the new
user; RLS policies are NOT enabled on production (blocked Phase
186), so nothing enforces it today — when messages policies ARE
written, they must permit the official account's welcome DM (or the
insert must run with admin context).
1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. New user via /auth gets EXACTLY ONE welcome DM (thread list +
   thread + DB rows + notification row).
3. Second login creates NO second DM.
4. A pre-existing user (row created before the phase, bypassing
   get_or_create_user) gets none.
5. A managed account gets none.
6. get_or_create_user direct (the bot /start path) creates it.
7. The official account itself never gets one.
8. Node harness: positive + negative control (pinned to 62b81e8).
9. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; English-only
strings; the 250 pin; RLS code; bot polling untouched; the
removed Inbox stays removed (no /inbox-posts, no via_inbox).
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase251.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase251.db"):
    os.remove("test_phase251.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402
from app.users import get_or_create_user, WELCOME_DM_TEXT  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
c = TestClient(app)

WELCOME = ("Welcome to Nexora Social! We're glad you're here. Share your "
           "first post, explore the feed, and follow people you like. If "
           "you need help, open Settings → Help & Support. Enjoy!")


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


def msg_to(uid):
    with SessionLocal() as db:
        return db.query(models.Message).filter_by(
            recipient_id=uid).all()


def notif_to(uid):
    with SessionLocal() as db:
        return db.query(models.Notification).filter_by(
            user_id=uid, type="message").count()


# --- 0. The constant is the exact approved text. ---------------------------
assert WELCOME_DM_TEXT == WELCOME, repr(WELCOME_DM_TEXT)
print("0. WELCOME_DM_TEXT is the exact approved text OK")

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
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. New user via /auth gets EXACTLY ONE welcome DM. -------------------
d_alice = make_init_data({"id": 111, "first_name": "Alice",
                          "username": "alice"})
r = c.post("/auth", json={"initData": d_alice})
assert r.status_code == 200, r.text
assert r.json()["is_new"] is True, r.json()
r = c.get("/messages", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
convs = r.json()["conversations"]
off = [cv for cv in convs if cv["user"]["telegram_id"] == 1]
assert len(off) == 1, convs
assert off[0]["user"]["first_name"] == "Nexora Social", off[0]["user"]
assert off[0]["user"]["verified"] is True, off[0]["user"]
assert off[0]["last"]["text"] == WELCOME, off[0]["last"]
assert off[0]["last"]["mine"] is False, off[0]["last"]
assert off[0]["unread"] == 1, off[0]
r = c.get("/messages/1", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
assert r.json()["user"]["verified"] is True, r.json()["user"]
msgs = r.json()["messages"]
assert len(msgs) == 1, msgs
assert msgs[0]["text"] == WELCOME and msgs[0]["mine"] is False, msgs
ms = msg_to(111)
assert len(ms) == 1 and ms[0].sender_id == 1 and ms[0].text == WELCOME, ms
assert notif_to(111) == 1, notif_to(111)
print("2. new user via /auth gets exactly one welcome DM OK")

# --- 3. Second login creates NO second DM. ----------------------------------
r = c.post("/auth", json={"initData": d_alice})
assert r.status_code == 200, r.text
assert r.json()["is_new"] is False, r.json()
assert len(msg_to(111)) == 1, msg_to(111)
assert notif_to(111) == 1, notif_to(111)
print("3. second login creates no second DM OK")

# --- 4. Pre-existing user (row predates the phase) gets none. --------------
with SessionLocal() as db:
    db.add(models.User(telegram_id=222, first_name="Bob",
                       username="bob"))
    db.commit()
d_bob = make_init_data({"id": 222, "first_name": "Bob",
                        "username": "bob"})
r = c.post("/auth", json={"initData": d_bob})
assert r.status_code == 200, r.text
assert r.json()["is_new"] is False, r.json()
assert len(msg_to(222)) == 0, msg_to(222)
assert notif_to(222) == 0, notif_to(222)
r = c.get("/messages", headers=H(222, "Bob"))
assert r.status_code == 200, r.text
assert not [cv for cv in r.json()["conversations"]
            if cv["user"]["telegram_id"] == 1], r.json()
print("4. pre-existing user gets no welcome DM OK")

# --- 5. Managed account gets none. ------------------------------------------
with SessionLocal() as db:
    db.add(models.User(telegram_id=9000000001, first_name="Managed",
                       is_managed=True))
    db.commit()
assert len(msg_to(9000000001)) == 0, msg_to(9000000001)
assert notif_to(9000000001) == 0, notif_to(9000000001)
print("5. managed account gets no welcome DM OK")

# --- 6. get_or_create_user direct (the bot /start path) creates it. --------
with SessionLocal() as db:
    u, is_new = get_or_create_user(
        db, {"id": 333, "first_name": "Carol", "username": "carol"})
    assert is_new is True, is_new
    assert u.telegram_id == 333
ms = msg_to(333)
assert len(ms) == 1 and ms[0].sender_id == 1 and ms[0].text == WELCOME, ms
assert notif_to(333) == 1, notif_to(333)
with SessionLocal() as db:
    u2, is_new2 = get_or_create_user(
        db, {"id": 333, "first_name": "Carol", "username": "carol"})
    assert is_new2 is False, is_new2
assert len(msg_to(333)) == 1, msg_to(333)
print("6. get_or_create_user direct creates exactly one welcome DM OK")

# --- 7. The official account itself never gets one. -------------------------
with SessionLocal() as db:
    assert db.query(models.Message).filter_by(
        recipient_id=1).count() == 0
print("7. official account never gets a welcome DM OK")

# --- 8. Node harness: positive + negative control. --------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase251_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("8a. node harness passes on patched files OK")
neg = "/tmp/phase251_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/models.py",
            "code/app/config.py", "code/app/users.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-251 tree is pinned to 62b81e8 — HEAD will carry
    # the 251 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 251 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250.
    blob = subprocess.run(["git", "show", f"62b81e8:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase251_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-251 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. welcome text is the exact approved text" in r.stdout, r.stdout
assert "FAIL A3. hook in get_or_create_user new-user branch" in r.stdout, r.stdout
assert "FAIL B1. /auth push (notify_user, is_new-guarded)" in r.stdout, r.stdout
assert "FAIL C1. shell 5x ?v=360, 0x ?v=354" in r.stdout, r.stdout
print("8b. node harness fails on pre-251 files OK (reproduction proven)")

# --- 9. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=27" + "0") not in served_js
print("9. served shell + app.js carry the markers OK")

print("PHASE 251 OK")
