"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase411.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase411.db"):
    os.remove("test_phase411.db")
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
        return ("video", ("/tmp/cs404_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs404file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs404vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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










USER = H(800, "Member", "member408")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=411") == 5
assert JS.count("?v=411") == 19
assert _health_version() == 411
assert len({r.path for r in app.routes}) == 260
assert len(_BACKUP_TABLES) == 74
for go in ("feed","videos","designs","games","tasks","leaderboard","profile"):
    assert f'data-go="{go}"' not in HTML.split('id="glassbar"')[1].split("</aside>")[0], go
assert "gb-tile398" in CSS and "pv-stack398" in JS and "pv-stack398" in CSS
assert "min(216px, 64vw)" in CSS
SB = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB and "gb-tile398" not in SB

GAMES = open(os.path.join(ROOT,"code/webapp/games.js")).read()
assert GAMES.count("registerGame({") == 6
assert 'id: "botixa"' not in GAMES and "botixa:" not in GAMES  # Phase 404 removal
assert ("?v=40" + "1") not in HTML
SB400 = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB400
assert "gb-text399" in SB400 and "gb-name399" in SB400
assert "flex-direction:column" in SB400 and "white-space:nowrap" in SB400
assert 'sec.prepend(_tile); sec.appendChild(_sub)' not in SB400
# Phase 402 safe code upload + smaller sidebar
assert "min(216px, 64vw)" in CSS
ADMINJS=open(os.path.join(ROOT,"code/webapp/admin.js")).read()
assert "code402-box" in ADMINJS and "loadCodeUpload402" in ADMINJS
# non-admin refused
r=c.get("/admin/code-upload",headers=USER);assert r.status_code in (401,403),r.status_code
# admin upload staged, validated, never executed
ADM=H(777,"Admin","admin408")
c.post("/auth",headers=ADM,json={"initData":ADM["X-Init-Data"]})
r=c.post("/admin/code-upload",headers=ADM,files={"file":("hello.py",b"x=1\n","text/x-python")})
assert r.status_code==200,r.text;assert r.json()["status"]=="staged"
uid=r.json()["id"]
r=c.post("/admin/code-upload",headers=ADM,files={"file":("bad.py",b"def (:\n","text/x-python")})
assert r.status_code==400
r=c.post("/admin/code-upload",headers=ADM,files={"file":(".env",b"SECRET=1","text/plain")})
assert r.status_code==400
r=c.get("/admin/code-upload",headers=ADM);assert r.status_code==200 and len(r.json()["uploads"])>=1
r=c.get(f"/admin/code-upload/{uid}",headers=ADM);assert r.status_code==200 and b"x=1" in r.content
r=c.delete(f"/admin/code-upload/{uid}",headers=ADM);assert r.status_code==200
# Phase 403 compact slim pill: collapsed hides every non-head child
for needle in ("Phase 403 compact original slim sidebar pill",
 "#glassbar:not(.open)>:not(.gb-head){display:none!important}",
 "width:48px!important","height:auto!important","max-height:none!important"):
    assert needle in CSS, needle
assert "width:min(216px, 64vw)!important" in CSS  # open panel unchanged
assert ("?v=40"+"2") not in HTML
# Phase 404: BOTIXA removed, other six games untouched
import re as _re
_ids=_re.findall(r'\n  id: "([\w-]+)",',GAMES)
assert _ids==["archery","forest-drive","runner-rush","plane-landing","highway-drive","nexora-hole"],_ids
for _gone in ("nx_botixa_points","botixa-joy","/games/botixa","gltf403"):
    assert _gone not in GAMES and _gone not in JS and _gone not in CSS,_gone
assert not os.path.exists(os.path.join(ROOT,"code/webapp/assets/botixa"))
assert not os.path.exists(os.path.join(ROOT,"code/webapp/vendor/three/gltf403.js"))
r=c.get("/games/botixa/profile",headers=USER);assert r.status_code==404,r.status_code
assert "6 games are built in" in JS
for _n in ("pf404-title","pf404-ring","pf404-avatar","pf404-socials","pf404-bar","P O R T F O L I O"):
    assert _n in JS or _n in CSS,_n
assert "#FFF6E9" in CSS and "#7FC8F8" in CSS and "#0B3C8C" in CSS
GAMES405=open(os.path.join(ROOT,"code/webapp/games.js")).read()
for _n in ("wet405","normalMap","roughnessMap","blob405","nav405","beacon405","streak405","castShadow","receiveShadow"):
    assert _n in GAMES405,_n
# DM react/reply/edit/delete proof markers
JS406=open(os.path.join(ROOT,"code/webapp/app.js")).read()
for _n in ("bubble-dots411","setChatReply","chat-reply-bar","bubble-quote","This message was deleted"):
    assert _n in JS406 or _n in open(os.path.join(ROOT,"code/webapp/index.html")).read(),_n

# Phase 406 functional proof: other user reacts + replies;
# own edit/delete; other cannot edit/delete.
OTHER = H(801, "Other", "other408")
assert c.post("/auth", headers=OTHER, json={"initData": OTHER["X-Init-Data"]}).status_code == 200
r = c.post("/messages/801", headers=USER, json={"text": "hello other"})
assert r.status_code == 200, r.text
mid = r.json()["id"]
r = c.post(f"/dm/messages/{mid}/react", headers=OTHER, json={"emoji": "❤️"})
assert r.status_code == 200 and r.json()["reacted"], r.text
r = c.post("/messages/800", headers=OTHER, json={"text": "replying", "reply_to_id": mid})
assert r.status_code == 200, r.text
rid = r.json()["id"]
r = c.get("/messages/801", headers=USER)
msgs = {m["id"]: m for m in r.json()["messages"]}
assert msgs[mid]["reactions"] == {"❤️": 1}, msgs[mid]
assert msgs[rid]["quote"]["text"] == "hello other", msgs[rid]
r = c.patch(f"/dm/messages/{mid}", headers=OTHER, json={"text": "hacked"})
assert r.status_code == 403, r.text
r = c.patch(f"/dm/messages/{mid}", headers=USER, json={"text": "hello edited"})
assert r.status_code == 200 and r.json()["edited"], r.text
r = c.delete(f"/dm/messages/{mid}", headers=OTHER)
assert r.status_code == 403, r.text
r = c.delete(f"/dm/messages/{mid}", headers=USER)
assert r.status_code == 200 and r.json()["deleted"], r.text
r = c.get("/messages/800", headers=OTHER)
msgs = {m["id"]: m for m in r.json()["messages"]}
assert msgs[mid]["deleted"] and msgs[mid]["text"] == "", msgs[mid]
assert msgs[rid]["quote"]["deleted"], msgs[rid]
print("DM406 react/reply/edit/delete OK")
G407=open(os.path.join(ROOT,"code/webapp/games.js")).read()
for _n in ("win407","cheat407","gear407","blur407","pl-blur407"):
    assert _n in G407 or _n in open(os.path.join(ROOT,"code/webapp/style.css")).read(),_n
G408=open(os.path.join(ROOT,"code/webapp/games.js")).read()
for _n in ("sky408","sunDisc408","env408","fov408","gov408","fps408"):
    assert _n in G408,_n
# Phase 409 sidebar bot logo replaces the N letter
assert '<img class="gb-logo-img409" src="bot-logo.webp"' in HTML
assert '<div class="gb-logo">N<' not in HTML  # negative control
assert "gb-logo-img409" in CSS and "object-fit:cover" in CSS
_logo=os.path.join(ROOT,"code/webapp/bot-logo.webp")
assert os.path.exists(_logo) and os.path.getsize(_logo) < 20000
r=c.get("/webapp/bot-logo.webp"); assert r.status_code==200, r.status_code
assert ("?v=40"+"8") not in HTML
print("ALL PHASE 411 TESTS PASS")
# Phase 410 service-worker cache-bust fix
SW410=open(os.path.join(ROOT,"code/webapp/sw.js")).read()
assert 'const V = "nexora-v411"' in SW410
assert '"app.js?v=411"' in SW410 and '"style.css?v=411"' in SW410
assert "nexora-v400" not in SW410  # negative control: frozen v400 cache gone
assert 'fetch(r, { cache: "no-cache" })' in SW410  # shell network-first
assert 'c.put("index.html", copy)' in SW410  # plain key, not navigate request
assert "c.navigate(c.url)" in SW410  # old shell windows reload on activate
assert "skipWaiting" in SW410 and "clients.claim" in SW410
assert 'register("sw.js?v=411",{updateViaCache:"none"})' in JS
assert "controllerchange" in JS and "hadCtrl410" in JS
assert "sw410" in JS  # diagnostics line
r=c.get("/webapp/sw.js?v=411"); assert r.status_code==200, r.status_code
assert r.headers.get("cache-control")=="no-cache", r.headers.get("cache-control")
assert "nexora-v411" in r.text
r=c.get("/webapp/app.js?v=411"); assert r.status_code==200
assert "immutable" in r.headers.get("cache-control","")  # versioned assets still hard-cache
r=c.get("/webapp/"); assert r.status_code==200 and "?v=411" in r.text
assert r.headers.get("cache-control")=="no-cache"
# Phase 411 DM hold-react + 3-dot menu (owner redesign)
JS411=open(os.path.join(ROOT,"code/webapp/app.js")).read()
CSS411=open(os.path.join(ROOT,"code/webapp/style.css")).read()
for _n in ("bubble-dots411","bubble-menu411","react-picker411",
           "closeBubblePopups411","pointerdown","450",
           "16 + w / 14","Math.min(34","Math.max(20"):
    assert _n in JS411, _n
assert "bubble-actions" not in JS411  # negative: visible pills gone
assert "bubble-actions" not in CSS411
assert 'mkBtn("React"' not in JS411 and 'mkBtn("Reply"' not in JS411
for _n in ('mkItem("Reply"','mkItem("Edit"','mkItem("Delete"'):
    assert _n in JS411, _n
assert ".bubble-dots411{position:absolute;top:4px;right:4px" in CSS411
assert ".react-picker411{position:absolute;bottom:calc(100% + 6px)" in CSS411
print("DM411 hold-react + dots menu OK")
print("ALL PHASE 411 TESTS PASS")

