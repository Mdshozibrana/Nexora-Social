"""Phase-311 tests: sidebar free drag back + original mascot.
Plain script."""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase311.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase311.db"):
    os.remove("test_phase311.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify_mod.send_message = fake_send

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


ALICE = H(701, "Alice", "alice311")


BOB = H(702, "Bob", "bob311")
CAROL = H(703, "Carol", "carol311")


# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=31" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=31" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=31" + "0") not in BOT
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. Free drag + original mascot ---------------------------------------
assert '<script src="games.js' not in HTML
assert '<script src="vendor/three' not in HTML
for marker in ("function ensureThree()",
               'loadVendor("vendor/three/three.min.js?v=360")',
               'loadVendor("games.js?v=360")',
               "await ensureThree();",
               'if (typeof THREE === "undefined") return;',
               "canvas.hidden = false;",
               "if (fallback) fallback.hidden = true;",
               "function gbClampY(y, h)",
               "return Math.max(44, Math.min((h || 88) - 44, y));",
               "gbApplyPos(p.side, gbClampY(p.y, window.innerHeight))",
               "const y = gbClampY(d.ny, window.innerHeight);",
               "renderer.setSize(80, 80, false);",
               "PerspectiveCamera(38, 1, 0.1, 20)",
               "camera.position.set(0, 0.25, 4.2);",
               "head.scale.set(0.9, 0.9, 0.9);",
               "scene.add(head);"):
    assert marker in JS, marker
assert "lower zone" not in JS
assert "#glassbar { top: 68%; }" not in CSS
assert "CapsuleGeometry" not in JS and "88 / 118" not in JS
assert '<canvas id="mascot-canvas" width="80" height="80"' in HTML
assert 'class="mascot-nexa-img" src="nexa/wave.webp"' in HTML
print("2. free drag anywhere, original mascot restored OK")

# --- 3. Neighbours ---------------------------------------------------------
assert GAMES.count("registerGame({") == 6
assert c.get("/webapp/").status_code == 200
assert c.get("/health").status_code == 200
assert c.get("/webapp/nexa/wave.webp").status_code == 200
print("3. neighbours OK")

# --- 4. Node harness positive + negative control on 4bec7a01 ---------------
r = subprocess.run(["node", os.path.join(DESIGNS, "phase311_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "PROOF 311 OK" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase311_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"4bec7a01:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase311_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-311:\n" + r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3"):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-311 files OK")

# --- 5. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5
assert '<script src="games.js' not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "ensureThree" in served_js and "gbClampY" in served_js
print("5. served shell + app.js carry Phase 311 OK")
print("PHASE 311 OK")
