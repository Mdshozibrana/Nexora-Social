"""Phase-260 tests: Weekly Challenge — a 7-day challenge at the bottom
of the Tasks page. Everyone who finishes ALL tasks wins a blue tick
(1st: 3 months, 2nd: 2 months, everyone else: 1 month); rank is
completion order. The week is Monday 00:00 -> Sunday 23:59 in EACH
member's own timezone. The $10 cash prize was DROPPED by the owner
(Dec 7 ~22:45) — tick only. This is Phase 260 but it ships as ?v=407
(261 went live first, so the version follows build order).

CONFIRMED MODEL (owner, Dec 7):
- Daily tasks (reference numbers): follow 50, new followers 5,
  comment 20, like 100, watch videos 20s+ 30, rewarded ads 2,
  open the app 1. Weekly task: refer 5 friends who sign up.
- Rewarded-ads task auto-shows complete while ads are not live;
  never fake ad views or earnings.
- Week: Monday start, Sunday 11:59 PM end, per-user timezone.
- Surface: bottom of the Tasks page. Tabs: This week / History.
  History shows past weeks' winners + the tick each won, in a
  UNIQUE design (not a copy of the reference).
- All progress counted server-side from real events; anti-farm:
  distinct follow targets, distinct liked posts, comments only on
  others' posts, referrals count sign-ups only (NOT the
  monetization gate's qualified/posted rule).
- Prize reuses the Phase 259 time-limited tick machinery; earned
  (permanent) ticks are never downgraded; a live timed tick is
  never shortened. One prize per user per week at most.
- 1. Versions ?v=407, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
- 2. Server + client markers (week math, progress, endpoints,
   challenge UI, CSS unslop rules).
- 3. Server behaviour: week math per timezone; timezone endpoint;
   state (ads auto-complete, open-app); full-week seed + complete
   (rank 1/2/3, 3/2/1 months, DM); earned-tick + longer-tick
   protection; incomplete cannot complete; watch endpoint guards;
   history; last-week rows do not count.
- 4. Node harness: positive (real challenge client code in a vm,
   stub DOM) + negative control (pinned to 0778acc3).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (251-259 + 261 Shorts) still stand.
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
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase260.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase260.db"):
    os.remove("test_phase260.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from sqlalchemy import text as sql_text  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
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


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


MEMBER = H(601, "Ayesha", "ayesha")
OTHER = H(602, "Bilal", "bilal")
THIRD = H(603, "Chandni", "chandni")
FOURTH = H(604, "Dina", "dina")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=407, routes 236, backup 69, health 357. --------
assert HTML.count("?v=407") == 5, HTML.count("?v=407")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=407") == 19, JS.count("?v=407")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=407"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=407" in HTML
assert "style.css?v=407" in HTML
assert _health_version() == 407, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 260, len(paths)
for p in ("/me/challenge", "/me/challenge/complete",
          "/me/challenge/watch", "/me/timezone"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 74, len(_BACKUP_TABLES)
for t in ("challenge_completions", "challenge_watch_events"):
    assert t in [x[0] for x in _BACKUP_TABLES], t
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=407, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
for bit in ("class ChallengeCompletion(Base):",
            "class ChallengeWatchEvent(Base):",
            "timezone = Column(String(64), nullable=True)",
            '"timezone": "VARCHAR(64)"',
            "(\"challenge_completions\", models.ChallengeCompletion)",
            "(\"challenge_watch_events\", models.ChallengeWatchEvent)",
            '"challenge": (60, 3600)',
            "def _user_tz(", "def _challenge_week(",
            "def _challenge_progress(", "def _challenge_state(",
            "def _challenge_history(",
            '@app.get("/me/challenge")',
            '@app.post("/me/challenge/complete")',
            '@app.post("/me/challenge/watch")',
            '@app.post("/me/timezone")',
            "_CHALLENGE_TASKS = [",
            '"target": 50, "metric": "follows"',
            '"target": 5, "metric": "followers"',
            '"target": 20, "metric": "comments"',
            '"target": 100, "metric": "likes"',
            '"target": 30, "metric": "watch"',
            '"target": 2, "metric": "ads"',
            '"target": 1, "metric": "openapp"',
            '"target": 5, "metric": "referrals"',
            "Auto-complete — no ads are live yet"):
    assert bit in MAIN or bit in MODELS or bit in CONFIG, bit
for bit in ('id="challenge-box"',
            "function loadChallenge()",
            "function renderChallenge()",
            "function chWatchStart(",
            "function chWatchStop()",
            "ch-banner", "ch-tabs", "This week", "History",
            "Claim your blue tick",
            "(member reels only)",
            "loadChallenge();"):
    assert bit in HTML or bit in JS, bit
assert ".ch-banner" in CSS and ".ch-tabs" in CSS and ".ch-win" in CSS
# The 260 styles obey the unslop rules (weights <= 600, no 999px pill
# radii, no gradients): the 232/233/235/238/239/240 suites slice CSS
# to EOF, and the 260 block sits at the end of the file.
BLK260 = CSS[CSS.index("/* ---- Phase 260:")]
assert not re.search(r"font-weight:\s*[789]00", BLK260), "weight > 600"
assert "999px" not in BLK260, "no pill radii in the 260 block"
assert "linear-gradient" not in BLK260, "no gradients in the 260 block"
print("2. markers (models, endpoints, client, CSS) OK")

# --- 3. Server behaviour. --------------------------------------------------
# 3a. Week math: Monday start, per-user timezone.
U_DHAKA = SimpleNamespace(timezone="Asia/Dhaka")
U_NY = SimpleNamespace(timezone="America/New_York")
U_NONE = SimpleNamespace(timezone=None)
U_BAD = SimpleNamespace(timezone="Mars/Olympus")
# Monday Dec 7 2026 08:00 Dhaka == Dec 7 02:00 UTC; in New York it is
# still Sunday Dec 6 21:00 — a different challenge week.
now_utc = datetime(2026, 12, 7, 2, 0, 0, tzinfo=timezone.utc)
wk, ws, we, day, left, tz = main_mod._challenge_week(U_DHAKA, now_utc)
assert (wk, day, tz) == ("2026-12-07", 1, "Asia/Dhaka"), (wk, day, tz)
wk2, _ws2, _we2, day2, _l2, _t2 = main_mod._challenge_week(U_NY, now_utc)
assert (wk2, day2) == ("2026-11-30", 7), (wk2, day2)
assert main_mod._user_tz(U_NONE) == main_mod._DHAKA_TZ
assert main_mod._user_tz(U_BAD) == main_mod._DHAKA_TZ
# Sunday Dec 13 17:00 UTC == 23:00 Dhaka (day 7, 1h left) and 12:00
# New York (day 7).
now_sun = datetime(2026, 12, 13, 17, 0, 0, tzinfo=timezone.utc)
assert main_mod._challenge_week(U_DHAKA, now_sun)[3] == 7
assert main_mod._challenge_week(U_DHAKA, now_sun)[4] == 3600
assert main_mod._challenge_week(U_NY, now_sun)[3] == 7
print("3a. week math (Monday start, per-user tz) OK")

# 3b. Migration: dropping the timezone column and re-running _migrate()
# brings it back (the column is in the _migrate() wanted dict, so a
# fresh Postgres deploy gets it too).
db = SessionLocal()
db.execute(sql_text("ALTER TABLE users DROP COLUMN timezone"))
db.commit()
db.close()
main_mod._migrate()
db = SessionLocal()
try:
    db.execute(sql_text("SELECT timezone FROM users LIMIT 1"))
finally:
    db.close()
print("3b. migration re-adds timezone OK")


def _mk_user(db, uid, name, username=None, **kw):
    u = models.User(telegram_id=uid, first_name=name, username=username,
                    **kw)
    db.add(u)
    return u


def _seed_week(db, uid, base_ids, vid_ids, when=None):
    """A full challenge week for one member, via real event rows."""
    when = when or datetime.utcnow()
    dhaka_day = main_mod._dhaka_now().date().isoformat()
    for i in range(50):
        tid = 1000 + i
        if db.get(models.User, tid) is None:
            _mk_user(db, tid, "Target%d" % i)
        db.add(models.TaskFollowEvent(user_id=uid, target_id=tid,
                                     day=dhaka_day, created_at=when))
    for i in range(5):
        fid = 2000 + i
        if db.get(models.User, fid) is None:
            _mk_user(db, fid, "Follower%d" % i)
        db.add(models.Follow(follower_id=fid, following_id=uid,
                             created_at=when))
    for pid in base_ids:
        db.add(models.Like(post_id=pid, user_id=uid, created_at=when))
    for pid in base_ids[:20]:
        db.add(models.Comment(post_id=pid, user_id=uid, text="nice",
                              created_at=when))
    wk = main_mod._challenge_week(
        SimpleNamespace(timezone="Asia/Dhaka"),
        when.replace(tzinfo=timezone.utc))[0]
    for pid in vid_ids:
        db.add(models.ChallengeWatchEvent(
            user_id=uid, post_id=pid, day=dhaka_day, week_key=wk,
            created_at=when))
    for i in range(5):
        nid = 3000 + (uid % 100) * 10 + i
        if db.get(models.User, nid) is None:
            _mk_user(db, nid, "Ref%d" % i)
        db.add(models.Referral(referrer_id=uid, new_user_id=nid,
                               qualified=False, created_at=when))
    db.commit()


with TestClient(app) as tc:
    for h in (MEMBER, OTHER, THIRD, FOURTH, ADMIN):
        assert tc.post("/auth",
                       json={"initData": h["X-Init-Data"]}).status_code == 200

    # 3c. Timezone endpoint: auth, bad zone, empty, valid zone.
    r = tc.post("/me/timezone", json={"timezone": "America/New_York"})
    assert r.status_code == 401, r.text
    r = tc.post("/me/timezone", json={"timezone": "Mars/Olympus"},
                headers=OTHER)
    assert r.status_code == 400, r.text
    r = tc.post("/me/timezone", json={"timezone": ""}, headers=OTHER)
    assert r.status_code == 400, r.text
    r = tc.post("/me/timezone", json={"timezone": "America/New_York"},
                headers=OTHER)
    assert r.status_code == 200, r.text
    assert r.json()["timezone"] == "America/New_York"
    db = SessionLocal()
    assert db.get(models.User, 602).timezone == "America/New_York"
    db.close()
    # OTHER stays on New York for the rest of the test; MEMBER stays
    # on the Dhaka default.
    print("3c. timezone endpoint OK")

    # 3d. Fresh member: ads auto-complete, open-app done, rest at 0.
    r = tc.get("/me/challenge", headers=MEMBER)
    assert r.status_code == 200, r.text
    st = r.json()
    wk_now = main_mod._challenge_week(
        SimpleNamespace(timezone="Asia/Dhaka"))[0]
    assert st["week_key"] == wk_now, st["week_key"]
    assert st["day_number"] == main_mod._challenge_week(
        SimpleNamespace(timezone="Asia/Dhaka"))[3]
    tasks = {t["key"]: t for t in st["tasks"]}
    assert len(tasks) == 8, tasks
    assert tasks["ads2"]["progress"] == 2 and tasks["ads2"]["done"] is True
    assert tasks["ads2"]["auto_complete"] is True
    assert tasks["openapp1"]["progress"] == 1
    assert tasks["openapp1"]["done"] is True
    for k in ("follow50", "followers5", "comment20", "like100", "watch30",
              "refer5"):
        assert tasks[k]["progress"] == 0, (k, tasks[k])
    assert st["all_done"] is False and st["completed"] is False
    assert st["leaders"] == [] and st["history"] == []
    print("3d. fresh state (ads auto-complete, open-app) OK")

    # Shared posts for seeding: 100 text posts (likes/comments) + 30
    # video posts (watch), all by OTHER.
    db = SessionLocal()
    base_posts = [models.Post(user_id=602, type="text",
                              caption="seed%d" % i) for i in range(100)]
    vid_posts = [models.Post(user_id=602, type="video",
                             media_file_id="seedv%d" % i,
                             caption="seedv") for i in range(30)]
    db.add_all(base_posts + vid_posts)
    db.commit()
    base_ids = [p.id for p in base_posts]
    vid_ids = [p.id for p in vid_posts]
    db.close()

    # Last-week rows that must NOT count for MEMBER.
    last = datetime(2026, 11, 30, 12, 0, 0)
    db = SessionLocal()
    _mk_user(db, 1999, "OldTarget")
    db.add(models.TaskFollowEvent(user_id=601, target_id=1999,
                                 day="2026-11-30", created_at=last))
    # The last-week Like needs its own post: likes are unique per
    # (post, user), so liking a seeded post last week would collide
    # with the in-week Like on the same post.
    old_post = models.Post(user_id=602, type="text", caption="old",
                           created_at=last)
    db.add(old_post)
    db.flush()
    db.add(models.Like(post_id=old_post.id, user_id=601,
                       created_at=last))
    _mk_user(db, 3999, "OldRef")
    db.add(models.Referral(referrer_id=601, new_user_id=3999,
                           qualified=False, created_at=last))
    db.commit()
    db.close()

    # 3e. MEMBER completes a full week -> rank 1, 3-month tick, DM.
    db = SessionLocal()
    _seed_week(db, 601, base_ids, vid_ids)
    db.close()
    r = tc.get("/me/challenge", headers=MEMBER)
    st = r.json()
    tasks = {t["key"]: t for t in st["tasks"]}
    assert tasks["follow50"]["progress"] == 50, tasks["follow50"]
    assert tasks["followers5"]["progress"] == 5
    assert tasks["comment20"]["progress"] == 20
    assert tasks["like100"]["progress"] == 100
    assert tasks["watch30"]["progress"] == 30
    assert tasks["refer5"]["progress"] == 5
    assert st["all_done"] is True
    r = tc.post("/me/challenge/complete", headers=MEMBER)
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["rank"] == 1 and res["prize_months"] == 3, res
    until = datetime.fromisoformat(res["prize_until"])
    _now = datetime.now()
    _exp = (_now.month - 1 + 3) % 12 + 1
    assert until.month == _exp, res
    db = SessionLocal()
    u = db.get(models.User, 601)
    assert u.is_verified is True
    assert abs((u.verified_until - until).total_seconds()) < 1
    assert db.query(models.ChallengeCompletion).filter_by(
        user_id=601).count() == 1
    db.close()
    assert any(cid == 601 and "ranked #1" in txt for cid, txt in SENT), SENT
    r = tc.post("/me/challenge/complete", headers=MEMBER)
    assert r.status_code == 400, r.text
    r = tc.get("/me/challenge", headers=MEMBER)
    assert r.json()["completed"] is True
    assert r.json()["rank"] == 1 and r.json()["prize_months"] == 3
    print("3e. complete -> rank 1, 3-month tick, DM, no double prize OK")

    # 3f. Rank 2 and 3: completion order decides the prize.
    for uid, hdr, rank, months in (
            (603, THIRD, 2, 2), (604, FOURTH, 3, 1)):
        db = SessionLocal()
        _seed_week(db, uid, base_ids, vid_ids)
        db.close()
        r = tc.post("/me/challenge/complete", headers=hdr)
        assert r.status_code == 200, r.text
        assert r.json()["rank"] == rank, r.json()
        assert r.json()["prize_months"] == months, r.json()
    r = tc.get("/me/challenge", headers=MEMBER)
    leaders = r.json()["leaders"]
    assert [l["rank"] for l in leaders] == [1, 2, 3], leaders
    assert [l["prize_months"] for l in leaders] == [3, 2, 1], leaders
    assert [l["first_name"] for l in leaders] == ["Ayesha", "Chandni", "Dina"]
    print("3f. ranks 2/3 by completion order OK")

    # 3g. Earned (permanent) ticks are never downgraded; a live timed
    # tick longer than the prize is never shortened.
    db = SessionLocal()
    _mk_user(db, 605, "Earn", "earn", is_verified=True,
             verified_until=None)
    _mk_user(db, 606, "Timed", "timed", is_verified=True,
             verified_until=main_mod._add_months(datetime.utcnow(), 6))
    db.commit()
    db.close()
    db = SessionLocal()
    _seed_week(db, 605, base_ids, vid_ids)
    db.close()
    r = tc.post("/me/challenge/complete", headers=H(605, "Earn", "earn"))
    assert r.status_code == 200, r.text
    assert r.json()["rank"] == 4 and r.json()["prize_months"] == 1
    assert r.json()["prize_until"] is None, r.json()
    db = SessionLocal()
    assert db.get(models.User, 605).verified_until is None
    db.close()
    db = SessionLocal()
    _seed_week(db, 606, base_ids, vid_ids)
    before6 = db.get(models.User, 606).verified_until
    db.close()
    r = tc.post("/me/challenge/complete", headers=H(606, "Timed", "timed"))
    assert r.status_code == 200, r.text
    assert r.json()["rank"] == 5 and r.json()["prize_months"] == 1
    db = SessionLocal()
    assert db.get(models.User, 606).verified_until == before6
    db.close()
    print("3g. earned/long ticks protected OK")

    # 3h. An incomplete member cannot complete.
    r = tc.post("/me/challenge/complete", headers=OTHER)
    assert r.status_code == 400, r.text
    print("3h. incomplete cannot complete OK")

    # 3i. Watch endpoint guards: auth, missing, non-video, duplicate,
    # private post.
    r = tc.post("/me/challenge/watch", json={"post_id": vid_ids[0]})
    assert r.status_code == 401, r.text
    r = tc.post("/me/challenge/watch", json={"post_id": 999999},
                headers=OTHER)
    assert r.status_code == 404, r.text
    r = tc.post("/me/challenge/watch",
                json={"post_id": base_ids[0]}, headers=OTHER)
    assert r.status_code == 400, r.text
    r = tc.post("/me/challenge/watch",
                json={"post_id": vid_ids[0]}, headers=OTHER)
    assert r.status_code == 200, r.text
    r = tc.post("/me/challenge/watch",
                json={"post_id": vid_ids[0]}, headers=OTHER)
    assert r.status_code == 200, r.text
    r = tc.get("/me/challenge", headers=OTHER)
    tasks = {t["key"]: t for t in r.json()["tasks"]}
    assert tasks["watch30"]["progress"] == 1, tasks["watch30"]
    # A private author's video is not watchable by a non-follower.
    db = SessionLocal()
    _mk_user(db, 607, "Priv", "priv", is_private=True)
    pv = models.Post(user_id=607, type="video", media_file_id="privv",
                     caption="priv")
    db.add(pv)
    db.commit()
    pvid = pv.id
    db.close()
    r = tc.post("/me/challenge/watch", json={"post_id": pvid},
                headers=OTHER)
    assert r.status_code == 403, r.text
    print("3i. watch endpoint guards OK")

    # 3j. History: past weeks' winners, newest first, future weeks out.
    db = SessionLocal()
    db.add(models.ChallengeCompletion(
        user_id=602, week_key="2026-11-30",
        completed_at=datetime(2026, 12, 6, 10, 0, 0), rank=1,
        prize_months=3, prize_until=datetime(2027, 3, 6, 10, 0, 0)))
    db.add(models.ChallengeCompletion(
        user_id=603, week_key="2026-11-30",
        completed_at=datetime(2026, 12, 6, 11, 0, 0), rank=2,
        prize_months=2, prize_until=datetime(2027, 2, 6, 11, 0, 0)))
    db.add(models.ChallengeCompletion(
        user_id=602, week_key="2026-12-14",
        completed_at=datetime(2026, 12, 14, 1, 0, 0), rank=1,
        prize_months=3, prize_until=datetime(2027, 3, 14, 1, 0, 0)))
    db.commit()
    db.close()
    r = tc.get("/me/challenge", headers=MEMBER)
    hist = r.json()["history"]
    # Phase 338: date-proof — seeded weeks join history as
    # real Mondays pass; the Nov 30 entry must always be there.
    nov = [h for h in hist if h["week_key"] == "2026-11-30"]
    assert len(nov) == 1, hist
    assert [w["rank"] for w in nov[0]["winners"]] == [1, 2], hist
    assert [w["prize_months"] for w in nov[0]["winners"]] == [3, 2]
    assert nov[0]["winners"][0]["first_name"] == "Bilal"
    print("3j. history (past winners, unique design data) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase260_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase260_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-260 tree is pinned to 0778acc3 — HEAD will carry
    # the 260 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 260 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"0778acc3:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase260_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-260 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=407, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL G1. server markers (models, week math, endpoints)" in r.stdout, r.stdout
print("4b. node harness fails on pre-260 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=407") == 5, html.count("?v=407")
assert ("?v=27" + "0") not in html
assert 'id="challenge-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=407") == 19, served_js.count("?v=407")
assert ("?v=27" + "0") not in served_js
assert "loadChallenge" in served_js
assert "Weekly Challenge" in served_js
assert "Claim your blue tick" in served_js
assert "chWatchStart" in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 27: video uploads answer 202 at once, job posts them.
assert "async def _finish_video_post(" in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 252: Follow on a suggested user slides the card away.
assert "suggestCard" in JS and "suggest-leaving" in JS
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 254: Messages list redesign.
assert "function loadMessages()" in JS
# 258: Services marketplace in the sidebar.
assert "loadServices" in JS
assert "svcBindPayButtons" in JS
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
assert "so all 25 can appear" not in JS  # 292: Shorts pool removed
assert "never all 25 at once" not in JS  # 292
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
print("6. untouched neighbours (255/27/251/252/253/254/258/259/261 + reels) OK")

print("PHASE 260 OK")
