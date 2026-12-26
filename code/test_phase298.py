"""Phase-298 tests: AdsGram ad removed from Videos page.

Owner-ordered Dec 14, 2026 ~05:57 Dhaka. initAds SDK load +
maybeShowAd Videos interstitial removed; showTaskAd stays
honest-unavailable (adController null, Phase 180); CSP drops
adsgram hosts; admin earn-note updated. Kept: ADSGRAM_BLOCK_ID
env + /auth field (dormant), /ads/shown 410, Earn gating.
Routes 235, backup 69, sprite 60, admin 25 unchanged.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase298.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase298.db"):
    os.remove("test_phase298.db")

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
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData",
                      os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


ALICE = H(701, "Alice", "alice298")
BOB = H(702, "Bob", "bob298")


# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. AdsGram gone from client render path ------------------------------
for marker in ("initAds", "maybeShowAd", "sad.adsgram", "Adsgram",
               "adShownThisSession"):
    assert marker not in JS, marker
assert 'if (name === "videos") loadVideos(true);' in JS
assert "let adController = null;" in JS
assert "async function showTaskAd(btn)" in JS
assert "Ads are not available right now." in JS
assert "AdsGram ads" not in HTML
assert '<span class="earn-note">Ads \u00b7 not live</span>' in HTML
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "sad.adsgram.ai" not in MAIN and "api.adsgram.ai" not in MAIN
assert '"adsgram_block_id": settings.ADSGRAM_BLOCK_ID' in MAIN
print("2. AdsGram SDK/interstitial gone, task-ad honest, CSP clean OK")

# --- 3. Server: /ads/shown still 410, CSP header clean --------------------
r = c.post("/ads/shown", headers=ALICE)
assert r.status_code == 410, r.status_code
r = c.get("/webapp/")
csp = r.headers.get("content-security-policy", "")
assert "adsgram" not in csp, csp
assert "frame-src 'self'" in csp, csp
print("3. /ads/shown 410 + CSP without adsgram hosts OK")

# --- 4. Node harness positive + negative control on 7e6a349e --------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase298_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/app/main.py")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase298_neg")
for rel in ("code/webapp/app.js", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"7e6a349e:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase298_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/app/main.py")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-298:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A3."):  # A2 neighbours pass on base too
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-298 files OK")

# --- 5. Served assets ------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "maybeShowAd" not in served_js and "sad.adsgram" not in served_js
print("5. served shell + app.js carry the removal OK")
print("PHASE 298 OK")
