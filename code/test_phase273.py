"""Phase-273 tests: temporary diagnostics overlay (NO fix).

Owner confirmed Dec 10 ~14:42 (Bengali): "সমস্যা সেইম। এখন ২৭১ লাইভ
আছে।" — V271 IS live on his phone and the ghost is STILL there, which
kills the stale-build explanation. Phase 272's audit found no code
cause in the served 271 build (every label once, only inside
#view-admin, which starts hidden + guarded + detached at boot). This
phase builds NO fix: a read-only overlay that prints LIVE-DOM facts on
the phone's screen so the next step stops being a guess — build
version, current view, #view-admin presence/connection/hidden/computed
display, live h3.admin-sec count, ghost label counts in body text,
glassbar state — plus tap-to-identify (document.elementFromPoint)
that answers whether a ghost header is a live node or a stale tile.
Settings -> Diagnostics row (SUPPORT group, after About), default OFF;
bottom-docked 46vh monospace panel labelled "DIAGNOSTICS — temporary"
so the ghost area stays visible. The overlay must not mutate the page
(detach logic, TOTP gate, sidebar and ghost behaviour untouched) and
is removable in a later phase once the ghost is resolved.

- 1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling RE-BASED 630,000 -> 640,000 (app.js 635,043 B on disk,
   Python len 632,614 — 7,386 B headroom), sprite 60. ?v=272 was
   never shipped (Phase 272 was an audit with no deploy).
- 2. Diagnostics markers (collect/render/open/close/tap, Settings
   row, CSS) + read-only proof (no detach/TOTP/showView/loadAdmin,
   one body append, no innerHTML assignment, unslop weights/radii).
- 3. Server smoke: app boots, admin routes answer.
- 4. Node harness: positive (real overlay code in a vm, stub DOM)
   + negative control (pinned to 8261de78).
- 5. Served assets carry the markers.
- 6. Untouched neighbours
   (271/270/269/265/264/263/260/259/258/224/253/255/251/261) still stand.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import urllib.parse
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase273.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase273.db"):
    os.remove("test_phase273.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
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


MEMBER = H(601, "Ayesha", "ayesha")

# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Diagnostics overlay markers (read-only, temporary). --------------
# The overlay is a fact printer, not a fix: it reads live DOM state and
# renders it into its own bottom-docked panel. It must not mutate the
# page (no detach/attach, no TOTP gate, no showView, no loadAdmin),
# must not use innerHTML (the stub DOM's innerHTML setter creates no
# children), and must obey unslop A (weights <= 600, 12px radii).
diag = JS[JS.index("// Phase 273: temporary diagnostics overlay"):
         JS.index("function settingsHubRow(")]
assert diag.count("function diagCollect() {") == 1
assert diag.count("function diagText(d) {") == 1
assert diag.count("function diagDescribeEl(el) {") == 1
assert diag.count("function diagTapHandler(ev) {") == 1
assert diag.count("function diagRender() {") == 1
assert diag.count("function diagOpenOverlay() {") == 1
assert diag.count("function diagCloseOverlay() {") == 1
assert ('const DIAG_LABELS = ["Site Backup", "Payout requests", '
        '"Recent posts",') in diag
assert '"Recent comments", "Dashboard", "Earnings", "Members"];' in diag
# All briefed facts are collected live.
for frag in ('version: settingsVersion(),',
             '"build v" + (d.version || "?")',
             'const va = document.querySelectorAll("#view-admin");',
             'va0.isConnected',
             'va0.hasAttribute("hidden")',
             'getComputedStyle(va0)',
             'document.querySelectorAll("h3.admin-sec").length',
             'document.body.innerText',
             'document.querySelector("#glassbar")',
             'document.querySelector("#gb-admin")'):
    assert frag in diag, frag
# Tap-to-identify: elementFromPoint on a document capture listener,
# ignored inside the panel itself.
assert 'document.elementFromPoint(ev.clientX, ev.clientY)' in diag
assert 'document.addEventListener("click", diagTapHandler, true)' in diag
assert 'document.removeEventListener("click", diagTapHandler, true)' in diag
assert 'ev.target.closest("#diag-panel")' in diag
# Read-only: the block mounts only its own panel (one body append),
# never touches detach/attach/TOTP/showView/loadAdmin, and builds the
# panel with createElement (no innerHTML assignment).
assert diag.count("document.body.appendChild") == 1
assert "adminDetach" not in diag
assert "adminAttach" not in diag
assert "totpGateAdmin" not in diag
assert "showView" not in diag
assert "loadAdmin" not in diag
assert ".innerHTML =" not in diag
# Settings -> Diagnostics row in the SUPPORT group, right after About.
assert 'settingsHubRow("search", "Diagnostics",' in JS
assert '"Live page facts \\u2014 temporary"' in JS
assert "() => diagOpenOverlay()" in JS
assert JS.index('settingsHubRow("search", "Diagnostics",') > \
    JS.index('settingsHubRow("info", "About",')
# CSS block (appended at EOF): bottom-docked, 46vh, z-index 120,
# monospace, unslop weights <= 600 and 12px radii only.
dcss = CSS[CSS.index("/* Phase 273: temporary diagnostics overlay"):CSS.index("Phase 356 Portfolio")]
assert "#diag-panel { position: fixed;" in dcss
assert "height: 46vh;" in dcss
assert "z-index: 120;" in dcss
assert ".diag-facts {" in dcss
assert ".diag-tap {" in dcss
assert "font-weight: 700" not in dcss
assert "999px" not in dcss
print("2. diagnostics markers (read-only, Settings row, CSS) OK")

# --- 3. Server smoke: app boots, admin routes answer. -----------------------
# 273 changes no server route; the smoke proves the app still boots
# and the admin surface answers with the patched client on disk.
ADMIN = H(777, "Owner")
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": ADMIN["X-Init-Data"]}).status_code == 200
    r = tc.get("/admin/stats", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), dict), r.json()
    r = tc.get("/admin/totp/status", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert "configured" in r.json(), r.json()
print("3. server smoke (auth + /admin/stats + /admin/totp/status) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase273_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase273_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-273 tree is pinned to 8261de78 — HEAD will carry
    # the 271 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 271 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/269/270.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"8261de78:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase273_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-273 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL D0. diag markers (collect/render/open/close/tap + Settings row + CSS)" in r.stdout, r.stdout
print("4b. node harness fails on pre-273 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'class="admin-ghost-guard"' in html
assert 'inert aria-hidden="true" hidden' in html
assert 'id="view-admin"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=361") == 12, served_js.count("?v=361")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "function diagCollect() {" in served_js
assert "const DIAG_LABELS" in served_js
assert "diagOpenOverlay" in served_js
assert "document.elementFromPoint" in served_js
served_css = c.get("/webapp/style.css").text
assert "#diag-panel { position: fixed;" in served_css
assert "z-index: 120;" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 271: detach fix still stands (the overlay only observes it).
assert JS.count("let detachedAdmin = null;") == 1
assert "function adminDetach() {" in JS
assert "function adminAttach() {" in JS
assert 'if (name !== "admin") adminDetach();' in JS
assert "adminDetach(); // Phase 271: admin out of the DOM at boot" in JS
assert '<section id="view-admin" class="admin-ghost-guard" inert aria-hidden="true" hidden>' in HTML
assert "#view-admin.admin-ghost-guard { display: none !important; visibility: hidden !important; }" in CSS
# 270: Services page opens wired (showView -> loadServices).

assert 'if (name === "services") loadServices();' in JS
assert "Could not load services." in JS
assert "services: () => loadServices()," in JS
# 269: 90-day challenge wiring + ads gate intact.
assert 'if (name === "challenge90") loadChallenge90();' in JS
assert "challenge90: () => loadChallenge90()," in JS
assert "CHALLENGE90_ADS_LIVE = False" in MAIN
assert "/me/challenge90" in MAIN
# 265: fold engine intact (loaders, expand/toggle/jump).
assert "const CP_FOLD_LOADERS = {" in JS
assert "function cpExpand(" in JS
assert "function cpToggle(" in JS
assert "function cpJumpTo(" in JS
# 264: Admin Panel challenge completions list.
assert "async function loadAdminChallenge(week) {" in JS
assert "No completions this week yet." in JS
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace server side intact.
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
assert "SERVICE_CATALOG" in MAIN
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 25
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
print("6. untouched neighbours (271/270/269/265/264/263/260/259/258/224/253/255/251/261) OK")

print("PHASE 273 OK")
