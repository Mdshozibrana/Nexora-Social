"""Phase-346 tests: Daily Challenge + Invite + Speed."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase346.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase346.db"):
    os.remove("test_phase346.db")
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

ADMIN = H(777, "Admin", "admin346")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=34" + "5") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 39ab614b
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase346_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase346_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 daily challenge flow: state, honest progress, claim once
U = H(346001, "Daily", "daily346")
r = c.post("/auth", headers=U, json={"initData": U["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.get("/me/daily-challenge", headers=U)
assert r.status_code == 200, r.text
d = r.json()
assert d["key"] in ("post", "comment", "like", "follow", "game"), d
assert d["points"] == 30 and d["target"] >= 1, d
assert d["claimed"] is False and d["streak"] == 0, d
assert d["progress"] == 0 and d["claimable"] is False, d
r = c.post("/me/daily-challenge/claim", headers=U)
assert r.status_code == 400, r.text
# complete it with real actions, whatever today rotates to
from app.main import _daily346_for, _today
from app import models
from app.db import SessionLocal
day, _ = _today()
key = _daily346_for(day)["key"]
db = SessionLocal()
me_row = db.query(models.User).filter_by(telegram_id=346001).first()
assert me_row is not None
other = H(346002, "Other", "other346")
c.post("/auth", headers=other, json={"initData": other["X-Init-Data"]})
if key == "post":
    db.add(models.Post(user_id=346001, caption="hi", type="text"))
elif key == "comment":
    p0 = models.Post(user_id=346002, caption="x", type="text")
    db.add(p0); db.flush()
    for i in range(3):
        db.add(models.Comment(user_id=346001, post_id=p0.id, text="c"))
elif key == "like":
    for i in range(5):
        p0 = models.Post(user_id=346002, caption="x", type="text")
        db.add(p0); db.flush()
        db.add(models.Like(user_id=346001, post_id=p0.id))
elif key == "follow":
    db.add(models.TaskFollowEvent(user_id=346001, target_id=346002, day=day))
    db.add(models.TaskFollowEvent(user_id=346001, target_id=777, day=day))
elif key == "game":
    db.add(models.GamePlaneScore(user_id=346001, score=10))
db.commit(); db.close()
r = c.get("/me/daily-challenge", headers=U)
d = r.json()
assert d["claimable"] is True, d
bal0 = None
r = c.post("/me/daily-challenge/claim", headers=U)
assert r.status_code == 200, r.text
out = r.json()
assert out["points_awarded"] == 30 and out["claimed"] is True, out
assert out["streak"] == 1 and out["best_streak"] == 1, out
r = c.post("/me/daily-challenge/claim", headers=U)
assert r.status_code == 400, r.text
r = c.get("/me/daily-challenge")
assert r.status_code == 401, r.text
print("3. daily challenge flow OK (key=%s)" % key)

# 4 invite wiring + speed pins
DAILY = open(os.path.join(ROOT, "code/webapp/daily.js")).read()
assert "?start=ref_" in DAILY and "t.me/share/url" in DAILY
assert "Invite friends" in JS and "daily346-box" in HTML
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "compresslevel=9" in MAIN
assert "daily346-card" in CSS
# neighbours: banner/mascot/sidebar/upload pins still present
for bit in ("upload-status", "studio.js?v=361", "games.js?v=361"):
    assert bit in JS or bit in MAIN, bit
print("4. invite + speed + neighbours OK")
print("PHASE 346 ALL OK")
