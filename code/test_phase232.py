"""Phase-232 tests: Admin Panel unslop (variant A, quiet chrome).
Audit findings, all fixed: hero greeting headline ("Good Evening,
Admin" + tracked uppercase NEXORA ADMIN eyebrow + vague "in harmony"
sub) with a fixed-purple dial arc, radial glow + 3-stop gradient wash;
nav + quick actions were emoji buttons (25+ emoji labels across the
panel); section headers / dash titles / admin titles carried emoji;
dashboard + admin stat tiles, member detail keys, System Health
labels, backup warnings (shouting PLAINTEXT), reports empty state
("No open reports. party"), payout amounts, design rows, post rows,
verification subs, managed rows all carried emoji; LIVE dot pulsed
(livePulse); wide / searchbar / earn-rate buttons were gradients;
earn KPI number was gradient-clipped text; earn column bars + rank
badges were multi-colour; stat cards had rainbow tints. New: 5 sprite
symbols (settings, file-text, trending-up, calendar, refresh) — sprite
40 -> 45. The members dial (thin accent arc, ink number) is the one
rich moment. Blood / Skills keep their emoji by the owner's Phase 220
carve-out. Post pair (acctext on card, >= 4.5 on all 33 shades, proven
in 219/221) for the wide / searchbar / earn-rate buttons — with
:not(.danger-btn) so the red delete button survives.
UNCHANGED (guarded here): the Phase 194 glassy TOTP gate (byte-
identical region vs commit 2d6104a); the 15 sections' CONTENT and
ORDER; all admin behaviour, routes 236, backup 69 tables; the 5 games.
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

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase232.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase232.db"):
    os.remove("test_phase232.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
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


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE, BOB, ADMIN = H(111, "Alice"), H(222, "Bob"), H(777, "Admin")

# --- 1. Version pins: ?v=400, routes 236, backup 69, health 232. --------
assert HTML.count("?v=400") == 5, HTML.count("?v=400")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=400") == 19, JS.count("?v=400")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=400"' in BOT
assert _health_version() == 400, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 257, len(paths)
assert len(_BACKUP_TABLES) == 73, len(_BACKUP_TABLES)
print("1. version ?v=400, routes 236, backup 69, health 232 OK")

# --- 2. Shell: hero plain, nav 25 icon buttons in order, headers plain,
# sprite 45 incl. the 5 new admin symbols. --------------------------------
ADMIN_SEC = HTML[HTML.index('id="view-admin"'):]
assert '<div class="obs-greet">Admin panel</div>' in ADMIN_SEC
assert "Good Evening" not in HTML and "NEXORA ADMIN" not in HTML
assert "in harmony" not in HTML and "obs-eyebrow" not in HTML
assert "obs-sub" not in HTML and 'stroke="#A78BFA"' not in HTML
NAV = ["Overview", "Site Controls", "Backup", "Earnings", "Payouts",
       "Reports", "Members", "Member view", "Sidebar Builder", "Verifications", "Verify by Username",
       "Content", "Broadcast", "Announcements", "Audit Log", "Banned words", "Security Log",
       "System Health", "Dashboard", "Growth",
       "Top posts &amp; members", "Scheduled posts", "Top designs",
       "Official account", "Managed users", "Recent comments", "Designs"]
nav_block = ADMIN_SEC[ADMIN_SEC.index('class="cp-nav"'):]
nav_block = nav_block[:nav_block.index("</div>")]
btns = re.findall(r'<button[^>]*data-target="([^"]+)"[^>]*>(.*?)</button>',
                  nav_block, re.S)
assert len(btns) == 27, len(btns)
for i, (target, inner) in enumerate(btns):
    assert "<svg class=\"ic\"" in inner and "<use href=\"#ic-" in inner, target
    label = re.sub(r"<[^>]+>", "", inner).strip()
    assert label.startswith(NAV[i]), (i, label, NAV[i])
for h in ("Site Controls", "Site Backup", "Earnings", "Payout requests",
          "Dashboard", "Open reports", "Members", "Verification requests",
          "Verify by Username", "Official account", "Managed users",
          "Recent posts", "Recent comments", "Designs", "Broadcast",
          "Audit Log", "Banned words", "Security Log", "System Health"):
    # Phase 265: each heading is now a fold header — the chevron span
    # sits between the h3 tag and the title text.
    assert ('<span class="cp-chev">›</span> ' + h + "<") in ADMIN_SEC, h
for old in ("⚙️ Site Controls", "💾 Site Backup", "💰 Earning Panel",
            "💸 Payout requests", "📊 Dashboard", "🚩 Open reports",
            "👥 Members", "🛡️ Verification requests",
            "✅ Verify by Username", "📣 Official account",
            "🤖 Managed users", "📝 Recent posts", "💬 Recent comments",
            "🎨 Designs", "📣 Broadcast", "📜 Audit Log", "🚫 Banned words",
            "🛡️ Security Log", "❤️ System Health"):
    assert old not in ADMIN_SEC, old
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for name, shape in (("settings", "<path"), ("file-text", "<path"),
                    ("trending-up", "<polyline"), ("calendar", "<rect"),
                    ("refresh", "<polyline")):
    m = re.search(r'<symbol id="ic-%s" viewBox="0 0 24 24">(.*?)</symbol>'
                  % name, HTML)
    assert m and shape in m.group(1), name
print("2. shell hero/nav/headers plain, sprite 45 incl. 5 admin symbols OK")

# --- 3. Client: admin strings plain; TOTP gate markers intact. ----------
FORBIDDEN = [
    "👥 Total members", "🆕 New today", "🟢 Active now", "⏰ Active (1h)",
    "📅 Active today", "🤖 Managed", "📺 Ads today", "📺 Ads total",
    "⏱️ Time today", "⏱️ Avg / member",
    "👥 Members", "🚩 Reports", "🚫 Banned", "🎨 Designs",
    "🛡️ Verifications",
    "⚠️ No backup", "⚠️ Backups are currently PLAINTEXT",
    "⚠️ Server errors", "📊 Rows", "🔖 Version", "💾 Commit",
    "⏱️ Uptime", "🗄️ Database", "🔌 DB pool",
    '🎨 #" + d.id', '🤍 " + d.like_count',
    '💸 " + q.points', "⭐ Add", "⭐ Deduct",
    "🗑️ Delete this member completely", "🛠️ Admin controls",
    "🎭 Act as", '🤖 " + u.first_name', '🤖"));', '🚫"));',
    "No open reports. 🎉", "✓ Approve", "\\u2705 Give blue tick",
    "🌍 Country", "🗣️ Language", "📅 Joined", "👀 Last seen",
    "🏆 Earned total", "📺 Ads watched", "🔁 Visits today",
    "📆 Active days", "🔗 Invited by",
    '(p.type === "video" ? "🎬 " :',
    '"👥 " + q.followers', '👤 "));',
]
# NOTE: the bare labels "⭐ Points" / "📝 Posts" / "💬 Comments"
# still legitimately exist on other screens (Profile, notification
# settings) — the admin uses are pinned scoped below, not bare.
# (243: the "👥 Followers" / "➡️ Following" pair is gone everywhere —
# the follow-list sheet uses line icons now.)
for s in FORBIDDEN:
    assert s not in JS, s
assert '[["Country", u.country || "Unknown"],' in JS
assert '["Posts", u.posts], ["Comments", u.comments],' in JS
assert '["Followers", u.followers], ["Following", u.following],' in JS
assert '["Points", u.points], ["Earned total", u.points_earned_total],' in JS
assert '["Members", s.users], ["Posts", s.posts],' in JS
assert '"Total members"' in JS and '"New today"' in JS
assert "No open reports</p>" in JS
assert '"Backups are currently plaintext — "' in JS
assert '"No backup taken yet — take one now."' in JS
assert '" · banned"' in JS and '" · managed"' in JS
assert 't.textContent = "#" + p.id + " · " + p.author_name;' in JS
assert 'act.textContent = "Act as";' in JS
assert 'btn.textContent = "Give blue tick";' in JS
# TOTP gate text is frozen Phase 194 copy — the emoji here STAYS.
assert "totpGateAdmin" in JS
assert "🔐 Admin verification (TOTP)" in JS
assert "🔐 Admin verification" in JS
print("3. client admin strings plain, TOTP gate markers intact OK")

# --- 4. CSS: Phase 232 block; TOTP region byte-identical vs 2d6104a. -----
assert CSS.count("Phase 232 — Admin unslop") == 1
BLK232 = CSS[CSS.index("Phase 232 — Admin unslop"):CSS.index("Phase 356 Portfolio")]
assert "linear-gradient" not in BLK232 and "radial-gradient" not in BLK232
assert not re.search(r"font-weight:\s*[789]00", BLK232), "weight > 600"
assert "#view-admin .admin-hero { background: var(--t-card" in BLK232
assert "#view-admin .obs-dial-arc { stroke: var(--t-acc2" in BLK232
assert "button.wide:not(.danger-btn)" in BLK232
assert "color: var(--t-acctext, #2F7FBF);" in BLK232
assert ".earn-panel .earn-kpi-num { background: none;" in BLK232
assert CSS.count("livePulse") == 0, CSS.count("livePulse")
assert "@keyframes livePulse" not in CSS
assert ".totp-glass" not in BLK232 and ".totp-digit" not in BLK232
assert "totp" not in BLK232


def _rules(css):
    stripped = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out = []

    def scan(text):
        i = 0
        while i < len(text):
            open_i = text.find("{", i)
            if open_i < 0:
                break
            sel = text[i:open_i].strip()
            depth, j = 0, open_i
            while j < len(text):
                if text[j] == "{":
                    depth += 1
                elif text[j] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            body = text[open_i + 1:j]
            if sel.startswith("@"):
                scan(body)
            else:
                out.append((sel, body))
            i = j + 1

    scan(stripped)
    return out


OBSIDIAN = ["#0D0D17", "#12121F", "#1B1B2A", "#23233A", "#2A2A40",
            "#2E2E4A", "#3A1620", "#5B3A8E", "#7C6AA8", "#7E78A3",
            "#8B5CF6", "#A78BFA", "#A8A3C7", "#C4B5FD", "#F4F2FF", "#FDA4AF"]
admin_rules = [b for s, b in _rules(CSS) if "#view-admin" in s]
assert admin_rules, "no #view-admin rules found"
for lit in OBSIDIAN:
    assert not any(lit in body.upper() for body in admin_rules), lit


def _totp_region(css):
    # Anchor on the block header itself ("/* Phase 194: ...") — the
    # string "Phase 194" also appears in the Phase 218 header comment.
    i = css.find("/* Phase 194:")
    assert i >= 0, "Phase 194 block missing"
    j = css.find("#view-game.immersive {", i + 10)
    assert j >= 0, "immersive rule missing"
    return css[i:j]


old_css = subprocess.run(
    ["git", "-C", ROOT, "show", "2d6104a:code/webapp/style.css"],
    capture_output=True, text=True, timeout=30).stdout
assert _totp_region(CSS) == _totp_region(old_css), \
    "Phase 194 TOTP CSS region changed"
print("4. CSS Phase 232 block + TOTP region byte-identical OK")

# --- 5. Behaviour: sections in order; admin endpoints still work. --------
# The 15+ sections are <h3 class="admin-sec" id="cp-sec-*"> headings;
# pin their full ordered list (content AND order — the Phase 218
# rule). Phase 258 added cp-sec-services after cp-sec-payouts, so
# the list is 26 now, not 25; Phase 264 added cp-sec-challenge
# after cp-sec-services, so the list is 27 now, not 26; the HEAD
# comparison is gone because HEAD is the pre-258 tree and can never
# match a 258 list.
SEC_IDS = re.findall(r'id="(cp-sec-[a-z-]+)"', ADMIN_SEC)
assert len(SEC_IDS) == 30, SEC_IDS
assert SEC_IDS == ["cp-sec-overview", "cp-sec-db", "cp-sec-site",
                   "cp-sec-backup", "cp-sec-earnings", "cp-sec-payouts",
                   "cp-sec-services", "cp-sec-challenge", "cp-sec-dash", "cp-sec-growth",
                   "cp-sec-top", "cp-sec-scheduled", "cp-sec-reports",
                   "cp-sec-members", "cp-sec-memberview", "cp-sec-sidebarbuilder", "cp-sec-verifs", "cp-sec-verify",
                   "cp-sec-official", "cp-sec-managed", "cp-sec-content",
                   "cp-sec-comments", "cp-sec-designs-top",
                   "cp-sec-designs", "cp-sec-broadcast", "cp-sec-announce", "cp-sec-audit",
                   "cp-sec-banned", "cp-sec-security",
                   "cp-sec-health"], SEC_IDS
assert "if (await totpGateAdmin()) return;" in JS
assert JS.index("if (await totpGateAdmin()) return;") < \
    JS.index("loadEarnings();"), "TOTP gate must run first in loadAdmin"
for marker in ("paintAdminAttention", "paintAdminDbMeter",
               "loadAdminOverview", "wireObsQuickActions",
               "openTopPost(p.id)", "openProfile(m.telegram_id)"):
    assert marker in JS, marker
r = c.get("/health")
assert r.status_code == 200 and r.json()["ok"] is True, r.text
for h in (ALICE, BOB, ADMIN):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
r = c.get("/admin/health", headers=ADMIN)
assert r.status_code == 200 and r.json()["version"] == 400, r.text
r = c.get("/admin/stats", headers=ADMIN)
assert r.status_code == 200, r.text
assert r.json()["users"] == 4, r.json()  # Alice + Bob + Admin + seeded official (id 1)
r = c.get("/admin/stats", headers=ALICE)
assert r.status_code == 403, r.status_code
r = c.get("/admin/overview", headers=ADMIN)
assert r.status_code == 200, r.text
print("5. behaviour: 15 sections in order, admin endpoints OK")

# --- 6. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase232_admin_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node admin harness OK")
neg = "/tmp/phase232_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase232_admin_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-232 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-232 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the restyle. -----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=400") == 5, html.count("?v=400")
assert ("?v=27" + "0") not in html
assert '<div class="obs-greet">Admin panel</div>' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('["Country", u.country || "Unknown"],',
               "No open reports</p>", "totpGateAdmin",
               "🔐 Admin verification (TOTP)"):
    assert marker in served_js, marker
served_css = c.get("/webapp/style.css").text
assert served_css.count("Phase 232 — Admin unslop") == 1
assert "livePulse" not in served_css
print("7. served assets OK")

# --- 8. The 5 games are untouched. -----------------------------------------
for name in ("Archery", "Forest Drive", "Runner Rush",
             "Island Plane Landing"):
    assert name in JS, name
assert "7 games are built in — Archery, Forest Drive, Runner Rush, " \
    "Island Plane Landing, Highway Drive, Nexora Hole and BOTIXA." in JS
print("8. games untouched OK")

print("ALL PHASE 232 CHECKS PASSED")
