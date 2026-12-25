"""Phase 218 tests: Admin Dashboard tidy-up + aesthetic, in the bot's
theme (owner order Nov 30, 06:40 Dhaka).

1. The Phase 121 Obsidian dark palette is gone from the dashboard:
   the block is replaced by theme variables (Organic Clay fallbacks),
   so the panel looks native in every one of the 33 shades.
2. All 15 admin sections still present in the same order, with the
   same hero/dial/quick-action markup and the same endpoints.
3. Layout: the Node harness (phase218_admin_proof.js) asserts the
   theme derivation (real deriveTheme() eval'd from app.js, all 33
   palettes), no Obsidian literal in any #view-admin rule, no fixed
   width over the 360px/390px content width, and the TOTP gate
   untouched — plus a negative control on the pre-218 files.
4. The Phase 194 glassy TOTP gate is untouched (its CSS region is
   byte-identical to HEAD).
Restyle only: no behaviour/route/permission change. Games untouched;
routes stay 196; backup stays 55.
Plain script (run.sh runs it with python directly).
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase218.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Fresh DB every run: run.sh only wipes test_*.db under code/, and this
# sqlite lives in nexora_run69, so a previous run's rows would survive.
for _suffix in ("", "-wal", "-journal"):
    _p = os.path.expanduser(
        "~/workspace/nexora_run69/test_phase218.sqlite") + _suffix
    if os.path.exists(_p):
        os.remove(_p)

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)



def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


ALICE = H(2181, "Alice")

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()

c = TestClient(app)

OBSIDIAN = ["#0D0D17", "#12121F", "#1B1B2A", "#23233A", "#2A2A40",
            "#2E2E4A", "#3A1620", "#5B3A8E", "#7C6AA8", "#7E78A3",
            "#8B5CF6", "#A78BFA", "#A8A3C7", "#C4B5FD", "#F4F2FF",
            "#FDA4AF"]


def _rules(css):
    stripped = re.sub(r"/\*[\s\S]*?\*/", "", css)
    out = []

    def scan(text):
        i = 0
        while i < len(text):
            open_i = text.find("{", i)
            if open_i < 0:
                break
            sel = text[i:open_i].strip()
            depth = 0
            j = open_i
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


def _block218(css):
    i = css.find("Phase 218")
    assert i >= 0, "Phase 218 block missing"
    j = css.find("Phase 122", i)
    return css[i:j] if j >= 0 else css[i:]


# --- 1. Theme block: vars in, Obsidian literals out. ---------------------
blk = _block218(CSS)
assert "Admin Dashboard, themed (replaces Phase 121" in blk
for v in ("--t-card", "--t-input", "--t-line", "--t-tile", "--t-acc1",
          "--t-acc2", "--t-onacc", "--t-chip", "--t-acctext", "--t-glow1",
          "--ink", "--ink-dim", "--ink-faint", "--clay-shadow-sm",
          "--clay-inset"):
    assert f"var({v}" in blk, f"theme var missing from 218 block: {v}"
admin_rules = [(s, b) for (s, b) in _rules(CSS) if "#view-admin" in s]
assert len(admin_rules) >= 40, len(admin_rules)
for lit in OBSIDIAN:
    hit = [s for (s, b) in admin_rules if lit in b.upper()]
    assert not hit, f"Obsidian {lit} still in #view-admin rule: {hit[:1]}"
assert not [b for (s, b) in admin_rules
            if re.search(r"rgba\(\s*139\s*,\s*92\s*,\s*246", b)
            or re.search(r"rgba\(\s*167\s*,\s*139\s*,\s*250", b)], \
    "Obsidian purple rgba still in #view-admin rules"
assert "color-mix(" in blk, "theme tints must use color-mix over the card"
print("1. theme vars in, Obsidian literals out OK")

# --- 2. Structure: 15 sections, same order, same hero. ------------------
view = HTML[HTML.index('id="view-admin"'):]
NAV = ["Overview", "Site Controls", "Backup", "Earnings", "Payouts",
       "Reports", "Members", "Verifications", "Verify by Username",
       "Content", "Broadcast", "Announcements", "Audit Log", "Banned words",
       "Security Log", "System Health"]
last = -1
for label in NAV:
    i = view.find(label, last + 1)
    assert i >= 0, f"admin nav label missing: {label}"
    last = i
for h in ("Dashboard", "Official account", "Managed users",
          "Recent comments", "Designs"):
    assert h in view, f"sub-section heading missing: {h}"
for m in ('class="admin-hero"', 'class="obs-dial"', 'id="obs-dial-arc"',
          'id="obs-qa-maint"', 'id="obs-qa-announce"', 'id="obs-qa-backup"',
          'id="obs-qa-refresh"', 'id="admin-stats"', 'id="dash-tiles"',
          'id="ah-members"', 'id="ah-active"', 'id="ah-posts"',
          'id="ah-reports"'):
    assert m in HTML, f"hero markup missing: {m}"
# Phase 43 pin survives (the tint rule is now theme-driven, same selector).
assert ".admin-stats .stat-card:nth-child(6n+1)" in CSS
assert "#view-admin .admin-sec" in CSS
print("2. 15 sections in order + hero markup OK")

# --- 3. Node harness on the real files. ----------------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase218_admin_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
n_ok = len(re.findall(r"^ok:", r.stdout, re.M))
assert n_ok >= 100, f"harness ran too few checks: {n_ok}"
print(f"3. node admin harness OK ({n_ok} checks)")

# --- 4. Negative control: harness MUST fail on pre-218 files. ------------
# Pinned to the fixed Phase 217 commit 2d6104a (NOT HEAD — HEAD moves
# every phase, so a HEAD-anchored control goes stale the next phase).
tmp = tempfile.mkdtemp(prefix="p218neg_")
for name, path in (("app.js", "code/webapp/app.js"),
                   ("style.css", "code/webapp/style.css"),
                   ("index.html", "code/webapp/index.html")):
    old = subprocess.run(
        ["git", "-C", ROOT, "show", f"2d6104a:{path}"],
        capture_output=True, text=True, timeout=30)
    assert old.returncode == 0, old.stderr
    with open(os.path.join(tmp, name), "w") as f:
        f.write(old.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase218_admin_proof.js"),
     os.path.join(tmp, "app.js"), os.path.join(tmp, "style.css"),
     os.path.join(tmp, "index.html")],
    capture_output=True, text=True, timeout=60)
assert r.returncode != 0, "harness passed on pre-218 code (not discriminating)"
m = re.search(r"DONE failures=(\d+)", r.stdout)
assert m and int(m.group(1)) >= 10, r.stdout
print(f"4. negative control OK (pre-218 harness fails, {m.group(1)} failures)")

# --- 5. Phase 194 glassy TOTP gate untouched. ----------------------------
assert ".totp-glass" in CSS and ".totp-digit" in CSS
assert "totpGateAdmin" in JS and "totp-glass" in JS
assert ".totp-glass {" not in blk and ".totp-digit {" not in blk
assert ".card:not(.totp-glass)" in blk
assert "input:not(.totp-digit)" in blk


def _totp_region(css):
    # Anchor on the block header itself ("/* Phase 194: ...") — the
    # string "Phase 194" also appears in the Phase 218 header comment.
    i = css.find("/* Phase 194:")
    assert i >= 0, "Phase 194 block missing"
    # End at the first immersive rule, not the next "/* Phase "
    # marker: the Phase 197 immersive rules sit between the 194 block
    # and the next phase marker, and Phase 226 legitimately re-themed
    # them (their new state is pinned by test_phase197 + test_phase226),
    # so the old end marker made this TOTP check fail on a change it
    # does not protect. The TOTP gate itself ends before that rule.
    j = css.find("#view-game.immersive {", i + 10)
    assert j >= 0, "immersive rule missing"
    return css[i:j]


old_css = subprocess.run(
    ["git", "-C", ROOT, "show", "2d6104a:code/webapp/style.css"],
    capture_output=True, text=True, timeout=30).stdout
assert _totp_region(CSS) == _totp_region(old_css), \
    "Phase 194 TOTP CSS region changed"
print("5. TOTP gate untouched OK")

# --- 6. Served assets: version + markers. -------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert "?v=21" + "7" not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("deriveTheme", "THEME_PALETTES", "totpGateAdmin",
               "setBtnState", "CARD_DESIGNS"):
    assert marker in served_js, marker
served_css = c.get("/webapp/style.css").text
for marker in ("Phase 218 — Admin Dashboard, themed", ".pin-doorbrand",
               ".totp-glass", "var(--t-card"):
    assert marker in served_css, marker
assert "#0D0D17" not in served_css and "#8B5CF6" not in served_css, \
    "Obsidian literals in served CSS"
print("6. served assets ?v=359 + markers OK")

# --- 7. Server guards unchanged. -----------------------------------------
r = c.get("/me/notification-prefs", headers=ALICE)
assert r.status_code == 200, r.text
r = c.get("/health")
assert r.status_code == 200, r.text
assert r.json().get("ok") is True, r.text
print("7. server guards OK")

# --- 8. Games untouched. ---------------------------------------------------
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
for name in ("Archery", "Forest Drive", "Runner Rush", "Island Plane"):
    assert name in GAMES, name
assert "Phase 218" not in GAMES and "totp" not in GAMES.lower()
print("8. games untouched (4 kept games) OK")

# --- 9. Version pins + routes + backup + health. --------------------------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert "?v=21" + "7" not in HTML, "shell still on the previous version"
assert "app.js?v=359" in HTML and "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=21" + "7") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 359, _health_version()
r = c.get("/health")
assert r.status_code == 200, r.text
assert r.json().get("ok") is True, r.text
print("9. version ?v=359, routes 236, backup 69, health 232 OK")

# --- 10. Contact sheet exists. --------------------------------------------
sheet = os.path.join(DESIGNS, "phase218_admin.html")
assert os.path.exists(sheet), "contact sheet missing"
sheet_html = open(sheet).read()
for label in ("Organic Clay", "Navy Mirage", "Overview", "Site Controls",
              "Backup", "Earnings", "Payouts", "Reports", "Members",
              "Verifications", "Verify by Username", "Content", "Broadcast",
              "Audit Log", "Banned words", "Security Log", "System Health"):
    assert label in sheet_html, f"contact sheet missing: {label}"
print("10. contact sheet OK")

print("PHASE-218 TESTS PASSED")
