"""Phase-345 tests: upload diagnostics + fast-ack fix."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase345.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase345.db"):
    os.remove("test_phase345.db")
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

ADMIN = H(777, "Admin", "admin345")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=34" + "2") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 344 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase345_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase345_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 server wiring: fast-ack, failed state, attempt diagnostics
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for bit in ("_UPLOAD_ACK_WAIT_S = 25", "_upload_failed",
            "_failed_put", "_failed_hit", "_upload_diag",
            '"upload_attempt"', 'stage={stage}',
            '"state": "failed"',
            '"/posts/upload-media",\n                                  len(data))',
            '"/posts/upload",\n                                  len(data))',
            "recent_upload_attempts", "upload_attempts_24h",
            "stage={stage} tries=", "health={health}"):
    assert bit in MAIN, bit
for bit in ("const pollStatus = async () => {",
            'r.state === "failed"',
            "entry.stage = stage; entry.tries = tries + 1;",
            "entry.health = health;",
            "entry.app_v = appVersionTag();",
            'fetch("/health"',
            'nm.className = "attach-name"',
            "recent_upload_attempts"):
    assert bit in JS, bit
tail = CSS[CSS.index("/* Phase 345: attach chip"):CSS.index("Phase 356 Portfolio")]
assert ".attach-name { overflow: hidden;" in tail
assert "flex-shrink: 0;" in tail
import re as _re
assert not _re.search(r"font-weight: [789]00", tail)
assert "999px" not in tail and "gradient" not in tail
print("3. diagnostics/fast-ack/chip wiring OK")

# 4 neighbours: banner, mascot, sidebar, sheet, Hole, desktop,
# upload bar, fullscreen gate, buses, studio
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "height: 70%" in CSS and ".cmt-handle" in CSS
assert "function loadDeskRails()" in JS
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
assert 'id: "nexora-hole"' in GAMES
assert GAMES.count("registerGame({") == 6
assert "const BUS_STYLES = [" in GAMES
assert "function upBar(pct, label, cls)" in JS
assert "/posts/upload-status/" in JS
assert "innerWidth >= 1024" in JS
assert 'ed.className = "attach-edit"' in JS
print("4. neighbours OK")

# 5 landed-post proof: fast send 200, slow send 202 -> poll
# done, failing send -> poll failed with true reason, and
# durable attempt events for each.
from app import tgupload as _tg
import app.main as _main
import io as _io
from PIL import Image as _Img
_buf = _io.BytesIO()
_Img.new("RGB", (64, 64), (10, 120, 200)).save(_buf, "PNG")
_png = _buf.getvalue()

async def _fast_up(chat_id, filename, data, content_type):
    return ("photo", "fileid_345_fast", None)
_tg.upload_media = _fast_up
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-345-fast"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("1000031361.png", _png, "image/png")},
            data={"caption": "fast landed 345"})
assert _r.status_code == 200, _r.text
assert _r.json()["caption"] == "fast landed 345", _r.json()

import asyncio as _aio
async def _slow_up(chat_id, filename, data, content_type):
    await _aio.sleep(0.6)
    return ("photo", "fileid_345_slow", None)
_tg.upload_media = _slow_up
_main._UPLOAD_ACK_WAIT_S = 0.05
# Context client keeps the portal (and the background job)
# alive across requests, like the production uvicorn loop.
c = TestClient(app).__enter__()
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-345-slow"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("1000031361.png", _png, "image/png")},
            data={"caption": "slow landed 345"})
assert _r.status_code == 202, _r.text
assert _r.json()["status"] == "processing", _r.json()
_st = c.get("/posts/upload-status/up-345-slow", headers=ADMIN)
assert _st.json()["state"] in ("pending", "done"), _st.text
for _ in range(50):
    _st = c.get("/posts/upload-status/up-345-slow", headers=ADMIN)
    if _st.json()["state"] == "done":
        break
    time.sleep(0.1)
assert _st.json()["state"] == "done", _st.text
assert _st.json()["body"]["caption"] == "slow landed 345"
_feed = c.get("/feed", headers=ADMIN).json()["posts"]
assert sum(1 for x in _feed
           if x["caption"] == "slow landed 345") == 1

async def _fail_up(chat_id, filename, data, content_type):
    await _aio.sleep(0.2)
    raise _tg.TelegramUploadError("failed")
_tg.upload_media = _fail_up
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-345-fail"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("1000031361.png", _png, "image/png")},
            data={"caption": "will fail 345"})
assert _r.status_code == 202, _r.text
for _ in range(50):
    _st = c.get("/posts/upload-status/up-345-fail", headers=ADMIN)
    if _st.json()["state"] == "failed":
        break
    time.sleep(0.1)
assert _st.json()["state"] == "failed", _st.text
assert "Upload failed" in _st.json()["detail"], _st.text
_main._UPLOAD_ACK_WAIT_S = 25

# client failure report carries stage/tries/health/app_v
_r = c.post("/me/upload-failure", headers=ADMIN, json={
    "path": "/posts/upload", "kind": "network", "status": 0,
    "file_name": "1000031361.png", "file_size": 176000,
    "file_type": "image/png", "init_data_age": 60,
    "stage": "posting", "tries": 3, "elapsed_ms": 45000,
    "last_pct": 100, "health": "ok", "app_v": 345})
assert _r.status_code == 200, _r.text

# admin health exposes attempts + enriched failure detail
import pyotp as _pyotp
_r = c.post("/admin/totp/verify", headers=ADMIN,
            json={"code": _pyotp.TOTP(TOTP_SECRET).now()})
assert _r.status_code == 200, _r.text
_r = c.get("/admin/health", headers=ADMIN)
assert _r.status_code == 200, _r.text
_hj = _r.json()
assert _hj["upload_attempts_24h"] >= 6, _hj["upload_attempts_24h"]
_details = " | ".join(e["detail"]
                      for e in _hj["recent_upload_attempts"])
assert "stage=received" in _details, _details
assert "stage=done" in _details, _details
assert "stage=failed" in _details, _details
_fdetails = " | ".join(e["detail"]
                       for e in _hj["recent_upload_failures"])
assert "stage=posting" in _fdetails, _fdetails
assert "tries=3" in _fdetails and "health=ok" in _fdetails
assert "app_v=345" in _fdetails, _fdetails
print("5. landed-post fast/slow/failed + diagnostics OK")
print("PHASE 345 ALL PASS")
