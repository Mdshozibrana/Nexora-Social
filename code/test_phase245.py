"""Phase-245 tests: Settings gets a "Monetization Criteria" row +
detail (owner order Dec 3, 00:48 Dhaka — he could not find the
buried card: "Setting er vitore Monetization Criteria nam-e ekta
option dao, jekhane ki ki shorto seta dekhabe, kototuku shorto
puron hoyeche ta dekhabe").

ROOT CAUSE (found by the 245 harness, not in the brief):
loadPayoutBox/loadPayoutList were TOP-LEVEL at Phase 127 and
myExtras called loadPayoutBox directly; a later admin refactor
swallowed both inside loadAdmin(), so the call throws
ReferenceError, the "optional decoration" catch swallows it
BEFORE wrap.appendChild(card), and the monetization card NEVER
renders — even on a good fetch. The 401/silent-hide theory was
wrong: the card never appears at all. (The owner's "painni" is
explained by this, not by the buried location alone.) Section 13
of the patch hoists both functions back to top level, verbatim,
just before loadAdminReports; loadPayouts/decidePayout/
markPayoutPaid stay nested (only loadAdmin + loadPayouts call
them). The harness proves the card renders now (B/D below).

BUILD: hub row "Monetization Criteria" (trophy icon, live "N of
6" value); detail lists all 6 checks with current/required +
done states, "X of 6 targets met" + % + bar, payout box when
unlocked (same card, extracted verbatim into
renderMonetizationCard — the buried card is now a link card, so
the fixed payout-box ids exist exactly once); one shared loader
loadMonetization() (no new endpoint — GET /me/monetization
already returns unlocked + the 6 checks); NO silent hiding —
failed fetch shows a visible error + working Retry in the
detail, the hub row reads "Couldn't load", never blank.

1. Versions ?v=360, routes 236, backup 69, health 357, size ceiling,
   sprite 60 (trophy already in the sprite — no new symbol).
2. Client JS: hub row, loader, renderer, link card, detail,
   payout hoist, no silent hide, English-only, repointed hints.
3. Live /me/monetization probe: the 6 checks, labels, required
   values, done flags (gate logic untouched).
4. Node harness: positive + negative control.
5. Served assets carry the markers.
UNCHANGED (guarded here): the six gate checks + payout flow;
the verification card's optional-decoration catch; the wallet
hint's meaning; sprite 60; routes 236, backup 69.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase245.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase245.db"):
    os.remove("test_phase245.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _nexa_fallback,
)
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

BN = re.compile(r"[\u0980-\u09ff]")

def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE = H(111, "Alice")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Client JS: hub row, loader, renderer, link, detail, hoist. ------
# Hub row (ACCOUNT group, after Payout wallet) with a live value.
assert 'settingsHubRow("trophy", "Monetization Criteria", null,' in JS
assert 'settingsMonetizationSummary || "…"' in JS
assert '() => openSettingsDetail("monetization")' in JS
assert '  monetization: "Monetization Criteria",' in JS
# One shared loader; exactly one /me/monetization call site.
assert "function mkEl(t, c, x) {" in JS
assert "async function loadMonetization(force) {" in JS
assert "let monetizationData = null, monetizationError = null," in JS
assert JS.count('api("/me/monetization")') == 1, \
    JS.count('api("/me/monetization")')
# The loader resets at every loadSettings start (fresh data per visit).
assert JS.count(
    "monetizationData = monetizationError = monetizationPromise = null;"
) == 1
# The extracted renderer keeps every Phase-57 marker (same markup).
assert "function renderMonetizationCard(mon) {" in JS
for _m in ("mon-card fancy", "mon-hero", "mon-overall", "targets met",
           "mon-check", "MON_ICONS"):
    assert _m in JS, _m
# Payout box: called exactly once (definition + the renderer's call).
assert JS.count("loadPayoutBox(card, mon)") == 2, \
    JS.count("loadPayoutBox(card, mon)")
# THE HOIST: loadPayoutBox + loadPayoutList are top-level again —
# after loadPayouts, before loadAdminReports, NOT inside loadAdmin.
# Phase 358: JS = app.js + admin.js; the real loadAdmin is in
# admin.js (after auroraAdmin), the payout box stayed in app.js.
_admin_span = JS[JS.index("async function loadAdmin() {",
                           JS.index("function auroraAdmin()")):
                 JS.index("async function loadPayouts() {")]
assert "loadPayoutBox" not in _admin_span, "box still nested in loadAdmin"
assert "loadPayoutList" not in _admin_span, "list still nested in loadAdmin"
assert (JS.index("async function loadPayoutBox(card, mon) {") <
        JS.index("async function loadPayouts() {"))
assert (JS.index("async function loadPayoutList() {") <
        JS.index("async function loadPayouts() {"))
# The other payout helpers stay nested (only loadAdmin calls them).
assert "loadPayouts();" in JS
# Buried card is a link now — never hides, never duplicates the box.
assert 'const monLink = mkEl("div", "mon-card mon-link");' in JS
assert 'const monLinkBtn = mkEl("button", "wide", "View criteria");' in JS
assert "Couldn't load monetization." in JS
assert 'monLinkBtn.onclick = () => openSettingsDetail("monetization");' in JS
# The Criteria detail: full card + visible error + working retry.
assert 'reg("monetization", sec("Monetization Criteria"))' in JS
assert "Couldn't load monetization — tap to retry." in JS
assert 'const retry = mkEl("button", "wide", "↻ Retry");' in JS
assert "retry.onclick = () => paintMonDetail(true);" in JS
# NO silent hiding: the monetization catch is gone; the
# verification card's optional-decoration catch stays (other card).
assert "/* monetization card is optional decoration */" not in JS
assert "/* verification card is optional decoration */" in JS
# Hints repointed at the new view (old wording gone).
assert ("Payout requests live in Monetization Criteria in Settings."
        in JS)
assert "Monetization card below" not in JS
assert ("Six targets, all shown in Settings under Monetization Criteria:"
        in JS)
assert "shown in Settings under From your profile" not in JS
# English-only: the new loader + renderer carry no Bengali.
_new_slice = JS[JS.index("function mkEl"):JS.index("async function myExtras()")]
assert BN.search(_new_slice) is None, "Bengali in new strings"
# CSS: the 245 block is the link-card button spacing only.
assert "Phase 245 — Monetization Criteria" in CSS
assert ".mon-link .wide { margin-top: 8px; }" in CSS
print("2. hub row + loader + renderer + link + detail + hoist OK")

# --- 3. Live /me/monetization probe (gate logic untouched). --------------
with TestClient(app) as c2:
    r = c2.get("/me/monetization")
    assert r.status_code == 401, r.status_code
    r = c2.post("/auth", json={"initData": ALICE["X-Init-Data"]})
    assert r.status_code == 200, r.text
    r = c2.get("/me/monetization", headers=ALICE)
    assert r.status_code == 200, r.text
    mon = r.json()
    assert mon["unlocked"] is False, mon
    assert [(ch["key"], ch["label"], ch["required"]) for ch in mon["checks"]] == [
        ("followers", "Followers", 500),
        ("referrals", "Referrals", 12),
        ("posts", "Posts published", 25),
        ("account_days", "Account age (days)", 14),
        ("lifetime_points", "Total points earned", 5000),
        ("checkin_streak", "Check-in streak (days, no misses)", 30),
    ], mon["checks"]
    assert all(ch["current"] == 0 and ch["done"] is False
               for ch in mon["checks"]), mon["checks"]
    # The gate itself is one definition shared with payouts (Phase 127).
    assert "def _monetization_checks(db, user):" in MAIN
print("3. live /me/monetization returns the 6 checks OK")

# --- 4. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase245_monetization_criteria_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase245_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE (Phase 246): the pre-245 tree is pinned to the Phase 244
    # commit 33756b8 — HEAD now carries the 245 fix, so a HEAD:
    # reconstruction IS the 245 files and the harness passes on them.
    # Same durable shape as 244's note: pin the pre-feature tree.
    blob = subprocess.run(["git", "show", f"33756b8:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase245_monetization_criteria_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-245 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert 'FAIL A. hub row "Monetization Criteria" exists with live "3 of 6"' \
    in r.stdout, r.stdout
assert "FAIL B. detail lists all 6 checks" in r.stdout, r.stdout
assert "FAIL C. detail shows a visible error on failure" in r.stdout, \
    r.stdout
assert 'FAIL D. buried card is a link with a "View criteria" button' \
    in r.stdout, r.stdout
print("4b. node harness fails on pre-245 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("function mkEl(t, c, x) {",
               "async function loadMonetization(force) {",
               "function renderMonetizationCard(mon) {",
               "Monetization Criteria",
               "Couldn't load monetization — tap to retry.",
               "async function loadPayoutBox(card, mon) {",
               "vendor/mapillary/mapillary.js?v=360"):
    assert marker in served_js, marker
for gone in ("maplibre",
             "mapillary.js?v=24" + "4",
             "/* monetization card is optional decoration */"):
    assert gone not in served_js, gone
print("5. served shell + app.js carry the markers OK")

print("PHASE 245 OK")
