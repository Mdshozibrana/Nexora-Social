"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase397.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase397.db"):
    os.remove("test_phase397.db")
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
        return ("video", ("/tmp/cs397_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs397file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs397vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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









USER = H(797, "Member", "member397")
ADMIN = H(777, "Admin", "admin397")
for h in (USER, ADMIN):
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
assert HTML.count("?v=404") == 5
assert JS.count("?v=404") == 19
assert _health_version() == 404
assert len({r.path for r in app.routes}) == 259
assert len(_BACKUP_TABLES) == 74
assert "20000" in JS and "30000" in JS and "Timed out" in JS
# roles: admin assigns moderator, cannot assign admin
r=c.post("/admin/users/797/role",headers=ADMIN,json={"role":"admin"})
assert r.status_code == 400, r.text
r=c.post("/admin/users/797/role",headers=ADMIN,json={"role":"moderator"})
assert r.status_code == 200 and r.json()["role"]=="moderator", r.text
r=c.get("/admin/reports",headers=USER)
assert r.status_code == 200, r.text
r=c.get("/admin/roles",headers=ADMIN)
assert r.status_code == 200 and "matrix" in r.json()
r=c.get("/admin/roles",headers=USER)
assert r.status_code == 403
# queue durable + retry/fail
from app.db import SessionLocal
from app.main import enqueue_job397, process_jobs397
import asyncio, app.models as models
db=SessionLocal()
job=enqueue_job397(db,"notify",{"user_id":797,"text":"hi397"})
assert asyncio.run(process_jobs397(db)) >= 1
db.refresh(job); assert job.status=="done", job.status
bad=enqueue_job397(db,"nope",{})
asyncio.run(process_jobs397(db)); db.refresh(bad)
assert bad.attempts==1 and bad.status=="pending"
db.close()
r=c.get("/admin/queue",headers=ADMIN)
assert r.status_code==200 and r.json()["jobs"]
# idempotency helper replay
from app.main import _idem_get397,_idem_put397
db=SessionLocal()
_idem_put397(db,797,"k1","/me/payout/request",{"id":42})
assert _idem_get397(db,797,"k1","/me/payout/request")=={"id":42}
db.close()
print("ALL PHASE 397 TESTS PASS")
