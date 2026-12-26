"""Phase-357 tests: 32-prompt audit pack: brotli, argon2id, logs, p95, breaker."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase357.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase357.db"):
    os.remove("test_phase357.db")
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

ADMIN = H(777, "Admin", "admin357")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=35" + "7") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 brotli preferred, gzip fallback, request-id + structured log
r = c.get("/webapp/app.js?v=361", headers={"Accept-Encoding": "br, gzip"})
assert r.status_code == 200 and r.headers.get("content-encoding") == "br", r.headers
assert r.headers.get("x-request-id"), "request id missing"
r2 = c.get("/webapp/app.js?v=361", headers={"Accept-Encoding": "gzip"})
assert r2.headers.get("content-encoding") == "gzip", r2.headers
print("2. brotli/gzip/request-id OK")

# 3 argon2id new hashes, legacy pbkdf2 still verifies
from app.main import _pin_hash, _pin_check, _p95_ms, _GEMINI_BREAKER
h = _pin_hash("1234")
assert h.startswith("$argon2id$"), h
assert _pin_check("1234", h) and not _pin_check("9999", h)
import hashlib as _hl
salt = "ab" * 16
dk = _hl.pbkdf2_hmac("sha256", b"1234", salt.encode(), 200000)
legacy = f"pbkdf2$200000${salt}${dk.hex()}"
assert _pin_check("1234", legacy) and not _pin_check("0000", legacy)
print("3. argon2id + legacy verify OK")

# 4 p95 + admin health fields + circuit breaker state
assert _p95_ms() is None or isinstance(_p95_ms(), float)
r = c.get("/health")
assert r.status_code == 200 and r.headers.get("x-request-id")
assert "fails" in _GEMINI_BREAKER and "open_until" in _GEMINI_BREAKER
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for bit in ('"p95_ms"', '"latency_samples"', "nexora.http",
            "_GEMINI_BREAKER", "import brotli"):
    assert bit in MAIN, bit
REQ = open(os.path.join(ROOT, "code/requirements.txt")).read()
assert "brotli==1.2.1" in REQ and "argon2-cffi==25.1.0" in REQ
print("4. p95/health/breaker/requirements OK")
print("PHASE357 PASS")
