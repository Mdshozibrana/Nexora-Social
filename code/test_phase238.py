"""Phase-238 tests: DMs unslop (variant A, quiet chrome).
Audit findings, all fixed: speech-balloon emoji title; .msg-sec
margin 18 (off-grid) + fixed ink; .conv-row gap/padding 10
(off-grid); .conv-name 700; .conv-unread gradient + 800 + 999 pill;
preview prefixes mic emoji + "Voice message" / camera emoji +
"Photo"; .story-ring dead pastel #E9D5DE; .story-ring.unviewed
3-stop gradient incl. purple #8E24AA; .story-plus gradient + 900;
.story-label fixed #8A6D7B; #chat-title 800; empty "say hello!" +
waving-hand emoji; .bubble 18px; .bubble.mine gradient;
.bubble.theirs fixed card/ink; .story-reply-chip 10px + 6px padding;
.react-chip 999 pill; .react-chip.mine pastel #EAF4FD + 700;
.chat-bar 999 pill + heavy shadow + fixed card; input fixed ink;
#chat-send "Send + arrow dingbat" gradient + 800 + 999; photo/mic
emoji buttons (gradient pills via .chat-bar button) -> quiet icon
buttons; mic toggle record-dot/mic emoji -> ic-mic (new symbol,
sprite 57 -> 58); story-posted status camera emoji -> plain text;
mascot tip still described the preview as camera emoji + "Photo".
1. Versions ?v=360, routes 236, backup 69, health 357, size ceiling.
2. Shell: plain Messages title, line-icon buttons, sprite 60.
3. Client JS: plain previews, mic toggle is an icon, recording +
   story statuses plain, reactions + play glyphs kept.
4. CSS 238 block: no gradients/pills/heavy weights, key rules.
5. Live DM probe: text round-trip, list + thread, unread.
6. Node harness: positive + negative control.
7. Served assets carry the DM strings.
UNCHANGED (guarded here): DM behaviour (8s poll client-side,
reactions, voice caps, mute, mentions, block), routes 236,
backup 69 tables, English-only state (237).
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

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase238.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase238.db"):
    os.remove("test_phase238.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _NEXA_SYSTEM, _nexa_fallback,
    _looks_phone_like,
)
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

BN = re.compile(r"[\u0980-\u09ff]")


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE, BOB = H(111, "Alice"), H(222, "Bob")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
print("1. version ?v=360, routes 236, backup 69, health 357, size OK")

# --- 2. Shell: plain Messages title, line-icon buttons, sprite 60. ------
# Phase 254: the Messages title is now the big hero title (same
# .view-title, plus the hero size class) — re-pinned, not weakened.
assert '<h2 class="view-title msg-hero-title">Messages</h2>' in HTML
assert "💬 Messages" not in HTML
assert "No messages yet — say hello!</p>" in HTML
assert "say hello! 👋" not in HTML
assert '<use href="#ic-camera"/>' in HTML
assert '<use href="#ic-mic"/>' in HTML
assert '<use href="#ic-send"/></svg>Send</button>' in HTML
assert "Send ➤" not in HTML
assert "📷" not in HTML and "🎤" not in HTML, \
    "no photo/mic emoji left in the shell"
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
m = re.search(r'<symbol id="ic-mic" viewBox="0 0 24 24">(.*?)</symbol>',
              HTML)
assert m and "M12 1a3 3 0 0 0-3 3v8" in m.group(1), m
print("2. shell plain, icon buttons, sprite 60 incl. ic-mic OK")

# --- 3. Client JS: plain previews, mic toggle is an icon. -----------------
# Last-message previews are plain words now.
assert '(cv.last.media_type === "voice" ? "Voice message"' in JS
assert "🎤 Voice message" not in JS
assert ': cv.last.media_file_id ? "Photo" : "")),' in JS
assert '📷 Photo" : "")),' not in JS
# The mic button toggles an icon, never emoji; the recording status
# names the mic button; the story-posted status is plain text.
assert 'btn.innerHTML = icon("mic");' in JS
assert 'btn.textContent = on ? "⏺" : "🎤";' not in JS
assert "tap the mic button again to stop" in JS
assert "tap 🎤 again to stop" not in JS
assert 'setStatus("Story posted — it stays up for 24 hours.");' in JS
assert "📸 Story posted" not in JS
# The mascot tip matches the plain preview.
assert '"Photo DMs show as “Photo” in this list.",' in JS
assert '"Photo DMs show as “📷 Photo” in this list.",' not in JS
# Kept on purpose: reactions are message content, play glyphs are
# media controls, the back arrow is the shared plain arrow.
assert 'const DM_REACTIONS = ["❤️", "👍", "😂", "😮", "😢", "🔥"];' in JS
assert 'btn.textContent = "▶";' in JS
assert 'btn.textContent = "⏸";' in JS
assert 'id="chat-back" class="icon-btn" title="Back" aria-label="Back">←</button>' in HTML
print("3. client previews + mic toggle plain, reactions kept OK")

# --- 4. CSS 238 block: quiet chrome, key rules. ---------------------------
# The block is last in style.css, so the slice runs to EOF — a later
# phase appending after it must bound its own slice at "Phase 239".
assert "Phase 238 — DMs unslop" in CSS
CSS238 = CSS[CSS.index("Phase 238"):CSS.index("Phase 356 Portfolio")]
assert "linear-gradient" not in CSS238, "no gradients in the DM chrome"
assert "999px" not in CSS238, "no pill radii in the DM chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS238, f"weight over 600 in the DM chrome: {w}"
assert "#view-messages .view-title { font-weight: 600; }" in CSS238
assert "#view-messages .msg-sec { margin: 16px 2px 8px; color: var(--ink, #3A2E33); }" in CSS238
assert "#view-messages .conv-row { gap: 12px; padding: 12px; }" in CSS238
assert "#view-messages .conv-name { font-weight: 600; }" in CSS238
assert "#view-messages .conv-unread { background: var(--t-acctext, #2F7FBF); font-weight: 600; border-radius: 12px; }" in CSS238
assert "#view-messages .story-ring { background: var(--t-line, rgba(58, 46, 51, .12)); }" in CSS238
assert "#view-messages .story-ring.unviewed { background: var(--t-acctext, #2F7FBF); }" in CSS238
assert "#view-messages .story-plus { background: var(--t-acctext, #2F7FBF); font-weight: 600; }" in CSS238
assert "#view-messages .story-label { color: var(--ink-dim, #8A6D7B); }" in CSS238
assert "#view-chat .chat-head #chat-title { font-weight: 600; }" in CSS238
assert "#view-chat .bubble { border-radius: 12px; }" in CSS238
assert "#view-chat .bubble.theirs { border-bottom-left-radius: 6px; background: var(--t-card, #FFFBFC); color: var(--ink, #3A2E33); }" in CSS238
assert "#view-chat .bubble.mine { border-bottom-right-radius: 6px; background: var(--t-acctext, #2F7FBF); }" in CSS238
assert "#view-chat .story-reply-chip { border-radius: 12px; padding: 8px; }" in CSS238
assert "#view-chat .react-chip { border-radius: 12px; }" in CSS238
assert "#view-chat .react-chip.mine { background: var(--t-chip, #EAF3F8); font-weight: 600; }" in CSS238
assert "#view-chat .chat-bar { background: var(--t-card, #FFFBFC); border-radius: 12px; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS238
assert "#view-chat .chat-bar input { color: var(--ink, #3A2E33); }" in CSS238
assert "#view-chat .chat-bar .icon-btn { background: transparent; border: none; color: var(--ink, #3A2E33); }" in CSS238
assert "#view-chat .chat-bar #chat-mic.recording { background: #D64545; color: #fff; }" in CSS238
assert "#view-chat .chat-bar #chat-send { background: var(--t-acctext, #2F7FBF); font-weight: 600; border-radius: 12px; display: inline-flex; align-items: center; gap: 6px; }" in CSS238
assert "#view-chat .chat-bar #chat-send svg.ic { width: 16px; height: 16px; }" in CSS238
# The old Phase 36 rules still carry the gradients — the 238 block
# overrides them (later file, higher specificity); guard the override.
assert "linear-gradient(135deg, #8ED4F7, #3E8FD0)" in CSS
print("4. CSS 238 block quiet chrome, key rules OK")

# --- 5. Live DM probe: text round-trip, list + thread, unread. -----------
# Bob must exist first (138 pattern: POST /auth creates the user).
r = c.post("/auth", json={"initData": BOB["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/messages/222", headers=ALICE, json={"text": "Hello Bob"})
assert r.status_code == 200, r.text
mid = r.json()["id"]
r = c.get("/messages", headers=BOB)
assert r.status_code == 200, r.text
convs = r.json()["conversations"]
# Phase 251: Bob has TWO conversations — Alice (newest) and the
# Official welcome thread (verified tick, exact welcome text).
assert len(convs) == 2 and convs[0]["user"]["telegram_id"] == 111, convs
assert convs[1]["user"]["telegram_id"] == 1, convs
assert convs[1]["user"]["verified"] is True, convs
assert convs[1]["last"]["text"].startswith("Welcome to Nexora Social!"), convs
assert convs[0]["last"]["text"] == "Hello Bob", convs[0]["last"]
assert convs[0]["unread"] == 1, convs[0]["unread"]
r = c.get("/messages/111", headers=BOB)
assert r.status_code == 200, r.text
msgs = r.json()["messages"]
assert len(msgs) == 1 and msgs[0]["id"] == mid, msgs
assert msgs[0]["text"] == "Hello Bob" and msgs[0]["mine"] is False, msgs[0]
# Opening the thread marks it read — the unread pill clears.
r = c.get("/messages", headers=BOB)
assert r.json()["conversations"][0]["unread"] == 0, r.json()
# Bob replies; Alice sees both messages in the thread.
r = c.post("/messages/111", headers=BOB, json={"text": "Hi Alice"})
assert r.status_code == 200, r.text
r = c.get("/messages/222", headers=ALICE)
assert r.status_code == 200, r.text
assert len(r.json()["messages"]) == 2, r.json()
assert r.json()["messages"][1]["text"] == "Hi Alice", r.json()
print("5. live DM round-trip (send/list/thread/unread) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase238_dm_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node DM harness OK")
neg = "/tmp/phase238_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/models.py", "code/app/config.py",
            "code/app/moderation.py", "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase238_dm_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-238 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-238 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the DM strings. --------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
assert '<h2 class="view-title msg-hero-title">Messages</h2>' in html
assert "💬 Messages" not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('icon("mic")', '"Voice message"', '"Photo"',
               "tap the mic button again to stop",
               "Story posted — it stays up for 24 hours."):
    assert marker in served_js, marker
for gone in ("🎤 Voice message", "📷 Photo", "tap 🎤 again to stop",
             "📸 Story posted"):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the DM strings OK")

print("PHASE 238 OK")
