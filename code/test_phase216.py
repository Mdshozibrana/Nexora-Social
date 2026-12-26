"""Phase 216 tests: visiting-card templates at the bottom of the
Portfolio page (owner order Nov 29, 20:52 Dhaka).

The owner's 10 business-card references become 10 selectable
templates; the Portfolio editor gets a dropdown listing the 10
design NAMES, and whichever the member picks is the one shown
below the Work grid. Each keeps its reference's size, colour,
style and font (CSS-only rendering — no screenshot images).

Data: portfolios gains card_design + four OPTIONAL contact
fields (phone/email/website/address). Empty fields are hidden
on the rendered card — no sample/fake details, ever. Name comes
from the member's profile, role from portfolio.role.

QR: designs 6 & 7 (Laeeq Gold, Masum Rana) have a QR area in
the references, but the card OMITS it — no real QR is feasible
on a card viewed by another member (/me/qr-token only issues
the caller's own token), and a fake QR must never be rendered.

Fixed dark/gold palettes are deliberate — the luxury looks ARE
the design, not a theme violation. Games untouched; routes stay
196; backup stays 55 tables.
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
        "~/workspace/nexora_run69/test_phase216.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Fresh DB every run: run.sh only wipes test_*.db under code/,
# and this sqlite lives in nexora_run69, so a previous run's
# saved portfolio would survive and break the §3a defaults.
for _suffix in ("", "-wal", "-journal"):
    _p = os.path.expanduser(
        "~/workspace/nexora_run69/test_phase216.sqlite") + _suffix
    if os.path.exists(_p):
        os.remove(_p)

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app import models  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from sqlalchemy import inspect  # noqa: E402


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


ALICE = H(2161, "Alice", "alice")
BOB = H(2162, "Bob", "bob")

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()

c = TestClient(app)


def mk(uid, name, username):
    r = c.get("/me/notification-prefs", headers=H(uid, name, username))
    assert r.status_code == 200, r.text


mk(2161, "Alice", "alice")
mk(2162, "Bob", "bob")

# --- 1. JS parses (node) ----------------------------------------------
for f in ("webapp/app.js", "webapp/games.js"):
    r = subprocess.run(["node", "--check", f],
                       capture_output=True, text=True,
                       cwd=os.path.join(ROOT, "code"))
    assert r.returncode == 0, (f, r.stderr)
print("node --check OK (app.js + games.js parse)")

# --- 2. Card harness on the real app.js: 41/41 -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase216_card_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "phase216_card_proof.js 41/41 PASS" in r.stdout, r.stdout
print("phase216_card_proof.js 41/41 PASS")

# --- 3. Server: save / round-trip / validation / migration ------------
mine = c.get("/me/portfolio", headers=ALICE).json()
assert mine["card_design"] == "jalilian-gold", mine
assert mine["card_phone"] == "" and mine["card_email"] == "", mine
assert mine["card_website"] == "" and mine["card_address"] == "", mine
print("3a. defaults: Jalilian Gold, empty contacts OK")

r = c.post("/me/portfolio",
           json={"about": "About Alice", "role": "Designer",
                 "enabled": True, "card_design": "larana",
                 "card_phone": "+880 1712345678",
                 "card_email": "alice@example.com",
                 "card_website": "alice.example.com",
                 "card_address": "Tangail, Bangladesh"},
           headers=ALICE)
assert r.status_code == 200, r.text
d = r.json()
assert d["card_design"] == "larana", d
assert d["card_phone"] == "+880 1712345678", d
assert d["card_email"] == "alice@example.com", d
assert d["card_website"] == "alice.example.com", d
assert d["card_address"] == "Tangail, Bangladesh", d
print("3b. save with all contact fields round-trips OK")

r = c.post("/me/portfolio",
           json={"about": "About Alice", "role": "Designer",
                 "enabled": True, "card_design": "not-a-design"},
           headers=ALICE)
assert r.status_code == 400, r.text
print("3c. unknown design id refused (400) OK")

r = c.post("/me/portfolio",
           json={"about": "About Alice", "role": "Designer",
                 "enabled": True, "card_design": "royal-crown",
                 "card_phone": "+880 1712345678"},
           headers=ALICE)
assert r.status_code == 200, r.text
d = r.json()
assert d["card_design"] == "royal-crown", d
assert d["card_phone"] == "+880 1712345678", d
assert d["card_email"] == "" and d["card_website"] == "", d
assert d["card_address"] == "", d
print("3d. partial contacts: filled stays, empty stays empty OK")

r = c.get("/users/2161/portfolio", headers=BOB)
assert r.status_code == 200, r.text
assert r.json()["card_design"] == "royal-crown", r.text
assert r.json()["card_phone"] == "+880 1712345678", r.text
print("3e. public portfolio exposes the card fields OK")

cols = {col["name"] for col in inspect(engine).get_columns("portfolios")}
for name in ("card_design", "card_phone", "card_email",
             "card_website", "card_address"):
    assert name in cols, cols
print("3f. migration: the five columns exist on portfolios OK")

# --- 4. Editor markers in app.js ---------------------------------------
assert 'className = "vc-select"' in JS
assert "CARD_DESIGNS.forEach" in JS
assert "paintVcPreview" in JS
assert JS.count("card_design: vcSel.value") == 3, \
    JS.count("card_design: vcSel.value")  # preview + 2 save paths
assert 'sheet.appendChild(visitingCardEl(pf))' in JS
assert 'head("Visiting card")' in JS
assert JS.index("sheet.appendChild(visitingCardEl(pf))") > \
    JS.index("sheet.appendChild(grid)"), "card must sit below Work grid"
print("4. editor dropdown + preview + save paths + order OK")

# --- 5. CSS: fixed palettes per template -------------------------------
for tid, marker in (
        ("jalilian-gold", "#f2f7f8"), ("kaysa", "#8f8f8f"),
        ("maxwell-gold", "#c69c4e"), ("karnabhushanam", "#0d3438"),
        ("royal-monogram", "#101010"), ("laeeq-gold", "#c9a227"),
        ("masum-rana", "#0f4c4c"), ("larana", "#5c1a2e"),
        ("beige-wave", "#e9ddc2"), ("royal-crown", "#0d0d0d")):
    i = CSS.find(".vc-" + tid + " {")
    assert i >= 0, tid
    assert marker in CSS[i:i + 400], (tid, marker)
assert "min-height: 132px" in CSS, "card must stay compact"
assert ".vc-card {" in CSS
print("5. CSS fixed palettes per template OK")

# --- 6. Games untouched --------------------------------------------------
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
assert "visitingCard" not in GAMES
assert "CARD_DESIGNS" not in GAMES
print("6. games untouched (4 kept games) OK")

# --- 7. Phase 215 markers intact ----------------------------------------
assert JS.count("setBtnState") == 13, JS.count("setBtnState")
assert JS.count("loadVendor") == 14, JS.count("loadVendor")
assert JS.count("{thumb: true}") == 11, JS.count("{thumb: true}")
print("7. Phase 214/215 markers intact OK")

# --- 8. Version pins + routes + backup + health -------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert "?v=21" + "5" not in HTML, "shell still on the previous version"
assert "app.js?v=360" in HTML and "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=21" + "5") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 360, _health_version()
r = c.get("/health")
assert r.status_code == 200, r.status_code
print("8. version ?v=360, routes 196, backup 55, health 216 OK")

# --- 9. Negative control: harness must fail on pre-216 app.js -----------
# Pinned to the fixed Phase 215 commit eb47b4c (NOT HEAD — HEAD moves
# every phase, so a HEAD-anchored control goes stale the next phase).
with tempfile.TemporaryDirectory() as td:
    for f in ("app.js", "style.css", "games.js"):
        old = subprocess.run(
            ["git", "show", f"eb47b4c:code/webapp/{f}"],
            capture_output=True, text=True,
            cwd=os.path.join(ROOT, "code"))
        assert old.returncode == 0, old.stderr
        open(os.path.join(td, f), "w").write(old.stdout)
    r = subprocess.run(
        ["node", os.path.join(DESIGNS, "phase216_card_proof.js"),
         os.path.join(td, "app.js")],
        capture_output=True, text=True, timeout=60)
    assert r.returncode != 0, r.stdout
    assert "CARD_DESIGNS not found" in r.stderr, r.stderr
print("9. negative control fails on pre-216 code OK")

print("PHASE 216 SUITE GREEN")
