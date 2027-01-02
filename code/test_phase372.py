"""Phase-372 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase372.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase372.db"):
    os.remove("test_phase372.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
import app.main as main_mod
_counter=[0]
async def fake_upload(user, file, caption=""):
    _counter[0]+=1
    kind="video" if (file.filename or "").endswith(".mp4") else "photo"
    if kind=="video":
        return ("video", ("/tmp/cs372_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs372file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs372vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
main_mod._finish_video_post = fake_finish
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

ADMIN = H(777, "Admin", "admin371")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
ADMINJS = open(os.path.join(ROOT, "code/webapp/admin.js")).read()
# 1 version pins
assert HTML.count("?v=409") == 5
assert ("?v=37" + "1") not in HTML
assert JS.count("?v=409") == 19, JS.count("?v=409")
assert 'menu_url.rstrip("/") + "/?v=409"' in BOT
assert _health_version() == 409
assert len({r.path for r in app.routes}) == 260
assert len(_BACKUP_TABLES) == 74
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")
# 2 markers: id-keyed grant + wrap layout
assert "telegram_id: int | None" in MAIN and "Phase 372" in MAIN
assert "vbu-row372" in ADMINJS and "telegram_id: u.telegram_id" in ADMINJS
assert "who372" in ADMINJS
assert ".vbu-row372 { flex-wrap: wrap; }" in CSS
assert "overflow-wrap: anywhere" in CSS
print("2. markers OK")
# 3 behaviour: member with NO username (owner screenshot case)
FAIZA = H(372001, "Faiza")
r = c.post("/auth", headers=FAIZA, json={"initData": FAIZA["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.get("/admin/users/search?q=Faiza", headers=ADMIN)
assert r.status_code == 200, r.text
users = r.json()["users"]
assert users and users[0]["telegram_id"] == 372001, users
assert not users[0]["username"], users
# old client shape (username null) was the bug: now grant by id
r = c.post("/admin/verify-by-username", headers=ADMIN,
           json={"telegram_id": 372001, "action": "grant", "duration": "30d"})
assert r.status_code == 200, r.text
assert r.json()["changed"] is True and r.json()["is_verified"] is True
assert r.json()["verified_until"]
# revoke by id too
r = c.post("/admin/verify-by-username", headers=ADMIN,
           json={"telegram_id": 372001, "action": "revoke"})
assert r.status_code == 200 and r.json()["is_verified"] is False, r.text
# old username-only client still works
r = c.post("/admin/verify-by-username", headers=ADMIN,
           json={"username": "admin371", "action": "grant", "duration": "7d"})
assert r.status_code == 200, r.text
r = c.post("/admin/verify-by-username", headers=ADMIN,
           json={"username": "admin371", "action": "revoke"})
assert r.status_code == 200, r.text
# neither id nor username -> 400; unknown id -> 404; non-admin -> 403
assert c.post("/admin/verify-by-username", headers=ADMIN,
              json={"action": "grant"}).status_code == 400
assert c.post("/admin/verify-by-username", headers=ADMIN,
              json={"telegram_id": 999999001, "action": "grant"}).status_code == 404
assert c.post("/admin/verify-by-username", headers=FAIZA,
              json={"telegram_id": 372001, "action": "grant"}).status_code == 403
print("3. username-less grant/revoke + fallbacks OK")
print("ALL PHASE 372 TESTS PASS")
