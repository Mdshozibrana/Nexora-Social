"""Phase-329 tests: banner slot upload fails.
Root cause: mutating admin calls need initData <5 min;
owner adding banners past that got 401, client hid the
reason (upload generic, save blamed https). Recent TOTP
now satisfies step-up; stale asks inline; real errors."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase329.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase329.db"):
    os.remove("test_phase329.db")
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

ADMIN = H(777, "Admin", "admin329")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text
STALE = H(777, "Admin", "admin329", auth_date=int(time.time()) - 600)

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=32" + "8") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 wiring: fresh check, FormData factory, real errors, checkbox
for m in ("s.fresh", "typeof f === \"function\"",
          "cb || (() => {})",
          'apiFormProgress("/admin/banner-image", () => {',
          "const nbErr = e =>",  # Phase 330 re-pin: status shown
          "st.textContent = nbErr(e)",
          "renderBannerSlots", "loadAnnouncementBar();"):
    assert m in JS, m
assert "check each link starts with" not in JS
assert "#view-admin .bc-card .nb-on-row input" in CSS
print("2. wiring OK")

# 3 proof harness + negative control on 328 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase329_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase329_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server: stale session -> inline TOTP -> banner save/upload
import pyotp
import app.main as main_mod
# stale + unverified: asks for code (403), not dead-end 401
r = c.post("/admin/announcement", headers=STALE,
           json={"banners": [{"title": "W", "text": "", "link": "",
                              "image": "welcome329"}], "on": True})
assert r.status_code == 403, r.text
assert "Admin verification required" in r.text, r.text
# verify endpoint itself works with stale initData (code = proof)
r = c.post("/admin/totp/verify", headers=STALE,
           json={"code": "000000"})
assert r.status_code == 400 and "Wrong code" in r.text, r.text
r = c.post("/admin/totp/verify", headers=STALE,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
r = c.get("/admin/totp/status", headers=STALE)
assert r.json()["verified"] is True and r.json()["fresh"] is True, r.text
# now the stale session can save banners (recent TOTP step-up)
five = [{"title": "", "text": "", "link": "", "image": "img329_%d" % i}
        for i in range(5)]
r = c.post("/admin/announcement", headers=STALE,
           json={"banners": five, "on": True})
assert r.status_code == 200, r.text
assert len(r.json()["banners"]) == 5
# slot upload with stale session (telegram send stubbed)
async def fake_upload(user, file, caption=""):
    data = await file.read()
    assert data
    return "photo", "slot329file"
main_mod._telegram_upload_or_400 = fake_upload
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452")
r = c.post("/admin/banner-image", headers=STALE,
           files={"file": ("b.png", PNG, "image/png")},
           data={"slot": "1"})
assert r.status_code == 200, r.text
assert r.json()["banners"][1]["image"] == "slot329file", r.text
assert len(r.json()["banners"]) == 5
# non-https link still refused with its real reason
bad = [dict(five[0], link="javascript:alert(1)")]
r = c.post("/admin/announcement", headers=STALE,
           json={"banners": bad, "on": True})
assert r.status_code == 400 and "https://" in r.text, r.text
# member still cannot save/upload
MEMBER = H(1606, "Member329", "member329")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/admin/announcement", headers=MEMBER,
           json={"banners": five, "on": True})
assert r.status_code in (401, 403), r.text
r = c.post("/admin/banner-image", headers=MEMBER,
           files={"file": ("b.png", PNG, "image/png")},
           data={"slot": "1"})
assert r.status_code in (401, 403), r.text
print("4. stale-session banner save/upload OK")

# 5 neighbours
for marker in ("mascotInit3D", "glassbar", "function totpGateAdmin()",
               "composer-post", "nb-track"):
    assert marker in JS, marker
assert "#glassbar:not(.open) { width: 52px" in CSS
r = c.get("/health")
assert r.status_code == 200
print("5. neighbours OK")
print("PHASE 329 OK")
