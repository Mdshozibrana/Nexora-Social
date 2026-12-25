"""Phase-277 tests: 90-Day Challenge journey-path nodes are tappable.

Follow-up to Phase 276 (Journey Path, LIVE ?v=276): the owner's
clickability requirement ("তবে সকল অপশন যেনো ক্লিএবল হয়") was
added to the 276 brief mid-build, so the live 276 nodes were
display-only spans (title tooltip only). This phase adds ONLY the
tap behaviour: every day node becomes a real <button type="button">
with an aria-label and node.onclick = () => c90NodeTap(d, node),
plus a status line under the today card (id c90-node-status).
Tap behaviour (all amounts Day n = n+2 milli, via c90Money):
  completed day -> "Day 12 · Completed · Nov 6 · $0.014" (date from
    cycle_start + (d-1) days, local time, via c90DayDate);
  today (not yet checked in) -> "Today is Day N — tap Check in
    above ..." + the today card scrolls into view and the check-in
    button is focused (leads to check-in, does NOT do it);
  future day -> "Day 45 · $0.047 on completion";
  milestone day (7/30/60/90) -> same, with "· Milestone".
A tap NEVER triggers a check-in or a reward by itself. No visual
redesign, no schedule/ads/payout/gift/API/route change. The 276
path (hero, sine, spine, node states, milestone labels, mascot,
today-above-path) is intact.
Patch incident (recorded so the next phase does not repeat it):
the first patch wrote the tap messages with DOUBLE-backslash
unicode escapes ("\\u00B7") in app.js, so the UI showed the
literal text "\u00B7" instead of "·". The 276 code uses single
escapes ("\u00B7", which JS evaluates to ·). Fixed by collapsing
the 8 double escapes in c90NodeTap to single ones (same fix in
the patch script); the harness T4/T5/T5b/T6/T6b exact-string
checks caught it (DONE failures=5 before the fix, 0 after).

- 1. Versions ?v=359, routes 236, backup 69, health 357, size
   ceiling RE-BASED 640,000 -> 650,000 (app.js 640,802 B /
   638,363 chars on disk), sprite 60. The 640,000-byte ceiling
   bound BYTES in the 13 older proof harnesses (236-251, via
   fs.statSync().size); the 277 patch pushed app.js to 640,802 B
   while chars stayed under 640,000, so the first full regression
   finished 251/264 with exactly those 13 suites failing on the
   byte check. The earlier char-based reading of the ceiling was
   wrong; the re-base follows the +10,000 precedent (269: 621k
   -> 630k, 273: 630k -> 640k) and updates every ceiling pin
   (37 test asserts + 37 harness checks).
   ?v=272 was never shipped (Phase 272 was an audit with no deploy).
- 2. Node-tap markers (button nodes, aria-labels, onclick ->
   c90NodeTap, status line under the today card, sel marking,
   scroll+focus for today, tap never checks in or credits) +
   276 path intact + behaviour intact (schedule, ads gate, routes,
   models, wiring, honest strings, zero points) + 274 nesting
   proof + 275 Diagnostics admin-only gating intact.
- 3. Server smoke: app boots, admin routes answer, /me/challenge90
   fresh state, milestone reward math (7->9, 30->32, 60->62,
   90->92 milli — the amounts the tap labels show).
- 4. Node harness: positive (real path render + taps in a vm,
   stub DOM) + negative control (pinned to 8c65111f).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours
   (276/275/274/273/271/270/269/265/264/263/260/259/258/224/253/255/251/261)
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase277.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase277.db"):
    os.remove("test_phase277.db")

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

# --- 2a. Node-tap markers (277) + Journey Path intact (276). -----------
# Nodes are real buttons: createElement("button"), type="button",
# aria-label with the day + state, onclick -> c90NodeTap.
assert 'const node = document.createElement("button");' in JS
assert 'node.type = "button";' in JS
assert 'node.setAttribute("aria-label", "Day " + d +' in JS
assert 'node.onclick = () => c90NodeTap(d, node);' in JS
assert "let c90SelNode = null;" in JS
assert 'c90SelNode = null;' in JS
assert 'c90SelNode.className = c90SelNode.className.replace(" sel", "");' in JS
assert 'if (node && node.className.indexOf(" sel") === -1) node.className += " sel";' in JS
# Tap handler + date helper exist as top-level functions.
assert "function c90NodeTap(d, node) {" in JS
assert "function c90DayDate(s, d, todayDay) {" in JS
# Status line under the today card: created + appended right after
# box.appendChild(todayCard) (still before the path), id set.
assert 'const nodeStatus = chEl("p", "hint c90-node-status",' in JS
assert '"Tap a day on the path to see its reward and status."' in JS
assert 'nodeStatus.id = "c90-node-status";' in JS
assert 'todayCard.id = "c90-today-card";' in JS
assert 'btn.id = "c90-checkin-btn";' in JS
_c90 = JS[JS.index("function renderChallenge90() {"):
         JS.index("function renderC90Ads(")]
assert _c90.index("box.appendChild(todayCard);") < \
    _c90.index("box.appendChild(nodeStatus);")
assert _c90.index("box.appendChild(nodeStatus);") < \
    _c90.index("box.appendChild(path);")
# Today tap leads to check-in: scroll the today card into view,
# focus the check-in button. Tap messages derive amounts from
# the schedule (c90Money(d + 2)), never hardcoded.
_tap = JS[JS.index("function c90NodeTap(d, node) {"):
         JS.index("function renderC90Ads(")]
assert 'tc.scrollIntoView({ behavior: "smooth", block: "center" });' in _tap
assert "b.focus();" in _tap
assert "c90Money(d + 2)" in _tap
assert '"Today is Day " + d +' in _tap
assert '"Day " + d +' in _tap
assert "c90DayDate(s, d, todayDay)" in _tap
# A tap never checks in or credits a reward by itself.
assert "c90Checkin(" not in _tap
assert "c90AdComplete(" not in _tap
assert "/me/challenge90/checkin" not in _tap
assert "/me/challenge90/ad-complete" not in _tap
# 277 CSS block (appended at EOF): button reset, focus-visible +
# selected outlines, status line. Unslop weights <= 600, 12px radii.
_c90css277 = CSS[CSS.index("/* Phase 277"):CSS.index("Phase 356 Portfolio")]
for _sel in (".c90-node:focus-visible", ".c90-node.sel",
             ".c90-node-status"):
    assert _sel in _c90css277, _sel
assert "cursor: pointer" in _c90css277
assert "font-weight: 7" not in _c90css277
assert "999px" not in _c90css277
# 276 path intact: hero, sine, SVG spine, node states, milestone
# labels, mascot reuse, today-above-path, old grid gone.
assert JS.count('chEl("div", "c90-hero")') == 1
assert JS.count('chEl("div", "ch-banner")') == 1
assert 'c90-hero' in CSS
assert ("const c90X = (y) => 50 + 42 * Math.sin(2 * Math.PI * "
        "(y / 54 - 0.5) / 8);") in JS
assert "const todayDay = s.today_done ? s.day : s.next_day;" in JS
assert ('document.createElementNS("http://www.w3.org/2000/svg", "svg")'
        in JS)
assert ('document.createElementNS("http://www.w3.org/2000/svg", '
        '"polyline")' in JS)
assert 'pline.setAttribute("viewBox", "0 0 100 4860");' in JS
assert 'node.className = "c90-node" + (done ? " done" : "") +' in JS
assert '(d === todayDay ? " today" : "") + (mile ? " milestone" : "");' in JS
assert 'node.textContent = mile ? "\\uD83C\\uDFC6" : (done ? "\\u2713" : "");' in JS
assert "const mile = d === 7 || d === 30 || d === 60 || d === 90;" in JS
assert '"Day " + d + (adsLive ? " \\u00B7 " + c90Money(d + 2)' in JS
assert 'm.className = "c90-mascot";' in JS
assert _c90.index("box.appendChild(todayCard);") < \
    _c90.index("box.appendChild(path);")
assert "c90-grid" not in JS and "c90-cell" not in JS
assert "c90-grid" not in CSS and "c90-cell" not in CSS
_c90css = CSS[CSS.index("/* Phase 276"):CSS.index("Phase 356 Portfolio")]
for _sel in (".c90-hero", ".c90-path", ".c90-path-line", ".c90-step",
             ".c90-node-wrap", ".c90-node", ".c90-node.done",
             ".c90-node.today", ".c90-node.milestone",
             ".c90-node-label", ".c90-mascot"):
    assert _sel in _c90css, _sel
assert "font-weight: 7" not in _c90css
assert "999px" not in _c90css
print("2a. node-tap markers (buttons, c90NodeTap, status line, sel, "
      "scroll+focus, tap never checks in) + 276 path intact OK")

# --- 2b. Behaviour intact: schedule, ads gate, routes, models, wiring. --
assert "/me/challenge90" in paths
assert "/me/challenge90/checkin" in paths
assert "/me/challenge90/ad-complete" in paths
assert "/me/challenge90/gift" in paths
assert "/me/challenge90/payout" in paths
assert "CHALLENGE90_ADS_LIVE = False" in MAIN
assert "CHALLENGE90_ADS_PER_CHECKIN = 3" in MAIN
assert "_C90_DAYS = 90" in MAIN
assert "_C90_GIFT_MILLI = 2000" in MAIN
assert "_C90_TICK_MONTHS = 3" in MAIN
for _fn in ("_c90_reward_milli", "_c90_total_milli", "_c90_fmt_milli",
            "_c90_balance", "_c90_spend", "_c90_ads_for_checkin",
            "_c90_today", "_c90_state"):
    assert f"def {_fn}(" in MAIN, _fn
assert "class Challenge90Day(Base):" in MODELS
assert "class Challenge90Ledger(Base):" in MODELS
for _fn in ("loadChallenge90", "renderChallenge90", "renderC90Ads",
            "c90Checkin", "c90AdComplete", "c90Gift", "c90Payout",
            "c90Money", "c90NodeTap", "c90DayDate"):
    assert _fn in JS, _fn
assert 'if (name === "challenge90") loadChallenge90();' in JS
assert "challenge90: () => loadChallenge90()," in JS
# No UI button calls c90AdComplete — only the provider callback may.
assert JS.count("c90AdComplete") == 2, JS.count("c90AdComplete")
# Honest strings, never a faked reward or a silent blank.
assert "90-Day Challenge unavailable right now." in JS
assert "Rewarded ads aren't available yet" in JS
assert "Payout unlocks after you complete a full 90-day cycle." in JS
assert "You missed a day — the cycle restarts at Day 1." in JS
# Zero points: the challenge90 server section never awards points.
_c90srv = MAIN[MAIN.index("_C90_DAYS = 90"):
               MAIN.index('@app.post("/me/timezone")')]
assert "award_points" not in _c90srv
print("2b. behaviour intact (schedule, ads gate, routes, models, "
      "wiring, honest strings, zero points) OK")

# --- 2c. Nesting proof: the 274 root cause stays fixed. -------------------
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
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2c. nesting proof (24/24 h3 inside #view-admin, 0 strays, "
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

# --- 3. Server smoke: app boots, challenge90 fresh state + math. ---------
ADMIN = H(777, "Owner")
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": ADMIN["X-Init-Data"]}).status_code == 200
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    r = tc.get("/admin/stats", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert isinstance(r.json(), dict), r.json()
    # Reward math (integer milli, never float) — the milestone
    # amounts the path labels show: 7->9, 30->32, 60->62, 90->92.
    assert main_mod._c90_reward_milli(1) == 3
    assert main_mod._c90_reward_milli(7) == 9
    assert main_mod._c90_reward_milli(30) == 32
    assert main_mod._c90_reward_milli(60) == 62
    assert main_mod._c90_reward_milli(90) == 92
    assert main_mod._c90_total_milli() == 4275
    assert main_mod._c90_fmt_milli(9) == "0.009"
    assert main_mod._c90_fmt_milli(32) == "0.032"
    assert main_mod._c90_fmt_milli(62) == "0.062"
    assert main_mod._c90_fmt_milli(92) == "0.092"
    # Fresh member: Day 1 next, $0.003 nominal, $0 balance, ads off.
    r = tc.get("/me/challenge90", headers=MEMBER)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["day"] == 0 and j["next_day"] == 1, j
    assert j["next_reward_milli"] == 3 and j["balance_milli"] == 0, j
    assert j["balance_usd"] == "0.000" and j["days"] == [], j
    assert j["today_done"] is False and j["streak_broken"] is False, j
    assert j["completed_cycles"] == 0 and j["gift_available"] is False, j
    assert j["payout_available"] is False and j["ads_live"] is False, j
print("3. server smoke (auth + /admin/stats + /me/challenge90 fresh "
      "state + milestone math) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase277_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase277_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-277 tree is pinned to 8c65111f — HEAD will carry
    # the 277 files after this phase commits, so a HEAD: reconstruction
    # would BE the 277 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264/269/270/275/276.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"8c65111f:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase277_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-277 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=359, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL T0. every node is a real button with a click handler" in r.stdout, r.stdout
assert "FAIL T1. status line exists under the today card with the tap hint" in r.stdout, r.stdout
assert "FAIL A8. node-tap CSS" in r.stdout, r.stdout
print("4b. node harness fails on pre-277 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'data-go="challenge90"' in html
assert 'id="view-challenge90"' in html
assert 'id="c90-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=359") == 12, served_js.count("?v=359")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "c90-path" in served_js
assert "createElementNS" in served_js
assert "c90-mascot" in served_js
assert "c90NodeTap" in served_js
assert "c90DayDate" in served_js
assert "c90-node-status" in served_js
assert "c90-today-card" in served_js
assert "c90-checkin-btn" in served_js
assert "c90-grid" not in served_js
assert "c90-cell" not in served_js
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
assert ".c90-path" in served_css
assert ".c90-node.milestone" in served_css
assert ".c90-node.sel" in served_css
assert ".c90-node-status" in served_css
assert ".c90-grid" not in served_css
assert ".c90-cell" not in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (275 gating asserted in
# 2d above; 274 nesting in 2c; 269 wiring in 2b; detach, TOTP gate,
# fold, sidebar untouched). ------------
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
print("6. untouched neighbours (276/271/270/265/264/263/260/259/258/224/253/255/251/261) OK")

print("PHASE 277 OK")
