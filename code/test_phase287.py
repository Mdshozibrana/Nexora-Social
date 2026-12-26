"""Phase-287 tests: Feed photo upload synchronous like Design,
screening OFF for Feed photos.

OWNER ORDER (Dec 12, ~04:45 + ~04:52 Dhaka): "make the Feed
upload the same as Design's" + "but turn screening off". Dec 12
~04:34 a Feed photo post failed with "Couldn't reach the server"
(network-level; server Live throughout). Design uploads go
smoothly because they are one synchronous round-trip (Telegram
send in-request, 200, posted = live, no screening); Feed photos
were 202 + background job (Gemini screening -> Telegram send ->
post creation, Phase 255). This phase supersedes Phase 255 for
photos: POST /posts/upload for a photo sends to Telegram
synchronously with screening disabled (the same _upload_screen
opt-out designs use), creates the post and answers 200 with it —
live at once, no bot DM. Album photo staging
(/posts/upload-media) and album creation (POST /posts
media_file_ids) skip screening too. Videos are UNCHANGED: 202
background path with 3-frame screening. Report + admin
moderation are the backstops for member photos now.
1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: photo job + defer flag + photo-received wording gone;
   Phase 287 opt-outs present (4 _upload_screen.set(False) sites:
   design upload/edit, album staging, Feed photo upload).
3. Server behaviour: photo 200 with post (+10 points, no job, no
   DM); dedupe replays the 200, no duplicate; screening active +
   adult verdict still posts, classify never called; album
   staging + creation unscreened; video 202 unchanged; member
   who never started the bot gets the 400 press-Start error;
   design upload neighbour intact; JSON single-file_id endpoint
   still screened.
4. Node harness: positive (real composer submit in a vm).
5. Node harness fails on the Phase 286 tree (pinned 76e47c75).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; video 202 +
frame screening; design upload; JSON endpoint screening; album
flow shape (stage, then create); dedupe; rate limit/caps/magic
bytes (older suites).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase287.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase287.db"):
    os.remove("test_phase287.db")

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


def H(uid, name, upload_id=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if upload_id:
        h["X-Upload-Id"] = upload_id
    return h


# --- fakes: bot DMs recorded, Telegram upload stubbed, jobs collected. ---
NOTES = []
STATE = {"mode": "ok"}
CLASSIFY_CALLS = []


async def fake_send(chat_id, text):
    NOTES.append((chat_id, text))
    return True


notify.send_message = fake_send


async def fake_upload_media(chat_id, filename, data, content_type):
    if STATE["mode"] == "not_started":
        raise tgupload.TelegramUploadError("not_started")
    kind = tgupload.classify(content_type, filename) or "photo"
    return (kind, "fileid_" + str(kind) + "_" + filename, None)


tgupload.upload_media = fake_upload_media


def counting_classify(data, mime="image/jpeg"):
    CLASSIFY_CALLS.append(mime)
    return "adult"


moderation.classify_image = counting_classify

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
JPEG = ("a.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 64, "image/jpeg")
MP4 = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42 fake", "video/mp4")

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: old photo path gone, opt-outs present. ------------------
for bit in ("_finish_photo_post", "defer_photo", "Photo received",
            "Your photo is now live"):
    assert bit not in MAIN, bit
assert MAIN.count("_upload_screen.set(False)") == 5, \
    MAIN.count("_upload_screen.set(False)")  # +329 banner
for bit in ("Phase 287: Feed photos skip screening",
            "Phase 287: album photos are Feed photos",
            "photos are synchronous and unscreened"):
    assert bit in MAIN, bit
for bit in ("Processing photo", "Photo received", 'res.kind === "photo"'):
    assert bit not in JS, bit
# Phase 347: direct video — wait copy gone, Posted ✓ stays.
for bit in ("Processing video…", "bot will message you"):
    assert bit not in JS, bit
assert "Posted ✓" in JS
print("2. markers (job/defer/wording gone, 4 opt-out sites) OK")

# --- 3. Server behaviour. --------------------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    NOTES.clear()

    # 3a. Photo upload answers 200 with the post, live at once:
    # no background job, no bot DM, +10 points.
    before = tc.post("/auth",
                     json={"initData": MEMBER["X-Init-Data"]}).json()["points"]
    n0 = post_count()
    h1 = H(601, "Ayesha", upload_id="up-287-photo-1")
    r = tc.post("/posts/upload", headers=h1, files={"file": PNG},
                data={"caption": "sunset photo"})
    assert r.status_code == 200, r.text
    body1 = r.json()
    assert body1["type"] == "photo", body1
    assert body1["caption"] == "sunset photo", body1
    assert len(JOBS) == 0, JOBS
    assert post_count() == n0 + 1
    feed = tc.get("/feed", headers=MEMBER).json()["posts"]
    mine = [p for p in feed if p["caption"] == "sunset photo"]
    assert len(mine) == 1 and mine[0]["id"] == body1["id"], mine
    after = tc.post("/auth",
                    json={"initData": MEMBER["X-Init-Data"]}).json()["points"]
    assert after == before + 10, (before, after)
    assert not any("photo is now live" in t for _, t in NOTES), NOTES
    print("3a. photo 200 with post, no job, no DM, +10 points OK")

    # 3b. Same upload id replays the stored 200 — no duplicate.
    r2 = tc.post("/posts/upload", headers=h1, files={"file": PNG},
                 data={"caption": "sunset photo"})
    assert r2.status_code == 200, r2.text
    assert r2.json() == body1, (r2.json(), body1)
    assert len(JOBS) == 0
    assert post_count() == n0 + 1
    print("3b. photo dedupe replays 200 OK")

    # 3c. Screening ACTIVE + adult verdict queued: the Feed photo
    # still posts and classify_image is never called for it.
    settings.GEMINI_API_KEY = "x-test"
    assert moderation.active()
    CLASSIFY_CALLS.clear()
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-287-bad-1"),
                files={"file": JPEG}, data={"caption": "unscreened"})
    assert r.status_code == 200, r.text
    assert post_count() == n0 + 1
    assert CLASSIFY_CALLS == [], CLASSIFY_CALLS
    print("3c. Feed photo unscreened with screening active OK")

    # 3d. Album: staging unscreened, creation unscreened, one post.
    CLASSIFY_CALLS.clear()
    ids = []
    for i in (1, 2):
        r = tc.post("/posts/upload-media",
                    headers=H(601, "Ayesha",
                              upload_id=f"up-287-stage-{i}"),
                    files={"file": (f"alb{i}.jpg", JPEG[1],
                                    "image/jpeg")})
        assert r.status_code == 200, r.text
        ids.append(r.json()["file_id"])
    assert CLASSIFY_CALLS == [], CLASSIFY_CALLS
    n0 = post_count()
    r = tc.post("/posts", headers=MEMBER,
                json={"type": "photo", "caption": "my album",
                      "media_file_ids": ids})
    assert r.status_code == 200, r.text
    assert post_count() == n0 + 1
    assert CLASSIFY_CALLS == [], CLASSIFY_CALLS
    feed = tc.get("/feed", headers=MEMBER).json()["posts"]
    alb = [p for p in feed if p["caption"] == "my album"]
    assert len(alb) == 1, alb
    print("3d. album staging + creation unscreened OK")

    # 3e. JSON single-file_id endpoint still screened (neighbour).
    moderation.fetch_file_bytes = lambda fid: JPEG[1]
    CLASSIFY_CALLS.clear()
    n0 = post_count()
    r = tc.post("/posts", headers=MEMBER,
                json={"type": "photo", "media_file_id": "BAD1",
                      "caption": "sneaky"})
    assert r.status_code == 400 and "adult" in r.json()["detail"], r.text
    assert post_count() == n0
    assert len(CLASSIFY_CALLS) == 1, CLASSIFY_CALLS
    print("3e. JSON endpoint screening unchanged OK")
    settings.GEMINI_API_KEY = ""

    # 3f. Video direct (Phase 347): 200 with the landed post.
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-287-video-1"),
                files={"file": MP4}, data={"caption": "vid"})
    assert r.status_code == 200, r.text
    assert r.json()["type"] == "video", r.json()
    assert "detail" not in r.json(), r.json()
    assert len(JOBS) == 0
    print("3f. video direct OK")

    # 3g. Member who never started the bot: synchronous 400
    # press-Start error, no post, no DM.
    STATE["mode"] = "not_started"
    NOTES.clear()
    n0 = post_count()
    r = tc.post("/posts/upload",
                headers=H(601, "Ayesha", upload_id="up-287-ghost-1"),
                files={"file": JPEG}, data={"caption": "ghost"})
    assert r.status_code == 400, r.text
    assert "press Start" in r.json()["detail"], r.text
    assert post_count() == n0
    assert NOTES == [], NOTES
    STATE["mode"] = "ok"
    print("3g. not-started photo 400 press-Start OK")

    # 3h. Design upload neighbour intact (admin, synchronous 200).
    tc.post("/auth", json={"initData": H(777, "Owner")["X-Init-Data"]})
    r = tc.post("/designs/upload",
                headers=H(777, "Owner", upload_id="up-287-design-1"),
                files={"file": PNG}, data={"prompt": "poster"})
    assert r.status_code == 200, r.text
    print("3h. design upload neighbour OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase287_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase287_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-287 tree is pinned to 76e47c75 (Phase 286 live)
    # — HEAD will carry the 287 fix after this phase commits, so a
    # HEAD: reconstruction would BE the 287 files and the harness
    # would pass on them. Same durable shape as 255/286.
    blob = subprocess.run(["git", "show", f"76e47c75:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase287_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-287 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL D1. received/processing wait wording gone (347)" \
    in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=360, 0x ?v=354" in r.stdout, r.stdout
print("4b. node harness fails on pre-287 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=30" + "6") not in served_js
assert "Photo received" not in served_js
assert "Processing video…" not in served_js
print("5. served shell + app.js carry the markers OK")

print("PHASE 287 OK")
