"""Phase-310 tests: mascot bigger + reference look + pill off composer.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase310.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase310.db"):
    os.remove("test_phase310.db")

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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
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


ALICE = H(701, "Alice", "alice310")


BOB = H(702, "Bob", "bob310")
CAROL = H(703, "Carol", "carol310")


# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=310") == 5, HTML.count("?v=310")
assert ("?v=30" + "9") not in HTML
assert JS.count("?v=310") == 6, JS.count("?v=310")
assert ("?v=30" + "9") not in JS
assert 'menu_url.rstrip("/") + "/?v=310"' in BOT
assert ("/?v=30" + "9") not in BOT
assert _health_version() == 310, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 236, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert len(JS.encode()) < 680000, len(JS.encode())
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=310, routes 236, backup 69, health 310 OK")

# --- 2. Mascot restore wiring ---------------------------------------------
assert '<script src="games.js' not in HTML
assert '<script src="vendor/three' not in HTML
for marker in ("function ensureThree()",
               'loadVendor("vendor/three/three.min.js?v=310")',
               'loadVendor("games.js?v=310")',
               "await ensureThree();",
               "requestIdleCallback(() => { ensureThree(); }, { timeout: 800 })",
               "idle(() => { ensureGamesAssets(); });",
               'if (typeof THREE === "undefined") return;',
               "canvas.hidden = false;",
               "if (fallback) fallback.hidden = true;",
               "if (!window.WebGLRenderingContext) return showFallback();",
               "whole body head-to-toe", "Original colours", "CapsuleGeometry",
               "body.add(torso)", "scene.add(body)",
               "function gbClampY(y, h)",
               "gbApplyPos(p.side, gbClampY(p.y, window.innerHeight))",
               "const y = gbClampY(d.ny, window.innerHeight);"):
    assert marker in JS, marker
assert 'class="mascot-nexa-img" src="nexa/wave.webp"' in HTML
assert 'id="mascot-fallback" hidden' not in HTML
assert ".mascot-nexa-img" in CSS
assert "#mascot-btn { background: transparent; box-shadow: none;" in CSS
assert "#mascot-fallback { background: transparent;" in CSS
# Phase 310: bigger 88x118 frame (owner overrode same-size).
assert "#mascot-btn { width: 88px; height: 118px;" in CSS
assert "#mascot-canvas { width: 88px; height: 118px; }" in CSS
assert "#mascot-wrap { right: 8px; bottom: 82px; }" in CSS
assert '<canvas id="mascot-canvas" width="176" height="236"' in HTML
for marker in ("renderer.setSize(176, 236, false);",
               "PerspectiveCamera(38, 88 / 118, 0.1, 20)",
               "curly", "rosy cheeks", "scarf tail",
               "right arm raised in a wave", "fluffy blue feet",
               "const lo = Math.min(460, hi);"):
    assert marker in JS, marker
assert "#glassbar:not(.open) .gb-sec," in CSS
assert "#glassbar { top: 68%; }" in CSS
print("2. mascot 88x118 reference look, pill compact+low OK")

# --- 3. Neighbours ---------------------------------------------------------
assert GAMES.count("registerGame({") == 5
assert c.get("/webapp/").status_code == 200
assert c.get("/health").status_code == 200
assert c.get("/webapp/nexa/wave.webp").status_code == 200
print("3. neighbours OK")

# --- 4. Node harness positive + negative control on aedce8ad ---------------
r = subprocess.run(["node", os.path.join(DESIGNS, "phase310_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "PROOF 310 OK" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase310_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"aedce8ad:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase310_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-310:\n" + r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3", "FAIL A4"):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-310 files OK")

# --- 5. Served assets -------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=310") == 5
assert '<script src="games.js' not in html
served_js = c.get("/webapp/app.js").text
assert "ensureThree" in served_js and "gbClampY" in served_js
print("5. served shell + app.js carry Phase 310 OK")
print("PHASE 310 OK")
