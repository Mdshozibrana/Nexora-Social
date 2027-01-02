"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase403.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase403.db"):
    os.remove("test_phase403.db")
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
        return ("video", ("/tmp/cs400_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs400file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs400vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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










USER = H(800, "Member", "member402")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=403") == 5
assert JS.count("?v=403") == 20
assert _health_version() == 403
assert len({r.path for r in app.routes}) == 267
assert len(_BACKUP_TABLES) == 76
for go in ("feed","videos","designs","games","tasks","leaderboard","profile"):
    assert f'data-go="{go}"' not in HTML.split('id="glassbar"')[1].split("</aside>")[0], go
assert "gb-tile398" in CSS and "pv-stack398" in JS and "pv-stack398" in CSS
assert "min(216px, 64vw)" in CSS
SB = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB and "gb-tile398" not in SB

GAMES = open(os.path.join(ROOT,"code/webapp/games.js")).read()
assert GAMES.count("registerGame({") == 7
for needle in ("BOTIXA","botixa","nx_botixa_points","botixaZoneR","botixaWaveCount","botixaPoints","Pistol","Rifle","Shotgun","Sniper","botixa-joy","botixa-fire","keys[\"w\"]","#FFF6E9","#7FC8F8","#0B3C8C"):
    assert needle in GAMES or needle in CSS, needle
assert "botixa:" in GAMES  # quest-path scene station
# negative control: separate points, no main-points award call in BOTIXA slice
slice400 = GAMES.split("Phase 399: BOTIXA")[1].split("(function buildGrid")[0]
assert "nx_botixa_points" in slice400 and "/points" not in slice400 and "award" not in slice400.lower()
assert ("?v=40" + "1") not in HTML
SB400 = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB400
assert "gb-text399" in SB400 and "gb-name399" in SB400
assert "flex-direction:column" in SB400 and "white-space:nowrap" in SB400
assert 'sec.prepend(_tile); sec.appendChild(_sub)' not in SB400
# Phase 400 BOTIXA graphics pack
s400 = GAMES.split("Phase 400: BOTIXA graphics")[1].split("(function buildGrid")[0]
for needle in ("gfx393.sky","gfx393.noise","gfx393.normal","gfx393.rough",
  "normalMap","roughnessMap","envMapIntensity","scene.environment",
  "aoBlob400","castShadow","receiveShadow","PCFSoft","gfx393.grade",
  "botixa-blur400","gfxTier400","prefers-reduced-motion",
  "hdri-sky","soft-shadow","motion-blur","color-grade"):
    assert needle in s400 or needle in CSS, needle
assert "MeshLambertMaterial" not in s400  # PBR standard now
assert "MeshStandardMaterial" in s400
# negative control: other games / points untouched
assert GAMES.count("registerGame({") == 7 and "nx_botixa_points" in s400

# Phase 401 BOTIXA lobby/economy/modes/graphics/UI
s401=GAMES.split("Phase 401: BOTIXA")[1].split("(function buildGrid")[0]
for needle in ("botixa-lobby401","data-mode","duo","squad","allies","armor401",
 "planar401","particles401","Volumetric","Subsurface","Planar Reflection",
 "growing-card401","shrinking-headline401","drawn-underline401","button-to-tick401",
 "gallery-stretch401","soft-shake401","tab-glide401","grey-shapes401",
 "page-slide401","curtain401","text-mask401","botixa-marquee401","botixa-sideways401","sticky-stack401","tilt-card401","film-grain401","colour-shift401","cursor-label401","/games/botixa/profile","match/start","match/finish"):
    assert needle in s401 or needle in CSS, needle
assert "bot-teams" in open(os.path.join(ROOT,"code/app/main.py")).read()
r=c.get("/games/botixa/profile",headers=USER);assert r.status_code==200,r.text
d=r.json();assert d["gold"]==200 and d["level"]==1 and d["multiplayer"]=="bot-teams"
r=c.post("/games/botixa/daily",headers=USER);assert r.status_code==200 and r.json()["gold"]==250
r=c.post("/games/botixa/daily",headers=USER);assert r.status_code==409
r=c.post("/games/botixa/shop/buy",headers=USER,json={"skin":"gold"});assert r.status_code==400
r=c.post("/games/botixa/match/start",headers=USER,json={"mode":"squad"})
assert r.status_code==200 and r.json()["allies"]==3
tok=r.json()["token"]
r=c.post("/games/botixa/match/finish",headers=USER,json={"token":tok,"kills":5,"wave":2,"won":False,"seconds":60})
assert r.status_code==400  # too short: server anti-fake
r=c.get("/games/botixa/leaderboard",headers=USER);assert r.status_code==200
# negative: other games untouched count
assert GAMES.count("registerGame({")==7

# Phase 402 safe code upload + smaller sidebar
assert "min(216px, 64vw)" in CSS
ADMINJS=open(os.path.join(ROOT,"code/webapp/admin.js")).read()
assert "code402-box" in ADMINJS and "loadCodeUpload402" in ADMINJS
# non-admin refused
r=c.get("/admin/code-upload",headers=USER);assert r.status_code in (401,403),r.status_code
# admin upload staged, validated, never executed
ADM=H(777,"Admin","admin402")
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
# Phase 403 BOTIXA visual rebuild (owner rejected washed-out look)
for needle in ("visual403","sky403","house403","tree403","crate403","gun403",
 "botixa-map403","botixa-hpbar403","toneMappingExposure = 0.92",
 "#4E9A45","camD = 8.8"):
    assert needle in GAMES or needle in CSS, needle
assert "0xF3E3C2" not in GAMES.split("Phase 399: BOTIXA")[1].split("(function buildGrid")[0]
for needle in ("attachRig403","loadRig403","setAnim403","knight","rogue",
 "botixa-compass403","botixa-feed403","beam403","flash403","terrain403"):
    assert needle in GAMES or needle in CSS, needle
import os as _os
for f in ("knight.glb","rogue.glb","LICENSE-KayKit.txt","CREDITS.md"):
    assert _os.path.getsize(_os.path.join(ROOT,"code/webapp/assets/botixa",f))>100, f
assert _os.path.getsize(_os.path.join(ROOT,"code/webapp/vendor/three/gltf403.js"))>50000
print("ALL PHASE 403 TESTS PASS")
