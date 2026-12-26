"""Phase-349 tests: direct video post, NO conversion (owner Dec 23 23:09)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase349.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase349.db"):
    os.remove("test_phase349.db")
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

ADMIN = H(777, "Admin", "admin349")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=34" + "7") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on bd2e2f04 (Phase 348)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase349_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase349_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 wiring: no conversion anywhere in posting path
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
WIZ = open(os.path.join(ROOT, "code/webapp/wizard.js")).read()
TG = open(os.path.join(ROOT, "code/app/tgupload.py")).read()
assert "transcode_to_mp4" not in MAIN
assert "could not be converted" not in MAIN
assert '("sendDocument", "document"' in TG
assert "S.error !== S.stageError" in WIZ
assert 'loadVendor("wizard.js?v=360")' in JS
print("3. no-conversion wiring OK")

# 4 behaviour
from app import tgupload as _tg, moderation as _mod, videoutil as _vu
import app.main as _main
# transcode must NEVER be called in the upload path
def _boom(s, d):
    raise AssertionError("transcode called in posting path")
_vu.transcode_to_mp4 = _boom
MOV = ("clip.mov", b"\x00\x00\x00\x18ftypqt  original349", "video/quicktime")
MKV = ("clip.mkv", b"\x1a\x45\xdf\xa3original349mkv", "video/x-matroska")
SENT = []
_counter = [0]
async def _up(chat_id, filename, data, content_type):
    SENT.append((filename, content_type, data))
    _counter[0] += 1
    return ("video", "fileid_349_%d" % _counter[0], "thumb_349")
_real_upload_media = _tg.upload_media
_tg.upload_media = _up
U = H(349001, "Direct", "direct349")
r = c.post("/auth", headers=U, json={"initData": U["X-Init-Data"]})
assert r.status_code == 200, r.text
def post_count():
    from app import models
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        return db.query(models.Post).filter_by(is_deleted=False).count()
    finally:
        db.close()

# 4a staging: original MOV bytes/name/type sent unchanged, no post
n0 = post_count()
h = dict(U); h["X-Upload-Id"] = "stage-349-mov"
r = c.post("/posts/upload-media", headers=h, files={"file": MOV})
assert r.status_code == 200, r.text
assert SENT[-1] == ("clip.mov", "video/quicktime", MOV[1]), SENT[-1]
assert post_count() == n0
staged = r.json()
h = dict(U); h["X-Upload-Id"] = "pub-349-mov"
r = c.post("/posts", headers=h, json={"type": "video",
    "media_file_id": staged["file_id"], "caption": "",
    "category": "General"})
assert r.status_code == 200 and post_count() == n0 + 1, r.text
print("4a. staged original MOV unchanged -> publish OK")

# 4b direct upload MKV original unchanged
h = dict(U); h["X-Upload-Id"] = "direct-349-mkv"
r = c.post("/posts/upload", headers=h, files={"file": MKV},
           data={"caption": "mkv direct", "category": "Tech"})
assert r.status_code == 200, r.text
assert SENT[-1] == ("clip.mkv", "video/x-matroska", MKV[1]), SENT[-1]
print("4b. direct MKV original unchanged OK")

# 4c screening: actual verdict blocks; unreadable format does not
_mod.active = lambda: True
_mod.screen_video = lambda path: "gore"
n0 = post_count(); s0 = len(SENT)
h = dict(U); h["X-Upload-Id"] = "stage-349-gore"
r = c.post("/posts/upload-media", headers=h, files={"file": MOV})
assert r.status_code == 400 and post_count() == n0 and len(SENT) == s0
_mod.screen_video = lambda path: "unreadable"
h = dict(U); h["X-Upload-Id"] = "stage-349-unreadable"
r = c.post("/posts/upload-media", headers=h, files={"file": MOV})
assert r.status_code == 200, r.text
_mod.active = lambda: False
print("4c. verdict blocks, unreadable format posts OK")

# 4d corrupt/wrong-type still honestly refused
h = dict(U); h["X-Upload-Id"] = "stage-349-corrupt"
r = c.post("/posts/upload-media", headers=h,
           files={"file": ("x.mp4", b"not a video at all", "video/mp4")})
assert r.status_code == 400, r.text
print("4d. corrupt refused OK")

# 4e tgupload fallback: sendVideo rejects -> sendDocument original
import asyncio
from app import tgupload as tg2
tg2.upload_media = _real_upload_media
calls = []
class _Resp:
    def __init__(self, code, payload): self.status_code = code; self._p = payload
    def json(self): return self._p
class _Client:
    def __init__(self, timeout=None): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def post(self, url, data=None, files=None):
        calls.append((url.rsplit("/", 1)[-1], files))
        if url.endswith("sendVideo"):
            return _Resp(400, {"ok": False,
                "description": "Bad Request: wrong file type"})
        if url.endswith("sendDocument"):
            return _Resp(200, {"ok": True, "result": {
                "message_id": 5,
                "document": {"file_id": "doc_349"}}})
        return _Resp(200, {"ok": True, "result": True})
_real_client = tg2.httpx.AsyncClient
tg2.httpx.AsyncClient = _Client
try:
    kind, fid, thumb = asyncio.run(tg2.upload_media(
        42, "clip.mkv", MKV[1], "video/x-matroska"))
finally:
    tg2.httpx.AsyncClient = _real_client
assert (kind, fid) == ("video", "doc_349"), (kind, fid)
methods = [m for m, _ in calls]
assert methods[:2] == ["sendVideo", "sendDocument"], methods
assert calls[1][1]["document"][1] == MKV[1]
print("4e. sendVideo reject -> sendDocument original OK")

print("PHASE 349 OK")
