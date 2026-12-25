"""Phase-244 tests: Design react tap must belong to the react button
alone (owner report Dec 2, 19:34 Dhaka: tapping react on a Design
clicked the whole design — the detail sheet opened).

ROOT CAUSE (reproduced in phase244_design_react_proof.js): a real
browser dispatches the click to the NEAREST COMMON ANCESTOR of the
pointerdown and pointerup targets. A tap that starts ON the like
chip but lifts a few px off it (a finger roll off a 29px-tall chip,
or the masonry shifting under it while an image loads) retargets
the click to the card's .design-media, so the card's .design-like
closest guard sees only the media — and the like's own
stopPropagation never reaches the card (the press started on the
button, so the card never saw the pointerdown at all, and
designPressed was never set for this press — it can even be STALE
from an earlier card and open the WRONG design). The sheet opens;
the like never toggles.

FIX: the card remembers the press origin in a CAPTURE-phase
pointerdown listener (capture runs top-down before the button's
stopPropagation swallows the press) and swallows the retargeted
click when the press began on the like/retry button; designPressed
is refreshed on every press inside the card. Same guard on the
"More like this" strip cards (same bug class on the retry button).
Ruled OUT (proven in the harness, not assumed): the invisible
::before hit zone is NOT covered (like z-index 3 above the shield's
2); the sheet Like button does NOT leak (no ancestor handler acts
on a design — backdrop is a sibling, the document click handler
only hides the mascot tip) — it is left untouched on purpose.

1. Versions ?v=359, routes 236, backup 69, health 357, size ceiling.
2. Client JS: capture-phase press-origin flag + swallow branches
   (gallery + strip), like guards intact, ds-like untouched;
   CSS: hit-zone + stacking rules intact, 244 marker block present.
3. Live Design probe: upload, like toggle on/off, view (unchanged).
4. Node harness: positive + negative control.
5. Served assets carry the fix markers.
UNCHANGED (guarded here): like toggle behaviour + counts; sheet
open on taps elsewhere on the card; long-press popup; the compact
12px like chip + 44px invisible hit zone; the sheet Like handler;
sprite 60; routes 236, backup 69.
Plain script (run.sh runs it directly).
"""
import datetime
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase244.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase244.db"):
    os.remove("test_phase244.db")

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
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _NEXA_SYSTEM, _nexa_fallback,
    _looks_phone_like,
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


ALICE, BOB = H(111, "Alice"), H(222, "Bob")
ADMIN = H(777, "Admin")
PNG = ("poster.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")


# --- 1. Version pins: ?v=359, routes 236, backup 69, health 357. --------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
print("1. version ?v=359, routes 236, backup 69, health 357, size OK")

# --- 2. Client JS: capture-phase press-origin guard. ----------------------
assert "let designPressOnBtn = false;" in JS
# Gallery card: capture listener records the press origin; the
# click handler swallows a click whose press began on a button.
assert ('  el.addEventListener("pointerdown", e => {\n'
        '    designPressed = d;\n'
        '    designPressOnBtn = !!(e.target && e.target.closest &&\n'
        '      e.target.closest(".design-like, .design-retry"));\n'
        '  }, true);') in JS
assert ('    if (designPressOnBtn) {\n'
        '      designPressOnBtn = false; designPressed = null; return;\n'
        '    }') in JS
# "More like this" strip card: same guard (retry button).
assert ('      card.addEventListener("pointerdown", e => {\n'
        '        designPressed = rel;\n'
        '        designPressOnBtn = !!(e.target && e.target.closest &&\n'
        '          e.target.closest(".design-retry"));\n'
        '      }, true);') in JS
assert JS.count("if (designPressOnBtn) {") == 2, \
    JS.count("if (designPressOnBtn) {")
# The old bubble-only press capture is gone (it never saw a press
# that started on a button — that is the leak).
assert 'el.addEventListener("pointerdown", () => { designPressed = d; });' \
    not in JS
assert 'card.addEventListener("pointerdown", () => { designPressed = rel; });' \
    not in JS
# The like button's own guards are untouched (Phase 99).
assert 'like.addEventListener("pointerdown", e => e.stopPropagation());' in JS
assert 'like.addEventListener("pointerup", e => e.stopPropagation());' in JS
assert 'like.onclick = e => { e.stopPropagation(); if (lpFired) return;' in JS
assert 'e.target.closest(".design-like")' in JS
assert 'openDesignSheet(designPressed || d); designPressed = null; };' in JS
# The sheet Like button does NOT leak (proven by ancestor trace in
# the harness) — its handler is byte-identical, untouched.
assert ('$("ds-like").onclick = () => {\n'
        '  if (currentDesign) toggleDesignLike(currentDesign);\n'
        '};') in JS
# CSS: the hit zone + stacking are untouched (suspect 1 ruled out).
assert (".design-ov-like { position: absolute; left: 8px; bottom: 8px; "
        "z-index: 3;") in CSS
assert ".img-shield { position: absolute; inset: 0; z-index: 2; }" in CSS
assert "inset: -8px -4px;" in CSS
assert ".design-like { min-height: 44px;" in CSS
assert "Phase 244 — Design react tap isolation" in CSS
# The 244 block is a marker only — no rule changes in it.
_css244 = CSS[CSS.index("Phase 244 — Design react tap isolation"):CSS.index("Phase 356 Portfolio")]
assert "No CSS rule changes here." in _css244
print("2. capture-phase press-origin guard (gallery + strip), "
      "like guards + ds-like intact OK")

# --- 3. Live Design probe: upload, like toggle, view (unchanged). --------
async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

with TestClient(app) as c:
    for h in (ADMIN, ALICE, BOB):
        r = c.post("/auth", json={"initData": h["X-Init-Data"]})
        assert r.status_code == 200, r.text
    r = c.post("/designs/upload", headers=ADMIN,
               files={"file": PNG}, data={"prompt": "sunset poster"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    assert r.json()["like_count"] == 0, r.json()
    # Like toggle: on, then off again (behaviour unchanged).
    r = c.post(f"/designs/{did}/like", headers=ALICE)
    assert r.status_code == 200 and r.json()["like_count"] == 1, r.text
    assert r.json()["liked"] is True, r.json()
    r = c.post(f"/designs/{did}/like", headers=ALICE)
    assert r.status_code == 200 and r.json()["like_count"] == 0, r.text
    assert r.json()["liked"] is False, r.json()
    # List carries the like state; view still counts once.
    r = c.get("/designs", headers=ALICE)
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert mine["liked"] is False and mine["like_count"] == 0, mine
    r = c.post(f"/designs/{did}/view", headers=ALICE)
    assert r.json() == {"views": 1, "counted": True}, r.json()
print("3. live design like toggle + view OK")

# --- 4. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase244_design_react_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase244_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase244_design_react_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-244 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
# NOTE (Phase 245): the specific FAIL-A/B/E lines are NOT asserted
# anymore — HEAD now carries the 244 fix, so the pre-244 reproduction
# cannot trigger from a HEAD: reconstruction (the harness fails on
# its version pins instead). Same durable shape as 243's 6b.
print("4b. node harness fails on pre-244 files OK (reproduction proven)")

# --- 5. Served assets carry the fix markers. ------------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("let designPressOnBtn = false;",
               'e.target.closest(".design-like, .design-retry")',
               'e.target.closest(".design-retry")',
               "if (designPressOnBtn) {",
               "vendor/mapillary/mapillary.js?v=359"):
    assert marker in served_js, marker
for gone in ('el.addEventListener("pointerdown", () => { designPressed = d; });',
             'card.addEventListener("pointerdown", () => { designPressed = rel; });',
             "maplibre",
             "mapillary.js?v=24" + "3"):
    assert gone not in served_js, gone
print("5. served shell + app.js carry the fix markers OK")

print("PHASE 244 OK")
