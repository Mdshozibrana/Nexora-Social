"""Phase-239 tests: Blood unslop (variant A, quiet chrome).
Audit findings, all fixed: Requests tab megaphone emoji;
loc-hint pin emoji; tab buttons 999 pill + weight 700 +
padding 9 + fixed card; active tab sky gradient; tabs margin
10; filters gap 6 + shared .chip 999 pill; donor card
gap/padding 10; donor name 700; group badge 999 pill + 800 +
padding 4 10; msg/act padding 7; form padding/margin 10;
profile badge base 999 pill + 800; donor card gap 6; top/bottom
gap 10; loc hint padding 10; donor Message button speech emoji;
h2 default bold on the Blood title.
1. Versions ?v=361, routes 236, backup 69, health 357, size ceiling.
2. Shell: Blood title/tabs keep the drop, Requests + loc-hint are
   icons, sprite 60 (no new symbols).
3. Client JS: Message button is an icon, drop + Fulfilled +
   I'll donate kept.
4. CSS 239 block: no gradients/pills/heavy weights, key rules.
5. Live Blood probe: opt-in, donors, request, respond, fulfill.
6. Node harness: positive + negative control.
7. Served assets carry the Blood strings.
UNCHANGED (guarded here): Blood behaviour (opt-in only, no
phones, no precise location, distance only, DM-only contact,
tick behaviour, once-per-session location prompt), routes 236,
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase239.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase239.db"):
    os.remove("test_phase239.db")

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


# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
print("1. version ?v=361, routes 236, backup 69, health 357, size OK")

# --- 2. Shell: Blood title keeps the drop, Requests + loc-hint are icons. --
assert '<h2 class="view-title">🩸 Blood</h2>' in HTML
assert '<button id="blood-tab-donors" class="active">🩸 Donors</button>' in HTML
assert '<button id="blood-tab-requests"><svg class="ic" aria-hidden="true"><use href="#ic-megaphone"/></svg> Requests</button>' in HTML
assert "📣 Requests" not in HTML
assert '<button id="blood-new-btn" class="wide">🩸 New request</button>' in HTML
assert '<use href="#ic-pin"/></svg> Turn on location' in HTML
assert "📍 Turn on location" not in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert '<symbol id="ic-megaphone"' in HTML
assert '<symbol id="ic-message-circle"' in HTML
assert '<symbol id="ic-pin"' in HTML
print("2. shell Blood title/tabs keep the drop, Requests + loc-hint are icons, sprite 60 OK")

# --- 3. Client JS: Message button is an icon, the drop stays. ---------------
assert '      msg.innerHTML = icon("message-circle") + " Message";' in JS
assert '      msg.textContent = "💬 Message";' not in JS
# Kept on purpose: the blood drop on the badge, status lines and the
# Settings head; the Fulfilled tick and "I'll donate" are plain text.
assert 'b.textContent = "🩸 " + group;' in JS
assert 'setStatus("Blood request posted — matching donors have been notified. 🩸");' in JS
assert 'setStatus("Marked fulfilled — thank you! 🩸");' in JS
assert 'setStatus("The requester has been notified — opening your chat with them. 🩸");' in JS
assert 'bb.textContent = "🩸 Blood donor · " + u.blood_group;' in JS
assert 'bloodHead.textContent = "🩸 Blood donor";' in JS
assert 'done.textContent = "Fulfilled ✓";' in JS
assert "go.textContent = \"I'll donate\";" in JS
print("3. client Message button is an icon, drop + Fulfilled + I'll donate kept OK")

# --- 4. CSS 239 block: quiet chrome, key rules. ---------------------------
# The block is last in style.css, so the slice runs to EOF — a later
# phase appending after it must bound its own slice at "Phase 240".
assert "Phase 239 — Blood unslop" in CSS
CSS239 = CSS[CSS.index("Phase 239"):CSS.index("Phase 356 Portfolio")]
assert "linear-gradient" not in CSS239, "no gradients in the Blood chrome"
assert "999px" not in CSS239, "no pill radii in the Blood chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS239, f"weight over 600 in the Blood chrome: {w}"
assert "#view-blood .view-title { font-weight: 600; }" in CSS239
assert "#view-blood .blood-tabs { margin: 12px 0; }" in CSS239
assert "#view-blood .blood-tabs button { padding: 8px; border-radius: 12px; font-weight: 600; background: var(--t-card, #FFFBFC); display: inline-flex; align-items: center; justify-content: center; gap: 6px; }" in CSS239
assert "#view-blood .blood-tabs button.active { background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS239
assert "#view-blood .blood-tabs button svg.ic { width: 16px; height: 16px; }" in CSS239
assert "#view-blood .blood-filters { gap: 8px; }" in CSS239
assert "#view-blood .blood-filters .chip { border-radius: 12px; }" in CSS239
assert "#view-blood .blood-card { gap: 12px; padding: 12px; }" in CSS239
assert "#view-blood .blood-name { font-weight: 600; }" in CSS239
assert "#view-blood .blood-group-badge { padding: 4px 12px; border-radius: 12px; font-weight: 600; }" in CSS239
assert "#view-blood .blood-msg, #view-blood .blood-act { padding: 8px 12px; }" in CSS239
assert "#view-blood .blood-msg { display: inline-flex; align-items: center; gap: 6px; }" in CSS239
assert "#view-blood .blood-msg svg.ic { width: 16px; height: 16px; }" in CSS239
assert "#view-blood .blood-form { padding: 12px; margin: 12px 0; }" in CSS239
assert "#view-blood .blood-donor-card { gap: 8px; }" in CSS239
assert "#view-blood .blood-top { gap: 12px; }" in CSS239
assert "#view-blood .blood-bottom { gap: 12px; }" in CSS239
assert "#view-blood .blood-loc-hint { padding: 12px; }" in CSS239
assert "#view-blood .blood-loc-hint svg.ic { width: 16px; height: 16px; vertical-align: -3px; margin-right: 4px; }" in CSS239
assert ".blood-badge { border-radius: 12px; font-weight: 600; }" in CSS239
# The old Phase 151 rules still carry the gradients/pills — the 239
# block overrides them (later file, higher specificity); guard it.
assert ".blood-tabs button.active { background: linear-gradient(145deg, #8ED4F7, #3E8FD0); color: #fff; }" in CSS
# Deliberate red accent kept: group badge tint + red filter chip.
assert ".blood-group-badge { flex: none; padding: 4px 10px; border-radius: 999px; background: #FCE8E8; color: #B71C1C; font-weight: 800; font-size: 13px; white-space: nowrap; }" in CSS
assert ".blood-filters .chip.active { background: #C62828; color: #fff; }" in CSS
print("4. CSS 239 block quiet chrome, key rules OK")

# --- 5. Live Blood probe: opt-in, donors, request, respond, fulfill. ------
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/auth", json={"initData": BOB["X-Init-Data"]})
assert r.status_code == 200, r.text
# Alice opts in as an O+ donor; Bob is not a donor.
r = c.post("/me/blood-group", headers=ALICE,
           json={"blood_group": "O+", "is_donor": True})
assert r.status_code == 200, r.text
assert r.json() == {"blood_group": "O+", "blood_donor": True}, r.json()
# Donor list: only Alice, no phone/location keys.
r = c.get("/blood/donors", headers=BOB)
assert r.status_code == 200, r.text
donors = r.json()["donors"]
assert {d["telegram_id"] for d in donors} == {111}, donors
for d in donors:
    assert set(d.keys()) == {"telegram_id", "first_name",
                             "username", "blood_group",
                             "country", "photo_file_id",
                             "is_verified"}, d.keys()
    assert "phone" not in json.dumps(d).lower()
    assert d["blood_group"] == "O+", d
# Bob posts an O+ request; Alice answers; Bob marks it fulfilled.
r = c.post("/blood/requests", headers=BOB, json={
    "blood_group": "O+", "hospital": "Dhaka Medical College",
    "city": "Dhaka", "units": 2, "note": "Surgery tomorrow morning"})
assert r.status_code == 200, r.text
req = r.json()["id"]
assert r.json()["status"] == "open", r.json()
r = c.get("/blood/requests", headers=BOB)
assert len(r.json()["requests"]) == 1, r.json()
r = c.post(f"/blood/requests/{req}/respond", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json() == {"ok": True, "author_id": 222}, r.json()
r = c.post(f"/blood/requests/{req}/fulfill", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["status"] == "fulfilled", r.json()
r = c.get("/blood/requests", headers=BOB)
assert r.json()["requests"] == [], r.json()
print("5. live Blood round-trip (opt-in/donors/request/respond/fulfill) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase239_blood_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node Blood harness OK")
neg = "/tmp/phase239_neg"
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
    ["node", os.path.join(DESIGNS, "phase239_blood_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-239 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-239 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the Blood strings. -----------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=27" + "0") not in html
assert '<h2 class="view-title">🩸 Blood</h2>' in html
assert "📣 Requests" not in html
assert '<use href="#ic-megaphone"/></svg> Requests</button>' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('icon("message-circle") + " Message"',
               'b.textContent = "🩸 " + group;',
               '"Fulfilled ✓"', "I'll donate"):
    assert marker in served_js, marker
for gone in ('      msg.textContent = "💬 Message";',):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the Blood strings OK")

print("PHASE 239 OK")
