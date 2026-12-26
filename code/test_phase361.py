"""Phase-361 tests: Reactions."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase361.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase361.db"):
    os.remove("test_phase361.db")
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

ADMIN = H(777, "Admin", "admin361")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
# 1 version pins
# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=36" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25

assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")
for s in ("RT361","Active now","freeze ready","Streak freeze used"):
    assert s in JS, s
print("2. client markers OK")
from datetime import datetime, timedelta
from app import models
from app.db import SessionLocal
from app.main import _dhaka_now, _checkin_streak, _presence361
db=SessionLocal()
for uid,name in ((36101,"Author"),(36102,"Fan"),(36103,"Stranger"),(36104,"Streaker")):
    if not db.get(models.User,uid):
        db.add(models.User(telegram_id=uid,first_name=name))
db.commit()
# presence buckets
a=db.get(models.User,36101); a.last_seen_at=datetime.utcnow()-timedelta(minutes=2)
f=db.get(models.User,36102); f.last_seen_at=datetime.utcnow()-timedelta(days=3)
db.add(models.Follow(follower_id=36102,following_id=36101))
db.commit(); db.close()
A=H(36101,"Author"); F=H(36102,"Fan"); S=H(36103,"Stranger"); K=H(36104,"Streaker")
for hdrs in (A,F,S,K):
    r=c.post("/auth",headers=hdrs,json={"initData":hdrs["X-Init-Data"]})
    assert r.status_code==200,r.text
r=c.get("/me/following",headers=F); assert r.status_code==200
u=[x for x in r.json()["users"] if x["telegram_id"]==36101][0]
assert u["presence"]=="active_now",u
r=c.get("/users/36101/followers",headers=S)
# stranger viewing author's followers: fan not followed by stranger -> no presence leak
fan=[x for x in r.json()["users"] if x["telegram_id"]==36102]
assert fan and fan[0]["presence"] is None,fan
print("3. presence + privacy OK")
# streak freeze: claims 4,3,2 days ago, missed yesterday, claim today
db=SessionLocal(); today=_dhaka_now().date()
for d in (4,3,2):
    db.add(models.DailyClaim(user_id=36104,task_key="checkin",
        day=(today-timedelta(days=d)).isoformat()))
db.commit(); db.close()
r=c.get("/me/tasks",headers=K)
chk=[t for t in r.json()["tasks"] if t["key"]=="checkin"][0]
assert chk["freeze_available"] is True,chk
r=c.post("/me/tasks/checkin/claim",headers=K)
assert r.status_code==200,r.text
assert r.json()["streak_frozen"] is True,r.json()
assert r.json()["streak"]==4,r.json()  # 3 old + today, freeze day not counted
db=SessionLocal()
assert _checkin_streak(db,36104)==4
assert db.query(models.DailyClaim).filter_by(user_id=36104,task_key="checkin-freeze").count()==1
db.close()
r=c.get("/me/tasks",headers=K)
chk=[t for t in r.json()["tasks"] if t["key"]=="checkin"][0]
assert chk["freeze_available"] is False,chk
print("4. streak freeze repair OK")
# first-comment: author posts -> active follower gets in-app new_post; stranger doesn't
r=c.post("/posts",headers=A,json={"type":"text","caption":"Fresh post 361"})
assert r.status_code==200,r.text
pid=r.json()["id"]
db=SessionLocal()
notes=db.query(models.Notification).filter_by(type="new_post",post_id=pid).all()
assert [n.user_id for n in notes]==[36102],[(n.user_id,n.text) for n in notes]
assert "first to comment" in notes[0].text
db.close()
# feed boost: fan explore contains fresh zero-comment followed post
r=c.get("/feed?tab=explore",headers=F)
assert r.status_code==200
assert pid in [p["id"] for p in r.json()["posts"]]
print("5. first-comment notify + feed OK")
print("PHASE361 ALL OK")
