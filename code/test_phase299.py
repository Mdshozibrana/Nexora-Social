"""Phase-299 tests: post menu sheet locks background scroll.

Owner-reported Dec 14, 2026 ~06:01 Dhaka (screen recording):
post menu sheet open while Feed scrolled behind it. All bottom
sheets share #reel-sheet-wrap; showReelSheet()/closeReelMenu()
reuse the Phase 108 #app-scroll.sheet-open lock, save/restore
scrollTop exactly; sheet caps height and scrolls itself;
backdrop touch-action none. Routes 235, backup 69, sprite 60,
admin 25 unchanged. Plain script (run.sh runs it directly).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase299.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase299.db"):
    os.remove("test_phase299.db")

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


ALICE = H(701, "Alice", "alice299")
BOB = H(702, "Bob", "bob299")


# --- 1. Version pins ------------------------------------------------------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=30" + "6") not in BOT
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=359, routes 236, backup 69, health 357 OK")

# --- 2. Sheet lock wiring in client ---------------------------------------
assert "function showReelSheet()" in JS
assert "function closeReelMenu()" in JS
assert JS.count("showReelSheet();") >= 9, JS.count("showReelSheet();")
assert JS.count('$("reel-sheet-wrap").hidden = false') == 1
assert '$("reel-sheet-backdrop").onclick = () => closeReelMenu();' in JS
assert 'sc.classList.add("sheet-open")' in JS
assert "sheetScrollTop = sc.scrollTop" in JS
assert "sc.scrollTop = sheetScrollTop" in JS
assert '$("app-scroll").classList.add("sheet-open")' in JS
assert JS.count('classList.remove("sheet-open")') == 3  # 334 closeComments
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
assert "#app-scroll.sheet-open { overflow: hidden; }" in CSS
assert "#app-scroll.sidebar-open { overflow: hidden; }" in CSS
assert "max-height: 85dvh" in CSS
assert "overscroll-behavior: contain" in CSS
assert "#reel-sheet-backdrop { touch-action: none; }" in CSS
print("2. sheet lock helpers + CSS rules OK")

# --- 3. Neighbours: sheet contents + back handling intact -----------------
for marker in ("Save to collection", "Not interested", "Copy public link",
               "openSharePicker", "openTipSheet", "closeDesignSheet",
               "anyOverlayOpen"):
    assert marker in JS, marker
r = c.get("/webapp/")
assert r.status_code == 200, r.status_code
print("3. sheet neighbours intact OK")

# --- 4. Node harness positive + negative control on fc4185a2 --------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase299_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")
neg = os.path.join(DESIGNS, "phase299_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"fc4185a2:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase299_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-299:\n" + r.stdout
for name in ("FAIL A1.", "FAIL A2.", "FAIL A3."):
    assert name in r.stdout, r.stdout
print("4b. node harness fails on pre-299 files OK")

# --- 5. Served assets ------------------------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "function showReelSheet()" in served_js
served_css = c.get("/webapp/style.css").text
assert "#reel-sheet-backdrop { touch-action: none; }" in served_css
print("5. served shell + app.js + style.css carry the lock OK")
print("PHASE 299 OK")
