"""Phase-319 tests: inline TOTP where needed.
Design/act-as/admin actions ask for the code in place and retry
the original action; security unchanged. Plain script."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase319.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase319.db"):
    os.remove("test_phase319.db")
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
def make_init_data(user):
    params = {"auth_date": str(int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u)}
ADMIN = H(777, "Admin", "admin319")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=31" + "7") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 inline wiring markers (api + upload both retry via withTotp)
for m in ("Phase 319: inline TOTP", "function totpInline()",
          "async function withTotp(fn)",
          "return withTotp(() => apiOnce(p, o))",
          "return withTotp(() => apiFormProgressOnce(p, mk(), cb",
          'apiFormProgress("/designs/upload"',
          "Your work stays here", "Wrong code",
          '"/admin/totp/verify"', '"/admin/totp/status"'):
    assert m in JS, m
assert "html[data-theme] .totp-inline-row button" in CSS
assert ".totp-inline { position: fixed" in CSS
print("2. inline wiring OK")

# 3 proof harness + negative control on 318 base
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase319_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase319_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server flow the inline prompt drives: 403 -> wrong code ->
# correct code -> original design action succeeds; security same
vid = {"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64,
                "video/mp4")}
r = c.post("/designs/upload", headers=ADMIN, files=vid, data={"prompt": "x"})
assert r.status_code == 403, r.text
assert "Admin verification required" in r.text, r.text
r = c.get("/admin/totp/status", headers=ADMIN)
assert r.json() == {"configured": True, "verified": False, "fresh": False}, r.text
r = c.post("/admin/totp/verify", headers=ADMIN, json={"code": "000000"})
assert r.status_code == 400 and "Wrong code" in r.text, r.text
import pyotp
r = c.post("/admin/totp/verify", headers=ADMIN,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
r = c.get("/admin/totp/status", headers=ADMIN)
assert r.json()["verified"] is True, r.text
# retry of the original action now reaches the handler (400 = the
# video itself is refused, not verification) — gate opened
r = c.post("/designs/upload", headers=ADMIN, files=vid, data={"prompt": "x"})
assert r.status_code == 400, r.text
print("4. server TOTP flow OK")

# 5 neighbours intact
for marker in ("mascotInit3D", "glassbar", "openGamesLazy",
               "function totpGateAdmin()", "35 shades"):
    assert marker in JS, marker
print("5. neighbours OK")
print("PHASE 319 OK")
