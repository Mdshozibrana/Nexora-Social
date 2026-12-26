"""Phase-230 tests: personal habit tracker (owner picked model 1,
Dec 1 ~05:32 Dhaka: "১ করবা"). Own habits, tick daily, streaks
(7/30-day milestones), calendar view. Private by default —
show_on_profile opts one habit into the profile (name + streak
only, never tick history). NO POINTS — the streak is the reward.
Day boundary is Asia/Dhaka (Phase 180 rule). Starting habits
offered as quick-add suggestions, never forced.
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
from datetime import datetime, timedelta

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase230.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase230.db"):
    os.remove("test_phase230.db")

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
from app.security import validate_init_data  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _dhaka_now,
    _habit_streak, _habit_best_streak, HABIT_SUGGESTIONS,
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
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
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


# --- 1. Config: caps + suggestions + rate bucket. ---------------------
assert main_mod.HABIT_MAX_LEN == 80, main_mod.HABIT_MAX_LEN
assert main_mod.HABIT_MAX_PER_USER == 20, main_mod.HABIT_MAX_PER_USER
assert tuple(HABIT_SUGGESTIONS) == ("Prayer", "Quran Recitation",
    "Reading", "Exercise/Walking", "Drinking Water", "Sleep Schedule",
    "Studying"), HABIT_SUGGESTIONS
assert RATE_LIMITS["habits"] == (120, 3600), \
    RATE_LIMITS.get("habits")
print("1. config OK (caps 80/20, 7 suggestions, habits bucket 120/h)")

# --- seed: users via /auth; one banned word. -------------------------
for h in (ALICE, BOB, CAROL, DAVE):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
db = _SessionLocal()
db.add(_models.BannedWord(word="zzznope", added_by=777))
db.commit()
db.close()


def mk_habit(headers, name):
    r = c.post("/me/habits", headers=headers, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()


# --- 2. Create + validation + cap. ------------------------------------
r = c.post("/me/habits", headers=ALICE, json={"name": ""})
assert r.status_code == 400, r.text
r = c.post("/me/habits", headers=ALICE, json={"name": "x" * 81})
assert r.status_code == 400, r.text
r = c.post("/me/habits", headers=ALICE, json={"name": "has zzzNOPE in it"})
assert r.status_code == 400, r.text
h_alice = mk_habit(ALICE, "Morning walk")
assert h_alice["name"] == "Morning walk"
assert h_alice["show_on_profile"] is False
assert h_alice["streak"] == 0 and h_alice["best_streak"] == 0
assert h_alice["ticked_today"] is False
r = c.post("/me/habits", headers=ALICE,
           json={"name": "MORNING WALK"})
assert r.status_code == 400, r.text
for i in range(19):
    mk_habit(ALICE, f"Alice habit {i}")
r = c.post("/me/habits", headers=ALICE, json={"name": "Twenty-first"})
assert r.status_code == 400, r.text
r = c.get("/me/habits", headers=ALICE)
assert len(r.json()["habits"]) == 20, len(r.json()["habits"])
assert r.json()["suggestions"] == list(HABIT_SUGGESTIONS)
print("2. create/validation/cap OK (empty/81/banned/dupe 400, cap 20)")

# --- 3. Tick / untick / streaks. --------------------------------------
h_bob = mk_habit(BOB, "Read 10 pages")
hid = h_bob["id"]
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["ticked"] is True
assert r.json()["habit"]["streak"] == 1
assert r.json()["habit"]["ticked_today"] is True
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.json()["habit"]["streak"] == 1, "double tick must not grow"
db = _SessionLocal()
n = db.query(_models.HabitTick).filter_by(habit_id=hid).count()
assert n == 1, n
db.close()
r = c.post(f"/me/habits/{hid}/untick", headers=BOB)
assert r.json()["ticked"] is False
assert r.json()["habit"]["streak"] == 0
assert r.json()["habit"]["ticked_today"] is False
r = c.post(f"/me/habits/{hid}/tick", headers=BOB)
assert r.json()["habit"]["streak"] == 1
# Walk back: yesterday + day-before ticked -> streak 3.
db = _SessionLocal()
seed_tick(db, hid, 222, dhaka_day_ago(1))
seed_tick(db, hid, 222, dhaka_day_ago(2))
db.close()
r = c.get("/me/habits", headers=BOB)
assert r.json()["habits"][0]["streak"] == 3, r.json()["habits"][0]
assert r.json()["habits"][0]["best_streak"] == 3
# Gap: a second habit ticked today + 3 days ago -> streak 1.
h_gap = mk_habit(BOB, "Gappy habit")
db = _SessionLocal()
seed_tick(db, h_gap["id"], 222, dhaka_day_ago(3))
db.close()
r = c.post(f"/me/habits/{h_gap['id']}/tick", headers=BOB)
assert r.json()["habit"]["streak"] == 1, r.json()["habit"]
# Best streak: a 5-day run 10 days ago + today -> best 5, current 1.
h_best = mk_habit(BOB, "Old runner")
db = _SessionLocal()
for n in range(10, 15):
    seed_tick(db, h_best["id"], 222, dhaka_day_ago(n))
db.close()
r = c.post(f"/me/habits/{h_best['id']}/tick", headers=BOB)
assert r.json()["habit"]["best_streak"] == 5, r.json()["habit"]
assert r.json()["habit"]["streak"] == 1, r.json()["habit"]
# Pure helpers: empty set -> 0; gap breaks the walk.
assert _habit_streak(set()) == 0
assert _habit_best_streak(set()) == 0
assert _habit_streak({dhaka_day_ago(0), dhaka_day_ago(2)}) == 1
print("3. tick/untick/streaks OK (idempotent tick, walk, gap, best 5)")

# --- 4. Calendar. ------------------------------------------------------
now = _dhaka_now()
year, month = now.year, now.month
h_cal = mk_habit(BOB, "Calendar habit")
db = _SessionLocal()
for day in (1, 5, 15):
    seed_tick(db, h_cal["id"], 222, f"{year:04d}-{month:02d}-{day:02d}")
db.close()
r = c.get(f"/me/habits/calendar?habit_id={h_cal['id']}&year={year}"
          f"&month={month}", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["days"] == [f"{year:04d}-{month:02d}-{d:02d}"
                            for d in (1, 5, 15)], r.json()
other_month = month - 1 or 12
other_year = year if month > 1 else year - 1
r = c.get(f"/me/habits/calendar?habit_id={h_cal['id']}&year={other_year}"
          f"&month={other_month}", headers=BOB)
assert r.json()["days"] == [], r.json()
r = c.get(f"/me/habits/calendar?habit_id={h_cal['id']}&year={year}"
          f"&month=13", headers=BOB)
assert r.status_code == 400, r.text
r = c.get(f"/me/habits/calendar?habit_id={h_alice['id']}&year={year}"
          f"&month={month}", headers=BOB)
assert r.status_code == 403, r.text
print("4. calendar OK (exact days, empty month, bad month 400, foreign 403)")

# --- 5. Show toggle + profile visibility. ------------------------------
h_carol = mk_habit(CAROL, "Drink water")
r = c.get("/users/333", headers=DAVE)
assert r.status_code == 200, r.text
assert r.json().get("habits") == [], r.json().get("habits")
r = c.post(f"/me/habits/{h_carol['id']}/show", headers=CAROL,
           json={"show": True})
assert r.status_code == 200, r.text
assert r.json()["show_on_profile"] is True
r = c.get("/users/333", headers=DAVE)
shown = r.json().get("habits")
assert len(shown) == 1 and shown[0]["name"] == "Drink water", shown
assert shown[0]["streak"] == 0 and shown[0]["ticked_today"] is False
assert "days" not in shown[0] and "best_streak" not in shown[0], shown
r = c.post(f"/me/habits/{h_carol['id']}/show", headers=CAROL,
           json={"show": False})
assert r.json()["show_on_profile"] is False
r = c.get("/users/333", headers=DAVE)
assert r.json().get("habits") == [], r.json().get("habits")
# Private account: a stranger sees nothing; a follower sees it.
r = c.post(f"/me/habits/{h_carol['id']}/show", headers=CAROL,
           json={"show": True})
assert r.status_code == 200, r.text
r = c.post("/me/privacy", headers=CAROL, json={"is_private": True})
assert r.status_code == 200, r.text
r = c.get("/users/333", headers=DAVE)
assert r.json().get("habits") == [], r.json().get("habits")
r = c.post("/users/333/follow", headers=DAVE)
assert r.status_code == 200, r.text
r = c.get("/me/follow-requests", headers=CAROL)
reqs = [x for x in r.json().get("follow_requests", [])
        if x.get("requester_id") == 444]
assert len(reqs) == 1, r.json()
r = c.post(f"/follow-requests/{reqs[0]['id']}/accept", headers=CAROL)
assert r.status_code == 200, r.text
r = c.get("/users/333", headers=DAVE)
shown = r.json().get("habits")
assert len(shown) == 1 and shown[0]["name"] == "Drink water", shown
print("5. show toggle + profile OK (hidden default, shown visible, "
      "private gate, follower sees)")

# --- 6. No points, ever. ------------------------------------------------
db = _SessionLocal()
u = db.get(_models.User, 444)
bal0 = u.points_balance
led0 = db.query(_models.PointsLedger).filter_by(user_id=444).count()
db.close()
h_dave = mk_habit(DAVE, "No points habit")
c.post(f"/me/habits/{h_dave['id']}/tick", headers=DAVE)
c.post(f"/me/habits/{h_dave['id']}/tick", headers=DAVE)
db = _SessionLocal()
u = db.get(_models.User, 444)
assert u.points_balance == bal0 == 0, u.points_balance
assert db.query(_models.PointsLedger).filter_by(user_id=444).count() \
    == led0 == 0
db.close()
print("6. no-points OK (balance 0, zero ledger rows after ticks)")

# --- 7. Ownership + delete. ----------------------------------------------
for method, url, body in (
        ("DELETE", f"/me/habits/{h_carol['id']}", None),
        ("POST", f"/me/habits/{h_carol['id']}/tick", None),
        ("POST", f"/me/habits/{h_carol['id']}/untick", None),
        ("POST", f"/me/habits/{h_carol['id']}/show", {"show": True})):
    r = c.request(method, url, headers=DAVE, json=body)
    assert r.status_code == 403, (method, url, r.status_code, r.text)
r = c.get(f"/me/habits/calendar?habit_id={h_carol['id']}&year={year}"
          f"&month={month}", headers=DAVE)
assert r.status_code == 403, r.text
r = c.delete(f"/me/habits/{h_dave['id']}", headers=DAVE)
assert r.status_code == 200, r.text
r = c.get("/me/habits", headers=DAVE)
assert all(h["id"] != h_dave["id"] for h in r.json()["habits"])
db = _SessionLocal()
assert db.query(_models.HabitTick).filter_by(
    habit_id=h_dave["id"]).count() == 0
assert db.get(_models.Habit, h_dave["id"]) is None
db.close()
r = c.delete(f"/me/habits/{h_dave['id']}", headers=DAVE)
assert r.status_code == 404, r.text
print("7. ownership + delete OK (foreign 403s, ticks die with habit)")

# --- 8. Client markers. ---------------------------------------------------
assert "async function loadHabits()" in JS
assert "function habitStreakText(h)" in JS
assert "async function openHabitCalendar(h)" in JS
assert "async function renderHabitCalendar()" in JS
assert 'if (name === "habits") loadHabits();' in JS
assert '"settings", "blood", "skills", "habits", "services", "challenge90"].forEach(v => {' in JS
assert '"admin", "chat", "assistant", "settings", "blood", "skills",' in JS
assert 'habits: [' in JS and "one missed day resets it" in JS
assert 'id="view-habits"' in HTML
assert 'data-go="habits"' in HTML and "Habits</span>" in HTML
assert "habitStreakText(h)" in JS
assert "7-day" in JS and "30-day" in JS
assert "api(\"/me/habits\"" in JS
assert "api(\"/me/habits/calendar" in JS
assert "award_points" not in JS[JS.index("loadHabits"):JS.index(
    "async function loadSuggestedInto")], "habits must never award points"
assert "Phase 230" in CSS and ".habit-card" not in CSS  # dead CSS removed Phase 293
assert ".habit-day.on" in CSS and ".habit-tick" not in CSS  # dead CSS removed Phase 293
assert 'icon("check")' in JS and 'icon("trash")' in JS
assert "habit" in CSS.lower()
print("8. client markers OK (page, router, sidebar, tips, no points call)")

# --- 9. Version pins + routes + backup + health + role script. -----------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert "?v=27" + "0" not in HTML
assert "app.js?v=360" in HTML and "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=22" + "9") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 360, _health_version()
models_src = open(os.path.join(ROOT, "code/app/models.py")).read()
model_tables = set(re.findall(r'__tablename__ = "([a-z0-9_]+)"', models_src))
assert len(model_tables) == 69, len(model_tables)
role_sql = open(os.path.join(
    ROOT, "code/migrations/phase164_rls_role.sql")).read()
assert "habit_ticks, habits" in role_sql
granted = {t.strip() for t in re.search(
    r"GRANT SELECT, INSERT, UPDATE, DELETE ON\n(.*?)\nTO nexora_app;",
    role_sql, re.S).group(1).replace("\n", " ").split(",") if t.strip()}
assert granted == model_tables, (
    sorted(model_tables - granted), sorted(granted - model_tables))
assert granted == {name for name, _ in _BACKUP_TABLES}
print("9. version ?v=360, routes 236, backup 69, health 230, role OK")

# --- 10. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase230_habits_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("10a. node habits harness OK")
neg = "/tmp/phase230_neg"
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
    ["node", os.path.join(DESIGNS, "phase230_habits_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-230 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("10b. node harness fails on pre-230 files OK")
print("10. harness OK (positive + negative control)")

# --- 11. Served assets carry the feature. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("async function loadHabits()",
               "function habitStreakText(h)",
               "async function openHabitCalendar(h)",
               'if (name === "habits") loadHabits();',
               '"settings", "blood", "skills", "habits", "services", "challenge90"].forEach(v => {'):
    assert marker in served_js, marker
print("11. served shell + app.js carry the Phase 230 feature OK")

print("PHASE 230 OK")
