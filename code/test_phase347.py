"""Phase-347 tests: direct video upload (owner Dec 23)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase347.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase347.db"):
    os.remove("test_phase347.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
from fastapi.testclient import TestClient
from app.main import app, _BACKUP_TABLES, _health_version
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)
def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None, auth_date=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u, auth_date)}

ADMIN = H(777, "Admin", "admin347")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=34" + "6") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on ebd160bf (Phase 346)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase347_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase347_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 wiring: no wait copy anywhere, screening kept, poll kept
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for bit in ("bot will message you", "Video received",
            "Processing video"):
    assert bit not in JS, bit
    assert bit not in MAIN, bit
for bit in ("body = await _finish_video_post(",
            "moderation.screen_video",
            'moderation.block_message("video", verdict)',
            "_shielded_upload(author_id, x_upload_id,"):
    assert bit in MAIN, bit
assert "_schedule_video_job(_finish_video_post(" not in MAIN
assert "i < 240" in JS and "/posts/upload-status/" in JS
assert 'upBar(100, "Posted ✓", "done");' in JS
print("3. direct-upload wiring OK")

# 4 neighbours: photo/album/Feed/Videos/composer markers
for bit in ("function upBar(pct, label, cls)",
            'apiFormProgress("/posts/upload-media"',
            'apiFormProgress("/posts/upload", form,',
            "loadAnnouncementBar", "mascotInit3D", "glassbar"):
    assert bit in JS, bit
print("4. neighbours OK")

# 5 behaviour: direct video 200, dedupe, screening reject,
# slow job 202 -> poll done, failing job -> poll failed,
# photo + album neighbours still land.
from app import tgupload as _tg, moderation as _mod, videoutil as _vu
import app.main as _main
import shutil as _sh
_vu.transcode_to_mp4 = lambda s, d: _sh.copyfile(s, d)
MP4 = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42 fake347", "video/mp4")
PNG = ("pic.png", b"\x89PNG\r\n\x1a\n fake347", "image/png")
SENT = []
async def _up(chat_id, filename, data, content_type):
    SENT.append((filename, content_type))
    kind = _tg.classify(content_type, filename)
    return (kind, "fileid_347_" + str(kind), None)
_tg.upload_media = _up
U = H(347001, "Direct", "direct347")
r = c.post("/auth", headers=U, json={"initData": U["X-Init-Data"]})
assert r.status_code == 200, r.text

def post_count():
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        return db.query(models.Post).filter_by(
            is_deleted=False).count()
    finally:
        db.close()

# 5a direct video: 200 with landed post, in Videos feed, +points path
n0 = post_count()
h = dict(U); h["X-Upload-Id"] = "up-347-video-1"
r = c.post("/posts/upload", headers=h, files={"file": MP4},
           data={"caption": "direct video 347"})
assert r.status_code == 200, r.text
body = r.json()
assert body["type"] == "video" and body["caption"] == "direct video 347", body
assert post_count() == n0 + 1
vids = c.get("/feed?type=video", headers=U).json()["posts"]
assert any(p["id"] == body["id"] for p in vids), vids
# dedupe replay: same id, same body, no duplicate
r2 = c.post("/posts/upload", headers=h, files={"file": MP4},
            data={"caption": "direct video 347"})
assert r2.status_code == 200 and r2.json() == body, r2.text
assert post_count() == n0 + 1
print("5a. direct video 200 + dedupe OK")

# 5b screening on + bad verdict: 400 with reason, nothing published,
# Telegram send never reached for that clip
_mod.active = lambda: True
_mod.screen_video = lambda path: "gore"
n0 = post_count(); sent0 = len(SENT)
h = dict(U); h["X-Upload-Id"] = "up-347-bad-1"
r = c.post("/posts/upload", headers=h, files={"file": MP4},
           data={"caption": "bad video 347"})
assert r.status_code == 400, r.text
assert "graphic" in r.json()["detail"], r.text
assert post_count() == n0 and len(SENT) == sent0
_mod.active = lambda: False
print("5b. screening reject surfaces, nothing published OK")

# 5c slow video job: 202 fast-ack -> poll done with post body
import asyncio as _aio
async def _slow_up(chat_id, filename, data, content_type):
    await _aio.sleep(0.6)
    return ("video", "fileid_347_slow", None)
_tg.upload_media = _slow_up
_main._UPLOAD_ACK_WAIT_S = 0.05
c = TestClient(app).__enter__()
h = dict(U); h["X-Upload-Id"] = "up-347-slow"
r = c.post("/posts/upload", headers=h, files={"file": MP4},
           data={"caption": "slow video 347"})
assert r.status_code == 202, r.text
assert r.json() == {"status": "processing"}, r.json()
for _ in range(50):
    st = c.get("/posts/upload-status/up-347-slow", headers=U)
    if st.json()["state"] == "done":
        break
    time.sleep(0.1)
assert st.json()["state"] == "done", st.text
assert st.json()["body"]["type"] == "video", st.text
assert st.json()["body"]["caption"] == "slow video 347", st.text
print("5c. slow video 202 -> poll done OK")

# 5d failing video job: poll failed with true reason
async def _fail_up(chat_id, filename, data, content_type):
    await _aio.sleep(0.2)
    raise _tg.TelegramUploadError("not_started")
_tg.upload_media = _fail_up
h = dict(U); h["X-Upload-Id"] = "up-347-fail"
r = c.post("/posts/upload", headers=h, files={"file": MP4},
           data={"caption": "fail video 347"})
assert r.status_code == 202, r.text
for _ in range(50):
    st = c.get("/posts/upload-status/up-347-fail", headers=U)
    if st.json()["state"] == "failed":
        break
    time.sleep(0.1)
assert st.json()["state"] == "failed", st.text
assert "press Start" in st.json()["detail"], st.text
_main._UPLOAD_ACK_WAIT_S = 25
print("5d. failing video poll failed with reason OK")

# 5e neighbours: photo direct 200, album staging 200, bad type 400
_tg.upload_media = _up
h = dict(U); h["X-Upload-Id"] = "up-347-photo-1"
r = c.post("/posts/upload", headers=h, files={"file": PNG},
           data={"caption": "photo neighbour 347"})
assert r.status_code == 200 and r.json()["type"] == "photo", r.text
h = dict(U); h["X-Upload-Id"] = "up-347-stage-1"
r = c.post("/posts/upload-media", headers=h, files={"file": PNG})
assert r.status_code == 200 and r.json()["file_id"], r.text
h = dict(U); h["X-Upload-Id"] = "up-347-txt-1"
r = c.post("/posts/upload", headers=h,
           files={"file": ("a.txt", b"hello", "text/plain")},
           data={"caption": "x"})
assert r.status_code == 400, r.text
print("5e. photo/album/type neighbours OK")

print("PHASE 347 OK")
