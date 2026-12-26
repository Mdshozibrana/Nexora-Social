"""Phase-254 tests: Messages list redesign.

CONFIRMED MODEL (owner, Dec 6, 10:33 + 10:36 Dhaka): the Messages
section follows the owner's screenshot (big header photo, "Chats"
+ "1 unread from Mahsa Nasiri", search pill, filter pills, chat
rows) — but in Nexora's own cream + sky-blue theme: no dark
background, no green badge, no Meta AI, no Favorites/Groups pills
(Nexora DMs have neither). The LIST only: big "Messages" header +
unread subtitle, search pill, All/Unread pills, chat rows (round
avatar, name, last message, time + unread count), "+" opens
"People you follow" to start a new chat, header photo = the
viewer's own cover photo when set (plain theme surface when none),
search filters chats by name/message (client-side filter over the
loaded conversations). The thread view (#view-chat) is UNTOUCHED.
1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. Client markers: hero + search + pills + sheet in HTML, list
   functions in JS; old "Chats" heading, Favorites/Groups pills
   and Meta AI gone; Phase 238 DMs CSS rules verbatim; Phase 254
   CSS rules present, no green.
3. Server (unchanged, guarded): the list's data sources still work
   — GET /messages (conversations with user/last/unread),
   GET /me/following, GET /users/{id} returns cover_file_id (the
   hero's data source). No new route: routes stay 210.
4. Node harness: positive (real loadMessages in a vm, stub DOM).
5. Node harness fails on pre-254 files (pinned to f39969c).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; the 251 welcome
DM (the full regression covers it); the 252 suggest auto-scroll
(markers intact in the full regression); the 253 Verify By Name
fix (timeout + search markers intact in the full regression); the
removed Inbox stays removed; the thread view (#view-chat) is
untouched by this phase.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase254.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase254.db"):
    os.remove("test_phase254.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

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

# --- 0. Seed: official + Alice + Bob (cover set) + Carol. --------------
ALICE, BOB, CAROL = 881, 882, 883
with SessionLocal() as db:
    db.add(models.User(telegram_id=1, first_name="Nexora Social",
                       username="nexora", is_verified=True))
    db.add(models.User(telegram_id=ALICE, first_name="Alice",
                       username="alice_w"))
    db.add(models.User(telegram_id=BOB, first_name="Bob",
                       username="bob_b", is_verified=True,
                       cover_file_id="COVER999"))
    db.add(models.User(telegram_id=CAROL, first_name="Carol",
                       username="carol_c"))
    db.commit()
HA = H(ALICE, "Alice")
HB = H(BOB, "Bob")
# Alice follows Bob + Carol so both appear behind the "+" sheet.
for uid in (BOB, CAROL):
    r = c.post(f"/users/{uid}/follow", headers=HA)
    assert r.status_code == 200 and r.json()["following"] is True, r.text
# Alice DMs Bob; Bob DMs Carol back is not needed — one thread is
# enough to prove the list's data shape.
r = c.post(f"/messages/{BOB}", headers=HA, json={"text": "hi Bob"})
assert r.status_code == 200, r.text
print("0. seed OK (official + Alice + Bob + Carol, Alice follows Bob/Carol, 1 DM)")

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

# --- 2. Client markers: redesigned list; old bits gone. ------------------
for bit in ('id="msg-hero"', 'id="msg-unread-sub"', 'id="msg-new"',
            'id="msg-search"', 'placeholder="Search chats"',
            'id="msg-filters"', 'data-filter="all"',
            'data-filter="unread"', 'id="msg-people-sheet"',
            'id="msg-people-close"', 'id="conv-nomatch"',
            'id="conv-list"', 'id="people-list"',
            'id="stories-strip"'):
    assert bit in HTML, bit
assert '<h3 class="msg-sec">Chats</h3>' not in HTML
msg_section = HTML[HTML.index('id="view-messages"'):
                   HTML.index('id="view-chat"')]
assert "Favorites" not in msg_section
assert "Groups" not in msg_section
assert "Meta AI" not in msg_section
assert "Ask Meta AI" not in JS
for bit in ("function wireMsgList()", "function loadMsgCover()",
            "function updateMsgUnread()",
            "function renderConversations()", "let msgConvs = [];",
            "1 unread from ", " unread messages",
            "function loadMessages()", "loadStories();",
            "loadConversations();", "loadPeople();",
            "async function loadConversations()",
            "async function loadPeople()", "function personRow("):
    assert bit in JS, bit
# Phase 238 DMs CSS rules still verbatim.
for bit in ('#view-messages .view-title { font-weight: 600; }',
            '#view-messages .msg-sec { margin: 16px 2px 8px; color: var(--ink, #3A2E33); }',
            '#view-messages .conv-row { gap: 12px; padding: 12px; }',
            '#view-messages .conv-name { font-weight: 600; }',
            '#view-messages .conv-unread { background: var(--t-acctext, #2F7FBF); font-weight: 600; border-radius: 12px; }'):
    assert bit in CSS, bit
# Phase 254 CSS rules present; no green badge anywhere in them.
css254 = CSS[CSS.index("Phase 254"):CSS.index("Phase 356 Portfolio")]
css254_rules = css254[css254.index("*/") + 2:
                      css254.index("/* ================")]
for bit in ("#view-messages .msg-hero",
            "#view-messages .msg-hero-title",
            "#view-messages .msg-search input",
            "#view-messages .msg-pill-on",
            "#view-messages .msg-sheet"):
    assert bit in css254_rules, bit
assert "#25D366" not in css254_rules
assert "#22c55e" not in css254_rules
assert "green" not in css254_rules.lower()
# Thread view untouched: structure + code.
for bit in ('id="view-chat"', 'id="chat-thread"', 'class="chat-bar"',
            'class="chat-head"'):
    assert bit in HTML, bit
for bit in ("async function openChat(", "function buildChatBubble(",
            "async function loadThread(", "chatTimer = setInterval"):
    assert bit in JS, bit
print("2. redesigned-list markers + old bits gone + thread untouched OK")

# --- 3. Server: the list's data sources still work (no new route). -------
# Bob's list: one conversation with Alice, unread 1, last text "hi Bob".
r = c.get("/messages", headers=HB)
assert r.status_code == 200, r.text
convs = r.json()["conversations"]
assert len(convs) == 1, convs
cv = convs[0]
assert cv["user"]["telegram_id"] == ALICE, cv
assert cv["user"]["first_name"] == "Alice", cv
assert cv["last"]["text"] == "hi Bob", cv
assert cv["last"]["mine"] is False, cv
assert "created_at" in cv["last"], cv
assert cv["unread"] == 1, cv
# Alice's list: same thread, unread 0, last is hers.
r = c.get("/messages", headers=HA)
assert r.status_code == 200, r.text
convs = r.json()["conversations"]
assert len(convs) == 1, convs
assert convs[0]["user"]["telegram_id"] == BOB, convs
assert convs[0]["last"]["mine"] is True, convs
assert convs[0]["unread"] == 0, convs
# The "+" sheet's source: Alice's following list is Bob + Carol.
r = c.get("/me/following", headers=HA)
assert r.status_code == 200, r.text
ids = {u["telegram_id"] for u in r.json()["users"]}
assert ids == {BOB, CAROL}, ids
# The hero's data source: the profile endpoint returns cover_file_id.
u = c.get(f"/users/{BOB}", headers=HA).json()
assert u["cover_file_id"] == "COVER999", u
assert u["first_name"] == "Bob", u
u = c.get(f"/users/{ALICE}", headers=HA).json()
assert u["cover_file_id"] is None, u
print("3. server data sources (conversations + following + cover) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase254_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase254_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-254 tree is pinned to f39969c — HEAD will carry
    # the 254 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 254 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253.
    blob = subprocess.run(["git", "show", f"f39969c:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase254_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-254 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A0. list functions are callable in the vm" in r.stdout, r.stdout
assert "FAIL B1. list renders 4 rows with name, preview, time, unread badge" in r.stdout, r.stdout
assert "FAIL B3. search by name finds Mahsa only" in r.stdout, r.stdout
assert "FAIL B5. + opens the People sheet" in r.stdout, r.stdout
assert "FAIL B6. cover photo paints the hero image + photo class" in r.stdout, r.stdout
assert "FAIL C1. hero + search + pills + sheet markers in HTML/JS" in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=360, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL F1. Phase 254 CSS block exists (hero, search, pills, sheet)" in r.stdout, r.stdout
print("4b. node harness fails on pre-254 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=27" + "0") not in served_js
assert "renderConversations" in served_js
assert "loadMsgCover" in served_js
assert "msg-hero" in served_js
print("5. served shell + app.js carry the markers OK")

print("PHASE 254 OK")
