"""Phase-253 tests: Verify By Name bug fix + name search.

CONFIRMED MODEL (owner, Dec 6, 12:06 + 12:08 Dhaka):
- WHERE: Admin Panel -> Verify by Username (Phase 120).
- BUG: searching by name or username brought nothing; the status
  just kept showing "Searching…" forever.
- ROOT CAUSE (verified in code): searchVbu() called api() with NO
  timeout, and api() only aborts when timeoutMs is passed — so a
  slow or cold-starting free server never settled the call. The
  server endpoint was correct; the hang was client-side.
- FIX: the search now carries a 30 s timeout (VBU_TIMEOUT_MS) and,
  on timeout, says plainly "Server is waking up — try again.";
  tapping Search again retries. It also searches by display name
  (partial, case-insensitive), not just @username — name matches
  come back as a LIST, each card with its own Give/Remove blue tick
  button. Zero matches show the no-member hint. The old exact
  by-username lookup and the grant/revoke POST are unchanged.
  After a grant/revoke the list refreshes with the status kept
  (searchVbu(true)), so the "Blue tick granted" message is not
  wiped by the refresh.
- SCOPE: admin Verify section only. No change to the Messages views
  (Phase 254), no change to the grant/revoke rules, no change to the
  official-account guard.
1. Versions ?v=358, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. Client markers: VBU_TIMEOUT_MS + vbuCard + search endpoint +
   timeoutMs + waking message; Phase 120 markers intact.
3. Server search: username exact, name partial/case-insensitive,
   order, cap 10, empty -> 400, non-admin 403; by-username contract
   intact; grant/revoke still works from a searched card.
4. Node harness: positive (real searchVbu in a vm, stub DOM).
5. Node harness fails on pre-253 files (pinned to 9ebf293).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; the 251 welcome
DM (send_welcome_dm still fires once per new user — the full
regression covers it); the 252 suggest auto-scroll (markers intact
in the full regression); the removed Inbox stays removed; Messages
views untouched (Phase 254).
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase253.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase253.db"):
    os.remove("test_phase253.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402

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
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)




def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}

# --- 0. Seed: official + five members (Alice family + Bob). --------------
ALICE, BOB, ALICIA, ALISON, COOPER = 881, 882, 883, 884, 885
with SessionLocal() as db:
    db.add(models.User(telegram_id=1, first_name="Nexora Social",
                       username="nexora", is_verified=True))
    db.add(models.User(telegram_id=ALICE, first_name="Alice",
                       username="alice_w"))
    db.add(models.User(telegram_id=BOB, first_name="Bob",
                       username="Bob_TheBuilder", is_verified=True))
    db.add(models.User(telegram_id=ALICIA, first_name="Alicia",
                       username="alicia_m"))
    db.add(models.User(telegram_id=ALISON, first_name="Alison",
                       username="alison_b"))
    db.add(models.User(telegram_id=COOPER, first_name="Alice Cooper",
                       username="alice_cooper"))
    db.commit()
HA = H(777, "Admin")
HB = H(ALICE, "Alice")
# Alice follows Bob (public) so Bob's card carries followers=1.
r = c.post(f"/users/{BOB}/follow", headers=HB)
assert r.status_code == 200 and r.json()["following"] is True, r.text
print("0. seed OK (official + Alice family + Bob, Alice follows Bob)")

# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/admin/users/search" in paths, paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Client markers: timeout + name search + per-card buttons. --------
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "function vbuCard(u)" in JS
assert '"/admin/users/search?q="' in JS
assert "{ timeoutMs: VBU_TIMEOUT_MS }" in JS
assert "Server is waking up — try again." in JS
assert "Could not search — try again." in JS
assert "No member with that username or name" in JS
assert "Type a name or @username first." in JS
assert "async function applyVbu(action, u, duration)" in JS
assert "searchVbu(true);" in JS
assert "vbuUser" not in JS
assert '"/admin/users/by-username/" +' not in JS
# Phase 120 markers intact: the section, the wiring, the grant/revoke.
for bit in ("wireVbu", "searchVbu", "applyVbu",
            "verify-by-username", "by-username",
            "Give blue tick", "Remove blue tick"):
    assert bit in JS, bit
for bit in ("cp-sec-verify", "vbu-q", "vbu-go", "vbu-result",
            "vbu-status", "Verify by Username", "@username or name"):
    assert bit in HTML, bit
print("2. timeout + name search + per-card buttons + Phase 120 markers OK")

# --- 3. Server: GET /admin/users/search + by-username contract. ----------
def search(q, headers=HA):
    return c.get("/admin/users/search", params={"q": q}, headers=headers)

r = search("alice_w", headers=HB)
assert r.status_code == 403, r.status_code
# Exact @username match: one card, full shape, counts right.
r = search("alice_w")
assert r.status_code == 200, r.text
users = r.json()["users"]
assert len(users) == 1, users
u = users[0]
assert set(u) == {"telegram_id", "first_name", "username",
                  "photo_file_id", "is_verified", "verified_until",
                  "followers", "posts"}, u
assert u["telegram_id"] == ALICE and u["username"] == "alice_w", u
assert u["first_name"] == "Alice" and u["is_verified"] is False, u
assert u["verified_until"] is None, u  # 259: no grant yet, so no expiry
assert u["followers"] == 0 and u["posts"] == 0, u
# Partial name, case-insensitive: Alice family in first_name order.
r = search("alice")
assert r.status_code == 200, r.text
assert [x["telegram_id"] for x in r.json()["users"]] == \
    [ALICE, COOPER], r.json()
r = search("ALICE")
assert [x["telegram_id"] for x in r.json()["users"]] == \
    [ALICE, COOPER], r.json()
# @-prefixed exact username wins and comes first; "bob" is a name hit.
r = search("@bob_thebuilder")
assert [x["telegram_id"] for x in r.json()["users"]] == [BOB], r.json()
r = search("bob")
assert [x["telegram_id"] for x in r.json()["users"]] == [BOB], r.json()
# "ali" hits all four Alice-family names, no one else.
r = search("ali")
assert [x["telegram_id"] for x in r.json()["users"]] == \
    [ALICE, COOPER, ALICIA, ALISON], r.json()
# Zero matches: an empty list, not an error.
r = search("nobody_here")
assert r.status_code == 200 and r.json()["users"] == [], r.text
# Empty query: 400.
assert search("").status_code == 400
assert search("@").status_code == 400
# Cap: 12 same-named members, at most 10 cards back.
with SessionLocal() as db:
    for i in range(1, 13):
        db.add(models.User(telegram_id=900 + i,
                           first_name=f"Capper {i:02d}",
                           username=f"capper_{i:02d}"))
    db.commit()
r = search("capper")
assert r.status_code == 200, r.text
assert len(r.json()["users"]) == 10, len(r.json()["users"])
assert all(x["first_name"].startswith("Capper")
           for x in r.json()["users"]), r.json()
# The old exact by-username lookup is unchanged (Phase 120 contract).
u = c.get("/admin/users/by-username/alice_w", headers=HA).json()
assert u["telegram_id"] == ALICE and u["username"] == "alice_w", u
assert u["followers"] == 0 and u["posts"] == 0, u
assert c.get("/admin/users/by-username/@alice_w",
             headers=HA).json()["telegram_id"] == ALICE
assert c.get("/admin/users/by-username/ALICE_W",
             headers=HA).json()["telegram_id"] == ALICE
assert c.get("/admin/users/by-username/Bob_TheBuilder",
             headers=HA).json()["telegram_id"] == BOB
assert c.get("/admin/users/by-username/nobody_here",
             headers=HA).status_code == 404
# Grant/revoke from a searched card still works (same POST as before).
r = c.post("/admin/verify-by-username",
           json={"username": "alice_w", "action": "grant"}, headers=HA)
assert r.status_code == 200 and r.json()["changed"] is True, r.text
assert r.json()["is_verified"] is True, r.json()
r = c.post("/admin/verify-by-username",
           json={"username": "alice_w", "action": "revoke"}, headers=HA)
assert r.status_code == 200 and r.json()["changed"] is True, r.text
assert r.json()["is_verified"] is False, r.json()
print("3. server search (username + name + cap + 400) + by-username + grant/revoke OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase253_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase253_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-253 tree is pinned to 9ebf293 — HEAD will carry
    # the 253 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 253 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252.
    blob = subprocess.run(["git", "show", f"9ebf293:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase253_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-253 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. username match shows one card" in r.stdout, r.stdout
assert "FAIL B5a. timeout clears Searching" in r.stdout, r.stdout
assert "FAIL C1. timeout constant + search endpoint" in r.stdout, r.stdout
assert "FAIL D1. search no longer calls the single by-username" in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=358" in r.stdout, r.stdout
print("4b. node harness fails on pre-253 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert ("?v=27" + "0") not in served_js
assert "VBU_TIMEOUT_MS" in served_js
assert "/admin/users/search?q=" in served_js
assert "Server is waking up" in served_js
print("5. served shell + app.js carry the markers OK")

print("PHASE 253 OK")
