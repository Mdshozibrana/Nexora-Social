"""Phase-320 tests: theme rebalance + feature check.
Palettes midway pre-318/318, contrast kept, features wired."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase320.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase320.db"):
    os.remove("test_phase320.db")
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
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)
def make_init_data(user):
    params = {"auth_date": str(int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


A = H(1601, "AuroraA", "auroraa320")
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=31" + "8") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 palettes present, 35 total, reference colours, no branding
import re
block = JS[JS.index("const THEME_PALETTES"):JS.index("];", JS.index("const THEME_PALETTES"))]
ids = re.findall(r'id: "([a-z0-9-]+)"', block)
assert len(ids) == 35 and len(set(ids)) == 35, ids
assert ids[-2:] == ["aurora-navy", "aurora-wine"], ids[-2:]
for hexv in ("#2A4861", "#6E7E74", "#7D3E4C", "#7C7C7C"):
    assert hexv in block, hexv
assert "Aurora Navy" in JS and "Aurora Wine" in JS
assert "Quietly moving" not in JS and "LOCKSCREEN" not in JS
assert "35 shades" in JS and "33 shades" not in JS
for harsh in ("#16324A", "#6E2B3A", "#050505", "#89E900"):
    assert harsh not in block, harsh
assert "Phase 320: rebalanced" in JS
print("2. palettes OK")

# 3 proof harness (contrast + wiring), negative control on base
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase320_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase320_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 pick persists server-side per account
r = c.post("/me/theme", headers=A, json={"picks": {
    "bg": "aurora-navy", "card": "aurora-navy",
    "accent": "aurora-navy"}})
assert r.status_code == 200, r.text
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.json()["theme"]["bg"] == "aurora-navy", r.text
r = c.post("/me/theme", headers=A, json={"picks": {
    "bg": "aurora-wine", "card": "aurora-wine",
    "accent": "aurora-wine"}})
assert r.status_code == 200, r.text
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.json()["theme"]["accent"] == "aurora-wine", r.text
print("4. persistence OK")

# 5 neighbours: mascot/sidebar/games/default theme intact
for marker in ("mascotInit3D", "glassbar", "openGamesLazy",
               "delete root.dataset.theme", "function themeCard()"):
    assert marker in JS, marker
print("5. neighbours OK")

# 6 feature wiring markers (320 full check)
for marker in ("loadFeed", "loadChallenge90", "totpInline",
               "function themeCard()", "openGamesLazy"):
    assert marker in JS, marker
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "sha256-gM5oIuKR4R5qSSS7romZb8+A83fAeJAKNCvT+TI0+xg=" in MAIN
assert "microphone=(self), geolocation=(self)" in MAIN
for marker in ("rb.onclick = openGamesLazy",
               "priorHidden", "Designs could not load",
               '$("feed-list").children.length) loadFeed(true)'):
    assert marker in JS, marker
assert 'onclick="openGamesLazy()"' not in JS
r = c.get("/health")
assert r.status_code == 200, r.text
print("6. feature wiring OK")
print("PHASE 320 OK")
