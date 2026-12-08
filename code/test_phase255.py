"""Phase-255 tests: photo uploads take the 202 background path.

CONFIRMED MODEL (owner, Dec 6, ~20:22 + ~20:32 Dhaka): an image
post from the app composer died with "Couldn't reach the server —
tap Post to try again." — the feed itself loaded fine, so the server
was reachable for reads. Root cause: POST /posts/upload held the
request open through Gemini screening + the Telegram send, and the
Telegram WebView drops such long-held upload requests at network
level (XHR dies, the one fetch retry dies too) — the EXACT bug
videos had, fixed in Phase 27 by answering 202 the moment the
bytes arrive. Photos still used the old hold-open pattern.
FIX (mirrors Phase 27): the photo request only receives the bytes
and answers 202 (body {"status": "processing", "kind": "photo"});
screening + Telegram send + post creation run in a background job
(_finish_photo_post, the photo twin of _finish_video_post); the
member hears the outcome from the bot ("Your photo is now live" /
the screen-reject reason / press-Start). The client shows the
photo "received" wording on 202. Upload-id dedupe still replays
the stored result, never a duplicate post. Album staging
(/posts/upload-media) keeps the synchronous path — it needs the
file_id back at once (noted as a follow-up in the PRD).
1. Versions ?v=264, routes 226, backup 63, health 264, size
   ceiling, sprite 60.
2. Server markers: _finish_photo_post + defer_photo + kind photo
   in main.py; photo wording + res.kind check in app.js; bootOk
   flushes queued upload-failure diagnostics.
3. Server behaviour: photo 202 (kind photo) + job posts it
   (+10 points, live DM); same upload-id replays, no duplicate;
   screen-rejected photo DMs the reason, no post; clean photo with
   screening on posts; not-started member gets the press-Start DM;
   video 202 unchanged (no kind field).
4. Node harness: positive (real composer submit in a vm, stub DOM).
5. Node harness fails on pre-255 files (pinned to 202a8e0).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 226, backup 63; the video 202
path; the 251 welcome DM; the 252 suggest auto-scroll; the 253
Verify By Name fix; the 254 Messages redesign; album staging
(/posts/upload-media) stays synchronous.
Plain script (run.sh runs it directly).
"""
import asyncio
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase255.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase255.db"):
    os.remove("test_phase255.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402
from app import models, notify, tgupload, moderation  # noqa: E402
import app.main as main_mod  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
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


def H(uid, name, upload_id=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if upload_id:
        h["X-Upload-Id"] = upload_id
    return h


# --- fakes: bot DMs recorded, Telegram upload stubbed, jobs collected. ---
NOTES = []
SENT = {}
STATE = {"mode": "ok"}


async def fake_send(chat_id, text):
    NOTES.append((chat_id, text))
    return True


notify.send_message = fake_send


async def fake_upload_media(chat_id, filename, data, content_type):
    SENT.update(chat_id=chat_id, filename=filename, data=data,
                content_type=content_type)
    if STATE["mode"] == "not_started":
        raise tgupload.TelegramUploadError("not_started")
    kind = tgupload.classify(content_type, filename) or "photo"
    return (kind, "fileid_" + str(kind), None)


tgupload.upload_media = fake_upload_media

JOBS = []


def collect_job(coro):
    JOBS.append(coro)


main_mod._schedule_video_job = collect_job

_DRAIN_LOOP = None


def drain_jobs():
    # Phase 19 pattern: one persistent loop for every drain —
    # asyncio primitives inside the jobs bind to the first loop
    # that runs them, and gather() needs the jobs on ITS loop.
    global _DRAIN_LOOP
    jobs, JOBS[:] = JOBS[:], []
    if not jobs:
        return
    if _DRAIN_LOOP is None or _DRAIN_LOOP.is_closed():
        _DRAIN_LOOP = asyncio.new_event_loop()
    asyncio.set_event_loop(_DRAIN_LOOP)
    _DRAIN_LOOP.run_until_complete(asyncio.gather(*jobs))


def post_count():
    db = SessionLocal()
    try:
        return db.query(models.Post).filter_by(is_deleted=False).count()
    finally:
        db.close()


MEMBER = H(601, "Ayesha")
PNG = ("pic.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")
JPEG = ("a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 64, "image/jpeg")
MP4 = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42 fake", "video/mp4")

# --- 1. Version pins: ?v=264, routes 226, backup 63, health 264. --------
assert HTML.count("?v=264") == 5, HTML.count("?v=264")
assert ("?v=26" + "3") not in HTML
assert JS.count("?v=264") == 4, JS.count("?v=264")
assert ("?v=26" + "3") not in JS
assert 'menu_url.rstrip("/") + "/?v=264"' in BOT
assert ("/?v=26" + "3") not in BOT
assert "games.js?v=264" in HTML
assert "style.css?v=264" in HTML
assert _health_version() == 264, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 226, len(paths)
assert len(_BACKUP_TABLES) == 63, len(_BACKUP_TABLES)
assert len(JS) < 618000, len(JS)
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=264, routes 226, backup 63, health 264, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
for bit in ("async def _finish_photo_post(",
            "the photo twin of _finish_video_post",
            "defer_photo=False",
            "Phase 255: answer 202 the moment the bytes arrive",
            '"kind": "photo"',
            "Your photo is now live on Nexora Social!"):
    assert bit in MAIN, bit
for bit in ("Processing photo…", "live in the Feed.",
            'res.kind === "photo"', "Processing video…",
            "live in Videos."):
    assert bit in JS, bit
# Diagnostics: bootOk flushes queued upload failures (Phase 236's
# boot flush, verified present — the queue no longer waits for a
# later successful upload).
boot = JS[JS.index("function bootOk()"):]
boot = boot[:boot.index("\n}\n")]
assert "flushUploadFailures()" in boot, boot
print("2. markers (photo job + defer + kind + photo wording + boot flush) OK")

# --- 3. Server behaviour. --------------------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})

    # 3a. Photo upload answers 202 at once (request NOT held open),
    # with kind photo; exactly one job scheduled.
    h1 = H(601, "Ayesha", upload_id="up-255-photo-1")
    r = tc.post("/posts/upload", headers=h1, files={"file": PNG},
                data={"caption": "sunset photo"})
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "processing", r.json()
    assert r.json()["kind"] == "photo", r.json()
    body1 = r.json()
    assert len(JOBS) == 1, JOBS
    print("3a. photo 202 + kind photo + 1 job OK")

    # 3b. Draining the job posts it (+10 points) and DMs the member.
    before = tc.post("/auth",
                     json={"initData": MEMBER["X-Init-Data"]}).json()["points"]
    n0 = post_count()
    drain_jobs()
    assert post_count() == n0 + 1
    r = tc.get("/feed", headers=MEMBER)
    mine = [p for p in r.json()["posts"]
            if p["caption"] == "sunset photo"]
    assert len(mine) == 1, mine
    assert mine[0]["type"] == "photo", mine[0]
    after = tc.post("/auth",
                    json={"initData": MEMBER["X-Init-Data"]}).json()["points"]
    assert after == before + 10, (before, after)
    assert any("Your photo is now live" in t for _, t in NOTES), NOTES
    print("3b. background job posts + points + live DM OK")

    # 3c. Same upload id replays the 202, schedules nothing, no duplicate.
    r2 = tc.post("/posts/upload", headers=h1, files={"file": PNG},
                 data={"caption": "sunset photo"})
    assert r2.status_code == 202, r2.text
    assert r2.json() == body1, (r2.json(), body1)
    assert len(JOBS) == 0, "retry must not schedule a second job"
    assert post_count() == n0 + 1
    print("3c. photo dedupe OK")

    # 3d. Screen-rejected photo: 202, drain, no post, DM with the reason.
    settings.GEMINI_API_KEY = "x-test"
    moderation.classify_image = lambda data, mime="image/jpeg": "adult"
    assert moderation.active()
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-bad-1"),
                files={"file": JPEG}, data={"caption": "bad"})
    assert r.status_code == 202, r.text
    assert len(JOBS) == 1
    drain_jobs()
    assert post_count() == n0
    assert any("adult" in t for _, t in NOTES), NOTES
    print("3d. screen-rejected photo DM OK")

    # 3e. Clean photo with screening on posts fine.
    moderation.classify_image = lambda data, mime="image/jpeg": "clean"
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-clean-1"),
                files={"file": JPEG}, data={"caption": "fine"})
    assert r.status_code == 202, r.text
    drain_jobs()
    assert post_count() == n0 + 1
    print("3e. screened-clean photo posts OK")

    # 3f. Member who never started the bot: 202, drain, press-Start DM.
    STATE["mode"] = "not_started"
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-ghost-1"),
                files={"file": JPEG}, data={"caption": "ghost"})
    assert r.status_code == 202, r.text
    drain_jobs()
    assert post_count() == n0
    assert any("press Start" in t for _, t in NOTES), NOTES
    STATE["mode"] = "ok"
    print("3f. not-started photo DM OK")

    # 3g. Video 202 unchanged (no kind field; one job).
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-video-1"),
                files={"file": MP4}, data={"caption": "vid"})
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "processing", r.json()
    assert "kind" not in r.json(), r.json()
    assert len(JOBS) == 1
    print("3g. video 202 unchanged OK")

    settings.GEMINI_API_KEY = ""

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase255_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase255_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-255 tree is pinned to 202a8e0 — HEAD will carry
    # the 255 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 255 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254.
    blob = subprocess.run(["git", "show", f"202a8e0:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase255_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-255 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. photo 202 shows Processing photo + Photo received" in r.stdout, r.stdout
assert "FAIL D1. photo markers in JS" in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=264, 0x ?v=263" in r.stdout, r.stdout
print("4b. node harness fails on pre-255 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=264") == 5, html.count("?v=264")
assert ("?v=26" + "3") not in html
served_js = c.get("/webapp/app.js").text
assert served_js.count("?v=264") == 4, served_js.count("?v=264")
assert ("?v=26" + "3") not in served_js
assert "Processing photo…" in served_js
assert 'res.kind === "photo"' in served_js
assert "_finish_photo_post" in MAIN
print("5. served shell + app.js carry the markers OK")

print("PHASE 255 OK")
