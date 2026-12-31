"""Phase-373 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase373.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase373.db"):
    os.remove("test_phase373.db")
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
        return ("video", ("/tmp/cs373_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs373file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs373vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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


ADMIN = H(777, "Admin", "admin373")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
ADMINJS = open(os.path.join(ROOT, "code/webapp/admin.js")).read()
assert HTML.count("?v=381") == 5
assert ("?v=37" + "2") not in HTML
assert JS.count("?v=381") == 18, JS.count("?v=381")
assert _health_version() == 381
assert len({r.path for r in app.routes}) == 254
assert len(_BACKUP_TABLES) == 71
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
for m in ["phone-from-telegram", "preview373", "act-as373",
          "member_preview373", "act_as_start373", "act_as_write373"]:
    assert m in MAIN, m
for m in ["mv373", "Member view", "Act as", "audit-logged"]:
    assert m in ADMINJS or m in HTML, m
assert "requestContact" in JS and "pc373-phone" in JS
assert "X-Act-As-Token" in JS
print("1. pins/markers OK")

# member with private phone/gmail + activity
MEM = H(373001, "Mina")
assert c.post("/auth", headers=MEM,
              json={"initData": MEM["X-Init-Data"]}).status_code == 200
r = c.post("/me/personal-info", headers=MEM, json={
    "phone": "+8801712345678", "email": "mina@gmail.com",
    "profession": "Teacher"})
assert r.status_code == 200, r.text
assert r.json()["show_phone"] is False
r = c.post("/posts", headers=MEM, json={"caption": "hello373"})
print("post", r.status_code, r.text[:200])

# phone one-tap: signed contact response
def contact_resp(uid, phone):
    params = {"auth_date": str(int(time.time())),
              "contact": json.dumps({"user_id": uid,
                                     "phone_number": phone,
                                     "first_name": "Mina"})}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
r = c.post("/me/phone-from-telegram", headers=MEM,
           json={"response": contact_resp(373001, "8801999999999")})
assert r.status_code == 200, r.text
assert r.json()["phone"] == "+8801999999999", r.json()
assert r.json()["show_phone"] is False  # private by default
# someone else's contact / tampered -> 400
assert c.post("/me/phone-from-telegram", headers=MEM,
    json={"response": contact_resp(999, "8801111111111")}
    ).status_code == 400
bad = contact_resp(373001, "8801222222222") + "x"
assert c.post("/me/phone-from-telegram", headers=MEM,
              json={"response": bad}).status_code == 400
print("2. phone one-tap OK")

# admin preview: own view incl private, activity; non-admin 403
r = c.get("/admin/users/373001/preview373", headers=ADMIN)
assert r.status_code == 200, r.text
d = r.json()
assert "Admin preview" in d["label373"]
assert d["profile"]["personal"]["phone"] == "+8801999999999"
assert d["profile"]["personal"]["email"] == "mina@gmail.com"
assert d["activity"]["messages_sent"] == 0
assert c.get("/admin/users/373001/preview373",
             headers=MEM).status_code == 403
print("3. preview OK")

# act-as: no token -> 403; start -> token; act; write audit; stop
hdr = dict(ADMIN); hdr["X-Act-As"] = "373001"
assert c.get("/me/personal-info", headers=hdr).status_code == 403
r = c.post("/admin/users/373001/act-as373/start", headers=ADMIN,
           json={})
assert r.status_code == 200, r.text
tok = r.json()["token"]
hdr["X-Act-As-Token"] = tok
r = c.get("/me/personal-info", headers=hdr)
assert r.status_code == 200 and r.json()["phone"] == "+8801999999999", r.text
r = c.post("/me/personal-info", headers=hdr,
           json={"profession": "Teacher373"})
assert r.status_code == 200, r.text
# PIN change blocked under act-as
assert c.post("/me/pin/set", headers=hdr,
              json={"pin": "1234"}).status_code == 403
# non-admin cannot start
assert c.post("/admin/users/373001/act-as373/start", headers=MEM,
              json={}).status_code == 403
r = c.post("/admin/users/373001/act-as373/stop", headers=ADMIN,
           json={})
assert r.status_code == 200, r.text
# audit rows exist
from app import models as _m
from app.db import SessionLocal as _SL
_db = _SL()
acts = [a.action for a in _db.query(_m.AdminAuditLog).filter_by(
    target_id=373001).all()]
for a in ["member_preview373", "act_as_start373",
          "act_as_write373", "act_as_stop373"]:
    assert a in acts, (a, acts)
print("4. act-as + audit OK")
print("ALL PHASE 373 TESTS PASS")
