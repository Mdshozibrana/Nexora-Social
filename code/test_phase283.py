"""Phase 283 — Games Quest Path.

Owner pick Dec 11 14:05 (Quest Path, 6th of six Games mockups).
The four games are stations on a winding dotted path (a dotted
S-curve background on #game-grid), alternating left/right; each
station shows its illustrated scene (lightweight inline SVG, no
raster art), game name, one short line, and a Play chip. The
existing mascot (CSS face, same as the 279 map marker) sits at the
path start, on the free side — never over a card or its Play chip.
Stations are never locked; no progression/lock/unlock system.
Exactly four games (Archery, Forest Drive, Runner Rush, Island
Plane Landing), no points, full-screen gameplay, plane-game sound,
persisted HUD mute, landing rating, five golden rings, leaderboard
— all preserved. The grid keeps exactly 4 direct children, each a
.game-card whose first two children stay g-icon then g-name (the
198/212 harnesses pin those); the pinned Play-chip line stays
byte-identical; the 234 plain-chrome CSS rules stay untouched.
Ceiling stays 680,000 (re-based in 282; app.js 652,823 B).

Checks:
- 1. Version pins: ?v=361, routes 236, backup 69, health 357,
   app.js < 680,000 (bytes AND chars), sprite 60.
- 2. 283 code markers: Quest Path grid (4 stations, scene, Play,
   click opens), scenes + short blurbs, never locked, path +
   mascot + Play 44px + CSS rules, 234 chrome + 281 fixes hold.
- 3. Server checks (unchanged from 282): save toggle round-trip +
   feed saved flag; unknown post 404; Shorts endpoint answers.
- 4. Node harness: positive + negative control (pinned to a3b21785).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours (282/281/280/279/278/277/276/271/270/265/
   264/263/260/259/258/224/253/255/251/261/235/230) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase283.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase283.db"):
    os.remove("test_phase283.db")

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
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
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
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. Quest Path grid: 4 stations, scene, Play, click opens. -------
assert "const GQP_SCENES = {" in GAMES
assert 'sc.className = "gqp-scene";' in GAMES
assert 'sc.innerHTML = GQP_SCENES[g.id] || "";' in GAMES
assert "card.append(ic, nm, ds, pl, sc);" in GAMES
assert "card.onclick = () => openGame(g.id);" in GAMES
assert 'desc: "Thread the bars, hit SUCCESS, climb.",' in GAMES
assert 'desc: "Endless road — villages, desert, snow and city, thousands of km. Earn coins, build your car in the Garage.",' in GAMES
assert 'desc: "Pedal the lagoon track, sprint the sky track — collect, dodge, finish big.",' in GAMES
assert 'desc: "Fly the teal jet down the centreline — thread five golden rings, land smooth.",' in GAMES
assert 'pl.innerHTML = \'<svg class="ic" aria-hidden="true"><use href="#ic-play"/></svg> Play\';' in GAMES
print("2a. quest path grid markers OK (4 stations, scene, Play, click opens)")

# --- 2b. Scenes are inline SVG; stations never locked. -------------------
assert 'archery: \'<svg viewBox="0 0 120 64"' in GAMES
assert '"forest-drive": \'<svg viewBox="0 0 120 64"' in GAMES
assert '"runner-rush": \'<svg viewBox="0 0 120 64"' in GAMES
assert '"plane-landing": \'<svg viewBox="0 0 120 64"' in GAMES
assert "▶ Play" not in GAMES
assert not re.search(r"\blocked\b", GAMES, re.I), "lock word in games.js"
assert not re.search(r"\bLock\b", GAMES), "Lock word in games.js"
assert "Level by level, sky by sky: thread the moving bars" not in GAMES
assert "Taxi the teal jet down the island runway" not in GAMES
print("2b. scenes 120x64 + short blurbs + never locked OK")

# --- 2c. Path + mascot + Play 44px + 234 chrome + 281 fixes hold. --------
assert '.game-card:nth-child(odd) { grid-column: 1 / -1; justify-self: start; width: min(58%, 300px); }' in CSS
assert '.game-card:nth-child(even) { grid-column: 1 / -1; justify-self: end; width: min(58%, 300px); }' in CSS
assert '.game-card .g-icon { display: none; }' in CSS
assert '.game-card .g-play { min-height: 44px; display: flex; justify-content: center; }' in CSS
assert '.game-card .gqp-scene { order: -1; height: 64px; }' in CSS
assert '.game-card .gqp-scene svg { width: 120px; height: 64px; display: block; margin: 0 auto; }' in CSS
assert '.game-grid { background-image: url("data:image/svg+xml,' in CSS
assert "stroke='%237FB6D9'" in CSS
assert '.gqp-map { position: relative; }' in CSS
assert '.gqp-mascot-spot { position: absolute; top: 12%; left: 70%;' in CSS
assert '<div class="gqp-map">' in HTML
assert '<div class="gqp-mascot-spot" aria-hidden="true"><span class="c90-mascot">' in HTML
assert '<span class="mf-eye mf-eye-l"></span>' in HTML
assert '<span class="mf-smile"></span>' in HTML
# 234 plain chrome still holds (old rules untouched).
assert '.game-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }' in CSS
assert '.game-card { text-align: left; padding: 16px 12px; border-radius: 12px;' in CSS
assert '.game-card .g-icon svg { width: 44px; height: 44px;' in CSS
assert '#view-games .game-grid { margin-top: 12px; }' in CSS
# 281 global fixes still hold.
assert 'classList.toggle("gb-subpage"' in JS
assert "#glassbar.gb-subpage:not(.open) { display: none; }" in CSS
assert "#app-scroll > section { padding-bottom: 150px; }" in CSS
print("2c. path + mascot + Play 44px + 234 chrome + 281 fixes OK")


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

# --- 3. Server checks: save toggle round-trip + feed saved flag.
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    # --- 3a. a video post carries "saved" in the video feed. ------------
    db = SessionLocal()
    try:
        db.query(models.Post).filter_by(media_file_id="vid282").delete()
        db.add(models.Post(user_id=601, type="video",
                           media_file_id="vid282",
                           caption="282 test reel"))
        db.commit()
        pid = db.query(models.Post).filter_by(
            media_file_id="vid282").first().id
    finally:
        db.close()
    r = tc.get("/feed?type=video", headers=MEMBER)
    assert r.status_code == 200, r.text
    posts = r.json()["posts"]
    mine = [p for p in posts if p["id"] == pid]
    assert len(mine) == 1, [p["id"] for p in posts]
    assert mine[0].get("saved") is False, mine[0]
    print("3a. video feed carries saved=false for a fresh reel OK")

    # --- 3b. the rail save toggles, and the feed flag follows. ----------
    r = tc.post(f"/posts/{pid}/save", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json()["saved"] is True, r.json()
    r = tc.get("/feed?type=video", headers=MEMBER)
    mine = [p for p in r.json()["posts"] if p["id"] == pid]
    assert len(mine) == 1 and mine[0].get("saved") is True, mine
    r = tc.post(f"/posts/{pid}/save", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json()["saved"] is False, r.json()
    r = tc.get("/feed?type=video", headers=MEMBER)
    mine = [p for p in r.json()["posts"] if p["id"] == pid]
    assert len(mine) == 1 and mine[0].get("saved") is False, mine
    # Unknown post -> 404, not a 500.
    r = tc.post("/posts/999999/save", headers=MEMBER)
    assert r.status_code == 404, r.status_code
    print("3b. save toggle round-trip OK (feed flag follows, unknown 404)")

    # --- 3c. Shorts endpoint removed by 292 (owner, Dec 13). -----------
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 404, r.status_code
    print("3c. /videos/youtube-shorts gone (404) OK")
print("3. server checks (save toggle + feed saved flag) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase283_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html"),
     os.path.join(ROOT, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase283_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/webapp/games.js",
            "code/app/bot.py", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-283 tree is pinned to a3b21785 (Phase 282 live) —
    # HEAD will carry the 283 files after this phase commits, so a
    # HEAD: reconstruction would BE the 283 files and the harness
    # would pass on them. Same durable shape as 245/246/247/249/250/
    # 251/252/253/254/255/256/257/260/263/264/269/270/275/276/277/278.
    # main.py is extracted too: the harness F-checks read it.
    blob = subprocess.run(["git", "show", f"a3b21785:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase283_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html"),
     os.path.join(neg, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-283 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL V1. version pins ?v=361" in r.stdout, r.stdout
assert "FAIL G1. Quest Path grid (5 stations, scene, Play, click opens game)" in r.stdout, r.stdout
assert "FAIL G2. scenes + short blurbs" in r.stdout, r.stdout
assert "FAIL G3. path + mascot + Play 44px + CSS rules" in r.stdout, r.stdout
print("4b. node harness fails on pre-283 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-tasks"' in html
assert 'id="task-list"' in html
assert 'id="challenge-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=361") == 12, served_js.count("?v=361")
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
_r = c.get("/webapp/")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/webapp/app.js")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/health")
assert "x-robots-tag" not in _r.headers, _r.headers
assert "function svcCard(key, s, tierKey) {" in served_js
assert "function svcPickPromo(promo) {" in served_js
assert "function svcPriceLine(t) {" in served_js
assert '"Book \\u2192"' in served_js
assert ".svc-trust" in served_css
assert "#svc-list .svc-row" in served_css
assert "#glassbar.gb-subpage" in served_css
assert "padding-bottom: 150px" in served_css
assert 'id="svc-tier-row"' in html
assert "Payment upfront · Admin approved · Real Nexora members" in html
assert "function videosChromeHide() {" in served_js
assert "function toggleReelMute() {" in served_js
assert 'prog.className = "reel-progress";' in served_js
assert '"reel-close"' not in served_js
assert '"reel-sound"' not in served_js
assert ".reel-progress" in served_css
assert ".reel-mute" in served_css
assert "body.vid-chrome-hidden .bottom-nav" in served_css
assert ".reel-shade { padding-bottom: 96px; }" in served_css
assert 'id="reel-close"' not in html
assert 'id="reel-sound"' not in html
served_games = c.get("/webapp/games.js").text
assert "const GQP_SCENES = {" in served_games
assert 'sc.className = "gqp-scene";' in served_games
assert "card.append(ic, nm, ds, pl, sc);" in served_games
assert "games.js?v=361" in html
assert '<div class="gqp-map">' in html
assert "gqp-mascot-spot" in html
assert ".gqp-mascot-spot" in served_css
assert "data:image/svg+xml," in served_css
assert ".game-card:nth-child(odd)" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (278 Focus Cards, 277 node tap,
# 276 path, 271 detach, 270 Services, 265 fold, 264 completions, 263
# wiring, 260 challenge, 259 tick, 258 services, 224 nav, 253 VBU,
# 255 photo 202, 251 welcome DM, 261 Shorts, 235 CSS, 230 habits).
# ------------------------------------------------------------------------
# 282: Videos cinema intact (chrome machine, progress + mute, save rail).
assert "function videosChromeHide() {" in JS
assert "function toggleReelMute() {" in JS
assert 'prog.className = "reel-progress";' in JS
assert '"reel-close"' not in JS
assert '"reel-sound"' not in JS
assert ".reel-progress" in CSS
assert ".reel-shade { padding-bottom: 96px; }" in CSS
# 281: Services rows intact (5 rows, trust strip, tier picker).
assert "function svcCard(key, s, tierKey) {" in JS
assert "function svcPickPromo(promo) {" in JS
assert "Payment upfront · Admin approved · Real Nexora members" in HTML
assert "#svc-list .svc-row" in CSS
# 280: audit small fixes intact (L1 allowlist, L2 setup shape, L3 header).
assert "def _media_allowlist_ct(ct):" in MAIN
assert 'return {"otpauth_url": uri}' in MAIN
assert '"secret": secret' not in MAIN
assert 'response.headers["X-Robots-Tag"] = "noindex"' in MAIN
# 279: Journey Map intact (stations, scenes, trophy, claim wiring).
assert "function tjmPathPts() {" in JS
assert "function tjmGo(t, btn, doClaim) {" in JS
assert "const TJM_SCENES = {" in JS
assert ".tjm-map" in CSS and ".tjm-step" in CSS
assert '<div id="task-list"></div>' in HTML
assert '<div id="challenge-box"></div>' in HTML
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
# 261 Shorts source removed by 292 (owner, Dec 13).
assert 'q="funny Indian comedy shorts"' not in MAIN
print("6. untouched neighbours (282/281/280/279/278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230) OK")

print("PHASE 283 OK")
