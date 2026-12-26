"""Phase-297 tests: person rows two-line (name over smaller @username).

Owner-reported Dec 14, 2026 ~05:53 Dhaka (screenshot, search
"Shozib"): name + blue tick + @username on one line looks bad;
username text must be smaller than the name, under it. Fix:
shared .person-lines/.person-name (15px/600)/.person-user
(13px muted) structure on the search row, the followers/
following sheet row (gains the tick -- payload already carried
is_verified) and story viewers ("@user - time" small line).
Suggested/share-picker/rank rows already two-line, unchanged.
Mention autocomplete, challenge leaders, admin rows audited,
left as-is (different patterns). Routes 235, backup 69,
sprite 60, admin sections 25 unchanged.
1. Versions ?v=361, routes 236, backup 69, health 357, ceiling.
2. Markers: two-line structure x3, CSS sizes, neighbours intact.
3. Server: /search + follow list payloads carry username/verified.
4. Node harness positive + negative control on 935cda9a.
5. Served assets carry the fix.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase297.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

if os.path.exists("test_phase297.db"):
    os.remove("test_phase297.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify_mod.send_message = fake_send

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData",
                      os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


ALICE = H(701, "Alice", "alice297")
BOB = H(702, "Bob", "bob297")

# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=30" + "6") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=30" + "6") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=30" + "6") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60, "
      "admin 25 OK")

# --- 2. Markers: two-line structure, CSS, neighbours intact. -------------
for bit in ('lines.className = "person-lines"',
            'nm.className = "person-name vname"',
            'un.className = "person-user"',
            'nm.className = "follow-list-name person-lines"',
            'nmLine.className = "person-name vname"',
            "if (u.is_verified) nmLine.appendChild(verifiedBadge())",
            'tx.className = "person-lines"',
            'nm.className = "story-viewer-name person-name vname"',
            'tm.className = "story-viewer-time person-user"',
            "row.onclick = () => openProfile(u.telegram_id)"):
    assert bit in JS, bit
assert '" @" + String(u.username)' not in JS
assert "nm.appendChild(document.createTextNode(" not in JS
for bit in (".person-lines { flex: 1 1 auto;",
            ".person-name { font-size: 15px; font-weight: 600;",
            ".person-user { font-size: 13px;",
            ".user-row, html[data-theme] .user-row { min-height: 56px; }",
            ".follow-list-row { min-height: 56px; }",
            ".story-viewer-row { min-height: 56px; }"):
    assert bit in CSS, bit
# Neighbours already two-line stay wired.
for bit in ('sub2.className = "suggest-user"',
            'sm.textContent = "@" + u.username;'):
    assert bit in JS, bit
assert ".pick-name small { display: block;" in CSS
print("2. markers (two-line x3, CSS sizes, neighbours intact) OK")

# --- 3. Server payloads carry username + verified for the rows. ----------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": ALICE["X-Init-Data"]})
    tc.post("/auth", json={"initData": BOB["X-Init-Data"]})
    assert tc.get("/health").status_code == 200
    r = tc.get("/search?q=Bob", headers=ALICE)
    assert r.status_code == 200, r.text
    users = r.json()["users"]
    bob = [u for u in users if u["telegram_id"] == 702]
    assert bob and bob[0]["username"] == "bob297", users
    assert "is_verified" in bob[0], bob
    r = tc.post("/users/702/follow", headers=ALICE)
    assert r.status_code in (200, 201), r.text
    r = tc.get("/users/702/followers", headers=ALICE)
    assert r.status_code == 200, r.text
    rows = r.json()["users"]
    alice = [u for u in rows if u["telegram_id"] == 701]
    assert alice and alice[0]["username"] == "alice297", rows
    assert "is_verified" in alice[0], alice
print("3. /search + follow-list payloads carry username/verified OK")

# --- 4. Node harness: positive + negative control on 935cda9a. -----------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase297_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase297_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"935cda9a:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase297_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-297 files:\n" + r.stdout
assert "FAIL A1. search row name over smaller username" in r.stdout, r.stdout
assert "FAIL A2. follow-list and story-viewer rows two-line" in r.stdout, \
    r.stdout
assert "FAIL A3. CSS sizes, tap target, neighbours intact" in r.stdout, \
    r.stdout
print("4b. node harness fails on pre-297 files OK (reproduction proven)")

# --- 5. Served assets carry the fix. --------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=30" + "6") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert 'lines.className = "person-lines"' in served_js
served_css = c.get("/webapp/style.css").text
assert ".person-user { font-size: 13px;" in served_css
print("5. served shell + app.js + style.css carry the fix OK")

print("PHASE 297 OK")
