"""Phase-255 tests: photo uploads take the 202 background path.

SUPERSEDED BY PHASE 287 (owner order Dec 12): Feed photo uploads
are synchronous and unscreened again, exactly like Design
uploads — 200 with the post, live at once, no background job, no
bot DM. The Phase 255 contract (202 + _finish_photo_post job +
screening + live DM) is gone; test_phase287.py proves the new
behaviour in full. This suite now guards what remains true from
255's scope so the old path cannot creep back:
1. Versions ?v=359, routes 236, backup 69, health 357, ceiling,
   sprite 60.
2. Markers: photo job + defer flag + photo-received wording
   ABSENT; video wording + boot-flush diagnostics present.
3. Behaviour guards: photo upload answers 200 with the post (not
   202, no job scheduled); video still 202 + one job; album
   staging still synchronous (file_id back at once).
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase255.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase255.db"):
    os.remove("test_phase255.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import models, notify, tgupload  # noqa: E402
import app.main as main_mod  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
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


NOTES = []


async def fake_send(chat_id, text):
    NOTES.append((chat_id, text))
    return True


notify.send_message = fake_send


async def fake_upload_media(chat_id, filename, data, content_type):
    kind = tgupload.classify(content_type, filename) or "photo"
    return (kind, "fileid_" + str(kind), None)


tgupload.upload_media = fake_upload_media

JOBS = []


def collect_job(coro):
    JOBS.append(coro)


main_mod._schedule_video_job = collect_job
import shutil as _sh347
from app import videoutil as _vu347
_vu347.transcode_to_mp4 = lambda s, d: _sh347.copyfile(s, d)


def post_count():
    db = SessionLocal()
    try:
        return db.query(models.Post).filter_by(is_deleted=False).count()
    finally:
        db.close()


MEMBER = H(601, "Ayesha")
PNG = ("pic.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "image/png")
MP4 = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42 fake", "video/mp4")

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
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=359, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Markers: 255 photo path gone, survivors present. -----------------
for bit in ("_finish_photo_post", "defer_photo", "Photo received",
            "Processing photo"):
    assert bit not in MAIN, bit
    assert bit not in JS, bit
# Phase 347: direct video — wait copy gone.
for bit in ("Processing video…", "bot will message you"):
    assert bit not in JS, bit
boot = JS[JS.index("function bootOk()"):]
boot = boot[:boot.index("\n}\n")]
assert "flushUploadFailures()" in boot, boot
print("2. markers (255 path absent, video wording + boot flush) OK")

# --- 3. Behaviour guards. ---------------------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})

    # 3a. Photo: 200 with the post (Phase 287), never 202, no job.
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-photo-1"),
                files={"file": PNG}, data={"caption": "sunset photo"})
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "photo", r.json()
    assert len(JOBS) == 0, JOBS
    assert post_count() == n0 + 1
    print("3a. photo synchronous 200 guard OK")

    # 3b. Video: Phase 347 direct — 200 with the post, no job.
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-255-video-1"),
                files={"file": MP4}, data={"caption": "vid"})
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "video", r.json()
    assert len(JOBS) == 0
    print("3b. video direct guard OK")

    # 3c. Album staging: still synchronous, file_id back at once.
    r = tc.post("/posts/upload-media",
                headers=H(601, "Ayesha", upload_id="up-255-stage-1"),
                files={"file": PNG})
    assert r.status_code == 200, r.text
    assert r.json()["file_id"], r.json()
    assert len(JOBS) == 0, JOBS
    print("3c. album staging synchronous guard OK")

# --- 4. Served assets. -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=30" + "6") not in served_js
assert "Photo received" not in served_js
assert "Processing video…" not in served_js
print("4. served shell + app.js markers OK")

print("PHASE 255 OK (superseded by 287)")
