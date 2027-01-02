"""Phase-363 tests: Games graphics pack."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase363.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase363.db"):
    os.remove("test_phase363.db")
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
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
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

ADMIN = H(777, "Admin", "admin363")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=407") == 5
assert ("?v=36" + "2") not in HTML
assert JS.count("?v=407") == 19, JS.count("?v=407")
assert 'menu_url.rstrip("/") + "/?v=407"' in BOT
assert _health_version() == 407
assert len({r.path for r in app.routes}) == 260
assert len(_BACKUP_TABLES) == 74
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")
# 2 GFX363 markers, both games wired, honest limits
for s in ("GFX363-BEGIN", "GFX363-END", "function gfx363MakeFx(opts)",
          "function gfx363Tier(fps, cur)", "InstancedMesh",
          "gfx363AsphaltTex", "gfx363WallTex", "gfx363WindowsTex",
          "PMREMGenerator", "const fdFx = gfx363MakeFx",
          "const hwFx = gfx363MakeFx", "fdFx.frame(rawMs)",
          "hwFx.frame(rawMs)", "fdFx.dispose()", "hwFx.dispose()",
          "Chaikin corner-cutting", "curved canopy sheet",
          "Honest browser limits", "no HDRI file", "(fake bloom)"):
    assert s in GAMES, s
assert ".gfx363-blur" in CSS
assert "pointer-events:none" in CSS
# gameplay/wallets untouched: separate keys still present
for s in ("nx_forestdrive_garage", "nx_highway_garage",
          "nx_forestdrive_bestdist", "nx_highway_bestdist"):
    assert s in GAMES, s
hw = GAMES[GAMES.index('id: "highway-drive"'):]
assert "nx_forestdrive_garage" not in hw
assert GAMES.count("registerGame({") == 6
print("2. GFX363 wiring + wallets separate OK")
# 3 node harness: governor thresholds + negative controls,
# items 7/8/10 auto-off, fx rig drop/recover/dispose
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase363_proof.js"),
     os.path.join(ROOT, "code/webapp/games.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
print(r.stdout.strip())
assert r.returncode == 0, r.stderr or r.stdout
assert "DONE failures=0" in r.stdout
print("3. node harness governor/fx OK")
# 4 shell serves
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("PHASE363 PASS")
