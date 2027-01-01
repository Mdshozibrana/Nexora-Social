"""Phase-375 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase375.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase375.db"):
    os.remove("test_phase375.db")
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
        return ("video", ("/tmp/cs375_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs375file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs375vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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




ADMIN = H(777, "Admin", "admin375")
USER = H(778, "Member", "member375")
for hdrs in (ADMIN, USER):
    r = c.post("/auth", headers=hdrs, json={"initData": hdrs["X-Init-Data"]})
    assert r.status_code == 200, r.text
assert HTML.count("?v=392") == 5 and ("?v=37" + "4") not in HTML
assert JS.count("?v=392") == 18
assert _health_version() == 392
assert len({r.path for r in app.routes}) == 254
assert HTML.count('h3 class="admin-sec"') == 27
assert "cp-sec-sidebarbuilder" in HTML and "gb-custom375" in HTML
SB=open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
for m in ["loadSidebar375","sb375-group","nx_sb375_open","aria-expanded"]:
    assert m in SB, m
assert "sidebar375.js?v=392" in JS
ADM = open(os.path.join(ROOT,"code/webapp/admin.js")).read()
assert "loadSidebarBuilder375" in ADM
# save grouped + plain, disabled hidden from users
items=[{"name":"My Group Item","group":"Explore","icon":"star","kind":"page","target":"games","order":2,"enabled":True},
 {"name":"Help Site","group":"Explore","icon":"link","kind":"link","target":"https://example.com","order":1,"enabled":True},
 {"name":"Hidden One","group":"","icon":"home","kind":"page","target":"feed","order":3,"enabled":False}]
r=c.post("/admin/sidebar-items",headers=ADMIN,json={"items":items})
assert r.status_code==200, r.text
r=c.get("/sidebar-items",headers=USER); assert r.status_code==200
names=[i["name"] for i in r.json()["items"]]
assert names==["Help Site","My Group Item"], names
# validation: bad link, html name, bad page, non-admin
for bad in [[{"name":"X","icon":"star","kind":"link","target":"http://x.com"}],
            [{"name":"<script>","icon":"star","kind":"page","target":"feed"}],
            [{"name":"X","icon":"star","kind":"page","target":"admin"}],
            [{"name":"X","icon":"nope","kind":"page","target":"feed"}]]:
    r=c.post("/admin/sidebar-items",headers=ADMIN,json={"items":bad})
    assert r.status_code==400, (bad,r.text)
r=c.post("/admin/sidebar-items",headers=USER,json={"items":[]})
assert r.status_code==403, r.text
print("ALL PHASE 375 TESTS PASS")
