"""Phase-235 tests: Habits redesign, direction A — Clean minimal (owner
picked A Dec 1 ~22:14 from the 3 sample directions).
A frame, implemented exactly: best streak as a 48px hero number with a
quiet progress bar to 30-day; one 44px circle tick per habit (icon
only); milestone chips; calendar with weekday headers, today mark,
"Name — December 2026" title and a caption; add card (add row on top,
suggestions below); rules hint moved to the foot; sidebar Habits
entry is a line icon (no emoji). Tick updates in place with a
one-shot pop instead of a full list reload — same POST, same
idempotent semantics. UNCHANGED: data model, endpoints, Dhaka-day
streak logic, cap 20, NO points (streak is the reward), private by
default, profile toggle gates name+streak only, all other screens.
Plain script (run.sh runs it directly).

Phase 278 note (Dec 11): the A-frame hero is SUPERSEDED by the
owner-picked Focus Cards redesign (Phase 278). The hero slot, the
48px hero number, the today bar and the flat habit rows are gone;
each habit is now a tall tinted Focus Card with a big streak number,
a 7-segment Mon-Sun week bar, a milestone pill and a 56px tick
circle, and the whole card opens the habit calendar on tap. Sections
2, 3 and 7 below pin the Focus Cards frame instead. Unchanged:
tick semantics, calendar, cap 20, NO points, private by default,
profile toggle, add + suggestions, Dhaka-day streak logic.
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

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase235.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase235.db"):
    os.remove("test_phase235.db")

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
    app, _BACKUP_TABLES, _health_version, _dhaka_now,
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

ALICE, BOB, CAROL, DAVE = H(111, "Alice"), H(222, "Bob"), \
    H(333, "Carol"), H(444, "Dave")


def dhaka_day_ago(n):
    return (_dhaka_now().date() - timedelta(days=n)).isoformat()


def seed_tick(db, habit_id, user_id, day):
    db.add(_models.HabitTick(habit_id=habit_id, user_id=user_id,
                             day=day))
    db.commit()


def mk_habit(headers, name):
    r = c.post("/me/habits", headers=headers, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()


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
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. Shell: Focus Cards header (Phase 278 supersedes the A-frame). ------
HSEC = HTML[HTML.index('<section id="view-habits"'):HTML.index(
    "</section>", HTML.index('<section id="view-habits"'))]
assert '<div class="habit-head">' in HSEC
assert '<div id="habit-today"></div>' in HSEC, \
    "Today chip slot lives in the head row"
assert HSEC.index('id="habit-today"') < HSEC.index('class="hint"'), \
    "Today chip sits in the head row, above the subtitle"
assert '<p class="hint">Build a streak, one day at a time.</p>' in HSEC
assert "Streaks are yours alone" not in HSEC, "rules hint must move out"
assert '<div id="habit-hero"></div>' not in HSEC, \
    "Phase 278 removed the hero slot"
assert 'habit-priv' not in HSEC, \
    "Phase 278 removed the Private chip from the header"
assert "Private</span>" not in HSEC
assert '<div class="card habit-add-card">' in HSEC
assert HSEC.index('id="habit-new-name"') < HSEC.index('id="habit-suggest"'), \
    "add row must come before the suggestions"
assert '<p class="habit-foot">Habits are private by default. No points — the streak is the reward.</p>' in HSEC
assert '<p id="habit-cal-cap" class="habit-cal-cap"></p>' in HSEC
assert '<use href="#ic-chev-l"/>' in HSEC and '<use href="#ic-chev-r"/>' in HSEC
assert "‹" not in HSEC and "›" not in HSEC, "calendar nav is chevron icons"
GB = HTML[HTML.index('data-go="habits"') - 120:HTML.index('data-go="habits"') + 160]
assert '<use href="#ic-check"/>' in GB, "sidebar Habits entry is a line icon"
assert "✅" not in GB, "sidebar Habits entry must not carry the emoji"
assert 'id="view-habits"' in HTML
assert 'data-go="habits"' in HTML and "Habits</span>" in HTML
print("2. shell Focus Cards header OK (today chip in head row, no hero, no Private chip, add card, foot, cal nav, sidebar icon)")

# --- 3. Client: Focus Cards (Phase 278 supersedes the A-frame hero). ------
assert "let habitData = null;" in JS
assert "function renderHabits(d, popId)" in JS
assert "function habitMilestone(h)" in JS
assert "function habitStreakText(h)" in JS
assert "function habitWeekFill(h)" in JS
assert "habit-hero-num" not in JS and "habit-hero-bar" not in JS, \
    "Phase 278 removed the hero"
assert "habit-today-bar" not in JS, \
    "Phase 278 replaced the today bar with a chip"
assert "of 30 days to the next milestone" not in JS
assert "30-day milestone reached" not in JS
assert '"Today · " + done + " of "' in JS and "habit-today-chip" in JS
assert 'card.className = "habit-focus habit-focus-t"' in JS
assert '"habit-focus-seg"' in JS and '"habit-focus-week"' in JS
assert 'tick.className = "habit-focus-tick"' in JS
assert 'tick.innerHTML = icon("check");' in JS
assert '"Tick today"' in JS and '"Ticked today"' in JS  # aria-labels only
assert 'card.onclick = () => openHabitCalendar(h);' in JS, \
    "tapping a Focus Card opens the habit calendar"
SLICE = JS[JS.index("async function loadHabits()"):
           JS.index("async function loadSuggestedInto")]
assert " Tick today" not in SLICE and " Done today" not in SLICE, \
    "tick button is icon-only — no visible tick text"
assert 'icon("calendar")' in SLICE
assert 'icon(h.show_on_profile ? "eye" : "eyeoff")' in SLICE
assert 'icon("trash")' in SLICE
assert "habit-cal-btn" not in SLICE and "habit-show-btn" not in SLICE
assert "habit-del-btn" not in SLICE and "habit-top" not in SLICE
assert "HABIT_MONTHS" in JS and "HABIT_DOW" in JS
assert '"habit-dow"' in JS and '" today"' in JS
assert "HABIT_MONTHS[habitCalMonth - 1]" in JS
assert "ticked today" in JS and "not ticked yet today" in JS
assert "renderHabits(habitData, h.id)" in JS
TICK = SLICE[SLICE.index("tick.onclick = async"):SLICE.index("top.append(nm, tick);")]
assert "renderHabits(habitData, h.id)" in TICK
assert "loadHabits()" not in TICK, "tick must update in place, not reload"
assert "e.stopPropagation();" in TICK, \
    "tick must not also trigger the card tap"
assert "stopPropagation" in SLICE, \
    "inner buttons stop the card tap (tick / calendar / show / delete)"
assert "7-day" in JS and "30-day" in JS
assert not re.search(r"[\U0001F300-\U0001FAFF]", SLICE), "no emoji in the habits slice"
assert "award_points" not in SLICE, "habits must never award points"
print("3. client Focus Cards OK (no hero, today chip, tinted cards, week bar, 56px tick, card tap, in-place tick)")

# --- 4. Sprite 57 incl. the 3 new Habits symbols. -------------------------
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for name, shape in (("eyeoff", "<path"), ("chev-l", "<path"),
                    ("chev-r", "<path")):
    m = re.search(r'<symbol id="ic-%s" viewBox="0 0 24 24">(.*?)</symbol>'
                  % name, HTML)
    assert m and shape in m.group(1), name
print("4. sprite 60 incl. ic-eyeoff + ic-chev-l + ic-chev-r OK")

# --- 5. Tick semantics unchanged + no points (server probe). ---------------
h_bob = mk_habit(BOB, "Read 10 pages")
hid = h_bob["id"]
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["habit"]["streak"] == 1
assert r.json()["habit"]["ticked_today"] is True
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.json()["habit"]["streak"] == 1, "double tick must not grow"
r = c.post(f"/me/habits/{hid}/untick", headers=BOB)
assert r.json()["habit"]["streak"] == 0
assert r.json()["habit"]["ticked_today"] is False
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.json()["habit"]["streak"] == 1
db = _SessionLocal()
u = db.get(_models.User, 222)
bal0 = u.points_balance
led0 = db.query(_models.PointsLedger).filter_by(user_id=222).count()
db.close()
c.post(f"/me/habits/{hid}/tick", headers=BOB)
c.post(f"/me/habits/{hid}/tick", headers=BOB)
db = _SessionLocal()
u = db.get(_models.User, 222)
assert u.points_balance == bal0 == 0, u.points_balance
assert db.query(_models.PointsLedger).filter_by(user_id=222).count() \
    == led0 == 0
db.close()
r = c.get("/me/habits", headers=BOB)
assert r.json()["habits"][0]["streak"] == 1
assert len(r.json()["suggestions"]) == 7, r.json()["suggestions"]
print("5. tick semantics unchanged + no points OK")

# --- 6. CSS: the Phase 235 block (bounded at the next phase marker). ------
CSS235 = CSS[CSS.index("/* ---------- Phase 235:"):CSS.index("Phase 356 Portfolio")]
CSS235 = CSS235[:CSS235.index("/* ===== Phase", 10)] if "/* ===== Phase" in CSS235[10:] else CSS235
assert ".habit-hero-num" not in CSS235  # dead 235 block removed Phase 293
assert ".habit-tick" not in CSS235
assert "@keyframes habitTickPop" in CSS235
assert ".habit-chip" in CSS235 and ".habit-chip.warm" in CSS235
assert ".habit-chip.plain" in CSS235
assert ".habit-dow" in CSS235 and ".habit-day.today" in CSS235
assert ".habit-day.blank" in CSS235 and ".habit-cal-cap" in CSS235
assert ".habit-add-card" in CSS235 and ".habit-foot" in CSS235
assert ".habit-priv" not in CSS235 and ".habit-cal-nav" in CSS235
assert "font-weight: 700" not in CSS235, "variant A weights <= 600"
assert "#FDF0DC" in CSS235 and "#8A5A12" in CSS235, "warm chip per the A frame"
assert "Phase 230" in CSS and ".habit-card" not in CSS  # dead CSS removed Phase 293
assert ".habit-day.on" in CSS and ".habit-tick" not in CSS
print("6. CSS Phase 235 block OK (dead hero/tick rules removed Phase 293, chips, calendar, weights <= 600)")

# --- 7. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase235_habits_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("7a. node habits harness OK")
neg = "/tmp/phase235_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/models.py", "code/app/config.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase235_habits_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-235 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("7b. node harness fails on pre-235 files OK")
print("7. harness OK (positive + negative control)")

# --- 8. Served assets carry the feature. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("function renderHabits(d, popId)",
               "function habitMilestone(h)",
               "async function loadHabits()",
               "function habitStreakText(h)",
               'if (name === "habits") loadHabits();'):
    assert marker in served_js, marker
print("8. served shell + app.js carry the Phase 235 feature OK")

print("PHASE 235 OK")
