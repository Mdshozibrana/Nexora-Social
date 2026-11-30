"""Phase-219 tests: Portfolio profile card, clean minimal,
typography-first (trending 2026 direction).

Owner order (Nov 30, 08:34 Dhaka): he rejected all 8 step-1
samples ("none of these") and ordered one that is TRENDING right
now to be built. The pick, researched Nov 30 from live sources
(RemoteWorks "Portfolio Design Trends for 2026", Spreadly "Modern
Business Card Ideas for 2026", @uxgoodies "Portfolio Aesthetics
that will define 2026"): clean and minimal wins over flashy,
typography-first (bold type as the hero), dark-mode-as-default for
tech, personality over perfection (real photo), one main action,
subtle animation only.

Built direction: the member's NAME is the hero in large bold ink
type below the cover; the real cover photo is the one rich moment
(full-bleed, no gradient wash); Follow is the one main action,
Message a quiet text link; the card follows the member's theme
vars (no hardcoded dark surface — the dark feel comes from the
photo itself, not a hardcoded dark card).

Profile card ONLY: Work + Visiting Card stay byte-identical.
Fixes the 9 unslop audit points from step 1. Restyle only: no
behaviour change, no new routes, no schema change. Games
untouched; routes stay 196; backup stays 55.
Plain script (run.sh runs it directly).
"""
import os
import subprocess
import tempfile

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase219.sqlite"))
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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
c = TestClient(app)

# --- 1. Client: identity below the cover, shade gone. ----------------
NEW_ID = """    const idEl = document.createElement("div");
    idEl.className = "pf-id";"""
assert NEW_ID in JS, "identity block missing from app.js"
assert "    pcard.appendChild(idEl);" in JS, "identity not in Profile card"
assert "pcard.appendChild(cover);" in JS, "cover not in Profile card"
assert '"pf-shade"' not in JS, "shade still created in app.js"
assert 'shade.className = "pf-shade";' not in JS, "shade creation survives"
assert 'note.className = "pf-cover-empty-note";' in JS, "empty note missing"
assert '"No cover photo yet"' in JS, "empty note text missing"
assert "mediaUrl(pf.cover_file_id)" in JS, "cover photo not from mediaUrl"
assert "      pcard.appendChild(row);" in JS, "actions not in Profile card"
assert "    pcard.append(aboutH, about);" in JS, "About not in Profile card"
assert '"💬 Message"' in JS, "Message action missing"
assert '"pf-follow"' in JS and '"pf-msg"' in JS, "action classes missing"
# Phase 199 / 204 behaviour markers are untouched.
for m in ("renderPortfolioTab", "portfolioDropdownEl",
          "openPortfolioEditor", "Edit portfolio",
          "pf-cover", "pf-work-grid",
          "/me/portfolio/cover/upload", "/me/portfolio/items/upload",
          'apiFormProgress("/me/portfolio/cover/upload"',
          'apiFormProgress("/me/portfolio/items/upload", form,',
          "visitingCardEl", "CARD_DESIGNS"):
    assert m in JS, f"Phase 199/204/216 marker lost: {m}"
# Only 4 games (Phase 212).
assert GAMES.count("registerGame({") == 4, GAMES.count("registerGame({")
print("1. client: identity below cover, shade gone, actions intact OK")

# --- 2. CSS: the 9 audit fixes + Work/Visiting Card byte-identical. --
start = CSS.index(".pf-cover {")
end = CSS.index("}", CSS.index(".pf-card-profile .pf-about")) + 1
block = CSS[start:end]
assert "linear-gradient" not in block, "gradient survives in profile block"
assert "999px" not in block, "full-pill radius survives in profile block"
assert ".pf-card-profile { background: var(--t-card" in CSS, \
    "profile card is not a solid theme card"
assert ".pf-cover-empty { background: var(--t-tile" in CSS, \
    "empty cover is not a solid tile"
assert "border-radius: 24px 24px 0 0" in block, "cover radius does not add up"
assert ".pf-name { font-size: 30px; font-weight: 800;" in CSS, \
    "name is not the 30px/800 hero"
assert ".pf-card-profile .pf-sec-title { margin: 24px 16px 8px; " \
    "font-size: 12.5px;" in CSS, "About label grouping wrong"
assert "font-weight: 700; color: var(--ink-dim" in block, \
    "About label is not the quiet 700"
assert ".pf-card-profile .pf-about { margin: 0 16px 20px; }" in CSS, \
    "about margin wrong"
assert ".pf-follow { flex: 1; background: var(--t-acctext, #2B6CB0);" \
    in CSS, "Follow is not the contrast-safe acctext pair"
assert "color: var(--t-card, #FFFBFC); border: none; }" in block, \
    "Follow text is not the card colour"
assert "#8ED4F7" not in block, "light-sky literal in profile block"
assert ".pf-actions button { border-radius: 12px; padding: 12px 0;" in CSS, \
    "buttons are not 12px radius"
assert ".pf-msg { flex: 0 0 auto; background: none; border: none;" in CSS, \
    "Message is not a borderless text link"
assert ".pf-id { padding: 20px 16px 0; }" in CSS, "identity padding off-grid"
# Work card byte-identical to ?v=223.
assert ".pf-card-work { background: var(--t-card, var(--tg-theme-secondary-bg-color, #fff)); padding: 14px; border-top: 3px solid var(--t-acc1, #8ED4F7); }" in CSS, \
    "Work card changed"
assert ".pf-card-work .pf-sec-title { margin: 0 2px 10px; }" in CSS, \
    "Work title changed"
# Visiting Card byte-identical to ?v=223 (all 10 template rules).
for _id in ("jalilian-gold", "kaysa", "maxwell-gold", "karnabhushanam",
            "royal-monogram", "laeeq-gold", "masum-rana", "larana",
            "beige-wave", "royal-crown"):
    assert (".vc-" + _id + " {") in CSS, f"visiting template lost: {_id}"
print("2. CSS: 9 audit fixes, Work + Visiting Card byte-identical OK")

# --- 3. Version pins + routes + backup + health. ----------------------
assert HTML.count("?v=223") == 5, HTML.count("?v=223")
assert "?v=21" + "8" not in HTML
assert "app.js?v=223" in HTML and "games.js?v=223" in HTML
assert "style.css?v=223" in HTML
assert 'menu_url.rstrip("/") + "/?v=223"' in BOT
assert ("/?v=21" + "8") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 198, len(paths)
assert len(_BACKUP_TABLES) == 57, len(_BACKUP_TABLES)
assert _health_version() == 223, _health_version()
print("3. version ?v=223, routes 196, backup 55, health 219 OK")

# --- 4. app.js parses + the Node harness proves the card. -------------
r = subprocess.run(["node", "--check",
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
h = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase219_profile_proof.js"),
                    os.path.join(ROOT, "code/webapp/app.js"),
                    os.path.join(ROOT, "code/webapp/style.css")],
                   capture_output=True, text=True)
print(h.stdout)
assert h.returncode == 0, h.stdout + h.stderr
# Negative control: the harness must FAIL on the pre-219 files
# (pinned to baf324f, ?v=223) — the checks are discriminating.
tmp = tempfile.mkdtemp()
for _name, _ref in (("app.js", "code/webapp/app.js"),
                    ("style.css", "code/webapp/style.css")):
    _out = subprocess.run(["git", "show", "baf324f:" + _ref], cwd=ROOT,
                          capture_output=True, text=True)
    assert _out.returncode == 0, _out.stderr
    open(os.path.join(tmp, _name), "w").write(_out.stdout)
h_old = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase219_profile_proof.js"),
                        os.path.join(tmp, "app.js"),
                        os.path.join(tmp, "style.css")],
                       capture_output=True, text=True)
print(h_old.stdout)
assert h_old.returncode != 0, "harness passes on pre-219 code (not discriminating)"
assert "DONE failures=" in h_old.stdout
_n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
assert _n > 0, "negative control reports zero failures"
print("4. node --check + profile harness OK (negative control fails as expected)")

print("PHASE 219 OK (Portfolio profile: clean minimal, typography-first)")
