"""Phase-328 tests: Admin verification Verify no response.
Root cause: under act-as Official every request carried
X-Act-As, so /admin/totp/verify hit the act-as TOTP gate
itself. Admin calls now act as the real admin; server
step-up unchanged."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase328.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase328.db"):
    os.remove("test_phase328.db")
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
ADMIN = H(777, "Admin", "admin328")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text
ACT = {**ADMIN, "X-Act-As": "1"}

# 1 version pins
assert HTML.count("?v=358") == 5
assert ("?v=32" + "7") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert _health_version() == 358
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 wiring: admin calls omit act-as; card progress/no-double
for m in ("Phase 328: admin calls act as the real admin",
          "const actAsHdr = p =>",
          'startsWith("/admin/")', "...actAsHdr(path)",
          'actAsHdr(path)["X-Act-As"]',
          "function totpInline()", "async function withTotp(fn)",
          "Checking…", "timeoutMs: 15000",
          "Wrong code — may be expired",
          "No response — check connection",
          "Your work stays here",
          '"/admin/totp/verify"', '"/admin/totp/status"'):
    assert m in JS, m
# no unconditional act-as header left in the request builders
assert '...(actAsId() ? { "X-Act-As": actAsId() } : {})' not in JS
assert "html[data-theme] .totp-inline-row button" in CSS
print("2. wiring OK")

# 3 proof harness + negative control on 327 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase328_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase328_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server contract the fixed client relies on (step-up same)
import pyotp
code = pyotp.TOTP(TOTP_SECRET).now()
# act-as write asks for verification
r = c.post("/posts", headers=ACT, json={"text": "official post"})
assert r.status_code == 403, r.text
assert "Admin verification required" in r.text, r.text
# the bug: verify WITH act-as header is gated before checking
r = c.post("/admin/totp/verify", headers=ACT, json={"code": code})
assert r.status_code == 403, r.text
# wrong code as real admin: clear 400
r = c.post("/admin/totp/verify", headers=ADMIN, json={"code": "000000"})
assert r.status_code == 400 and "Wrong code" in r.text, r.text
# correct code as real admin (what the client now sends): 200
r = c.post("/admin/totp/verify", headers=ADMIN,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
r = c.get("/admin/totp/status", headers=ADMIN)
assert r.json()["verified"] is True, r.text
# original act-as action now completes
r = c.post("/posts", headers=ACT, json={"text": "official post"})
assert r.status_code == 200, r.text
# banner save as real admin works; with act-as it is refused
r = c.post("/admin/announcement", headers=ADMIN,
           json={"banners": [{"title": "T328", "text": "",
                              "link": "", "image": ""}], "on": True})
assert r.status_code == 200, r.text
r = c.post("/admin/announcement", headers=ACT,
           json={"banners": [], "on": True})
assert r.status_code == 403, r.text
r = c.get("/announcement")
assert r.json()["banners"][0]["title"] == "T328", r.text
# member still cannot verify or save
MEMBER = H(1605, "Member328", "member328")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/admin/totp/verify", headers=MEMBER, json={"code": code})
assert r.status_code in (401, 403), r.text
print("4. server TOTP/act-as contract OK")

# 5 neighbours
for marker in ("mascotInit3D", "glassbar", "loadAnnouncementBar();",
               "function totpGateAdmin()", "renderBannerSlots",
               "composer-post"):
    assert marker in JS, marker
assert "#glassbar:not(.open) { width: 52px" in CSS
print("5. neighbours OK")
print("PHASE 328 OK")
