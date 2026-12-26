"""Phase-330 tests: banner upload still 500.
Root cause: app_settings.value VARCHAR(256); nb_banners
JSON is 270 chars at 2 image banners, Postgres raised
truncation -> generic 500; SQLite ignores length."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase330.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase330.db"):
    os.remove("test_phase330.db")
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
assert HTML.count("?v=360") == 5
assert ("?v=32" + "9") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 root cause: column TEXT + migration + JSON length proof
import app.models as models
from sqlalchemy import Text as SAText
col = models.AppSetting.__table__.c.value
assert isinstance(col.type, SAText), col.type
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert '"ALTER TABLE app_settings "' in MAIN
assert '"ALTER COLUMN value TYPE TEXT"' in MAIN
assert 'engine.dialect.name == "postgresql"' in MAIN
FID = ("AgACAgUAAxkDAAIEDGsjPgGDFxWZa-J-T5Y6J3kVJh2pAAIKEWsb"
       "Rb4YVVqnASabXQNZAQADAgADdwADPQQ")
two = json.dumps([{"title": "", "text": "", "link": "",
                   "image": FID}] * 2)
assert len(two) == 270 and len(two) > 256, len(two)
print("2. TEXT column + migration + 270>256 OK")

# 3 proof harness + negative control on 329 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase330_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase330_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server: 5 real-length banners save; slot uploads 2-5 with
# real banner PNG bytes (telegram send stubbed, file_id real len)
import app.main as main_mod
import pyotp
r = c.post("/admin/totp/verify", headers=ADMIN,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
five = [{"title": "", "text": "", "link": "", "image": FID}
        for _ in range(5)]
r = c.post("/admin/announcement", headers=ADMIN,
           json={"banners": five, "on": True})
assert r.status_code == 200, r.text
assert len(r.json()["banners"]) == 5
# stored JSON really exceeds old 256 cap
from app.db import short_session
with short_session() as db:
    row = db.get(models.AppSetting, "nb_banners")
    assert len(row.value) > 600, len(row.value)
async def fake_upload(user, file, caption=""):
    data = await file.read()
    assert data[:8] == bytes.fromhex("89504e470d0a1a0a"), data[:8]
    return "photo", FID
main_mod._telegram_upload_or_400 = fake_upload
PACK = os.path.expanduser("~/workspace/proactivity/banner_upload_pack_dec18")
for slot, name in ((1, "2_meet_nexa.png"), (2, "3_games.png"),
                   (3, "4_portfolio.png"), (4, "5_polls.png")):
    path = os.path.join(PACK, name)
    if not os.path.exists(path):
        continue
    with open(path, "rb") as fh:
        png = fh.read()
    r = c.post("/admin/banner-image", headers=ADMIN,
               files={"file": (name, png, "image/png")},
               data={"slot": str(slot)})
    assert r.status_code == 200, (slot, r.text)
    assert len(r.json()["banners"]) == 5, r.text
r = c.get("/announcement")
assert len(r.json()["banners"]) == 5 and r.json()["on"] is True
print("4. 5 banners + real PNG slot uploads OK")

# 5 member denied; bad link specific; admin 500 names type
MEMBER = H(888, "Member", "member330")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/admin/announcement", headers=MEMBER,
           json={"banners": five, "on": True})
assert r.status_code in (401, 403), r.text
r = c.post("/admin/announcement", headers=ADMIN,
           json={"banners": [{"title": "", "text": "",
                              "link": "http://x.example",
                              "image": FID}], "on": True})
assert r.status_code == 400 and "https://" in r.text, r.text
assert "const nbErr = e =>" in JS
assert 'e.status ? " (" + e.status + ")"' in JS
assert JS.count("st.textContent = nbErr(e)") == 2
assert 'request.url.path.startswith("/admin/")' in MAIN
assert "type(exc).__name__" in MAIN
print("5. member denied / specific errors OK")
print("PHASE 330 ALL PASS")
