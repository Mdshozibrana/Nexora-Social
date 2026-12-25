"""Phase-322 tests: blended admin cards + slim sidebar."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase322.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase322.db"):
    os.remove("test_phase322.db")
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


A = H(1602, "Aurora322", "auroraa322")
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.status_code == 200, r.text
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()

# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=32" + "0") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 Aurora 3-part wiring: page-open build before TOTP gate,
#    fold loaders + inline TOTP preserved
assert "function auroraAdmin()" in JS
assert "function auroraAdminTheme()" in JS
assert JS.index("auroraAdmin(); // Phase 321") < \
    JS.index("if (await totpGateAdmin()) return;")
assert "if (name === \"admin\") loadAdmin();" in JS
for marker in ("CP_FOLD_LOADERS", "cpExpand", "cpToggle",
               "totpInline", "wireCpFold", "loadDashboard"):
    assert marker in JS, marker
blk = CSS[CSS.index("Phase 321"):CSS.index("Phase 356 Portfolio")]
for marker in ('[data-aur="navy"]', '[data-aur="wine"]',
               "#2A4861", "#E8E4DC", "#477A61", "#7D3E4C",
               "border-radius: 0 0 12px 48px",
               "grid-template-columns: repeat(2, 1fr)",
               "html[data-theme] #view-admin.aurora-admin .aur-search"):
    assert marker in blk, marker
assert "gradient" not in blk
print("2. aurora wiring OK")

# 3 proof harness (layout/search/theme/contrast), negative
#    control on base 7da38d2d must fail
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase322_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase322_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

blk322 = CSS[CSS.index("Phase 322"):CSS.index("Phase 356 Portfolio")]
assert "#FFFFFF" not in blk322 and "aur-sub" in JS
assert "#glassbar:not(.open) { width: 52px; padding: 8px 6px;" in blk322
print("3b. blended cards + slim sidebar OK")

# 4 neighbours untouched markers
for marker in ("mascotInit3D", "glassbar", "openGamesLazy",
               "function themeCard()", "loadFeed",
               "loadChallenge90"):
    assert marker in JS, marker
r = c.get("/health")
assert r.status_code == 200 and _health_version() == 359
print("4. neighbours OK")
print("PHASE 322 OK")
