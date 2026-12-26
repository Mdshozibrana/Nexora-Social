"""Phase-359 tests: Creator Analytics."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase359.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase359.db"):
    os.remove("test_phase359.db")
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

ADMIN = H(777, "Admin", "admin359")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=35" + "9") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")

# 2 lazy module + entry points, no eager tag
CA = open(os.path.join(ROOT, "code/webapp/analytics.js")).read()
assert 'loadVendor("analytics.js?v=361")' in JS
assert "analytics.js" not in HTML
assert "Creator Analytics" in JS and "Creator Analytics" in CA
assert "openCreatorAnalytics" in CA
assert ".ca-grid" in CSS and "min-width:1024px" in CSS
print("2. lazy analytics module OK")

# 3 seed real rows: creator 35901, fans 35902/35903
from datetime import datetime, timedelta
from app.db import SessionLocal
from app import models
for uid, name in ((35901, "Creator"), (35902, "FanA"), (35903, "FanB")):
    hh = H(uid, name, "u%d" % uid)
    rr = c.post("/auth", headers=hh, json={"initData": hh["X-Init-Data"]})
    assert rr.status_code == 200, rr.text
db = SessionLocal()
now = datetime.utcnow()
p1 = models.Post(user_id=35901, type="text", caption="Top post",
                 created_at=now - timedelta(days=2))
p2 = models.Post(user_id=35901, type="photo", caption="Second",
                 created_at=now - timedelta(days=40))
db.add_all([p1, p2]); db.commit()
db.add_all([
    models.PostView(post_id=p1.id, user_id=35902,
                    created_at=now - timedelta(days=1)),
    models.PostView(post_id=p1.id, user_id=35903,
                    created_at=now),
    models.PostView(post_id=p2.id, user_id=35902,
                    created_at=now - timedelta(days=35)),
    models.Like(post_id=p1.id, user_id=35902,
                created_at=now - timedelta(days=1)),
    models.Comment(post_id=p1.id, user_id=35903, text="hi",
                   created_at=now),
    models.PostShare(post_id=p1.id, from_user_id=35902,
                     to_user_id=35903, created_at=now),
    models.SavedPost(post_id=p1.id, user_id=35902,
                     created_at=now),
    models.Follow(follower_id=35902, following_id=35901,
                  created_at=now - timedelta(days=3)),
    models.Follow(follower_id=35903, following_id=35901,
                  created_at=now - timedelta(days=20)),
    models.ProfileView(profile_id=35901, viewer_id=35902,
                       created_at=now - timedelta(days=1)),
])
db.commit(); db.close()

CRE = H(35901, "Creator", "u35901")
r = c.get("/me/insights?days=30", headers=CRE)
assert r.status_code == 200, r.text
d = r.json()
t = d["totals"]
assert t["views"] == 3 and t["likes"] == 1 and t["comments"] == 1, t
assert t["shares"] == 1 and t["saves"] == 1 and t["posts"] == 2, t
assert t["followers"] == 2 and t["profile_views"] == 1, t
assert t["engagement_rate"] == round(4 * 100.0 / 3, 1), t
assert len(d["daily"]) == 30
assert d["period"]["views"] == 2, d["period"]
assert d["previous"]["views"] == 1, d["previous"]
assert d["period"]["followers"] == 2
assert d["daily"][-1]["followers_total"] == 2
assert d["top_posts"][0]["caption_excerpt"] == "Top post"
assert d["top_posts"][0]["views"] == 2
assert d["best_day"]["views"] == 1
print("3. 30d analytics real rows OK")

r = c.get("/me/insights?days=7", headers=CRE)
assert r.status_code == 200 and len(r.json()["daily"]) == 7
assert r.json()["period"]["followers"] == 1
# default = 30, Phase 134 keys kept
r = c.get("/me/insights", headers=CRE)
assert r.json()["days"] == 30 and "top_posts" in r.json()
print("4. 7d + default OK")

# 5 negative controls
assert c.get("/me/insights?days=14", headers=CRE).status_code == 400
assert c.get("/me/insights").status_code in (401, 403)
# another member sees only own (empty) analytics, never creator's
FAN = H(35902, "FanA", "u35902")
r = c.get("/me/insights?days=30", headers=FAN)
assert r.json()["totals"]["views"] == 0
assert r.json()["totals"]["followers"] == 0
print("5. negative controls OK")
print("PHASE359 ALL OK")
