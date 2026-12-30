"""Phase-365 tests: Collaborative Stories."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase365.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase365.db"):
    os.remove("test_phase365.db")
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
        return ("video", ("/tmp/cs365_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs365file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs365vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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

ADMIN = H(777, "Admin", "admin365")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=378") == 5
assert ("?v=36" + "3") not in HTML
assert JS.count("?v=378") == 17, JS.count("?v=378")
assert 'menu_url.rstrip("/") + "/?v=378"' in BOT
assert _health_version() == 378
assert len({r.path for r in app.routes}) == 254, len({r.path for r in app.routes})
assert len(_BACKUP_TABLES) == 71
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")

# 2 client markers
for s in ("CS365", "collab-new", "collab-panel", "collab-file",
          "story-video", "story-collab-bar", "Start a collaborative story",
          "Add yours", "/stories/collab"):
    assert s in JS or s in HTML or s in CSS, s
print("2. client markers OK")

def reg(uid, name, username):
    h = H(uid, name, username)
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    return h

A = reg(365001, "Alice", "alice365")   # owner
B = reg(365002, "Bob", "bob365")       # invited friend
C = reg(365003, "Cara", "cara365")     # follower viewer
D = reg(365004, "Dan", "dan365")       # stranger / blocked later
# C follows A; B follows A
for h in (B, C):
    r = c.post("/users/365001/follow", headers=h)
    assert r.status_code == 200, r.text

PNG = ("a.png", b"\x89PNG\r\n\x1a\n" + b"0" * 64, "image/png")
MP4 = ("v.mp4", b"\x00\x00\x00\x18ftypmp42" + b"0" * 64, "video/mp4")

# 3 create + invite (self/official/unknown filtered)
r = c.post("/stories/collab", headers=A, json={
    "title": "Trip day", "invite_ids": [365002, 365001, 1, 999999]})
assert r.status_code == 200, r.text
collab = r.json(); cid = collab["id"]
assert collab["mine"] and collab["can_add"] and collab["title"] == "Trip day"
statuses = {m["user"]["telegram_id"]: m["status"] for m in collab["members"]}
assert statuses == {365001: "joined", 365002: "invited"}, statuses
print("3. create+invite OK")

# 4 invitee sees it, cannot add before joining (negative control)
r = c.get("/stories/collab", headers=B); assert r.status_code == 200
assert [x["id"] for x in r.json()["collabs"]] == [cid]
assert r.json()["collabs"][0]["my_status"] == "invited"
r = c.post(f"/stories/collab/{cid}/upload", headers=B,
           files={"file": PNG})
assert r.status_code == 403, r.text
# stranger Dan: owner public but Dan does not follow A -> not in strip list
r = c.get("/stories/collab", headers=D)
assert cid not in [x["id"] for x in r.json()["collabs"]]
# unauthenticated rejected
assert c.get("/stories/collab").status_code in (401, 403)
print("4. invite visibility + pre-join refusal OK")

# 5 owner adds photo, Bob joins and adds video
r = c.post(f"/stories/collab/{cid}/upload", headers=A, files={"file": PNG})
assert r.status_code == 200, r.text
assert r.json()["media_kind"] == "photo" and r.json()["collab_id"] == cid
r = c.post(f"/stories/collab/{cid}/join", headers=B, json={"accept": True})
assert r.status_code == 200 and r.json()["can_add"], r.text
r = c.post(f"/stories/collab/{cid}/upload", headers=B, files={"file": MP4})
assert r.status_code == 200, r.text
assert r.json()["media_kind"] == "video", r.json()
print("5. join + photo/video items OK")

# 6 follower viewer sees all items with contributor names; /stories rides along
r = c.get("/stories", headers=C); assert r.status_code == 200
cs = [x for x in r.json()["collabs"] if x["id"] == cid]
assert len(cs) == 1, r.json()["collabs"]
items = cs[0]["stories"]
assert [i["contributor"]["first_name"] for i in items] == ["Alice", "Bob"]
assert [i["media_kind"] for i in items] == ["photo", "video"]
# collab items do not leak into normal story groups
for g in r.json()["groups"]:
    assert all(s.get("collab_id") is None for s in g["stories"])
print("6. viewer sees contributors OK")

# 7 notifications: invite + join + new item rows exist
from app.db import SessionLocal
from app import models as _m
db = SessionLocal()
notes = db.query(_m.Notification).filter_by(type="collab_story").all()
pairs = {(n.user_id, n.actor_id) for n in notes}
assert (365002, 365001) in pairs, pairs   # invite
assert (365001, 365002) in pairs, pairs   # join + Bob's item to Alice
print("7. notifications OK")

# 8 block: Dan invited by Alice after blocking -> refused; Bob blocked by
#    Cara -> Bob's item hidden for Cara but Alice's stays
r = c.post("/users/365004/block", headers=A)
assert r.status_code == 200, r.text
r = c.post(f"/stories/collab/{cid}/invite", headers=A,
           json={"user_id": 365004})
assert r.status_code == 400, r.text
r = c.post("/users/365002/block", headers=C)
assert r.status_code == 200, r.text
r = c.get("/stories/collab", headers=C)
cs = [x for x in r.json()["collabs"] if x["id"] == cid]
assert [i["contributor"]["first_name"] for i in cs[0]["stories"]] == ["Alice"]
print("8. block rules OK")

# 9 private owner: new collab invisible to non-follower Dan, visible to invitee
r = c.post("/me/privacy", headers=A, json={"is_private": True})
if r.status_code != 200:  # fall back to direct DB flip
    u = db.get(_m.User, 365001); u.is_private = True; db.commit()
r = c.post("/stories/collab", headers=A,
           json={"title": "Private trip", "invite_ids": [365002]})
assert r.status_code == 200, r.text
cid2 = r.json()["id"]
r = c.get("/stories/collab", headers=D)
assert cid2 not in [x["id"] for x in r.json()["collabs"]]
r = c.get("/stories/collab", headers=B)
assert cid2 in [x["id"] for x in r.json()["collabs"]]
print("9. private owner OK")

# 10 expiry: backdate collab beyond 24h -> gone everywhere, upload 404
from datetime import datetime, timedelta
row = db.get(_m.CollabStory, cid2)
row.created_at = datetime.utcnow() - timedelta(hours=25); db.commit()
r = c.get("/stories/collab", headers=B)
assert cid2 not in [x["id"] for x in r.json()["collabs"]]
r = c.post(f"/stories/collab/{cid2}/upload", headers=A, files={"file": PNG})
assert r.status_code == 404, r.text
print("10. expiry OK")

# 11 delete: non-owner refused, owner deletes whole collab + items
r = c.delete(f"/stories/collab/{cid}", headers=B)
assert r.status_code == 403, r.text
r = c.delete(f"/stories/collab/{cid}", headers=A)
assert r.status_code == 200, r.text
assert db.query(_m.Story).filter_by(collab_id=cid).count() == 0
assert db.get(_m.CollabStory, cid) is None
db.close()
print("11. delete OK")
print("ALL PHASE 365 TESTS PASSED")
