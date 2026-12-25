"""Phase-348 tests: multi-step posting + background staging (owner Dec 23)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase348.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase348.db"):
    os.remove("test_phase348.db")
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

ADMIN = H(777, "Admin", "admin348")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=34" + "7") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on cd0856dd (Phase 347)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase348_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase348_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 wiring
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
WIZ = open(os.path.join(ROOT, "code/webapp/wizard.js")).read()
for bit in ("stage_only=True", "_staged_put(", "_staged_peek(",
            "POST_CATEGORIES", "Pick a category from the list",
            "category VARCHAR(32) DEFAULT 'General'"):
    assert bit in MAIN, bit
for bit in ('"/posts/upload-media"', '"Add photo or video"',
            '"Add a caption"', '"Pick a category"', '"Next"',
            '"Back"', '"Post"', "await startStaging();",
            "Caption is optional"):
    assert bit in WIZ, bit
assert 'loadVendor("wizard.js?v=359")' in JS
print("3. wizard/staging wiring OK")

# 4 behaviour
from app import tgupload as _tg, moderation as _mod, videoutil as _vu
import app.main as _main
import shutil as _sh
_vu.transcode_to_mp4 = lambda s, d: _sh.copyfile(s, d)
MP4 = ("clip.mp4", b"\x00\x00\x00\x18ftypmp42 fake348", "video/mp4")
PNG = ("pic.png", b"\x89PNG\r\n\x1a\n fake348", "image/png")
SENT = []
_counter = [0]
async def _up(chat_id, filename, data, content_type):
    SENT.append((filename, content_type))
    _counter[0] += 1
    kind = _tg.classify(content_type, filename)
    return (kind, "fileid_348_%s_%d" % (kind, _counter[0]),
            "thumb_348_%d" % _counter[0])
_tg.upload_media = _up
U = H(348001, "Wizard", "wizard348")
V = H(348002, "Viewer", "viewer348")
for h in (U, V):
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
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

# 4a stage video: no post created, staged invisible to others,
# publish with caption+category, dedupe double publish = one post
n0 = post_count()
h = dict(U); h["X-Upload-Id"] = "stage-348-v1"
r = c.post("/posts/upload-media", headers=h, files={"file": MP4})
assert r.status_code == 200, r.text
staged = r.json()
assert staged["kind"] == "video" and staged["file_id"], staged
assert staged["thumb_file_id"], staged
assert post_count() == n0, "staging must not publish"
# staged media invisible: media endpoint refuses viewer + author
for h2 in (U, V):
    r = c.get("/media/" + staged["file_id"], headers=h2)
    assert r.status_code in (401, 403, 404), (r.status_code, r.text)
h = dict(U); h["X-Upload-Id"] = "pub-348-v1"
r = c.post("/posts", headers=h, json={
    "type": "video", "media_file_id": staged["file_id"],
    "caption": "wizard video", "category": "Travel"})
assert r.status_code == 200, r.text
body = r.json()
assert body["type"] == "video" and body["category"] == "Travel", body
assert body["thumb_file_id"] == staged["thumb_file_id"], body
assert post_count() == n0 + 1
r2 = c.post("/posts", headers=h, json={
    "type": "video", "media_file_id": staged["file_id"],
    "caption": "wizard video", "category": "Travel"})
assert r2.status_code == 200 and r2.json()["id"] == body["id"], r2.text
assert post_count() == n0 + 1
vids = c.get("/feed?type=video", headers=U).json()["posts"]
assert any(p["id"] == body["id"] and p["category"] == "Travel"
           for p in vids), vids
print("4a. stage video -> publish category + dedupe OK")

# 4b screening reject at staging: reason, nothing staged/published
_mod.active = lambda: True
_mod.screen_video = lambda path: "gore"
n0 = post_count(); sent0 = len(SENT)
h = dict(U); h["X-Upload-Id"] = "stage-348-bad"
r = c.post("/posts/upload-media", headers=h, files={"file": MP4})
assert r.status_code == 400, r.text
assert "graphic" in r.json()["detail"], r.text
assert post_count() == n0 and len(SENT) == sent0
# foreign file_id publish still screened (Phase 81 unchanged)
r = c.post("/posts", headers=U, json={
    "type": "video", "media_file_id": "foreign_348",
    "caption": "x", "category": "General"})
assert r.status_code == 400, r.text
_mod.active = lambda: False
print("4b. screening reject at staging + foreign screened OK")

# 4c bad category refused; text post category; old post General
r = c.post("/posts", headers=U, json={
    "type": "text", "caption": "hi", "category": "Nope"})
assert r.status_code == 400, r.text
r = c.post("/posts", headers=U, json={
    "type": "text", "caption": "tech text 348", "category": "Tech"})
assert r.status_code == 200 and r.json()["category"] == "Tech", r.text
r = c.post("/posts", headers=U, json={
    "type": "text", "caption": "plain text 348"})
assert r.status_code == 200 and r.json()["category"] == "General", r.text
print("4c. category validation + defaults OK")

# 4d album staging + publish with category, empty caption allowed
ids = []
for i in range(2):
    h = dict(U); h["X-Upload-Id"] = "stage-348-p%d" % i
    r = c.post("/posts/upload-media", headers=h, files={"file": PNG})
    assert r.status_code == 200, r.text
    ids.append(r.json()["file_id"])
n0 = post_count()
r = c.post("/posts", headers=U, json={
    "type": "photo", "media_file_ids": ids, "caption": "",
    "category": "Nature"})
assert r.status_code == 200, r.text
assert r.json()["category"] == "Nature" and post_count() == n0 + 1
print("4d. album + category + empty caption OK")

# 4e single photo stage -> publish; direct upload category;
# staged kind mismatch refused; bad type staging refused
h = dict(U); h["X-Upload-Id"] = "stage-348-photo1"
r = c.post("/posts/upload-media", headers=h, files={"file": PNG})
fid = r.json()["file_id"]
r = c.post("/posts", headers=U, json={
    "type": "video", "media_file_id": fid, "caption": "",
    "category": "General"})
assert r.status_code == 400, r.text
r = c.post("/posts", headers=U, json={
    "type": "photo", "media_file_id": fid, "caption": "",
    "category": "Food"})
assert r.status_code == 200 and r.json()["category"] == "Food", r.text
h = dict(U); h["X-Upload-Id"] = "direct-348-1"
r = c.post("/posts/upload", headers=h, files={"file": PNG},
           data={"caption": "direct", "category": "Sports"})
assert r.status_code == 200 and r.json()["category"] == "Sports", r.text
h = dict(U); h["X-Upload-Id"] = "direct-348-badcat"
r = c.post("/posts/upload", headers=h, files={"file": PNG},
           data={"caption": "direct", "category": "Nope"})
assert r.status_code == 400, r.text
h = dict(U); h["X-Upload-Id"] = "stage-348-txt"
r = c.post("/posts/upload-media", headers=h,
           files={"file": ("a.txt", b"hello", "text/plain")})
assert r.status_code == 400, r.text
print("4e. photo/direct/mismatch/type neighbours OK")

print("PHASE 348 OK")
