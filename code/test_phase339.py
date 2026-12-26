"""Phase-339 tests: Desktop wide layout."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase339.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase339.db"):
    os.remove("test_phase339.db")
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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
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

ADMIN = H(777, "Admin", "admin339")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=33" + "7") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness (real clicks) + negative control on 338 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase339_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase339_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 desktop wiring: rails markup, CSS breakpoints, JS loader
assert HTML.count('data-nav="nav-') == 7
for bit in ('id="desk-left"', 'id="desk-right"', 'id="desk-search"',
            'id="desk-trend"', 'id="desk-suggest"', 'id="desk-tags"'):
    assert bit in HTML, bit
assert "function loadDeskRails()" in JS
assert "window.innerWidth < 1024" in JS
assert 'api("/suggested-users?limit=5")' in JS
assert 'api("/trending/hashtags")' in JS
assert 'b.onclick = () => $(b.dataset.nav).click()' in JS
assert 'window.addEventListener("resize", loadDeskRails)' in JS
assert "\nloadDeskRails();" in JS
e339 = CSS[CSS.index("Phase 339"):CSS.index("Phase 356 Portfolio")]
eof = CSS[CSS.index("Phase 334"):CSS.index("Phase 356 Portfolio")]
assert ".desk-rail { display: none; }" in e339
assert "@media (min-width: 1024px)" in e339
assert "left: 248px; right: 328px" in e339
assert ".bottom-nav { display: none; }" in e339
assert e339.count("body:has(#nav-") == 7
assert "html[data-theme] .desk-rail" in e339
assert "html[data-theme] .desk-btn" in e339
assert "@media (min-width: 768px)" in e339
assert "linear-gradient" not in eof and "999px" not in eof
print("3. desktop wiring + CSS OK")

# 4 neighbours: banner, mascot, sidebar, sheet, Hole, smooth
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "height: 70%" in CSS and ".cmt-handle" in CSS
assert ".skel-card" in CSS and "heartBurst(likeBtn)" in JS
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
assert 'id: "nexora-hole"' in GAMES
assert GAMES.count("registerGame({") == 6
print("4. neighbours OK")
print("PHASE 339 ALL PASS")
