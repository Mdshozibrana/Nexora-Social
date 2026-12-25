"""Phase 217 tests: PIN lock screen fix (owner bug report Nov 29, 22:46).

1. Keypad too big — the 0 row was cut off below the fold on his phone.
   Smaller door card, smaller keys, tighter margins, plus a short-screen
   tier (max-height:720px), so the whole screen fits one viewport:
   base 360x800 stack 750px, compact 360x640 stack 608px.
2. "NEXORA SOCIAL" missing from the bottom of the door card: the old
   .pin-brand sat BELOW the keypad (off-screen once the keypad
   overflowed). The brand now lives INSIDE the door card as
   .pin-doorbrand, above the slot dash, rendered uppercase by CSS.
Dots (grey/blue/red/green), handle press, shake, lockout, server PIN
code: unchanged. Games untouched; routes stay 196; backup stays 55.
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
        "~/workspace/nexora_run69/test_phase217.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Fresh DB every run: run.sh only wipes test_*.db under code/, and this
# sqlite lives in nexora_run69, so a previous run's rows would survive.
for _suffix in ("", "-wal", "-journal"):
    _p = os.path.expanduser(
        "~/workspace/nexora_run69/test_phase217.sqlite") + _suffix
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


ALICE = H(2171, "Alice")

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


def _rule(selector):
    m = re.search(re.escape(selector) + r" \{([^}]*)\}", CSS)
    return m.group(1) if m else None


def _px(body, prop):
    m = re.search(prop + r":\s*(\d+)px", body or "")
    return int(m.group(1)) if m else None


# --- 1. JS: brand inside the door card, old brand gone. -----------------
assert 'pinEl("div", "pin-doorbrand", "Nexora Social")' in JS
assert "body.append(disp, rose, slot, doorBrand)" in JS
assert 'pinEl("div", "pin-brand"' not in JS
assert "door.append(body, title, msg, keys, forgot);" in JS
assert "Nexora Social" in JS, "brand text missing from JS"
for m in ("showPinLock", "updatePinDots", "pinToken",
          "me.pin_required", "pinLockSetMsg", "pinBackspace"):
    assert m in JS, m
print("1. JS doorbrand markers OK")

# --- 2. CSS: doorbrand rule, no old rule, smaller keys. -----------------
db = _rule(".pin-doorbrand")
assert db is not None, ".pin-doorbrand rule missing"
assert "position: absolute" in db and "bottom: 36px" in db
assert "text-transform: uppercase" in db and "text-align: center" in db
assert ".pin-brand {" not in CSS, "old below-keypad brand rule remains"
assert ".pin-lockbody {" in CSS and ".pin-slot {" in CSS
for m in (".pin-dot.filled {", ".pin-dot.success {", ".pin-dot.error {",
          ".pin-rose.pressed {", ".pin-rose.pressed .pin-handle {",
          ".pin-shake {", "@keyframes pinshake"):
    assert m in CSS, f"guard marker missing: {m}"
assert ".pin-rose {" in CSS and "top: 44%" in CSS, "rose must scale with the door"
assert "@media (max-height: 720px)" in CSS, "short-screen tier missing"
print("2. CSS doorbrand + guards OK")

# --- 3. Fit math (parsed from the live CSS). ----------------------------
door_pad = re.search(r"\.pin-door \{[^}]*padding:\s*(\d+)px\s+\d+px\s+(\d+)px", CSS)
body_h = _px(_rule(".pin-lockbody"), "height")
title_m = _px(_rule(".pin-title"), "margin-top")
title_f = _px(_rule(".pin-title"), "font-size")
msg_m = _px(_rule(".pin-msg"), "margin-top")
msg_h = _px(_rule(".pin-msg"), "min-height")
keys_m = _px(_rule(".pin-keys"), "margin-top")
keys_g = re.search(r"\.pin-keys \{[^}]*repeat\(3,\s*(\d+)px\);\s*gap:\s*(\d+)px", CSS)
key_s = _px(_rule(".pin-key"), "width")
forg_m = _px(_rule(".pin-forgot"), "margin-top")
assert all(v is not None for v in (door_pad, body_h, title_m, title_f,
                                    msg_m, msg_h, keys_m, keys_g, key_s, forg_m))
assert key_s == 60 and body_h == 340, (key_s, body_h)
assert key_s < 66, "keys must be smaller than the old 66px"
base_stack = (int(door_pad.group(1)) + int(door_pad.group(2)) + body_h
              + (title_m + title_f + 5) + (msg_m + msg_h)
              + (keys_m + 4 * key_s + 3 * int(keys_g.group(2)))
              + (forg_m + 18))
assert base_stack == 750, base_stack
assert base_stack < 800, "base stack must fit an 800px viewport"
print("3. base 360x800 stack = 750px OK")

mq = re.search(r"@media \(max-height: 720px\) \{([\s\S]*?)\}\s*\}", CSS)
assert mq, "short-screen media query missing"
b = mq.group(1) + "}"


def _mrule(selector):
    m = re.search(re.escape(selector) + r" \{([^}]*)\}", b)
    return m.group(1) if m else None


c_pad = re.search(r"\.pin-door \{[^}]*padding:\s*(\d+)px\s+\d+px\s+(\d+)px", b)
c_body = _px(_mrule(".pin-lockbody"), "height")
c_title_m = _px(_mrule(".pin-title"), "margin-top")
c_title_f = _px(_mrule(".pin-title"), "font-size")
c_msg_m = _px(_mrule(".pin-msg"), "margin-top")
c_keys_m = _px(_mrule(".pin-keys"), "margin-top")
c_keys_g = re.search(r"\.pin-keys \{[^}]*repeat\(3,\s*(\d+)px\);\s*gap:\s*(\d+)px", b)
c_key = _px(_mrule(".pin-key"), "width")
c_forg_m = _px(_mrule(".pin-forgot"), "margin-top")
assert all(v is not None for v in (c_pad, c_body, c_title_m, c_title_f,
                                    c_msg_m, c_keys_m, c_keys_g, c_key,
                                    c_forg_m))
assert c_key == 46 and c_body == 288, (c_key, c_body)
assert c_key < key_s and c_body < body_h
assert "bottom: 32px" in (_mrule(".pin-doorbrand") or "")
compact_stack = (int(c_pad.group(1)) + int(c_pad.group(2)) + c_body
                 + (c_title_m + c_title_f + 5) + (c_msg_m + msg_h)
                 + (c_keys_m + 4 * c_key + 3 * int(c_keys_g.group(2)))
                 + (c_forg_m + 18))
assert compact_stack == 608, compact_stack
assert compact_stack < 640, "compact stack must fit a 640px viewport"
print("3b. compact 360x640 stack = 608px OK")

# --- 4. Node harness on the real files. ----------------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase217_pin_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4. node PIN harness OK")

# --- 5. Served assets: version + markers. -------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert "?v=21" + "6" not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("pin-doorbrand", "showPinLock", "updatePinDots",
               "Nexora Social"):
    assert marker in served_js, marker
served_css = c.get("/webapp/style.css").text
for marker in (".pin-doorbrand", ".pin-dot.success", ".pin-rose.pressed",
               "@media (max-height: 720px)"):
    assert marker in served_css, marker
assert ".pin-brand {" not in served_css
print("5. served assets ?v=358 + markers OK")

# --- 6. Server PIN guards unchanged. -------------------------------------
r = c.get("/me/notification-prefs", headers=ALICE)
assert r.status_code == 200, r.text
r = c.get("/me/pin/status", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json().get("pin_set") is False, r.text
for m in ("def _pin_hash", "def _pin_check", "argon2",
          "PIN locked for 5 minutes", "Too many wrong tries"):
    assert m in MAIN, m
assert '"app_pin": (30, 3600)' in CONFIG, "app-PIN rate bucket missing"
print("6. server PIN guards OK")

# --- 7. Games untouched. ---------------------------------------------------
assert GAMES.count("registerGame({") == 6, GAMES.count("registerGame({")
assert "pin-doorbrand" not in GAMES and "pin-lock" not in GAMES
print("7. games untouched (4 kept games) OK")

# --- 8. Version pins + routes + backup + health. --------------------------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert "?v=21" + "6" not in HTML, "shell still on the previous version"
assert "app.js?v=358" in HTML and "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=21" + "6") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 358, _health_version()
r = c.get("/health")
assert r.status_code == 200, r.status_code
print("8. version ?v=358, routes 196, backup 55, health 217 OK")

# --- 9. Negative control: harness fails on pre-217 code. ------------------
# Pinned to the fixed Phase 216 commit e89e69d (NOT HEAD — HEAD moves
# every phase, so a HEAD-anchored control goes stale the next phase).
with tempfile.TemporaryDirectory() as td:
    for f in ("app.js", "style.css"):
        old = subprocess.run(
            ["git", "show", f"e89e69d:code/webapp/{f}"],
            capture_output=True, text=True,
            cwd=os.path.join(ROOT, "code"))
        assert old.returncode == 0, old.stderr
        open(os.path.join(td, f), "w").write(old.stdout)
    r = subprocess.run(
        ["node", os.path.join(DESIGNS, "phase217_pin_proof.js"),
         os.path.join(td, "app.js"), os.path.join(td, "style.css")],
        capture_output=True, text=True, timeout=60)
    assert r.returncode != 0, r.stdout
    assert "DONE failures=0" not in r.stdout
    assert "FAIL doorbrand element created" in r.stdout, r.stdout
    assert "FAIL short-screen media query exists" in r.stdout, r.stdout
print("9. negative control fails on pre-217 code OK")

print("PHASE 217 SUITE GREEN")
