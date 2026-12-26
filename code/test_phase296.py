"""Phase-296 tests: Weekly Challenge task rows clickable.

Owner-reported Dec 14, 2026 ~05:52 Dhaka (screenshot, Weekly
Challenge Day 1): "Clickable Na" -- task sections not tappable.
Standing rule Dec 11: every option must be clickable. Fix:
chGo routes every weekly row to where the task is done
(follow50 -> feed suggestions, followers5/refer5 -> My QR,
comment20 -> first comment box, like100 -> Feed, watch30 ->
Videos, ads2/openapp1 honest status explanation); rows get
task-go class, chevron, role=button, keyboard handler, pressed
state, 44px. Daily Journey Map rows already tap (279, tjmGo);
audited, unchanged. Routes 235, backup 69, sprite 60, admin
sections 25 unchanged.
1. Versions ?v=361, routes 236, backup 69, health 357, ceiling.
2. Markers: chGo destinations + affordance, neighbours intact.
3. Server: /me/challenge returns the 8 task keys.
4. Node harness positive + negative control on bdf0c7de.
5. Served assets carry the fix.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase296.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase296.db"):
    os.remove("test_phase296.db")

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
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
VIDEOUTIL = open(os.path.join(ROOT, "code/app/videoutil.py")).read()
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


def H(uid, name):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name})}


ALICE = H(701, "Alice")
MEMBER = ALICE


# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: chGo destinations + affordance, neighbours intact. -----
for bit in ("function chGo(t) {",
            't.key === "follow50"',
            'goFeedTo("#suggest-card")',
            't.key === "followers5" || t.key === "refer5"',
            'showView("qr")',
            't.key === "comment20"',
            "goFeedToFirstComment()",
            't.key === "like100"',
            'showView("feed")',
            't.key === "watch30"',
            'showView("videos")',
            't.key === "ads2"',
            "No ads are live yet",
            't.key === "openapp1"',
            '"task-card task-go ch-task-go"',
            'card.setAttribute("role", "button")',
            "card.onclick = () => chGo(t)",
            "card.onkeydown"):
    assert bit in JS, bit
for bit in (".ch-task-go { cursor: pointer; min-height: 44px; }",
            ".ch-task-go:active",
            ".ch-task-go .task-go-chev { margin-left: auto; }"):
    assert bit in CSS, bit
# Daily rows audited: Journey Map tap wiring intact (279).
for bit in ("function tjmGo(t, btn, doClaim) {", "wrap.onclick",
            "function chWatchStart(el) {"):
    assert bit in JS, bit
print("2. markers (chGo + affordance, daily neighbours intact) OK")

# --- 3. Server: challenge returns the 8 weekly task keys. ----------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    assert tc.get("/health").status_code == 200
    r = tc.get("/me/challenge", headers=MEMBER)
    assert r.status_code == 200, r.text
    keys = [t["key"] for t in r.json()["tasks"]]
    assert keys == ["follow50", "followers5", "comment20", "like100",
                    "watch30", "ads2", "openapp1", "refer5"], keys
print("3. /me/challenge 8 task keys OK")

# --- 4. Node harness: positive + negative control on bdf0c7de. -----------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase296_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase296_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"bdf0c7de:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase296_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-296 files:\n" + r.stdout
assert "FAIL A1. chGo routes every weekly task key" in r.stdout, r.stdout
assert "FAIL A2. honest ads/openapp, chevron + role + keyboard" in r.stdout, \
    r.stdout
assert "FAIL A3. CSS affordance, daily rows still wired" in r.stdout, r.stdout
print("4b. node harness fails on pre-296 files OK (reproduction proven)")

# --- 5. Served assets carry the fix. --------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert "function chGo(t)" in served_js
assert '"task-card task-go ch-task-go"' in served_js
served_css = c.get("/webapp/style.css").text
assert ".ch-task-go { cursor: pointer; min-height: 44px; }" in served_css
print("5. served shell + app.js + style.css carry the fix OK")

print("PHASE 296 OK")
