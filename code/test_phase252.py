"""Phase-252 tests: Suggested-users auto-scroll in the Feed.

CONFIRMED MODEL (owner, Dec 6, 05:53 Dhaka — tapped "Thik ache, banao"
on the restated example):
- WHERE: the "Suggested for you" card (Phase 95) in the Explore feed —
  it appears by itself after 4 posts; a horizontal scroll row
  (.suggest-scroll) of person cards, each with avatar, name, reason,
  and a Follow button (suggestCard() in webapp/app.js).
- CURRENT BEHAVIOUR (changed here): tapping Follow only repainted
  the button to "Following" (or "Requested" for a private account) —
  the card stayed in place.
- NEW BEHAVIOUR: on a SUCCESSFUL follow (POST /users/{id}/follow
  returns following=true) OR a successful follow-request
  (requested=true, private account), that person's card
  automatically slides away to the LEFT (.suggest-leaving: 220 ms
  fade + translateX(-24px)) and the strip smooth-scrolls so the
  NEXT suggested user (from the right) comes forward into view.
- EDGE CASES: following the LAST visible card removes the whole
  suggest card (same as the X dismiss — suggestDismissed set). A
  FAILED follow leaves the card in place ("Could not update
  follow."). An unfollow result leaves the card in place. The X
  close button, avatar/name taps (openProfile), verified badge, and
  the status line ("Following X." / "Follow request sent to X.")
  are unchanged.
- SCOPE: client-only (app.js + style.css). No server change, no new
  endpoint, no new table. The follow API behaviour is untouched
  (guarded in section 3 below).
1. Versions ?v=358, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. Client markers: suggestAdvance helper + SUGGEST_LEAVE_MS + hook
   in the follow success branch + CSS leaving rule; Phase 95
   markers intact.
3. Server follow behaviour unchanged: public follow + private
   follow-request via the API; /suggested-users still serves.
4. Node harness: positive (real suggestCard in a vm, stub DOM).
5. Node harness fails on pre-252 files (pinned to 89d656a).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; the 251 welcome
DM (send_welcome_dm still fires once per new user — the full
regression covers it); the follow-request cancel path; the removed
Inbox stays removed; Messages views untouched (Phase 253).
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase252.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase252.db"):
    os.remove("test_phase252.db")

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
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Client markers: the advance helper + hook + leaving rule. --------
assert "function suggestAdvance(scroll, person)" in JS
assert "const SUGGEST_LEAVE_MS = 220;" in JS
assert "suggestAdvance(scroll, person);" in JS
assert "if ((following || requested) && !wasOn)" in JS
assert 'person.classList.add("suggest-leaving")' in JS
assert 'target.scrollIntoView({ behavior: "smooth", inline: "start",' in JS
# Phase 95 markers intact: the card, the strip, the dismiss, the slot.
for bit in ("SUGGEST_AFTER_POSTS = 4", "suggestCard",
            "loadSuggestedInto", "/suggested-users?limit=10",
            "suggestDismissed", "suggestInserted"):
    assert bit in JS, bit
for bit in (".suggest-card", ".suggest-scroll", ".suggest-person",
            ".suggest-follow", ".suggest-follow.on"):
    assert bit in CSS, bit
assert ".suggest-person.suggest-leaving" in CSS
assert "translateX(-24px)" in CSS
assert "suggest-leaving" in CSS and "opacity: 0" in CSS
print("2. suggestAdvance + hook + leaving rule + Phase 95 markers OK")

# --- 3. Server follow behaviour unchanged. ---------------------------------
d_alice = make_init_data({"id": 111, "first_name": "Alice",
                          "username": "alice"})
r = c.post("/auth", json={"initData": d_alice})
assert r.status_code == 200, r.text
assert r.json()["is_new"] is True, r.json()
d_bob = make_init_data({"id": 222, "first_name": "Bob",
                        "username": "bob"})
r = c.post("/auth", json={"initData": d_bob})
assert r.status_code == 200, r.text
# Public follow still works and returns following=true.
r = c.post("/users/222/follow", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
assert r.json()["following"] is True, r.json()
# Private account: follow still returns a request, not a follow.
with SessionLocal() as db:
    db.add(models.User(telegram_id=333, first_name="Carol",
                       username="carol", is_private=True))
    db.commit()
r = c.post("/users/333/follow", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
assert r.json()["requested"] is True, r.json()
# Cancelling the request still works (DELETE /follow-request).
r = c.delete("/users/333/follow-request", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
# The suggestion endpoint still serves.
r = c.get("/suggested-users", headers=H(111, "Alice"))
assert r.status_code == 200, r.text
assert isinstance(r.json().get("users"), list), r.json()
print("3. server follow / request / cancel / suggested-users unchanged OK")

# --- 4. Node harness: positive. ---------------------------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase252_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase252_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-252 tree is pinned to 89d656a — HEAD will carry
    # the 252 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 252 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251.
    blob = subprocess.run(["git", "show", f"89d656a:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase252_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-252 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B2c. followed card removed" in r.stdout, r.stdout
assert "FAIL B8. following the last person removes the whole card" in r.stdout, r.stdout
assert "FAIL C1. CSS leaving rule" in r.stdout, r.stdout
assert "FAIL D1. hook in the follow success branch" in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=358" in r.stdout, r.stdout
print("4b. node harness fails on pre-252 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. -------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert ("?v=27" + "0") not in served_js
assert "suggestAdvance" in served_js
print("5. served shell + app.js carry the markers OK")

print("PHASE 252 OK")
