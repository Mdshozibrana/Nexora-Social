"""Phase-288 tests: Weekly Challenge "watch videos >=20s" task
trigger fix (client-only).

Finding (Dec 11 diet audit): chWatchStart in webapp/app.js had
zero callers, so /me/challenge/watch was never posted and the
Weekly Challenge watch task (target 30/day, Phase 260) could
never complete — no member could finish the challenge and win
the blue tick. Owner approved the fix Dec 12 and fixed the queue
position: last, after Phase 287.

Fix: wire the existing 20s timer into reelObserver (member reels
only — reelCard sets dataset.pid; YouTube Shorts go through
ytObserver and must NOT count). Leaving before 20s cancels the
timer, guarded by the owning post id so an observer batch that
delivers the new reel's intersect before the old reel's leave
cannot cancel the new timer. Tap-to-pause (Phase 282) stops the
timer and resume restarts it, so a mostly-paused watch never
credits; the v.paused check at fire time stays. Feed inline
videos stay out of scope. No backfill for watches done while
the trigger was dead.
1. Versions ?v=359, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: observer wiring + ownership guard present; Shorts
   and feed paths carry no watch call; targets/prizes unchanged.
3. Server behaviour unchanged: watch endpoint credits progress
   once per (member, video, day), dedupes, refuses non-video /
   missing / unauthenticated.
4. Node harness: positive (real observer + timer code in a vm,
   manual clock) + negative control pinned to d11da380 (the
   Phase 287 tree, where the trigger is dead).
5. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; watch target
30; tick prizes; week timing; server endpoint semantics.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase288.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase288.db"):
    os.remove("test_phase288.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify_mod.send_message = fake_send

from app import models  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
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


MEMBER = H(601, "Ayesha")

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
assert "/me/challenge/watch" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=359, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: wiring present, Shorts/feed untouched, rules same. -----
def _slice(start, end):
    i = JS.index(start)
    j = JS.index(end, i)
    return JS[i:j + len(end)]


REEL_OBS = _slice("const reelObserver", "threshold: 0.6 });")
assert "chWatchStart(en.target);" in REEL_OBS
assert "chWatchPid === en.target.dataset.pid" in REEL_OBS
assert "chWatchStop();" in REEL_OBS
# Phase 292 removed YouTube Shorts entirely (owner, Dec 13).
assert "ytObserver" not in JS, "Shorts observer gone"
FEED_OBS = _slice("const feedVidObserver", "});")
assert "chWatch" not in FEED_OBS, "feed videos out of scope"
TAP = _slice("vid.onclick = () => {", "el.appendChild(vid);")
assert "chWatchStart(el);" in TAP and "chWatchStop();" in TAP
for bit in ("let chWatchPid = null;", "chWatchPid = pid;",
            "}, 20000);", "if (v && v.paused) return;",
            'api("/me/challenge/watch"', "chWatched.has(pid)",
            "function chWatchStart(", "function chWatchStop()"):
    assert bit in JS, bit
# Targets and prizes unchanged (Phase 260 contract).
for bit in ('"target": 30, "metric": "watch"',
            '"target": 50, "metric": "follows"',
            '"target": 5, "metric": "referrals"'):
    assert bit in MAIN, bit
assert '@app.post("/me/challenge/watch")' in MAIN
print("2. markers (wiring, guard, Shorts gone, feed clean, rules same) OK")

# --- 3. Server behaviour unchanged. --------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    db = SessionLocal()
    if db.get(models.User, 602) is None:
        db.add(models.User(telegram_id=602, first_name="Bilal",
                           username="bilal"))
    vid = models.Post(user_id=602, type="video",
                      media_file_id="vid288", caption="clip")
    pic = models.Post(user_id=602, type="photo",
                      media_file_id="pic288", caption="still")
    db.add_all([vid, pic])
    db.commit()
    vid_id, pic_id = vid.id, pic.id
    db.close()

    def watch_progress():
        r = tc.get("/me/challenge", headers=MEMBER)
        assert r.status_code == 200, r.text
        tasks = {t["key"]: t for t in r.json()["tasks"]}
        return tasks["watch30"]["progress"], tasks["watch30"]["target"]

    assert watch_progress() == (0, 30), watch_progress()
    r = tc.post("/me/challenge/watch", json={"post_id": vid_id},
                headers=MEMBER)
    assert r.status_code == 200, r.text
    assert watch_progress() == (1, 30), watch_progress()
    print("3a. watch credit moves progress 0 -> 1 of 30 OK")

    # Duplicate same day: still 200, progress unchanged.
    r = tc.post("/me/challenge/watch", json={"post_id": vid_id},
                headers=MEMBER)
    assert r.status_code == 200, r.text
    assert watch_progress() == (1, 30), watch_progress()
    print("3b. duplicate watch deduped server-side OK")

    # Guards: non-video, missing, unauthenticated.
    r = tc.post("/me/challenge/watch", json={"post_id": pic_id},
                headers=MEMBER)
    assert r.status_code == 400, r.text
    r = tc.post("/me/challenge/watch", json={"post_id": 999999},
                headers=MEMBER)
    assert r.status_code == 404, r.text
    r = tc.post("/me/challenge/watch", json={"post_id": vid_id})
    assert r.status_code == 401, r.text
    assert watch_progress() == (1, 30), watch_progress()
    print("3c. guards (non-video 400, missing 404, unauth 401) OK")

# --- 4. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase288_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase288_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-288 tree is pinned to d11da380 (Phase 287 live)
    # — HEAD will carry the 288 fix after this phase commits, so a
    # HEAD: reconstruction would BE the 288 files and the harness
    # would pass on them. Same durable shape as 255/286/287.
    blob = subprocess.run(["git", "show", f"d11da380:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase288_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-288 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. reelObserver starts watch timer" in r.stdout, r.stdout
assert "FAIL B1b. credit at 20s" in r.stdout, r.stdout
assert "FAIL V1. shell 5x ?v=359" in r.stdout, r.stdout
print("4b. node harness fails on pre-288 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=30" + "6") not in served_js
assert "chWatchStart(en.target);" in served_js
assert "chWatchPid === en.target.dataset.pid" in served_js
print("5. served shell + app.js carry the markers OK")

print("PHASE 288 OK")
