"""Phase-313 tests: audit fixes 2 — loader/race breakage.
Vendor failure eviction, games Retry reachable, Nearby race
guard, feed tab-switch sequence guard. Plain script."""
import os, subprocess
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase313.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase313.db"):
    os.remove("test_phase313.db")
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
c = TestClient(app)

# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=31" + "2") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 vendor loader eviction (audit 11)
assert JS.count("delete _vendorPromises[") == 2
assert "s.onerror = () => { delete _vendorPromises[src];" in JS
assert "l.onerror = () => { delete _vendorPromises[href];" in JS
assert "if (document.head) _vendorPromises[src] = p;" in JS
print("2. vendor failure eviction OK")

# 3 games Retry reachable (audit 10)
assert 'grid.querySelector(".game-card")' in JS
assert "Games could not load." in JS and "rb.onclick = openGamesLazy" in JS
assert "!grid.children.length" not in JS.split(
    "async function openGamesLazy")[1].split("let tab")[0]
print("3. games loading hint/retry OK")

# 4 Nearby race guard (audit 12)
assert "let nbGen = 0" in JS
assert "const gen = ++nbGen" in JS
assert 'gen === nbGen && currentView === "nearby"' in JS
assert "nbGen++;  // Phase 313" in JS
assert JS.count('currentView !== "nearby"') >= 2
assert 'if (name === "nearby") openNearby();' in JS
assert 'if (name !== "nearby") stopNearby();' in JS
print("4. Nearby race guard OK")

# 5 feed sequence guard
assert "let feedSeq = 0" in JS
assert "const seq = ++feedSeq" in JS
assert "const myTab = tab" in JS
assert "if (seq !== feedSeq) return;" in JS
assert "if (seq === feedSeq) setStatus" in JS
print("5. feed tab-switch sequence guard OK")

# 6 neighbours + harness + negative control
assert GAMES.count("registerGame({") == 6
assert "mascotInit3D" in JS and "ensureThree" in JS
assert "glassbar" in JS
assert JS.count("X-Pin-Token") >= 4
assert c.get("/health").status_code == 200
assert c.get("/webapp/").status_code == 200
r = subprocess.run(["node", os.path.join(DESIGNS, "phase313_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0 and "PROOF 313 OK" in r.stdout, r.stdout
neg = os.path.join(DESIGNS, "phase313_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"1ed8bff0:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase313_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3", "FAIL A4", "FAIL A5"):
    assert name in r.stdout, r.stdout
print("6. neighbours + harness + negative control OK")
print("PHASE 313 OK")
