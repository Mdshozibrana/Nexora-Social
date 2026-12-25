"""Phase-358 tests: Admin lazy-split into admin.js."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase358.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase358.db"):
    os.remove("test_phase358.db")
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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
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

ADMIN = H(777, "Admin", "admin358")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins

# 1 version pins
assert HTML.count("?v=358") == 5
assert ("?v=35" + "7") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert _health_version() == 358
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/sprite/admin-sections OK")

# 2 ceiling: app.js freed ~106KB, admin.js separate
app_bytes = len(JS.encode())
assert app_bytes < 600000, app_bytes
assert app_bytes < 680000
ADMINJS = open(os.path.join(ROOT, "code/webapp/admin.js")).read()
assert len(ADMINJS.encode()) > 100000
print("2. ceiling OK app.js=%d admin.js=%d" % (app_bytes, len(ADMINJS.encode())))

# 3 lazy: app.js only loads admin.js on panel open; no eager tag
assert 'loadVendor("admin.js?v=358")' in JS
assert "admin.js" not in HTML
assert "window.nxAdmin358" in ADMINJS
# admin-only code moved out of app.js
for bit in ("async function loadAdminStats", "function auroraAdmin(",
            "async function totpGateAdmin", "wireControlPanel",
            "loadAdminUsers", "Search sections"):
    assert bit in ADMINJS, bit
    assert bit not in JS, bit
# member neighbours stayed in app.js
for bit in ("async function loadAnnouncementBar",
            "async function loadServices(",
            "async function loadPayoutBox",
            "function startActAs", "function paintComposerAs",
            "function maybeOpenAdmin", "function relTime"):
    assert bit in JS, bit
print("3. lazy split + neighbours OK")

# 4 admin.js served, brotli still fine
r = c.get("/webapp/admin.js?v=358", headers={"Accept-Encoding": "br, gzip"})
assert r.status_code == 200, r.status_code
assert b"nxAdmin358" in r.content
r = c.get("/webapp/app.js?v=358")
assert r.status_code == 200 and b"admin.js?v=358" in r.content
print("4. admin.js served OK")

# 5 syntax both files (node if present)
import shutil
if shutil.which("node"):
    for f in ("app.js", "admin.js"):
        p = subprocess.run(["node", "--check",
            os.path.join(ROOT, "code/webapp", f)],
            capture_output=True, text=True)
        assert p.returncode == 0, (f, p.stderr)
print("5. syntax OK")
print("PHASE358 PASS")
