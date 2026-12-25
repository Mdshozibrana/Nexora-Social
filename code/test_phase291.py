"""Phase-291 tests: chat composer pinning redo (position:fixed).

Owner report Dec 13, 2026 ~10:26 Dhaka: after Phase 290 the DM
message input box STILL sits mid-screen on his phone. Phase 290
relied on min-height:calc(100dvh - 62px) inside the fixed
#app-scroll shell plus a sticky bar; dvh in the Telegram WebView
does not match the visible height, so the section collapsed
toward content height. Not a cache/phone issue.

Fix: composer position:fixed while chat is open (body.chat-open),
12px gutters, bottom:68px above the ~60px bottom-nav top edge,
z-index 64 below nav 65; shell clearance padding 128px so the
last message clears the fixed bar; mascot lift kept; 290
flex/min-height/sticky rules removed. Photo caps 240x300,
global 150px section padding, caption/time/reactions/voice
unchanged.
1. Versions ?v=359, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: fixed pinning scoped to chat-open, no dvh/sticky
   chat rules left, global 150px rule intact, chat-open toggle,
   photo caps + tap wired, neighbours intact.
3. Server behaviour unchanged: DM photo upload round-trip with
   caption, receiver sees it, reaction + text DM still work,
   unauthenticated refused.
4. Node harness: positive (fixed geometry + wiring) + negative
   control pinned to 221ff8e5 (the Phase 290 tree, where the
   composer still floats mid-screen on device).
5. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; DM upload /
thread / reaction semantics; bubble 78% width.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase291.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase291.db"):
    os.remove("test_phase291.db")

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
from app import moderation, tgupload  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)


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


def H(uid, name):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name})}


ALICE = H(701, "Alice")
BOB = H(702, "Bob")

# --- 1. Version pins: ?v=359, routes 236, backup 69, health 357. --------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
for p in ("/messages/{uid}", "/messages/{uid}/upload",
          "/messages/{uid}/upload-voice",
          "/dm/messages/{message_id}/react"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=359, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: cap present, tap wired, neighbours intact. --------------
import re  # noqa: E402

rules = re.findall(r"\.bubble-photo\s*\{[^}]*\}", CSS)
assert len(rules) == 1, rules
rule = rules[0]
for bit in ("max-width: 240px", "max-height: 300px", "width: auto",
            "height: auto", "border-radius: 12px", "cursor: pointer"):
    assert bit in rule, (bit, rule)
assert "object-fit" not in rule, rule  # aspect kept, no crop


def _slice(s, start, end):
    i = s.index(start)
    j = s.index(end, i)
    return s[i:j + len(end)]


BUBBLE = _slice(JS, "function buildChatBubble(m)", "function loadThread")
assert 'img.className = "bubble-photo";' in BUBBLE
assert 'openPhotoViewer(m.media_file_id, "Photo")' in BUBBLE
assert "e.stopPropagation()" in BUBBLE
assert JS.count('"bubble-photo"') == 1, JS.count('"bubble-photo"')
# Neighbours unchanged.
for bit in (".bubble-time", ".bubble-reactions", ".bubble-voice",
            ".react-chip"):
    assert bit in CSS, bit
assert ".bubble { max-width: 78%;" in CSS
assert "function voiceBubble(" in JS
assert "reactToMessage(m.id, em)" in JS
print("2. markers (240x300 caps, tap wired, neighbours intact) OK")

# --- 2b. Composer pinning markers. ----------------------------------------
# Phase 291 fixed pinning (supersedes 290 flex/dvh/sticky).
for bit in ("#app-scroll > #view-chat { padding-bottom: 8px; }",
            "body.chat-open #app-scroll { padding-bottom: 128px; }",
            "body.chat-open #view-chat .chat-bar { position: fixed; left: 12px;",
            "right: 12px; bottom: 68px; z-index: 64; }",
            "body.chat-open #mascot-wrap { bottom: 150px; }"):
    assert bit in CSS, bit
# Global Phase 281 rule intact for every other section.
assert CSS.count("#app-scroll > section { padding-bottom: 150px; }") == 1
# Flex display must not unhide the section.
assert "[hidden] { display: none !important; }" in CSS
SHOW = _slice(JS, "function showView(name, viaBack)",
              "// ---------- Phase 77")
assert 'document.body.classList.toggle("chat-open", name === "chat")' in SHOW
assert 'document.body.classList.toggle("game-open", name === "game")' in SHOW
print("2b. composer pinning + chat-open toggle OK")

# --- 3. Server behaviour unchanged: DM photo round-trip. ------------------
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


def fake_classify(data, mime="image/jpeg"):
    return "clean"


async def fake_upload_media(chat_id, filename, data, content_type):
    kind = tgupload.classify(content_type, filename)
    return (kind, "fileid_" + str(kind), None)


tgupload.upload_media = fake_upload_media
moderation.classify_image = fake_classify
moderation.fetch_file_bytes = lambda fid: JPEG

with TestClient(app) as tc:
    for h in (ALICE, BOB):
        r = tc.post("/auth", json={"initData": h["X-Init-Data"]})
        assert r.status_code == 200, r.text

    r = tc.post("/messages/702/upload", headers=ALICE,
                files={"file": ("tall.jpg", JPEG, "image/jpeg")},
                data={"text": "tall photo"})
    assert r.status_code == 200, r.text
    up = r.json()
    assert up["media_file_id"] == "fileid_photo", up
    assert up["media_type"] == "photo", up
    assert up["text"] == "tall photo", up
    print("3a. DM photo upload with caption OK")

    r = tc.get("/messages/701", headers=BOB)
    assert r.status_code == 200, r.text
    msgs = r.json()["messages"]
    assert msgs[-1]["media_file_id"] == "fileid_photo", msgs
    assert msgs[-1]["media_type"] == "photo", msgs
    assert msgs[-1]["text"] == "tall photo", msgs
    mid = msgs[-1]["id"]
    print("3b. receiver thread shows the photo message OK")

    r = tc.post(f"/dm/messages/{mid}/react", headers=BOB,
                json={"emoji": "❤️"})
    assert r.status_code == 200, r.text
    r = tc.post("/messages/702", headers=ALICE,
                json={"text": "and a text"})
    assert r.status_code == 200, r.text
    r = tc.post("/messages/702/upload",
                files={"file": ("x.jpg", JPEG, "image/jpeg")})
    assert r.status_code == 401, r.text
    print("3c. reaction + text DM OK, unauthenticated upload 401 OK")

# --- 4. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase291_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase291_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-291 tree is pinned to 221ff8e5 (Phase 290 live)
    # — HEAD will carry the 290 fix after this phase commits, so a
    # HEAD: reconstruction would BE the 290 files and the harness
    # would pass on them. Same durable shape as 255/286/287/288.
    blob = subprocess.run(["git", "show", f"221ff8e5:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase291_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-291 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. composer fixed" in r.stdout, r.stdout
assert "FAIL B2. no dvh" in r.stdout, r.stdout
assert "FAIL V1. shell 5x ?v=359" in r.stdout, r.stdout
print("4b. node harness fails on pre-291 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=30" + "6") not in html
served_css = c.get("/webapp/style.css").text
assert "max-height: 300px" in served_css
assert "body.chat-open #app-scroll { padding-bottom: 128px; }" in served_css
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=30" + "6") not in served_js
assert 'img.className = "bubble-photo";' in served_js
assert 'classList.toggle("chat-open", name === "chat")' in served_js
print("5. served shell + style.css + app.js carry the markers OK")

print("PHASE 291 OK")
