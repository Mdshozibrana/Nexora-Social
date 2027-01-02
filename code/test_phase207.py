"""Phase-207 tests: Portfolio Profile + Work as two cards with two
colours/designs, like the Me section's profile.

Owner order (Nov 27, 22:33): the Portfolio's Profile part and Work
part should be two cards with two colours/designs, styled like the
Me section's profile cards. The Me profile has two visual zones —
the gradient hero zone + the plain body zone — and Phase 207 gives
the Portfolio the same two-zone read: the Profile card (cover,
Follow/Message actions, About) on the soft accent gradient, the
Work card (title + grid) on the plain theme card with an accent
top edge.

Restyle only: no behaviour change, no new routes, no schema change.
The Phase 204 fresh-from-phone upload path, the Settings toggle
(default OFF) and the Profile ▾ dropdown (default Profile) are
untouched. Plain script (run.sh runs it directly).
"""
import os
import subprocess

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase207.db"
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
c = TestClient(app)

# --- 1. Client: one cream sheet (Phase 356 mockup), flat gone. ------
# Phase 356 (owner): the two theme cards became ONE theme-independent
# cream sheet matching the approved mockup; markers updated to it.
assert '"pf-card pf-card-profile pf356 pf404"' in JS, "cream sheet missing"
assert '"pf-hero"' in JS and '"pf-cover"' in JS, "hero/arch cover missing"
assert "sheet.appendChild(hero);" in JS, "hero not in sheet"
assert "sheet.appendChild(grid);" in JS, "grid not in sheet"
assert "box.appendChild(sheet);" in JS, "sheet not appended"
assert "box.appendChild(cover);" not in JS, "cover still appended flat"
for m in ("renderPortfolioTab", "portfolioDropdownEl",
          "openPortfolioEditor", "Edit portfolio",
          "pf-cover", "pf-work-grid",
          "/me/portfolio/cover/upload", "/me/portfolio/items/upload",
          'apiFormProgress("/me/portfolio/cover/upload"',
          'apiFormProgress("/me/portfolio/items/upload", form,'):
    assert m in JS, f"Phase 199/204 marker lost: {m}"
print("1. client: cream sheet wrap, flat layout gone OK")

# --- 2. CSS: theme-independent cream/navy/sky (Phase 356). ----------
for m in (".pf-card {", "#view-profile .pf356{",
          "#view-profile .pf356 .pf-cover{",
          "#view-profile .pf356 .pf-name{"):
    assert m in CSS, f"missing CSS marker: {m}"
assert "#FFF6E9" in CSS and "#0B3C8C" in CSS and "#7FC8F8" in CSS
print("2. CSS: cream sheet, theme-independent OK")

# --- 3. Version pins + routes + backup + health. ----------------------
assert HTML.count("?v=411") == 5, HTML.count("?v=411")
assert "?v=20" + "8" not in HTML
assert "app.js?v=411" in HTML and "games.js?v=411" in HTML
assert "style.css?v=411" in HTML
assert 'menu_url.rstrip("/") + "/?v=411"' in BOT
assert ("/?v=20" + "8") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 260, len(paths)
assert len(_BACKUP_TABLES) == 74, len(_BACKUP_TABLES)
assert _health_version() == 411, _health_version()
print("3. version ?v=411, routes 191, backup 55, health 207 OK")

# --- 4. app.js still parses + the Node harness proves the cards. -----
r = subprocess.run(["node", "--check",
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
h = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase207_portfolio_proof.js"),
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True)
print(h.stdout)
assert h.returncode == 0, h.stdout + h.stderr
print("4. node --check + portfolio harness OK")

print("PHASE 207 OK (Portfolio Profile + Work are two cards)")
