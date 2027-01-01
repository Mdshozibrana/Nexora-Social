"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase399.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase399.db"):
    os.remove("test_phase399.db")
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
        return ("video", ("/tmp/cs399_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs399file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs399vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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










USER = H(798, "Member", "member399")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=400") == 5
assert JS.count("?v=400") == 19
assert _health_version() == 400
assert len({r.path for r in app.routes}) == 257
assert len(_BACKUP_TABLES) == 73
for go in ("feed","videos","designs","games","tasks","leaderboard","profile"):
    assert f'data-go="{go}"' not in HTML.split('id="glassbar"')[1].split("</aside>")[0], go
assert "gb-tile398" in CSS and "pv-stack398" in JS and "pv-stack398" in CSS
assert "min(248px, 72vw)" in CSS
SB = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB and "gb-tile398" not in SB

GAMES = open(os.path.join(ROOT,"code/webapp/games.js")).read()
assert GAMES.count("registerGame({") == 7
for needle in ("BOTIXA","botixa","nx_botixa_points","botixaZoneR","botixaWaveCount","botixaPoints","Pistol","Rifle","Shotgun","Sniper","botixa-joy","botixa-fire","keys[\"w\"]","#FFF6E9","#7FC8F8","#0B3C8C"):
    assert needle in GAMES or needle in CSS, needle
assert "botixa:" in GAMES  # quest-path scene station
# negative control: separate points, no main-points award call in BOTIXA slice
slice399 = GAMES.split("Phase 399: BOTIXA")[1].split("(function buildGrid")[0]
assert "nx_botixa_points" in slice399 and "/points" not in slice399 and "award" not in slice399.lower()
assert ("?v=39" + "8") not in HTML
SB399 = open(os.path.join(ROOT,"code/webapp/sidebar375.js")).read()
assert "items hidden" not in SB399
assert "gb-text399" in SB399 and "gb-name399" in SB399
assert "flex-direction:column" in SB399 and "white-space:nowrap" in SB399
assert 'sec.prepend(_tile); sec.appendChild(_sub)' not in SB399
print("ALL PHASE 399 TESTS PASS")
