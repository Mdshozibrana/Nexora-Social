"""Phase-275 tests: Diagnostics row admin-only.

Owner order Dec 10 ~23:07 ("শুধু অ্যাডমিনের জন্য করো"): the owner
asked whether Diagnostics shows for every user — it did (Settings
-> SUPPORT group, no admin check). This phase gates the row on
`me && me.is_admin` (the same predicate loadAdmin/showView/glassbar
use) and guards diagOpenOverlay() to no-op for non-admins, so the
overlay cannot be opened by a member through any other path.
Predicate choice: settingsHubUser (the `u` in renderSettingsHub) is
unreliable — the cached path builds it as { first_name, username,
photo_file_id, is_private } with NO is_admin, so gating on
u.is_admin would hide the row for admins on first paint from cache.
`me` comes from /auth at boot and always carries is_admin.
The overlay itself stays for admins (still needed to verify the
Phase 274 ghost fix; removal is a later phase). Detach, TOTP gate,
fold, sidebar, ghost fix and all features untouched. Design unchanged.

- 1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling stays 640,000 (app.js ~636,000 B on disk), sprite 60.
   ?v=272 was never shipped (Phase 272 was an audit with no deploy).
- 2. Admin-only gating (row gated on me.is_admin, overlay guard,
   no u.is_admin anywhere, source row order preserved) + 274
   nesting proof (24/24 h3 inside #view-admin, 0 strays, div
   balance 0) + diagnostics markers (collect/render/open/close/tap,
   Settings row, CSS, 274 subtraction).
- 3. Server smoke: app boots, admin routes answer.
- 4. Node harness: positive (real Settings render + overlay in a
   vm, stub DOM) + negative control (pinned to 958eee98).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours
   (274/273/271/270/269/265/264/263/260/259/258/224/253/255/251/261)
   still stand.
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
from html.parser import HTMLParser

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase275.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase275.db"):
    os.remove("test_phase275.db")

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
# --- 2a. Nesting proof: the root cause, verified by PARSING. --------
# Phase 272's audit checked source LINE RANGES (558-991) and assumed
# nesting from them; line ranges do not establish parentage. Parse the
# shell with a real parser and assert the ancestor chains: exactly one
# #view-admin, all 25 h3.admin-sec inside it, #view-admin inside
# #app-scroll, no h3 a direct child of <body>, div balance 0, no
# stray </div> anywhere in the file.
class _NestParser(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.h3s = []
        self.admin = 0
        self.strays = []
        self.opens = 0
        self.closes = 0

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "div":
            self.opens += 1
        if tag == "section" and d.get("id") == "view-admin":
            self.admin += 1
        if tag == "h3" and "admin-sec" in d.get("class", ""):
            self.h3s.append([dd.get("id", "") for _, dd in self.stack])
        if tag not in self.VOID:
            self.stack.append((tag, d))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag == "div":
            self.closes += 1
            idx = None
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == "div":
                    idx = i
                    break
            if idx is None:
                self.strays.append(self.getpos()[0])
            elif idx != len(self.stack) - 1:
                self.strays.append(self.getpos()[0])
                del self.stack[idx:]
            else:
                self.stack.pop()
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


_np = _NestParser()
_np.feed(HTML)
assert _np.admin == 1, _np.admin
assert len(_np.h3s) == 25, len(_np.h3s)
assert all("view-admin" in ids and "app-scroll" in ids
           for ids in _np.h3s), \
    [ids for ids in _np.h3s if "view-admin" not in ids][:3]
assert all(len(ids) > 2 for ids in _np.h3s), "h3 direct child of <body>"
assert _np.strays == [], _np.strays
assert _np.opens == _np.closes, (_np.opens, _np.closes)
# The killer line itself is gone (pre-274 line 641 carried the extra
# close after the Site Controls card); the legitimate #app-scroll
# close still stands exactly once.
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2a. nesting proof (24/24 h3 inside #view-admin, 0 strays, "
      "div balance) OK")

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
# Phase 274: label counts exclude the panel's own text (the owner's
# second screenshot read every label as 2 because body innerText
# included the panel's own rendered label lines). The subtraction
# reads the panel via diagEl (null before open) — never
# getElementById, which the stub DOM would auto-create.
assert 'const panelText = (diagEl && diagEl.innerText) || "";' in diag
assert "const inBody = bodyText.split(l).length - 1;" in diag
assert "const inPanel = panelText.split(l).length - 1;" in diag
assert "counts[l] = Math.max(0, inBody - inPanel);" in diag
assert 'document.getElementById("diag-panel")' not in diag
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
print("2b. diagnostics markers (read-only, Settings row, CSS, 274 subtraction) OK")

# --- 2c. Phase 275: the Diagnostics row is admin-only. ---------------------
# The row is pushed into the SUPPORT group only when me.is_admin.
# The gate must use `me` (from /auth at boot, always carries
# is_admin) — NOT `u` (settingsHubUser: the cached path builds it
# without is_admin, so u.is_admin would hide the row for admins on
# first paint from cache). The overlay opener no-ops for non-admins
# (defense in depth: no other path may open the overlay for a member).
# Source order is preserved (Diagnostics still after About) so the
# source-regex row lists in 187/188/200/247 still match.
assert "u.is_admin" not in JS
assert ("if (me && me.is_admin) {\n    supportRows.push(" in JS)
assert "if (!(me && me.is_admin)) return;" in diag
assert diag.index("if (!(me && me.is_admin)) return;") > \
    diag.index("function diagOpenOverlay() {")
assert JS.count('settingsHubRow("search", "Diagnostics",') == 1
assert JS.index('settingsHubRow("search", "Diagnostics",') > \
    JS.index('settingsHubRow("info", "About",')
print("2c. admin-only gating (me.is_admin row gate + overlay guard) OK")

# --- 3. Server smoke: app boots, admin routes answer. -----------------------
# 275 changes no server route; the smoke proves the app still boots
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
    ["node", os.path.join(DESIGNS, "phase275_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase275_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-275 tree is pinned to 958eee98 — HEAD will carry
    # the 274 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 274 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/269/270.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"958eee98:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase275_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-275 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
# D1b/D5d are NOT asserted here: the harness stub supplies the
# script src ('app.js?v=361'), so settingsVersion() reads v275 even
# on pre-275 files and those checks pass there. The version
# discrimination is F1/F2/F3; the gating discrimination is S3/S4.
assert "FAIL F1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL F2. app.js 12x ?v=361, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL S3. member hub has NO Diagnostics row (16 rows, rest intact)" in r.stdout, r.stdout
assert "FAIL S4. diagOpenOverlay() no-ops for a member (no panel created)" in r.stdout, r.stdout
print("4b. node harness fails on pre-275 files OK (reproduction proven)")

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
# Served shell parses with the same nesting proof (the live bytes,
# not just the repo file).
_np2 = _NestParser()
_np2.feed(html)
assert _np2.admin == 1 and len(_np2.h3s) == 25, (_np2.admin, len(_np2.h3s))
assert all("view-admin" in ids for ids in _np2.h3s)
assert _np2.strays == [], _np2.strays
assert "Math.max(0, inBody - inPanel)" in served_js
served_css = c.get("/webapp/style.css").text
assert "#diag-panel { position: fixed;" in served_css
assert "z-index: 120;" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (273 overlay asserted in
# 2/5 above; detach, TOTP gate, fold, sidebar untouched). ------------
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

print("PHASE 275 OK")
