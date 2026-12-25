"""Phase-314 tests: audit fixes 3 — legal/copy truthfulness."""
import os, subprocess
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase314.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase314.db"):
    os.remove("test_phase314.db")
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
assert HTML.count("?v=359") == 5
assert ("?v=31" + "2") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359

# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=31" + "3") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 legal truthfulness
for m in ("15 December 2026", "ipapi.co", "heartbeat every 30 seconds",
          "who viewed your profile", "diagnostic note",
          "OpenStreetMap", "Mapillary",
          "Feed photos and official Design posts are not checked",
          "leave the story row after 24 hours",
          "encrypted backup is sent to the admin once a day",
          "Paid features, ticks and challenges",
          "no automatic refund", "no money is promised"):
    assert m in JS, m
for gone in ("Nobody else receives your data", "MapLibre and OpenFreeMap",
             "Stories are deleted after 24 hours",
             "sent to the admin once a week",
             "Every photo or video that would become a public post"):
    assert gone not in JS, gone
print("2. legal truthfulness OK")

# 3 90-Day money gated while ads not live
assert "const adsLive = !!s.ads_live" in JS
assert "check in to keep your streak going" in JS
assert "Finish all 90 and a gift waits at the end" in HTML
assert "Each check-in shows 2" not in HTML
print("3. 90-Day dollar gating OK")

# 4 stale copy gone
for gone in ("classic games", "nexora-9pip", "AdsGram panel",
             "Classic button-phone"):
    assert gone not in HTML, gone
assert "Six games on a quest path" in HTML
for gone in ("In-app upload is not available", "Tap the star on",
             "everything Nexora holds"):
    assert gone not in JS, gone
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
assert "ad task is paused" in MAIN
assert "everything Nexora holds" not in MAIN
assert "and Highway Drive" in USERS
print("4. stale copy OK")

# 5 neighbours + harness + negative control
assert GAMES.count("registerGame({") == 6
assert "mascotInit3D" in JS and "ensureThree" in JS
assert "glassbar" in JS
assert c.get("/health").status_code == 200
assert c.get("/webapp/").status_code == 200
r = subprocess.run(["node", os.path.join(DESIGNS, "phase314_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0 and "DONE failures=0" in r.stdout, r.stdout
neg = os.path.join(DESIGNS, "phase314_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"c456d1f4:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase314_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3", "FAIL A4", "FAIL A5",
             "FAIL A6"):
    assert name in r.stdout, r.stdout
print("5. neighbours + harness + negative control OK")
print("PHASE 314 OK")
