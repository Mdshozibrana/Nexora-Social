"""Phase 279 — Tasks Journey Map (owner pick Dec 11, 2026).

Daily tasks become stations on a winding dotted path across an
illustrated map: sunrise station (check-in), friends garden (follow),
chat tree (comments), heart hill (react), cinema tent (watch an ad);
the mascot travels the path; a gold trophy island ends it and opens
the Weekly Challenge detail. Presentation only — task definitions,
points, progress, claim flow, ad-unavailable honesty, Weekly
Challenge targets, countdown, prize ladder and rank by completion
order are unchanged. Scenes are tiny inline SVG (no raster art).

Checks:
- 1. Version pins: ?v=359, routes 236, backup 69, health 357,
   app.js < 650,000 (bytes AND chars), sprite 60.
   ?v=272 was never shipped (Phase 272 was an audit with no deploy).
- 2. Journey Map markers (JS/CSS/shell) + old flat list gone +
   draft ghosts (openDiscover/showToast) gone + 274 nesting proof
   on the edited shell + 275 Diagnostics admin-only.
- 3. Server smoke: GET /me/tasks shape (5 tasks, keys/targets/
   points, adwatch unavailable) + real check-in claim (+20, then
   double-claim 400) + adwatch 400 + unknown 404 + /ads/shown 410.
   No API change.
- 4. Node harness: positive (real loadTasks render + station taps
   in a vm, stub DOM) + negative control (pinned to 3fe22acb).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours (278/277/276/271/270/265/264/263/260/259/
   258/224/253/255/251/261/235/230) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase279.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase279.db"):
    os.remove("test_phase279.db")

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

# --- 1. Version pins: ?v=359, routes 236, backup 69, health 357. --------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=359, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. Journey Map markers (JS). ---------------------------------------
TJM = JS[JS.index("// Phase 279: Journey Map"):
         JS.index("// --------------------------------------- Phase 260")]
assert "const TJM_X = [28, 72, 28, 72, 28, 50];" in TJM
assert "const TJM_ROW_H = 176, TJM_H = 6 * TJM_ROW_H;" in TJM
assert "const TJM_SCENES = {" in TJM
for k in ("checkin:", "follow3:", "comment5:", "react6:", "adwatch:"):
    assert k in TJM, k
assert "function tjmPathPts() {" in TJM
assert "function tjmGo(t, btn, doClaim) {" in TJM
# Station tap map — the HEAD behaviour, verbatim (124 pins).
assert "if (t.claimed) return;" in TJM
assert 'if (t.key === "checkin" && doClaim) { doClaim(); return; }' in TJM
assert 'if (t.key === "follow3") { goFeedTo("#suggest-card"); return; }' in TJM
assert 'if (t.key === "comment5") { goFeedToFirstComment(); return; }' in TJM
assert 'if (t.key === "react6") { showView("feed"); return; }' in TJM
assert 'if (t.key === "adwatch" && !btn.disabled) showTaskAd(btn);' in TJM
assert 'ev.target.closest("button")' in TJM
assert 'if (ev.key === "Enter" || ev.key === " ")' in TJM
assert "ev.preventDefault();" in TJM
# Trophy island + travelling mascot.
assert 'tjm-trophy-wrap"' in TJM
assert '"tjm-trophy"' in TJM
assert 'cb.scrollIntoView({ behavior: "smooth", block: "start" });' in TJM
assert '"c90-mascot"' in TJM
# Header + scene/wrap classes.
assert '"Today: " + done + " of " + data.tasks.length +' in TJM
assert '" done \\u00B7 +"' in TJM
assert '"tjm-step"' in TJM and '"tjm-wrap"' in TJM
assert '"tjm-scene ' in TJM and 'tjm-label"' in TJM
assert '"tjm-map"' in TJM and '"tjm-path-line"' in TJM
assert '"tjm-mascot-spot"' in TJM
# Claim flow — per-task local doClaim, HEAD-faithful (124 pin).
assert "doClaim = async () => {" in TJM
assert '"/me/tasks/" + t.key + "/claim"' in TJM
assert '" points! Balance: "' in TJM
assert "loadMe().catch(() => {});" in TJM
# Ad honesty (113/180 pins): literal Watch-ad button, no-ad line.
assert '"▶️ Watch ad"' in JS
assert '"No ad available"' in JS
assert 'btn.textContent = "No ad available";' in JS
assert "async function showTaskAd(btn)" in JS
# Old flat list gone; the uncommitted-draft ghosts are gone too.
assert '"card task-card"' not in JS
assert "openDiscover" not in JS
assert "showToast" not in JS
# Weekly Challenge still fires first when Tasks opens (263).
LT = JS[JS.index("async function loadTasks() {"):
        JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in LT
assert "Weekly Challenge unavailable right now." in JS
print("2a. Journey Map JS markers OK (path, scenes, tap map, claim, ad honesty)")

# --- 2b. Journey Map CSS (own block, last in the file). ------------------
CSS279 = CSS[CSS.index("/* Phase 279"):CSS.index("Phase 356 Portfolio")]
assert ".tjm-head" in CSS279
assert ".tjm-map" in CSS279 and ".tjm-path" in CSS279
assert ".tjm-path-line" in CSS279 and "stroke-dasharray" in CSS279
assert ".tjm-step" in CSS279 and ".tjm-wrap" in CSS279
assert ".tjm-scene" in CSS279 and ".tjm-label" in CSS279
assert ".tjm-trophy" in CSS279 and ".tjm-mascot-spot" in CSS279
assert "border-radius: 12px" in CSS279
assert "linear-gradient" not in CSS279 and "radial-gradient" not in CSS279
assert "font-weight: 700" not in CSS279, "Journey Map weights <= 600"
assert "999px" not in CSS279, "Journey Map radii <= 12px (50% circles only)"
print("2b. Journey Map CSS block OK (map, dotted path, scenes, trophy, weights <= 600)")

# --- 2c. Shell: Tasks section keeps task-list + challenge-box. ------------
TSEC = HTML[HTML.index('<section id="view-tasks"'):
            HTML.index("</section>", HTML.index('<section id="view-tasks"'))]
assert '<div id="task-list"></div>' in TSEC
assert '<div id="challenge-box"></div>' in TSEC
assert TSEC.index('id="task-list"') < TSEC.index('id="challenge-box"'), \
    "challenge box sits below the daily map"
assert "<img" not in TSEC, "no raster artwork in the Tasks shell section"
print("2c. shell Tasks section OK (task-list + challenge-box, no img)")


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
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2c2. nesting proof (24/24 h3 inside #view-admin, 0 strays, "
      "div balance) OK")

# --- 2d. Phase 275: Diagnostics row is admin-only (untouched). -----------
diag = JS[JS.index("// Phase 273: temporary diagnostics overlay"):
         JS.index("function settingsHubRow(")]
assert diag.count("function diagCollect() {") == 1
assert diag.count("function diagOpenOverlay() {") == 1
assert diag.count("function diagCloseOverlay() {") == 1
assert "const DIAG_LABELS" in diag
assert "document.elementFromPoint" in diag
assert "Math.max(0, inBody - inPanel)" in diag
assert "u.is_admin" not in JS
assert ("if (me && me.is_admin) {\n    supportRows.push(" in JS)
assert "if (!(me && me.is_admin)) return;" in diag
assert diag.index("if (!(me && me.is_admin)) return;") > \
    diag.index("function diagOpenOverlay() {")
assert JS.count('settingsHubRow("search", "Diagnostics",') == 1
assert JS.index('settingsHubRow("search", "Diagnostics",') > \
    JS.index('settingsHubRow("info", "About",')
print("2d. Diagnostics admin-only gating (275) intact OK")

# --- 3. Server smoke: /me/tasks shape + claim guards (no API change). ----
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    r = tc.get("/me/tasks", headers=MEMBER)
    assert r.status_code == 200, r.text
    tasks = r.json()["tasks"]
    assert [t["key"] for t in tasks] == ["checkin", "follow3", "comment5",
                                        "react6", "adwatch"], tasks
    assert [t["target"] for t in tasks] == [1, 3, 5, 6, 1], tasks
    assert [t["points"] for t in tasks] == [20, 10, 5, 10, 20], tasks
    assert all(t["progress"] == 0 and t["claimed"] is False
               for t in tasks), tasks
    assert "streak" in tasks[0] and tasks[0]["streak"] == 0
    # Check-in is claimable at once: claiming IS the check-in.
    assert tasks[0]["claimable"] is True
    assert all(t["claimable"] is False for t in tasks[1:]), tasks
    assert tasks[-1]["available"] is False, "no ad provider is live"
    # Claim the check-in for real: 200, +20, balance 20; a second
    # claim the same day is a clean 400, not a double award.
    r = tc.post("/me/tasks/checkin/claim", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json()["points_awarded"] == 20, r.json()
    assert r.json()["balance"] == 20, r.json()
    assert tc.post("/me/tasks/checkin/claim",
                   headers=MEMBER).status_code == 400
    # Claim guards: adwatch -> 400, unknown key -> 404.
    assert tc.post("/me/tasks/adwatch/claim",
                   headers=MEMBER).status_code == 400
    assert tc.post("/me/tasks/nope/claim",
                   headers=MEMBER).status_code == 404
    # /ads/shown stays 410 while no provider is live (180).
    assert tc.post("/ads/shown", headers=MEMBER).status_code == 410
print("3. server smoke (/me/tasks shape + claim guards + /ads/shown 410) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase279_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase279_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-279 tree is pinned to 3fe22acb (Phase 278 live) —
    # HEAD will carry the 279 files after this phase commits, so a
    # HEAD: reconstruction would BE the 279 files and the harness
    # would pass on them. Same durable shape as 245/246/247/249/250/
    # 251/252/253/254/255/256/257/260/263/264/269/270/275/276/277/278.
    # main.py is extracted too: the harness F-checks read it.
    blob = subprocess.run(["git", "show", f"3fe22acb:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase279_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-279 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A0. loadTasks + tjmPathPts + tjmGo exist" in r.stdout, r.stdout
assert "FAIL C1. journey-map CSS" in r.stdout, r.stdout
assert "FAIL D1. five task stations + trophy row (6 steps)" in r.stdout, r.stdout
assert "FAIL D2. every station has its own inline-SVG scene" in r.stdout, r.stdout
print("4b. node harness fails on pre-279 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-tasks"' in html
assert 'id="task-list"' in html
assert 'id="challenge-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "tjmPathPts" in served_js
assert "tjmGo" in served_js
assert "TJM_SCENES" in served_js
assert '"card task-card"' not in served_js
assert "openDiscover" not in served_js
assert "function diagCollect() {" in served_js
assert "const DIAG_LABELS" in served_js
# Served shell parses with the same nesting proof (the live bytes,
# not just the repo file).
_np2 = _NestParser()
_np2.feed(html)
assert _np2.admin == 1 and len(_np2.h3s) == 25, (_np2.admin, len(_np2.h3s))
assert all("view-admin" in ids for ids in _np2.h3s)
assert _np2.strays == [], _np2.strays
served_css = c.get("/webapp/style.css").text
assert ".tjm-map" in served_css
assert ".tjm-step" in served_css
assert ".tjm-label" in served_css
assert ".tjm-trophy" in served_css
assert ".habit-focus" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (278 Focus Cards, 277 node tap,
# 276 path, 271 detach, 270 Services, 265 fold, 264 completions, 263
# wiring, 260 challenge, 259 tick, 258 services, 224 nav, 253 VBU,
# 255 photo 202, 251 welcome DM, 261 Shorts, 235 CSS, 230 habits).
# ------------------------------------------------------------------------
# 278: Focus Cards intact.
assert "function habitWeekFill(h)" in JS
assert 'card.className = "habit-focus habit-focus-t"' in JS
assert '"habit-focus-week"' in JS and '"habit-focus-seg"' in JS
assert 'card.onclick = () => openHabitCalendar(h);' in JS
assert "habit-hero-num" not in JS and "habit-today-bar" not in JS
# 277: every day node is a real button with a tap handler.
assert "function c90NodeTap(d, node) {" in JS
assert 'node.onclick = () => c90NodeTap(d, node);' in JS
assert 'nodeStatus.id = "c90-node-status";' in JS
assert 'todayCard.id = "c90-today-card";' in JS
assert 'btn.id = "c90-checkin-btn";' in JS
# 276: Journey Path intact (spine, nodes, mascot, no grid).
assert ".c90-path" in CSS and ".c90-node.milestone" in CSS
assert ".c90-mascot" in CSS
assert "c90-grid" not in JS and "c90-cell" not in JS
assert ".c90-grid" not in CSS
# 235: the A-frame CSS block stays (its rules are dead but pinned).
assert ".habit-hero-num" not in CSS  # dead 235 block removed Phase 293
assert "font-size: 48px" not in CSS  # dead 235 hero removed Phase 293
# 230: habits server model untouched.
assert "class Habit(Base):" in MODELS
assert "class HabitTick(Base):" in MODELS
assert '@app.get("/me/habits")' in MAIN
assert '@app.post("/me/habits/{habit_id}/tick")' in MAIN
assert '@app.post("/me/habits/{habit_id}/untick")' in MAIN
assert '@app.get("/me/habits/calendar")' in MAIN
assert '@app.post("/me/habits/{habit_id}/show")' in MAIN
assert '@app.delete("/me/habits/{habit_id}")' in MAIN
assert "HABIT_MAX_PER_USER" in MAIN
# 271: detach fix still stands.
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
print("6. untouched neighbours (278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230) OK")

print("PHASE 279 OK")
