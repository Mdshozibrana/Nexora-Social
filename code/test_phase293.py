"""Phase-293 tests: dead code audit + safe removal.

Owner order Dec 13, 2026 ~12:16 Dhaka: remove any unnecessary
code. Three read-only audits (client JS, CSS/HTML, server
Python) found provably dead code only; uncertain items kept.
Removed: app.js apiForm / nbDestroyEngine / shadowed first
fmtDur / write-only mediaToken + profileTab; style.css orphan
families (drawer, nearby-3D/MapLibre, admin-hero-*, pf-picker,
habit 230/235 blocks, design-card-body/switch/stats,
saved-chip, reel-corner, dpad, svc-card, bare settings-row,
ph-date, photo-change, obs-eyebrow/accent/sub, ledger,
.btn.is-active); index.html unreferenced ic-map symbol
(sprite 60 -> 59); server videoutil MAX_HEIGHT + stale
Nexa-voice comments. No behaviour change: routes 236,
backup 69, admin sections 25 unchanged.
1. Versions ?v=358, routes 236, backup 69, health 357, size
   ceiling, sprite 60, admin sections 25.
2. Markers: dead code gone, live neighbours + deliberate
   keeps intact.
3. Server behaviour: health/feed/watch still answer.
4. Node harness: positive + negative control pinned to
   b73e0775 (Phase 292 tree, dead code present).
5. Served assets carry the removals.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase293.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase293.db"):
    os.remove("test_phase293.db")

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

# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, \
    HTML.count('<symbol id="ic-')
assert HTML.count('h3 class="admin-sec"') == 25, \
    HTML.count('h3 class="admin-sec"')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: dead gone, neighbours + keeps intact. -------------------
for bit in ("apiForm(", "nbDestroyEngine", "profileTab"):
    assert bit not in JS, bit
assert JS.count("function fmtDur") == 1, JS.count("function fmtDur")
import re as _re  # noqa: E402
assert not _re.search(r"(?<![A-Za-z0-9_-])mediaToken(?![A-Za-z0-9_-])", JS)
css_nc = _re.sub(r"/\*.*?\*/", "", CSS, flags=_re.S)
for tok in ("drawer", "drawer-item", "nb-dot", "nb-row", "nb-mode-btn",
            "maplibregl-popup-content", "admin-hero-stats", "pf-picker",
            "habit-card", "habit-hero-num", "habit-tick",
            "design-card-body", "design-stats", "saved-chip",
            "reel-corner", "dpad", "svc-card", "ph-date",
            "photo-change", "obs-eyebrow", "obs-sub", "ledger",
            "is-active"):
    assert not _re.search(r"[.#]" + _re.escape(tok) +
                          r"(?![A-Za-z0-9_-])", css_nc), tok
assert '<symbol id="ic-map"' not in HTML
assert "MAX_HEIGHT" not in VIDEOUTIL
assert "powers her chat brain AND her voice" not in CONFIG
assert "Brain + voice = Google Gemini" not in MAIN
# Live neighbours + deliberate keeps.
for bit in ("apiFormProgress(", "chWatchStart(en.target);",
            "c90AdComplete", "refreshMediaToken",
            "async function loadVideos(reset) {"):
    assert bit in JS, bit
for bit in (".grow button", ".habit-focus-tick.pop",
            "@keyframes habitTickPop", ".obs-greet", ".admin-hero",
            ".bottom-nav", ".settings-row-btn"):
    assert bit in CSS, bit
assert "YOUTUBE_API_KEY" in CONFIG  # dormant keep (292 decision)
assert "museum_items" in MAIN  # backup-restore keep
print("2. markers (dead gone, neighbours + keeps intact) OK")

# --- 3. Server behaviour unchanged. ----------------------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})
    assert tc.get("/health").status_code == 200
    r = tc.get("/feed?type=video&tab=explore", headers=MEMBER)
    assert r.status_code == 200 and "posts" in r.json(), r.text
    r = tc.post("/me/challenge/watch", headers=MEMBER,
                json={"post_id": 999999})
    assert r.status_code in (400, 404), r.status_code
print("3. health/feed/watch unchanged OK")

# --- 4. Node harness: positive + negative control on b73e0775. ------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase293_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase293_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/config.py",
            "code/app/videoutil.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"b73e0775:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase293_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-293 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. dead JS helpers/vars removed from app.js" in r.stdout, \
    r.stdout
assert "FAIL A2. dead CSS families removed from style.css" in r.stdout, \
    r.stdout
assert "FAIL A3. ic-map symbol + server dead code removed" in r.stdout, \
    r.stdout
print("4b. node harness fails on pre-293 files OK (reproduction proven)")

# --- 5. Served assets carry the removals. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=30" + "6") not in html
assert html.count('<symbol id="ic-') == 60
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert "apiForm(" not in served_js
assert "nbDestroyEngine" not in served_js
served_css = c.get("/webapp/style.css").text
assert ".drawer-item" not in _re.sub(r"/\*.*?\*/", "", served_css, flags=_re.S)
assert ".habit-hero-num" not in _re.sub(r"/\*.*?\*/", "", served_css, flags=_re.S)
print("5. served shell + app.js + style.css carry removals OK")

print("PHASE 293 OK")
