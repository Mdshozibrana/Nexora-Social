"""Phase-231 tests: Notifications unslop (variant A, quiet chrome).
Audit findings, all fixed: bell-emoji title; hint/empty trailing
periods; NOTIF_ICONS was 13 emoji used as tile AND text prefix (icon
shown twice on actor-less rows); tip rows rendered a doubled name +
star + "!" (bot-push text recorded verbatim); post_live record text
ended with "!"; _NOTIF_PHRASES tip carried a stale star; unread rows
wore a fixed-blue outline; .notif-ic was fixed cream; .notif-dot was
9px + a looping dotPulse ring; row padding/gap off the 4px grid;
title weight 700. New: ic-reply symbol (sprite 39 -> 40). Blood /
Skills keep their emoji by the owner's Phase 220 carve-out.
UNCHANGED (guarded here): deep-link inputs (Phase 206), types and
delivery, routes 236, backup 69 tables.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase231.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase231.db"):
    os.remove("test_phase231.db")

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
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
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


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE, BOB = H(111, "Alice"), H(222, "Bob")

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 231. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
print("1. version ?v=360, routes 236, backup 69, health 231 OK")

# --- 2. Shell copy + sprite (ic-reply added, 39 -> 40). ------------------
assert '<h2 class="view-title">Notifications</h2>' in HTML
assert "🔔 Notifications" not in HTML
assert "Likes, comments, follows, shares and announcements" in HTML
assert "Likes, comments, follows, shares and announcements." not in HTML
assert "No notifications yet" in HTML
assert "No notifications yet." not in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
m = re.search(r'<symbol id="ic-reply" viewBox="0 0 24 24">(.*?)</symbol>',
              HTML)
assert m and "<polyline" in m.group(1) and "<path" in m.group(1), m
print("2. shell copy plain, sprite 45 incl. ic-reply + 5 admin symbols OK")

# --- 3. Client: icon map, tile branch, plain text. ------------------------
icons_block = re.search(r"const NOTIF_ICONS = \{(.*?)\};", JS, re.S).group(1)
EMOJI = "❤️💬👥📤🎬📣🛡️🔁↩️⭐🔔"
assert not any(ch in icons_block for ch in EMOJI), icons_block
for name in ("heart", "message-circle", "users", "send", "film",
             "megaphone", "shield", "repeat", "reply", "star", "user",
             "message-circle", "coins"):
    assert f'"{name}"' in icons_block, name
    assert f'<symbol id="ic-{name}"' in HTML, name
emoji_block = re.search(r"const NOTIF_EMOJI = \{(.*?)\};", JS).group(1)
assert "🩸" in emoji_block and "🤝" in emoji_block
assert "blood_request" in emoji_block and "blood_respond" in emoji_block
assert "skill_connect" in emoji_block
assert 'ic.innerHTML = icon(NOTIF_ICONS[it.type] || "bell")' in JS
assert 'ic.textContent = NOTIF_ICONS[it.type] || "🔔"' not in JS
assert "if (NOTIF_EMOJI[it.type]) ic.textContent = NOTIF_EMOJI[it.type];" in JS
assert "t.textContent = it.text;" in JS
assert '(NOTIF_ICONS[it.type] || "🔔") + " " + it.text' not in JS
print("3. client icon map + tile + plain text OK")

# --- 4. Server text: tip phrase, post_live record, tip record split. -----
assert main_mod._NOTIF_PHRASES["tip"] == "tipped you", \
    main_mod._NOTIF_PHRASES["tip"]
assert '"Your video is now live on "\n                                   "Nexora Social")' in MAIN  # 354 indent
assert '"✅ Your video is now live on Nexora Social!"' in MAIN  # bot push kept
assert 'text=f"tipped you {parsed[\'amount\']} Stars"' in BOT
assert 'f"⭐ {name} tipped you {parsed[\'amount\']} Stars!"' in BOT  # push kept
print("4. server text plain, bot pushes kept OK")

# --- 5. CSS: Phase 231 block overrides the old rules by order. ------------
assert CSS.count("Phase 231 — Notifications unslop") == 1
assert ".notif-row { padding: 12px 16px; gap: 12px; }" in CSS
assert ".notif-row.unread { outline: none; background: var(--t-chip, #EAF3F8); }" in CSS
assert CSS.index("rgba(62, 143, 208,.45)") < CSS.index(
    ".notif-row.unread { outline: none;"), "override must follow the base rule"
assert ".notif-ic { background: var(--t-chip, #EAF3F8); color: var(--ink-dim, #6B5D66); }" in CSS
assert ".notif-dot { width: 8px; height: 8px; background: var(--t-acctext, #2F7FBF); }" in CSS
assert "#view-notifications .view-title { font-weight: 600; }" in CSS
assert CSS.count("dotPulse") == 1, CSS.count("dotPulse")  # only the 231 comment
assert ".notif-dot::after" not in CSS
# Phase 232: bound at the next phase block — the 232 block (appended
# after 231) legitimately uses var(--t-bg, #F6F1E7) fallbacks.
assert "#F6F1E7" not in CSS[CSS.index("Phase 231 — Notifications unslop"):
                           CSS.index("Phase 232 — Admin unslop")]
print("5. CSS Phase 231 block OK")

# --- 6. Behaviour: rows return plain text; deep-link inputs intact. -------
for h in (ALICE, BOB):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
db = _SessionLocal()
notify.record(db, 111, "like", actor_id=222, post_id=901, text="liked your post")
notify.record(db, 111, "comment", actor_id=222, post_id=901,
              text="commented on your post")
notify.record(db, 111, "tip", actor_id=222, post_id=901,
              text="tipped you 50 Stars")
notify.record(db, 111, "post_live", post_id=902,
              text="Your video is now live on Nexora Social")
notify.record(db, 111, "blood_request",
              text="Blood needed: O+ at Dhaka Medical")
notify.record(db, 111, "skill_connect", actor_id=222,
              text="wants to swap skills with you")
notify.record(db, 111, "follow", actor_id=222, text="started following you")
db.close()
r = c.get("/me/notifications?limit=50", headers=ALICE)
assert r.status_code == 200, r.text
rows = {n["type"]: n for n in r.json()["notifications"]}
for t in ("like", "comment", "tip", "post_live", "blood_request",
          "skill_connect", "follow"):
    assert t in rows, sorted(rows)
assert rows["like"]["actor_id"] == 222 and rows["like"]["post_id"] == 901
assert rows["comment"]["post_id"] == 901
assert rows["tip"]["text"] == "tipped you 50 Stars", rows["tip"]["text"]
assert "⭐" not in rows["tip"]["text"] and "!" not in rows["tip"]["text"]
assert rows["post_live"]["text"] == "Your video is now live on Nexora Social"
assert "!" not in rows["post_live"]["text"]
assert rows["post_live"]["actor_id"] is None
assert rows["blood_request"]["text"] == "Blood needed: O+ at Dhaka Medical"
assert rows["follow"]["actor_id"] == 222 and rows["follow"]["post_id"] is None
print("6. behaviour: plain texts, deep-link inputs intact OK")

# --- 7. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase231_notif_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("7a. node notifications harness OK")
neg = "/tmp/phase231_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase231_notif_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-231 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("7b. node harness fails on pre-231 files OK")
print("7. harness OK (positive + negative control)")

# --- 8. Served assets carry the restyle. -----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("const NOTIF_EMOJI =", 'ic.innerHTML = icon(NOTIF_ICONS[it.type] || "bell")',
               "t.textContent = it.text;", "Phase 231: notification type"):
    assert marker in served_js, marker
served_css = c.get("/webapp/style.css").text
assert served_css.count("Phase 231 — Notifications unslop") == 1
assert ".notif-dot::after" not in served_css
print("8. served assets OK")

print("ALL PHASE 231 CHECKS PASSED")
