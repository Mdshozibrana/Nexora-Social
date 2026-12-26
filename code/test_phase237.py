"""Phase-237 tests: English-only (owner standing order Dec 1 ~22:15:
"the bot's text will all be in English"). Every USER-FACING Bengali
string is English now; the member's own typed content, the Bengali
input keywords Nexa matches on, the Bengali-digit normaliser, and
comments/test quotes are untouched.
1. Versions ?v=361, routes 236, backup 69, health 357, size ceiling.
2. No user-facing Bengali in app.js / index.html (comment-aware scan).
3. No user-facing Bengali in main.py: the Nexa fallback holds Bengali
   only inside its has() input-match lists; elsewhere only comments,
   docstrings and the digit normaliser may carry Bengali.
4. Habit suggestions are the 7 English names, served live too.
5. Nexa answers in English even when asked in Bengali (fallback +
   system prompt + live /assistant/chat probe).
6. Client strings: Blood button, donor checkbox, Stars note, help tip,
   BDT currency, earn-rate fine print — all English, no ৳ anywhere.
7. Bengali-digit input normalisation still works.
8. Node harness: positive + negative control.
9. Served assets carry the English strings.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase237.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase237.db"):
    os.remove("test_phase237.db")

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

# --- 2. No user-facing Bengali in app.js / index.html. -------------------
# A Bengali line is allowed only as a comment: a //-led line, or inside
# a /* */ block (app.js) / <!-- --> block (index.html). Everything else
# that a member can read must be English.
def bengali_code_lines(src, kind):
    bad = []
    in_block = False
    for i, ln in enumerate(src.splitlines(), 1):
        s = ln.strip()
        is_comment = s.startswith("//") or in_block
        if kind == "js":
            if "/*" in ln:
                is_comment = True
                in_block = True
            if "*/" in ln:
                in_block = False
        else:
            if "<!--" in ln:
                is_comment = True
                in_block = True
            if "-->" in ln:
                in_block = False
        if BN.search(ln) and not is_comment:
            bad.append((i, ln.strip()[:100]))
    return bad


assert bengali_code_lines(JS, "js") == [], bengali_code_lines(JS, "js")
assert bengali_code_lines(HTML, "html") == [], \
    bengali_code_lines(HTML, "html")
assert "৳" not in JS and "৳" not in HTML, "taka mark must be BDT now"
print("2. app.js + index.html carry no user-facing Bengali OK")

# --- 3. No user-facing Bengali in main.py. --------------------------------
# Inside _nexa_fallback, Bengali survives ONLY in the has() input-match
# lists (the member's own words, never displayed): strip those calls
# and the rest of the function must be Bengali-free.
fb_start = MAIN.index("def _nexa_fallback(text):")
fb_end = MAIN.index("# Google retires/renames Gemini models quickly",
                    fb_start)
fb = MAIN[fb_start:fb_end]
fb_no_has = re.sub(r"has\([^)]*\)", "", fb, flags=re.S)
assert not BN.search(fb_no_has), \
    [ln for ln in fb_no_has.splitlines() if BN.search(ln)]
# Outside the fallback, Bengali is allowed only in comments, docstrings
# (tracked by triple-quote state) and the digit normaliser.
rest = MAIN[:fb_start] + MAIN[fb_end:]
in_doc = False
bad = []
for ln in rest.splitlines():
    if BN.search(ln):
        s = ln.strip()
        if not (s.startswith("#") or '"""' in ln or in_doc
                or "_BN_DIGIT_TRANS" in ln):
            bad.append(ln.strip()[:100])
    if ln.count('"""') % 2 == 1:
        in_doc = not in_doc
assert bad == [], bad
assert "_nexa_is_bn" not in MAIN, "dead Bengali detector must be gone"
assert "reply in the same language the member writes in" not in MAIN
print("3. main.py Bengali only in has() lists + comments/docstrings OK")

# --- 4. Habit suggestions are English, live too. --------------------------
EN_SUGGESTIONS = ("Prayer", "Quran Recitation", "Reading",
                  "Exercise/Walking", "Drinking Water",
                  "Sleep Schedule", "Studying")
assert tuple(main_mod.HABIT_SUGGESTIONS) == EN_SUGGESTIONS, \
    main_mod.HABIT_SUGGESTIONS
r = c.get("/me/habits", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json()["suggestions"] == list(EN_SUGGESTIONS), r.json()
assert not BN.search(r.text), "served suggestions must be English"
print("4. habit suggestions English (tuple + live endpoint) OK")

# --- 5. Nexa answers in English even when asked in Bengali. --------------
assert "always reply in English" in _NEXA_SYSTEM, _NEXA_SYSTEM
assert "same language" not in _NEXA_SYSTEM
for q, want in (("পয়েন্ট কীভাবে পাবো?", "20"),
                ("গেম", "The Games page has 6 games"),
                ("বিদায়", "Bye!"),
                ("help", "monetization"),
                ("random words here", "Good question!")):
    reply = _nexa_fallback(q)
    assert want in reply, (q, reply)
    assert not BN.search(reply), (q, reply)
r = c.post("/assistant/chat", headers=ALICE,
           json={"message": "পয়েন্ট কীভাবে পাবো?"})
assert r.status_code == 200, r.text
j = r.json()
assert j["ai"] is False, j
assert "20" in j["reply"] and "point" in j["reply"].lower(), j
assert not BN.search(j["reply"]), j
print("5. Nexa English-only (fallback + system prompt + live probe) OK")

# --- 6. Client strings: Blood, Stars, donor, BDT, earn fine print. ------
assert "I'll donate" in JS
assert "আমি দেবো" not in JS
assert "I want to donate blood — show me as a donor of this group." in JS
assert "Pay in the bot chat — the invoice came " in JS
assert "from Telegram. " in JS
assert "Tap “I'll donate” on a request" in JS
assert '"BDT " + Number' in JS, "fmtTk must prefix BDT"
assert '"BDT " + parseFloat' in JS, "rate-per-ad must prefix BDT"
assert "Rate per 1,000 ads (BDT)" in HTML
assert "No ad provider is live" in HTML
assert "টাকার অঙ্কগুলো" not in HTML
# The 236 upload strings stayed English.
assert "Couldn't reach the server — tap to retry" in JS
assert "Upload stalled — try again" in JS
print("6. client strings English (Blood/Stars/donor/BDT/earn) OK")

# --- 7. Bengali-digit input normalisation still works. --------------------
assert '_BN_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")' in MAIN
assert _looks_phone_like("০১৭১২৩৪৫৬৭৮") is True
assert _looks_phone_like("01712345678") is True
print("7. Bengali-digit normalisation intact OK")

# --- 8. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase237_english_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("8a. node English harness OK")
neg = "/tmp/phase237_neg"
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
    ["node", os.path.join(DESIGNS, "phase237_english_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-237 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("8b. node harness fails on pre-237 files OK")
print("8. harness OK (positive + negative control)")

# --- 9. Served assets carry the English strings. --------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=27" + "0") not in html
assert "Rate per 1,000 ads (BDT)" in html
assert "No ad provider is live" in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("I'll donate",
               "Pay in the bot chat — the invoice came ",
               "from Telegram. ",
               "I want to donate blood",
               '"BDT " + Number',
               "Couldn't reach the server — tap to retry"):
    assert marker in served_js, marker
assert "আমি দেবো" not in served_js
assert "৳" not in served_js
print("9. served shell + app.js carry the English strings OK")

print("PHASE 237 OK")
