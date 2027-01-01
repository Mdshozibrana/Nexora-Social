"""Phase-370 tests: Forest Drive no traffic, roadside people, 320 km/h."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase370.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase370.db"):
    os.remove("test_phase370.db")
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
        return ("video", ("/tmp/cs370_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs370file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs370vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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

ADMIN = H(777, "Admin", "admin370")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text



# 1 version pins
assert HTML.count("?v=394") == 5
assert ("?v=36" + "9") not in HTML
assert JS.count("?v=394") == 18, JS.count("?v=394")
assert 'menu_url.rstrip("/") + "/?v=394"' in BOT
assert _health_version() == 394
assert len({r.path for r in app.routes}) == 254
assert len(_BACKUP_TABLES) == 71
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")

# 2 Forest Drive slice: no other cars, people roadside, 320 cap
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
fd = GAMES[GAMES.index('id: "forest-drive"'):]
fd = fd[:fd.index("Phase 196: Runner Rush")]
for s in ("Phase 370 (owner): NO other cars in Forest Drive",
          "topKmh: 320", "topKmh: 240", "Math.min(320 / 3.6, topU",
          "item.topKmh / 320", "traffic: () => 0",
          "standing and walking by the road",
          "for (let i = 0; i < 28; i++)",
          "forest: 0.75", "village: 1, city: 1, coast: 0.9",
          "fdFx.state().fps < 45 ? 0.5 : 1",
          "Reach 280 km/h today",
          "rw + 2.1"):
    assert s in fd, s
for bad in ("buildTrafficCar", "respawnTraffic", "for (const v of traffic)",
            "Near miss +10", "topKmh: 300", "Math.min(300 / 3.6"):
    assert bad not in fd, bad
print("2. Forest: only player car, roadside people, 320 OK")

# 3 Highway + neighbours unchanged (traffic/near-miss still there)
hw = GAMES[GAMES.index('id: "highway-drive"'):]
for s in ("Near miss +10", "topKmh: 300", "Math.min(300 / 3.6, topU",
          "nx_highway_mission"):
    assert s in hw, s
for gid in ('id: "archery"', 'id: "runner-rush"', 'id: "plane-landing"',
            'id: "nexora-hole"'):
    assert gid in GAMES, gid
print("3. Highway/other games unchanged OK")
print("ALL PHASE 370 TESTS PASS")
