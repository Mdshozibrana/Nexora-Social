"""Phase-364 tests: Reactions."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase364.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase364.db"):
    os.remove("test_phase364.db")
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

ADMIN = H(777, "Admin", "admin364")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
# 1 version pins
# 1 version pins
assert HTML.count("?v=408") == 5
assert ("?v=36" + "2") not in HTML
assert JS.count("?v=408") == 19, JS.count("?v=408")
assert 'menu_url.rstrip("/") + "/?v=408"' in BOT
assert _health_version() == 408
assert len({r.path for r in app.routes}) == 260
assert len(_BACKUP_TABLES) == 74
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")
# 2 client markers
for s in ("RX362", "RX_MORE362", "rxMore", "rx-plus", "rx-emo", "Celebrate", "Feelings", "Support", "Shine", "More reactions"):
    assert s in JS or s in CSS, s
assert ".rx-picker" in CSS
print("2. client picker OK")
# 3 seed users/post/comment
from app import models
from app.db import SessionLocal
db = SessionLocal()
for uid, name in ((36401, "Author"), (36402, "Fan")):
    if not db.get(models.User, uid):
        db.add(models.User(telegram_id=uid, first_name=name))
db.commit()
p = models.Post(user_id=36401, type="text", caption="React post")
db.add(p); db.commit(); db.refresh(p)
cm = models.Comment(post_id=p.id, user_id=36401, text="hi")
db.add(cm); db.commit(); db.refresh(cm)
pid, cid = p.id, cm.id
db.close()
A = H(36401, "Author"); F = H(36402, "Fan")
for hdrs in (A, F):
    r = c.post("/auth", headers=hdrs, json={"initData": hdrs["X-Init-Data"]})
    assert r.status_code == 200, r.text
# 4 tap = love, change to haha (count same), same again removes
r = c.post(f"/posts/{pid}/like", headers=F, json={})
assert r.json()["my_reaction"] == "love" and r.json()["like_count"] == 1, r.text
r = c.post(f"/posts/{pid}/like", headers=F, json={"reaction": "haha"})
j = r.json(); assert j["my_reaction"] == "haha" and j["like_count"] == 1, j
assert j["reactions"] == {"haha": 1}, j
r = c.post(f"/posts/{pid}/like", headers=A, json={"reaction": "wow"})
assert r.json()["reactions"] == {"haha": 1, "wow": 1}, r.text
r = c.post(f"/posts/{pid}/like", headers=F, json={"reaction": "haha"})
j = r.json(); assert j["liked"] is False and j["like_count"] == 1, j
# 5 invalid reaction + unauthenticated negative controls
r = c.post(f"/posts/{pid}/like", headers=F, json={"reaction": "bogus364"})
assert r.status_code == 400, r.text
r = c.post(f"/posts/{pid}/like", json={"reaction": "love"})
assert r.status_code in (401, 403), r.text
# 6 feed/post dict carries my_reaction + counts
r = c.get(f"/posts/{pid}", headers=A)
assert r.status_code == 200, r.text
d = r.json().get("post", r.json())
assert d["my_reaction"] == "wow" and d["reactions"] == {"wow": 1}, d
# 7 comment reactions
r = c.post(f"/posts/{pid}/comments/{cid}/like", headers=F,
           json={"reaction": "sad"})
j = r.json(); assert j["my_reaction"] == "sad" and j["like_count"] == 1, j
r = c.get(f"/posts/{pid}/comments", headers=F)
cs = r.json()["comments"]
assert cs[0]["my_reaction"] == "sad" and cs[0]["reactions"] == {"sad": 1}, cs
r = c.post(f"/posts/{pid}/comments/{cid}/like", headers=F,
           json={"reaction": "angry"})
assert r.json()["like_count"] == 1 and r.json()["my_reaction"] == "angry"
print("3-7. post+comment reactions OK")
# 8 extended reactions via + categories
r = c.post(f"/posts/{pid}/like", headers=F, json={"reaction": "fire"})
j=r.json(); assert j["my_reaction"]=="fire" and j["reactions"].get("fire")==1, j
r = c.post(f"/posts/{pid}/comments/{cid}/like", headers=F, json={"reaction": "rocket"})
assert r.json()["my_reaction"]=="rocket", r.text
from app.main import REACTIONS
assert len(REACTIONS)>=36 and all(len(k)<=16 for k in REACTIONS)
print("8. extended reactions OK")

# 9 Phase 364 emoji sizes: 44px targets, smaller glyphs
assert "RX364" in CSS
assert ".rx-picker button{font-size:23px}" in CSS
assert ".rx-grid button{font-size:22px}" in CSS
assert ".rx-picker button.rx-plus{font-size:22px}" in CSS
assert ".post .actions .rx-emo{font-size:16px" in CSS
assert ".comment-like-btn .rx-emo{font-size:14px" in CSS
assert ".reel-act button .rx-emo{font-size:22px}" in CSS
assert "width:44px;height:44px" in CSS
# negative control: old oversized glyph rules must not win later
assert CSS.rfind(".rx-picker button{font-size:23px}") > CSS.rfind(".rx-picker button{font-size:26px}")
print("9. emoji sizes OK")

# 10 SND364 layered sound
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
for s in ("SND364", "snd364Mix", "snd364Tier", "createConvolver",
          "createStereoPanner", "createDynamicsCompressor",
          "setScene", "cricket"):
    assert s in GAMES, s
assert GAMES.count("setScene({ drift: drifting") == 2
print("10. layered sound OK")
print("PHASE364 PASS")
