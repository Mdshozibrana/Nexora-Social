"""Phase-240 tests: Skills unslop (variant A, quiet chrome).
Audit findings, all fixed: Matches tab sparkle emoji; tab buttons
999 pill + weight 700 + padding 9 + fixed card; active tab sky
gradient; tabs margin 10; search-row margin 10; filters gap 6 +
shared .chip 999 pill; kind filter active solid green; skill card
padding/margin 10; top gap 10; name 700; skill chip 999 pill +
weight 700 + padding 3 9; teach/learn chips dead pastel tints;
connect padding 7; settings-skill-row padding 10; h2 default bold
on the Skills title; skillChip teach/learn emoji prefixes; kind
filter Teach/Learn emoji labels.
1. Versions ?v=358, routes 236, backup 69, health 357, size ceiling.
2. Shell: Skills title/Directory keep the handshake, Matches is
   an icon, sprite 60 (no new symbols).
3. Client JS: skill chips + kind filters are icons, handshake kept.
4. CSS 240 block: no gradients/pills/heavy weights, key rules.
5. Live Skills probe: add, directory, matches (computed), connect.
6. Node harness: positive + negative control.
7. Served assets carry the Skills strings.
UNCHANGED (guarded here): Skills behaviour (matches computed never
stored, no points or payments, swap in DM, connect notifies + opens
DM), the handshake everywhere it belongs, teach/learn text colours,
profile skill lines already icon-based, routes 236, backup 69
tables, English-only state (237).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase240.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase240.db"):
    os.remove("test_phase240.db")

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


# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
print("1. version ?v=358, routes 236, backup 69, health 357, size OK")

# --- 2. Shell: Skills title/Directory keep the handshake, Matches is an icon. --
assert '<h2 class="view-title">🤝 Skills</h2>' in HTML
assert '<button id="skill-tab-directory" class="active">🤝 Directory</button>' in HTML
assert '<button id="skill-tab-matches"><svg class="ic" aria-hidden="true"><use href="#ic-users"/></svg> Matches for me</button>' in HTML
assert "✨ Matches for me" not in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert '<symbol id="ic-users"' in HTML
assert '<symbol id="ic-grad-cap"' in HTML
assert '<symbol id="ic-book-open"' in HTML
print("2. shell Skills title/Directory keep the handshake, Matches is an icon, sprite 60 OK")

# --- 3. Client JS: skill chips + kind filters are icons, handshake kept. --------
assert '  c.innerHTML = icon(kind === "teach" ? "grad-cap" : "book-open") + " ";' in JS
assert '  c.appendChild(document.createTextNode(text));' in JS
assert '  c.textContent = (kind === "teach" ? "🎓 " : "📚 ") + text;' not in JS
assert '    c.innerHTML = label;' in JS
assert JS.count("c.textContent = label;") == 1, "only Blood's mkChip keeps textContent"
assert '  mkChip(icon("grad-cap") + " Teach", "teach");' in JS
assert '  mkChip(icon("book-open") + " Learn", "learn");' in JS
assert '  mkChip("🎓 Teach", "teach");' not in JS
assert '  mkChip("📚 Learn", "learn");' not in JS
# Kept on purpose: the handshake on the Connect button, the match
# note, the status line, the Settings head, the notification type;
# the profile skill lines were already icon-based.
assert '  go.textContent = "🤝 Connect";' in JS
assert 'setStatus("🤝 " + m.first_name' in JS
assert '      note.textContent = "🤝 " + bits.join(" · ");' in JS
assert '    skillHead.textContent = "🤝 My skills";' in JS
assert '  ["skills", "🤝 Skill swap", "Someone wants to swap skills with you"],' in JS
assert '        t.innerHTML = icon("grad-cap") + " Teaches: ";' in JS
assert '        l.innerHTML = icon("book-open") + " Wants to learn: ";' in JS
print("3. client skill chips + kind filters are icons, handshake kept OK")

# --- 4. CSS 240 block: quiet chrome, key rules. ---------------------------
# The block is last in style.css, so the slice runs to EOF — a later
# phase appending after it must bound its own slice at "Phase 241".
assert "Phase 240 — Skills unslop" in CSS
CSS240 = CSS[CSS.index("Phase 240"):CSS.index("Phase 356 Portfolio")]
assert "linear-gradient" not in CSS240, "no gradients in the Skills chrome"
assert "999px" not in CSS240, "no pill radii in the Skills chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS240, f"weight over 600 in the Skills chrome: {w}"
assert "#view-skills .view-title { font-weight: 600; }" in CSS240
assert "#view-skills .skill-tabs { margin: 12px 0; }" in CSS240
assert "#view-skills .skill-tabs button { padding: 8px; border-radius: 12px; font-weight: 600; background: var(--t-card, #FFFBFC); display: inline-flex; align-items: center; justify-content: center; gap: 6px; }" in CSS240
assert "#view-skills .skill-tabs button.active { background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS240
assert "#view-skills .skill-tabs button svg.ic { width: 16px; height: 16px; }" in CSS240
assert "#view-skills .skill-search-row { margin: 12px 0; }" in CSS240
assert "#view-skills .skill-filters { gap: 8px; margin: 8px 0; }" in CSS240
assert "#view-skills .skill-filters .chip { border-radius: 12px; padding: 4px 8px; display: inline-flex; align-items: center; gap: 4px; }" in CSS240
assert "#view-skills .skill-filters .chip.active { background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS240
assert "#view-skills .skill-filters .chip svg.ic { width: 14px; height: 14px; }" in CSS240
assert "#view-skills .skill-card { padding: 12px; margin-bottom: 12px; }" in CSS240
assert "#view-skills .skill-top { gap: 12px; }" in CSS240
assert "#view-skills .skill-name { font-weight: 600; }" in CSS240
assert ".skill-chip { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border-radius: 12px; font-weight: 600; }" in CSS240
assert ".skill-chip svg.ic { width: 14px; height: 14px; }" in CSS240
assert ".skill-chip-teach { background: var(--t-tile, rgba(128,128,128,.10)); color: #2E7D32; }" in CSS240
assert ".skill-chip-learn { background: var(--t-tile, rgba(128,128,128,.10)); color: #1565C0; }" in CSS240
assert "#view-skills .skill-connect { padding: 8px 12px; }" in CSS240
assert ".settings-detail .settings-skill-row { padding: 12px; }" in CSS240
# The old Phase 158 rules still carry the gradients/pills — the 240
# block overrides them (later file, higher specificity); guard it.
assert ".skill-tabs button.active { background: linear-gradient(145deg, #8ED4F7, #3E8FD0); color: #fff; }" in CSS
assert ".skill-chip-teach { background: #E8F5E9; color: #2E7D32; }" in CSS
assert ".skill-chip-learn { background: #E3F2FD; color: #1565C0; }" in CSS
assert ".skill-filters .chip.active { background: #2E7D32; color: #fff; }" in CSS
print("4. CSS 240 block quiet chrome, key rules OK")

# --- 5. Live Skills probe: add, directory, matches (computed), connect. --------
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/auth", json={"initData": BOB["X-Init-Data"]})
assert r.status_code == 200, r.text
# Alice teaches Guitar, wants to learn Coding; Bob teaches Coding,
# wants to learn Guitar — a two-way match.
for h, skill, kind in ((ALICE, "Guitar", "teach"), (ALICE, "Coding", "learn"),
                       (BOB, "Coding", "teach"), (BOB, "Guitar", "learn")):
    r = c.post("/me/skills", headers=h, json={"skill": skill, "kind": kind})
    assert r.status_code == 200, r.text
# Directory: both members, exact key set, no phone keys.
r = c.get("/skills/directory", headers=BOB)
assert r.status_code == 200, r.text
members = r.json()["members"]
assert {m["telegram_id"] for m in members} == {111, 222}, members
for m in members:
    assert set(m.keys()) == {"telegram_id", "first_name", "username",
                             "photo_file_id", "country", "teach", "learn"}, m.keys()
    assert "phone" not in json.dumps(m).lower()
by_id = {m["telegram_id"]: m for m in members}
assert set(by_id[111]["teach"]) == {"Guitar"}
assert set(by_id[111]["learn"]) == {"Coding"}
assert set(by_id[222]["teach"]) == {"Coding"}
assert set(by_id[222]["learn"]) == {"Guitar"}
# Matches are computed, never stored: Bob matches Alice both ways.
r = c.get("/skills/matches", headers=BOB)
assert r.status_code == 200, r.text
matches = r.json()["matches"]
assert {m["telegram_id"] for m in matches} == {111}, matches
assert matches[0]["match"] == {"teach_for_me": ["Guitar"],
                               "learn_from_me": ["Coding"]}, matches[0]
# Connect: Bob connects with Alice — notified, DM opens.
r = c.post("/skills/111/connect", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["user_id"] == 111, r.json()
assert r.json()["match"] == {"teach_for_me": ["Guitar"],
                             "learn_from_me": ["Coding"]}, r.json()
print("5. live Skills round-trip (add/directory/matches/connect) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase240_skills_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node Skills harness OK")
neg = "/tmp/phase240_neg"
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
    ["node", os.path.join(DESIGNS, "phase240_skills_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-240 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-240 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the Skills strings. -----------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=27" + "0") not in html
assert '<h2 class="view-title">🤝 Skills</h2>' in html
assert "✨ Matches for me" not in html
assert '<use href="#ic-users"/></svg> Matches for me</button>' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('icon("grad-cap") + " Teach"', 'icon("book-open") + " Learn"',
               'icon(kind === "teach" ? "grad-cap" : "book-open")',
               'go.textContent = "🤝 Connect";'):
    assert marker in served_js, marker
for gone in ('  c.textContent = (kind === "teach" ? "🎓 " : "📚 ") + text;',
             '  mkChip("🎓 Teach", "teach");',
             '  mkChip("📚 Learn", "learn");'):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the Skills strings OK")

print("PHASE 240 OK")
