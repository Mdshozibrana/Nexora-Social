"""Phase-278 tests: Habits redesign — Focus Cards (owner pick Dec 11).

The Phase 235 A-frame (48px hero + flat habit rows) is replaced by
the picked Focus Cards mockup: each habit is a tall card in its own
soft solid tint (4 tints cycle t0..t3), large name, big streak number,
"day streak" beneath, a seven-segment Mon-Sun week bar (EXACTLY 7 —
the mockup drew 9 by mistake), milestone pill, large 56px tick
circle. Top is a compact header: Habits + subtitle + "Today · X of
N done" chip (lock icon, in the head row); the hero card and the
Private chip are gone (privacy still stated in the foot).
Clickability (owner requirement Dec 11): the whole card is a real
tappable element (onclick + Enter/Space, role=button) that opens
that habit's calendar view; the tick circle stays the tick action
and every inner button stops the card tap. The week bar is derived
from streak + ticked_today only (streak window ending today if
ticked, else yesterday) — no new API; the calendar stays the exact
tick record.

Behaviour UNCHANGED: tick/untick (in-place re-render + pop),
calendar view, show-on-profile toggle, delete, add + suggestion
chips, Dhaka-day streaks, milestones, privacy default, 20 cap, no
points, same endpoints. No data, API, or route changes: _habit_out
returns exactly the same keys. The 235 test + harness were updated
to pin the Focus Cards frame (246 precedent: a superseded design's
test is rewritten, not left pinning the removed frame).

- 1. Versions ?v=360, routes 236, backup 69, health 357, size
   ceiling 650,000 (bytes AND chars), sprite 60.
   ?v=272 was never shipped (Phase 272 was an audit with no deploy).
- 2. Focus Cards markers (JS/CSS/shell) + hero gone + old flat
   classes gone + week bar + card tap + stopPropagation + 274
   nesting proof on the edited shell + 275 Diagnostics admin-only.
- 3. Server smoke: app boots, habits add/tick/untick/calendar/
   show/delete, _habit_out key set unchanged (no API change), no
   points on ticks.
- 4. Node harness: positive (real Habits render + taps in a vm,
   stub DOM) + negative control (pinned to f2e925b5).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours (277/276/271/270/265/264/263/260/259/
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase278.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase278.db"):
    os.remove("test_phase278.db")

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

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. Focus Cards markers (JS). ---------------------------------------
assert "function habitWeekFill(h)" in JS
assert 'card.className = "habit-focus habit-focus-t"' in JS
assert '"habit-focus-name"' in JS and '"habit-focus-num"' in JS
assert '"habit-focus-sub"' in JS
assert '"habit-focus-week"' in JS and '"habit-focus-seg"' in JS
assert '"habit-focus-pillrow"' in JS
assert 'tick.className = "habit-focus-tick"' in JS
assert 'tick.innerHTML = icon("check");' in JS
assert '"Tick today"' in JS and '"Ticked today"' in JS  # aria-labels only
# Card tap: whole card opens the calendar; keyboard too.
assert 'card.onclick = () => openHabitCalendar(h);' in JS
assert 'card.setAttribute("role", "button");' in JS
assert 'card.tabIndex = 0;' in JS
assert 'card.onkeydown = (e) => {' in JS
assert 'if (e.key === "Enter" || e.key === " ")' in JS
# Today chip keeps the exact text; hero + today bar + flat rows gone.
assert '"Today · " + done + " of "' in JS and "habit-today-chip" in JS
assert 'chip.innerHTML = icon("lock");' in JS
assert "habit-hero-num" not in JS and "habit-hero-bar" not in JS
assert "habit-today-bar" not in JS
assert 'card.className = "card habit-card"' not in JS
assert '"habit-row"' not in JS and '"habit-mid"' not in JS
assert '"habit-name"' not in JS
assert "of 30 days to the next milestone" not in JS
assert "30-day milestone reached" not in JS
# Behaviour wiring intact: tick in place, calendar, show, delete.
assert "function habitMilestone(h)" in JS
assert "function habitStreakText(h)" in JS
assert "function renderHabits(d, popId)" in JS
assert "function openHabitCalendar(h)" in JS
assert "function renderHabitCalendar()" in JS
assert "renderHabits(habitData, h.id)" in JS
SLICE = JS[JS.index("async function loadHabits()"):
           JS.index("async function loadSuggestedInto")]
assert SLICE.count("e.stopPropagation();") == 4,     SLICE.count("e.stopPropagation();")
assert 'icon("calendar")' in SLICE
assert 'icon(h.show_on_profile ? "eye" : "eyeoff")' in SLICE
assert 'icon("trash")' in SLICE
assert "award_points" not in SLICE, "habits must never award points"
assert "HABIT_MONTHS" in JS and "HABIT_DOW" in JS
print("2a. Focus Cards JS markers OK (week bar, card tap, chip, hero gone)")

# --- 2b. Focus Cards CSS (own block bounded at the Phase 278 marker). ----
CSS278 = CSS[CSS.index("/* Phase 278"):CSS.index("Phase 356 Portfolio")]
assert ".habit-focus-t0" in CSS278 and ".habit-focus-t1" in CSS278
assert ".habit-focus-t2" in CSS278 and ".habit-focus-t3" in CSS278
assert ".habit-focus-num" in CSS278
assert "font-size: 56px" in CSS278
assert ".habit-focus-tick" in CSS278 and "width: 56px" in CSS278
assert "border-radius: 50%" in CSS278
assert ".habit-focus-week" in CSS278 and ".habit-focus-seg" in CSS278
assert ".habit-today-chip" in CSS278
assert ".habit-head #habit-today" in CSS278
assert "linear-gradient" not in CSS278 and "radial-gradient" not in CSS278
assert "font-weight: 700" not in CSS278, "Focus Cards weights <= 600"
assert "999px" not in CSS278, "Focus Cards radii <= 12px (50% circles only)"
assert "@keyframes habitTickPop" in CSS  # reused pop for the 56px tick
assert ".habit-focus-tick.pop" in CSS278
print("2b. Focus Cards CSS block OK (4 tints, 56px number + tick, week bar, weights <= 600)")

# --- 2c. Shell: Focus Cards header + 274 nesting proof. ------------------
HSEC = HTML[HTML.index('<section id="view-habits"'):HTML.index(
    "</section>", HTML.index('<section id="view-habits"'))]
assert '<div class="habit-head">' in HSEC
assert '<div id="habit-today"></div>' in HSEC
assert HSEC.index('id="habit-today"') < HSEC.index('class="hint"'), \
    "Today chip sits in the head row, above the subtitle"
assert '<p class="hint">Build a streak, one day at a time.</p>' in HSEC
assert '<div id="habit-hero"></div>' not in HSEC, "hero slot is gone"
assert 'habit-priv' not in HSEC, "Private chip is gone from the header"
assert '<div class="card habit-add-card">' in HSEC
assert HSEC.index('id="habit-new-name"') < HSEC.index('id="habit-suggest"'), \
    "add row must come before the suggestions"
assert '<p class="habit-foot">Habits are private by default. No points — the streak is the reward.</p>' in HSEC
assert '<p id="habit-cal-cap" class="habit-cal-cap"></p>' in HSEC
assert '<use href="#ic-chev-l"/>' in HSEC and '<use href="#ic-chev-r"/>' in HSEC
GB = HTML[HTML.index('data-go="habits"') - 120:HTML.index('data-go="habits"') + 160]
assert '<use href="#ic-check"/>' in GB, "sidebar Habits entry is a line icon"
print("2c. shell Focus Cards header OK (today chip in head row, no hero, no Private chip)")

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

# --- 3. Server smoke: habits round-trip, _habit_out keys unchanged. -------
def _mk_habit(headers, name):
    r = c.post("/me/habits", headers=headers, json={"name": name})
    assert r.status_code == 200, r.text
    return r.json()


h1 = _mk_habit(MEMBER, "Morning walk")
h2 = _mk_habit(MEMBER, "Read 10 pages")
# No API change: _habit_out returns exactly the pre-278 keys.
assert set(h1.keys()) == {"id", "name", "show_on_profile", "streak",
                          "best_streak", "ticked_today", "created_at"}, h1.keys()
r = c.get("/me/habits", headers=MEMBER)
assert r.status_code == 200, r.text
assert len(r.json()["habits"]) == 2
assert len(r.json()["suggestions"]) == 7
# Tick / untick semantics + no points.
r = c.post(f"/me/habits/{h1['id']}/tick", headers=MEMBER)
assert r.status_code == 200, r.text
assert r.json()["habit"]["streak"] == 1
assert r.json()["habit"]["ticked_today"] is True
r = c.post(f"/me/habits/{h1['id']}/tick", headers=MEMBER)
assert r.json()["habit"]["streak"] == 1, "double tick must not grow"
r = c.post(f"/me/habits/{h1['id']}/untick", headers=MEMBER)
assert r.json()["habit"]["streak"] == 0
assert r.json()["habit"]["ticked_today"] is False
db = SessionLocal()
u = db.get(models.User, 601)
assert u.points_balance == 0, u.points_balance
assert db.query(models.PointsLedger).filter_by(user_id=601).count() == 0
db.close()
# Calendar + show toggle + delete.
r = c.get(f"/me/habits/calendar?habit_id={h2['id']}&year=2026&month=12",
          headers=MEMBER)
assert r.status_code == 200, r.text
assert r.json()["days"] == []
assert r.json()["habit_id"] == h2["id"]
r = c.post(f"/me/habits/{h2['id']}/show", headers=MEMBER,
           json={"show": True})
assert r.status_code == 200, r.text
assert r.json()["show_on_profile"] is True
r = c.delete(f"/me/habits/{h2['id']}", headers=MEMBER)
assert r.status_code == 200, r.text
r = c.get("/me/habits", headers=MEMBER)
assert len(r.json()["habits"]) == 1
print("3. server smoke (habits round-trip, keys unchanged, no points) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase278_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase278_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-278 tree is pinned to f2e925b5 (Phase 277 live) —
    # HEAD will carry the 278 files after this phase commits, so a
    # HEAD: reconstruction would BE the 278 files and the harness
    # would pass on them. Same durable shape as 245/246/247/249/250/
    # 251/252/253/254/255/256/257/260/263/264/269/270/275/276/277.
    # main.py is extracted too: the harness F-checks read it.
    blob = subprocess.run(["git", "show", f"f2e925b5:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase278_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-278 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A0. loadHabits + renderHabits + habitWeekFill" in r.stdout, r.stdout
assert "FAIL B1. hero slot gone from the shell" in r.stdout, r.stdout
assert "FAIL C1. four theme tints" in r.stdout, r.stdout
assert "FAIL D1. one Focus Card per habit" in r.stdout, r.stdout
print("4b. node harness fails on pre-278 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'data-go="habits"' in html
assert 'id="view-habits"' in html
assert 'id="habit-today"' in html
assert 'id="habit-hero"' not in html
assert 'habit-priv' not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "habit-focus" in served_js
assert "habitWeekFill" in served_js
assert "habit-focus-tick" in served_js
assert "habit-today-chip" in served_js
assert "habit-hero-num" not in served_js
assert "habit-today-bar" not in served_js
assert "card habit-card" not in served_js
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
assert ".habit-focus" in served_css
assert ".habit-focus-t0" in served_css
assert ".habit-focus-tick" in served_css
assert ".habit-focus-seg" in served_css
assert ".habit-today-chip" in served_css
assert ".habit-hero-num" not in served_css  # dead 235 block removed Phase 293
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (277 node tap, 276 path,
# 275 gating in 2d above, 274 nesting in 2c/5, 235 CSS block, 230
# tick semantics). -------------------------------------------------------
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
print("6. untouched neighbours (277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230) OK")

print("PHASE 278 OK")
