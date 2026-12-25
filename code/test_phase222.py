"""Phase-222 tests: Me + Profile unslop, variant A "quiet chrome".

Owner order (whole site, screen by screen; Feed done as 221): the Me
screen next. Applies the Phase 220 audit + site-wide direction to the
profile view (openProfile): solid theme surfaces, weights <= 600,
ONE inline-SVG line-icon set (the 221 set, extended to 37 symbols),
4px-grid spacing, radii that add up (hero 16/0, cover 16/12,
controls 10, badge 12, menu 12, sheet 16/0), quiet wide buttons
with Follow the one solid primary (the Phase 219 pair), the wave
kept as a quiet hairline divider (its glow is gone — the wave shape
is the owner's Nov 13 design). Also fixes the two Phase 221
leftovers: the post options sheet rows (all 15 emoji rows become
line icons; Phase 282 adds a 16th row, Tip, also icon()) and the drafts empty-state hint (plain text), plus the
Edit-post sheet's Save button (check icon).

Blood / Skills untouched (the blood drop stays on the donor badge);
verified tick, message reactions and the kept motion stay. No
behaviour change, no new routes/tables, no invented content.
Games, TOTP/admin, Feed (beyond the two leftovers), Reels untouched;
routes stay 196; backup stays 55.
Plain script (run.sh runs it directly).
"""
import os
import subprocess
import tempfile

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase222.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
c = TestClient(app)

# --- 1. Client: every Me emoji label is a line icon now. ---------------
assert "function icon(n)" in JS, "icon() helper missing from app.js"
for _call in ('icon("folder")', 'icon("send")', 'icon("link")',
              'icon("download")', 'icon("plus")', 'icon("ban")',
              'icon("flag")', 'icon("pushpin")', 'icon("edit")',
              'icon("trash")', 'icon("grad-cap")', 'icon("book-open")',
              'icon("volume-x")', 'icon("lock")', 'icon("check")',
              'icon("camera")', 'icon("star")', 'icon("message-circle")'):
    assert _call in JS, f"icon() call missing: {_call}"
for _old in ('cam.textContent = "📷";',
             't.textContent = "🎓 Teaches: "',
             'l.textContent = "📚 Wants to learn: "',
             'tBtn.textContent = "⭐ Tip "',
             'omBtn.textContent = "💬 Message";',
             '"🚫 Block this member"', '"🔇 Mute this member"',
             'eBtn.textContent = "✏️ Edit name & bio";',
             'note.textContent = "🔒 Name can be changed once every"',
             'lock.textContent = "🔒 This account is private',
             '"Pinned to your profile 📌"',
             '"tap 💾 Save draft"',
             '"Follow request sent — you\'ll see their posts once it\'s accepted 👥"',
             'sic.textContent = "💾";'):
    assert _old not in JS, f"Me emoji label survives in app.js: {_old}"
# The new icon forms are present, with user content on text nodes.
assert 'cam.innerHTML = icon("camera");' in JS, "cam badge not an icon"
assert 't.innerHTML = icon("grad-cap") + " Teaches: ";' in JS
assert 't.appendChild(document.createTextNode(u.skills.teach.join(", ")));' in JS
assert 'l.innerHTML = icon("book-open") + " Wants to learn: ";' in JS
assert 'tBtn.className = "wide";' in JS, "Tip is still a primary .btn"
assert 'tBtn.innerHTML = icon("star") + " Tip ";' in JS
assert 'tBtn.appendChild(document.createTextNode(u.first_name));' in JS
assert 'bBtn.innerHTML = icon("ban") + " " + (u.blocked_by_me' in JS
assert 'muBtn.innerHTML = icon("volume-x") + " " + (u.muted_by_me' in JS
assert 'eBtn.innerHTML = icon("edit") + " Edit name & bio";' in JS
assert 'note.innerHTML = icon("lock") + " Name can be changed once every"' in JS
assert JS.count('lock.innerHTML = icon("lock") + " This account is private') == 2, \
    "private lock icon not at both sites"
assert 'sic.innerHTML = icon("check");' in JS, "edit-sheet Save not an icon"
# The blood drop stays (owner carve-out).
assert 'bb.textContent = "🩸 Blood donor · " + u.blood_group;' in JS
assert "🩸" in HTML and "🤝" in HTML, "Blood/Skills emoji gone from index.html"
assert "🩸" in JS and "🤝" in JS, "Blood/Skills emoji gone from app.js"

# --- 2. Client: the post sheet rows + the 221 leftovers. ---------------
assert 'ic.innerHTML = icon;' in JS, "sheet row() still textContents the icon"
for _row in ('row(icon("bookmark"), p.saved',
             'row(icon("folder"), "Save to collection"',
             'row(icon("send"), "Share"',
             'row(icon("repeat"), p.reposted_by_me',
             'row(icon("link"), "Copy link"',
             'row(icon("link"), "Copy public link"',
             'row(icon("download"), "Download"',
             'row(icon("user"), "View profile"',
             'row(icon("plus"), "Follow @"',
             'row(icon("ban"), "Not interested"',
             'row(icon("flag"), "Report"',
             'row(icon("pushpin"), p.is_pinned',
             'row(icon("edit"), "Edit"',
             'row(icon("chart-bar"), "Insights"',
             'row(icon("trash"), "Delete"'):
    assert _row in JS, f"sheet row missing: {_row}"
assert 'row("✕", "Cancel", () => {});' in JS, "Cancel row changed (text char stays)"
for _old in ('row("🔖"', 'row("📁"', 'row("📤"', 'row("🔁"', 'row("🔗"',
             'row("⬇️"', 'row("👤"', 'row("➕"', 'row("🚫"', 'row("⚑"',
             'row("📌"', 'row("✏️"', 'row("📊"', 'row("🗑"'):
    assert _old not in JS, f"sheet emoji row survives: {_old}"
assert 'setStatus(r.pinned ? "Pinned to your profile." : "Pin removed.");' in JS
assert 'draftsBox.textContent = "No drafts yet — write something in the composer and tap Save draft.";' in JS
# Out of scope — the pass did not overreach into these.
assert 'msg.innerHTML = icon("message-circle") + " Message";' in JS, "blood donor Message moved (239: line icon)"
assert 'E("button","pf-msg","💬 Message")' in JS, "portfolio Message moved"
assert '" Tip " + (target.name || "this creator")' in JS, \
    "Tip sheet title moved (243: star is a line icon now)"
assert '  title.innerHTML = kind === "followers" ? icon("users") + " Followers"\n    : icon("user") + " Following";' in JS, \
    "follow-list title moved (243: line icons now)"
assert 'blob.textContent = "💰";' not in JS, "monetization 💰 blob removed by the Settings pass (233)"
assert '["Referral", "link"],' in JS, "monetization check icons moved"  # 233: emoji -> line-icon name
assert 'composerStatus("Write something first, then save it as a draft");' in JS, \
    "composer draft hint moved (243: emoji dropped, wording kept)"
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
print("1. Me + sheet icons OK (blood kept, out-of-scope pins hold)")

# --- 3. CSS: the 222 block — solid surfaces, quiet type, radii. --------
assert "Phase 222" in CSS, "Phase 222 block missing from style.css"
_block = CSS[CSS.index("Phase 222"):CSS.index("Phase 223")]
assert "linear-gradient" not in _block, "gradient survives in 222 block"
assert "radial-gradient" not in _block, "radial wash survives in 222 block"
assert "font-weight: 700" not in _block and "font-weight: 800" not in _block, \
    "a 700+ weight survives in the 222 block"
assert "#view-profile .profile-hero { background: var(--t-card" in CSS, \
    "hero not a solid theme card"
assert "border-radius: 16px 16px 0 0" in _block, "hero radius wrong"
assert "#view-profile .profile-cover { background: var(--t-tile" in CSS, \
    "cover not a solid theme surface"
assert "border-radius: 16px 16px 12px 12px" in _block, "cover radius wrong"
assert "#view-profile .wave-div .wave-line { stroke: var(--ink-faint" in CSS, \
    "wave not a quiet hairline"
assert "stroke-width: 2" in _block and "filter: none" in _block, \
    "wave glow survives"
assert '"wave-div"' in JS and '"wave-fill"' in JS and '"wave-line"' in JS, \
    "wave shape removed (it stays — owner's Nov 13 design)"
assert "0 16px 72px" in CSS, "hero padding pin broken (test_phase106)"
assert "#view-profile .profile-name { font-weight: 600; }" in CSS, \
    "profile name weight wrong"
assert "#view-profile .cam-badge { background: var(--t-acctext" in CSS, \
    "cam badge not a solid accent disc"
assert "#view-profile .blood-badge { background: var(--t-chip" in CSS, \
    "blood badge not a quiet chip"
assert "border-radius: 12px" in _block, "badge radius not 12px"
assert "#view-profile button.wide { margin-top: 12px;" in CSS, \
    "wide button gap not on the grid"
assert "#view-profile .wide.btn { background: var(--t-acctext" in CSS, \
    "Follow not the solid acctext/card pair"
assert "#view-profile .btn:hover { transform: none; }" in CSS, \
    "hover lift survives on the profile"
assert "#view-profile .btn::after { content: none; }" in CSS, \
    "hover sheen survives on the profile"
assert "#view-profile .btn:active { background: var(--t-acctext" in CSS, \
    "active dark flash survives on the profile"
assert "#view-profile .pf-dd-btn { border-radius: 10px; font-weight: 600; }" in CSS, \
    "dropdown button not quiet"
assert "#view-profile .pf-dd-menu { border-radius: 12px;" in CSS, \
    "dropdown menu radius wrong"
assert "#view-profile .profile-edit { gap: 8px; padding: 16px; margin-top: 12px; }" in CSS, \
    "edit form not on the grid"
assert ".hl-row { gap: 12px; }" in CSS, "highlight row gap off-grid"
assert ".hl-ring { border-color: var(--t-acctext" in CSS, \
    "highlight ring not the accent"
assert ".hl-sheet { background: var(--t-card" in CSS, \
    "highlight sheet not a solid theme card"
assert "#reel-sheet .sheet-row { padding: 12px 8px; font-size: 15px; }" in CSS, \
    "sheet row padding off-grid"
print("2. Phase 222 CSS block OK")

# --- 4. Version pins + routes + backup + health + sprite. --------------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=22" + "1") not in HTML
assert "app.js?v=359" in HTML and "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=22" + "1") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=22" + "1") not in BOT
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 359, _health_version()
print("3. version pins + routes + backup + health + sprite OK")

# --- 5. app.js parses + the Node harness proves the Me screen. ---------
r = subprocess.run(["node", "--check",
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
r = subprocess.run(["node", "--check",
                    os.path.join(ROOT, "code/webapp/games.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
h = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase222_me_proof.js"),
                    os.path.join(ROOT, "code/webapp/app.js"),
                    os.path.join(ROOT, "code/webapp/style.css"),
                    os.path.join(ROOT, "code/webapp/index.html")],
                   capture_output=True, text=True)
print(h.stdout)
assert h.returncode == 0, h.stdout + h.stderr
# Negative control: the harness must FAIL on the pre-222 files
# (pinned to ebc6890, "?v=22" + "1") — the checks are discriminating.
tmp = tempfile.mkdtemp()
for _name, _ref in (("app.js", "code/webapp/app.js"),
                    ("style.css", "code/webapp/style.css"),
                    ("index.html", "code/webapp/index.html")):
    _out = subprocess.run(["git", "show", "ebc6890:" + _ref], cwd=ROOT,
                          capture_output=True, text=True)
    assert _out.returncode == 0, _out.stderr
    open(os.path.join(tmp, _name), "w").write(_out.stdout)
h_old = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase222_me_proof.js"),
                        os.path.join(tmp, "app.js"),
                        os.path.join(tmp, "style.css"),
                        os.path.join(tmp, "index.html")],
                       capture_output=True, text=True)
print(h_old.stdout)
assert h_old.returncode != 0, "harness passes on pre-222 code (not discriminating)"
assert "DONE failures=" in h_old.stdout
_n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
assert _n > 0, "negative control reports zero failures"
print("4. node --check + Me harness OK (negative control fails as expected)")

print("PHASE 222 OK (Me + Profile unslop, variant A: quiet chrome)")
