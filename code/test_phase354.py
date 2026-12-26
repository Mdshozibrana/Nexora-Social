"""Phase-354 tests: upload Connection Cut after Neon migration (owner Dec 24)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase354.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase354.db"):
    os.remove("test_phase354.db")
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

ADMIN = H(777, "Admin", "admin354")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
import re
assert HTML.count("?v=360") == 5
assert ("?v=35" + "3") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 db.py Neon pool/connect args; SQLite untouched
import app.db as _db
assert _db._postgres_connect_args(
    "postgresql+psycopg://u:p@ep-x-pooler.aws.neon.tech/db") == {
        "connect_timeout": 10, "prepare_threshold": None}
assert _db._postgres_connect_args(
    "postgresql+psycopg://u:p@ep-x.aws.neon.tech/db") == {
        "connect_timeout": 10}
assert _db.connect_args == {"check_same_thread": False}
DBSRC = open(os.path.join(ROOT, "code/app/db.py")).read()
assert "pool_recycle=240" in DBSRC and "pool_recycle=1800" not in DBSRC
print("2. Neon connect args + recycle OK")

# 3 wiring: cache, session release, diag queue, threaded register
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for bit in ("_MAINT_CACHE_TTL = 20.0", "_maintenance_cache_set(body.on)",
            "await _maintenance_on()", "_release_request_db(db, user)",
            "_diag_queue", "_upload_diag_flush",
            "asyncio.to_thread(_register_photo)",
            "asyncio.to_thread(_register_video)",
            "_shielded_upload(author_id, x_upload_id,"):
    assert bit in MAIN, bit
assert MAIN.count("_release_request_db(db, user)") == 3  # def + 2 handlers
assert "_shielded_upload(user.telegram_id" not in MAIN
print("3. wiring OK")

# 4 maintenance cache behaviour + toggle immediacy + env wins
import pyotp as _pyotp
_r = c.post("/admin/totp/verify", headers=ADMIN,
            json={"code": _pyotp.TOTP(TOTP_SECRET).now()})
assert _r.status_code == 200, _r.text
import app.main as _main
from app.db import SessionLocal as _SL
from app import models as _models
_s = _SL()
_row = _s.get(_models.AppSetting, "maintenance")
if _row is None:
    _row = _models.AppSetting(key="maintenance", value="1")
    _s.add(_row)
else:
    _row.value = "1"
_s.commit(); _s.close()
_main._maintenance_cache_set(False)  # fresh cache: DB row unseen
assert c.get("/feed").status_code == 401  # not 503: cache served
assert c.get("/health").status_code == 200
_main._maint_cache["at"] = float("-inf")  # expire -> refresh sees row
assert c.get("/feed").status_code == 503
assert c.get("/health").status_code == 200  # exempt, zero DB work
_r = c.post("/admin/maintenance", headers=ADMIN, json={"on": False})
assert _r.status_code == 200 and _r.json()["maintenance"] is False, _r.text
assert c.get("/feed").status_code == 401  # toggle immediate via cache
_r = c.post("/admin/maintenance", headers=ADMIN, json={"on": True})
assert _r.json()["maintenance"] is True
assert c.get("/feed").status_code == 503
_r = c.post("/admin/maintenance", headers=ADMIN, json={"on": False})
assert _r.json()["maintenance"] is False
_main.settings.MAINTENANCE_MODE = "1"  # env still wins over cache
assert c.get("/feed").status_code == 503
_main.settings.MAINTENANCE_MODE = ""
assert c.get("/feed").status_code == 401
print("4. maintenance cache/toggle/env OK")

# 5 uploads land: photo direct, photo staged, video direct;
# diag rows land via the queue thread (flush, then Admin Health)
from app import tgupload as _tg
import io as _io
from PIL import Image as _Img
_buf = _io.BytesIO()
_Img.new("RGB", (64, 64), (10, 120, 200)).save(_buf, "PNG")
_png = _buf.getvalue()
async def _fast_up(chat_id, filename, data, content_type):
    kind = "video" if (content_type or "").startswith("video") else "photo"
    return (kind, "fileid_354_" + kind, None)
_tg.upload_media = _fast_up
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-354-photo"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("p354.png", _png, "image/png")},
            data={"caption": "photo 354", "category": "General"})
assert _r.status_code == 200 and _r.json()["caption"] == "photo 354", _r.text
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-354-stage"
_r = c.post("/posts/upload-media", headers=_h,
            files={"file": ("p354.png", _png, "image/png")})
assert _r.status_code == 200 and _r.json()["kind"] == "photo", _r.text
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-354-video"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("clip354.mp4",
                            b"\x00\x00\x00\x18ftypmp42 fake354",
                            "video/mp4")},
            data={"caption": "video 354", "category": "General"})
assert _r.status_code == 200 and _r.json()["type"] == "video", _r.text
assert _main._upload_diag_flush(5.0)
_r = c.get("/admin/health", headers=ADMIN)
assert _r.status_code == 200, _r.text
_hj = _r.json()
assert _hj["upload_attempts_24h"] >= 6, _hj["upload_attempts_24h"]
_details = " | ".join(e["detail"] for e in _hj["recent_upload_attempts"])
assert "stage=done" in _details, _details
print("5. photo/staged/video uploads + diag rows OK")

# 6 negative control: v353 tree has none of the fixes
neg = os.path.expanduser(
    "~/workspace/nexora_designs/phase354_neg/code")
if os.path.isdir(neg):
    nmain = open(os.path.join(neg, "app/main.py")).read()
    ndb = open(os.path.join(neg, "app/db.py")).read()
    assert "_MAINT_CACHE_TTL" not in nmain
    assert "_release_request_db" not in nmain
    assert "_diag_queue" not in nmain
    assert "pool_recycle=1800" in ndb
    assert "?v=360" not in open(
        os.path.join(neg, "webapp/index.html")).read()
    print("6. negative control OK (v353 tree)")

r = c.get("/health")
assert r.status_code == 200 and r.json()["ok"] is True
print("PHASE 354 OK")
