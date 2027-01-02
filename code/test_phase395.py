"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase395.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase395.db"):
    os.remove("test_phase395.db")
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
        return ("video", ("/tmp/cs395_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs395file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs395vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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







USER = H(795, "Member", "member395")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=404") == 5
assert JS.count("?v=404") == 19
assert _health_version() == 404
assert len({r.path for r in app.routes}) == 259
PACK = open(os.path.join(ROOT, "code/webapp/pack395.js")).read()
assert "nxImg" in PACK and "optRun395" in PACK and "nxPage395" in PACK
assert "data-src" not in PACK and "data-src" not in JS
assert "fetchPriority" in JS and "Load older comments" in JS
assert "cmt-temp395" in JS
assert '"/follow-request" : "/follow"' not in JS
# pagination: followers no dup/skip
for i in range(5):
    u = H(800+i, "Fan"+str(i), "fan395_"+str(i))
    c.post("/auth", headers=u, json={"initData": u["X-Init-Data"]})
    c.post("/users/795/follow", headers=u)
seen=[]
for off in (0,2,4):
    d=c.get(f"/users/795/followers?limit=2&offset={off}",headers=USER).json()
    seen += [x["telegram_id"] for x in d["users"]]
assert len(seen)==len(set(seen))==5, seen
d=c.get("/users/795/followers?limit=2&offset=0",headers=USER).json()
assert d["has_more"] is True and d["next_offset"]==2
# comments cursor
r=c.post("/posts",headers=USER,json={"caption":"p395","category":"General"})
pid=r.json().get("id") or r.json().get("post",{}).get("id")
assert pid, r.text
for i in range(4):
    c.post(f"/posts/{pid}/comments",headers=USER,json={"text":"c"+str(i)})
d=c.get(f"/posts/{pid}/comments?limit=2",headers=USER).json()
assert len(d["comments"])==2 and d["has_more"] and d["next_before"]
d2=c.get(f"/posts/{pid}/comments?limit=2&before_id={d['next_before']}",headers=USER).json()
ids=[x["id"] for x in d["comments"]]+[x["id"] for x in d2["comments"]]
assert len(ids)==len(set(ids))==4, ids
# search/payouts/drafts/design-saved/conversations shapes
for url,key in [("/search?q=Fan&limit=2&offset=0","users"),
                ("/me/payouts?limit=2","requests"),
                ("/drafts?limit=2","drafts"),
                ("/me/design-saved?limit=2","designs"),
                ("/messages?limit=2","conversations")]:
    d=c.get(url,headers=USER).json(); assert key in d and "has_more" in d, (url,d)
# suggested is_private field
d=c.get("/suggested-users",headers=USER).json()
assert all("is_private" in u for u in d["users"])
print("ALL PHASE 395 TESTS PASS")
