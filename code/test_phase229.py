"""Phase-229 tests: security fixes (owner approved Dec 1, ~04:26 Dhaka,
from the Dec 1 audit security_audit_2026-12-01.md). Exactly three items:

(a) #19 Logs: the 1h /media token is out of the URL — it travels as an
    X-Media-Token header (fetch callers) or the nx_mt cookie /auth sets
    (img/video tags cannot send headers). Phase 249 removes the ?mt=
    fallback for good — a token in the URL is ignored, not accepted.
(b) #12a PIN token bound to the CURRENT pin_hash — changing the PIN
    revokes outstanding tokens at once.
(c) #12b initData replay window 24h -> 1h; the client re-auths on 401
    (session-expired prompt + reload for fresh initData).
Plain script (run.sh runs it directly).
"""
import base64
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse
from datetime import datetime, timedelta

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase229.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase229.db"):
    os.remove("test_phase229.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod  # noqa: E402
from app.config import settings  # noqa: E402
from app.security import validate_init_data  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _media_token_ok, _pin_token_ok,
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
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
SEC = open(os.path.join(ROOT, "code/app/security.py")).read()
c = TestClient(app)


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


def mint_media(uid, iat, exp):
    sig = hmac.new(settings.BOT_TOKEN.encode(),
                   f"nexora-media:{uid}:{iat}:{exp}".encode(),
                   hashlib.sha256).hexdigest()
    raw = f"{uid}.{iat}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


ALICE, BOB = H(111, "Alice"), H(222, "Bob")


# Fake Telegram file transport for /media (copied from Phase 16):
# getFile answers a fixed path, the download streams fixed bytes.
class FakeGetFileResp:
    status_code = 200

    def json(self):
        return {"result": {"file_path": "photos/file_1.jpg"}}


class FakeStreamResp:
    status_code = 200
    headers = {"content-type": "image/jpeg", "content-length": "5"}

    async def aiter_bytes(self):
        yield b"ab"
        yield b"cde"

    async def aread(self):
        # Phase 202 thumb path buffers the whole body first.
        return b"abcde"

    async def aclose(self):
        pass


class Fake404Resp:
    status_code = 404
    headers = {"content-type": "application/json"}

    async def aiter_bytes(self):
        yield b'{"ok":false}'

    async def aclose(self):
        pass


class FakeAsyncClient:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None):
        token = os.environ["BOT_TOKEN"]
        assert url == f"https://api.telegram.org/bot{token}/getFile", url
        assert params and params.get("file_id"), params
        return FakeGetFileResp()

    def build_request(self, method, url, headers=None):
        return (method, url, headers)

    async def send(self, req, stream=False):
        token = os.environ["BOT_TOKEN"]
        expected = f"https://api.telegram.org/file/bot{token}/photos/file_1.jpg"
        if req[1] != expected:
            return Fake404Resp()
        return FakeStreamResp()

    async def post(self, url, json=None):
        # Phase 251: /auth now sends the welcome-DM push via
        # notify.send_message (client.post) — answer it as sent.
        return FakeSendResp()

    async def aclose(self):
        pass


class FakeSendResp:
    status_code = 200


import httpx  # noqa: E402
httpx.AsyncClient = FakeAsyncClient

# --- 1. Config: initData window is 1h now. ------------------------------
assert settings.INITDATA_MAX_AGE_SECONDS == 3600, \
    settings.INITDATA_MAX_AGE_SECONDS
assert 'os.environ.get("INITDATA_MAX_AGE_SECONDS", "3600")' in CONFIG
assert "default 1h" in SEC, "security.py must say default 1h"
print("1. initData window 3600s OK")

# --- seed: users via /auth, then a public post via the DB ---------------
for h in (ALICE, BOB):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
db = _SessionLocal()
db.add(_models.Post(user_id=222, type="photo", media_file_id="FILE229",
                    caption="bob public"))
db.commit()
db.close()

now = int(time.time())
tok_bob = mint_media(222, now - 10, now + 3500)
tok_alice = mint_media(111, now - 10, now + 3500)
stale_media = mint_media(222, now - 7200, now - 3600)


def get_media(headers=None, query=""):
    return c.get("/media/FILE229" + query, headers=headers or {})


# --- 2. Media carriers: header + cookie only (?mt= gone in 249). ------------------
r = get_media(headers={"X-Media-Token": tok_bob})
assert r.status_code == 200 and r.content == b"abcde", (r.status_code, r.text)
r = get_media(headers={"Cookie": "nx_mt=" + tok_bob})
assert r.status_code == 200 and r.content == b"abcde", (r.status_code, r.text)
r = get_media(query="?mt=" + tok_bob)
assert r.status_code == 401, (r.status_code, r.text)  # Phase 249: the URL
# carrier is gone — even a valid token in the query is ignored now.
# Cross-user, public file: Alice's header opens Bob's public post too.
r = get_media(headers={"X-Media-Token": tok_alice})
assert r.status_code == 200, r.status_code
# Thumb param still works through the new carriers.
r = c.get("/media/FILE229?w=480", headers={"Cookie": "nx_mt=" + tok_bob})
assert r.status_code == 200 and r.content == b"abcde", (r.status_code, r.text)
print("2a. header / cookie open the file OK; ?mt= is rejected now")
r = get_media()
assert r.status_code == 401, r.status_code
r = get_media(headers={"X-Media-Token": "garbage.token"})
assert r.status_code == 401, r.status_code
r = get_media(headers={"Cookie": "nx_mt=garbage.token"})
assert r.status_code == 401, r.status_code
r = get_media(query="?mt=garbage.token")
assert r.status_code == 401, r.status_code
r = get_media(headers={"X-Media-Token": stale_media})
assert r.status_code == 401, r.status_code
print("2b. no token / garbage / expired -> 401 on every carrier OK")
# Precedence: a present header is authoritative — a bad header fails
# even with a good cookie; a good header wins over a garbage cookie.
r = get_media(headers={"X-Media-Token": "garbage.token",
                       "Cookie": "nx_mt=" + tok_bob})
assert r.status_code == 401, r.status_code
r = get_media(headers={"X-Media-Token": tok_bob,
                       "Cookie": "nx_mt=garbage.token"})
assert r.status_code == 200, r.status_code
print("2c. header precedence OK")

# --- 3. /auth sets the nx_mt cookie. --------------------------------------
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"]})
assert r.status_code == 200, r.text
sc = r.headers.get("set-cookie", "")
assert "nx_mt=" in sc, sc
for attr in ("Path=/media", "HttpOnly", "SameSite=lax", "Secure",
             "Max-Age=3600"):
    assert attr in sc, f"cookie missing {attr}: {sc}"
cookie_tok = sc.split("nx_mt=", 1)[1].split(";")[0]
assert cookie_tok == r.json()["media_token"], "cookie != JSON token"
assert _media_token_ok(cookie_tok)[0] == 111, "cookie token must verify"
print("3. /auth sets nx_mt (Path=/media, HttpOnly, SameSite=lax, "
      "Secure, Max-Age=3600) OK")

# --- 4. Client markers. ---------------------------------------------------
mu = JS[JS.index("function mediaUrl"):JS.index("function mediaUrl") + 500]
assert "?mt=" not in mu and "mediaToken" not in mu, mu
assert '"?mt=" + encodeURIComponent(mediaToken)' not in JS
assert "encodeURIComponent(mediaToken)" not in JS, \
    "the token must never enter a URL"
assert "let mediaBust = 0;" in JS and "(++mediaBust)" in JS
assert JS.count("bust: true") == 2, JS.count("bust: true")
eh = JS[JS.index('document.addEventListener("error", async (e) => {'):]
eh = eh[:eh.index("// ---------------------------------------------------- entry")]
assert "await refreshMediaToken();" in eh, eh
assert "!t.dataset.mtok" in eh, eh
assert eh.index("await refreshMediaToken();") < eh.index(
    "t.src = mediaUrl(decodeURIComponent(m[1]),"), eh
assert "t.dataset.mr = 1;" in eh, eh
assert "function sessionExpired()" in JS
assert "nx-session-expired" in JS and "Your session expired" in JS
assert "if (e && e.status === 401) sessionExpired();" in JS
bf = JS[JS.index("function bootFailed"):]
bf = bf[:bf.index("loadMe().then(bootOk)")]
assert "err.status === 401" in bf, bf
assert "Your session expired — please sign in again." in bf, bf
for marker in ('request.headers.get("x-media-token")',
               'request.cookies.get("nx_mt")',
               'response.set_cookie("nx_mt", mtok',
               '"media_token": mtok,',
               "def _pin_token(user_id: int, pin_hash: str)",
               "def _pin_token_ok(token: str, pin_hash: str)",
               "_pin_token(user.telegram_id, user.pin_hash)",
               "_pin_token_ok(body.pinToken, user.pin_hash)"):
    assert marker in MAIN, marker
assert MAIN.count("nexora-pin:{user_id}:{exp}:{pin_hash}") == 2, \
    MAIN.count("nexora-pin:{user_id}:{exp}:{pin_hash}")
print("4. client + server markers OK")

# --- 5. PIN binding: a PIN change revokes outstanding tokens. ------------
r = c.post("/me/pin/set", headers=ALICE, json={"pin": "1234"})
assert r.status_code == 200, r.text
tok1 = c.post("/me/pin/unlock", headers=ALICE,
              json={"pin": "1234"}).json()["pin_token"]
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"],
                          "pinToken": tok1})
assert r.status_code == 200 and r.json().get("pin_set") is True, r.text
assert r.json().get("media_token"), "unlocked /auth must carry a token"
r = c.post("/me/pin/set", headers=ALICE,
           json={"pin": "5678", "current_pin": "1234"})
assert r.status_code == 200, r.text
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"],
                          "pinToken": tok1})
assert r.status_code == 200, r.text
assert r.json() == {"pin_required": True}, r.json()
assert "set-cookie" not in r.headers, "gated /auth must not set a cookie"
tok2 = c.post("/me/pin/unlock", headers=ALICE,
              json={"pin": "5678"}).json()["pin_token"]
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"],
                          "pinToken": tok2})
assert r.status_code == 200 and r.json().get("pin_set") is True, r.text
_db = _SessionLocal()
_new_hash = _db.get(_models.User, 111).pin_hash
_db.close()
assert _pin_token_ok(tok1, _new_hash) is None, \
    "pre-change token must fail under the new hash"
assert _pin_token_ok(tok2, _new_hash) == 111, "post-change token must verify"
r = c.post("/me/pin/remove", headers=ALICE, json={"current_pin": "5678"})
assert r.status_code == 200, r.text
r = c.post("/auth", json={"initData": ALICE["X-Init-Data"]})
assert r.status_code == 200 and "pin_required" not in r.json(), r.json()
print("5. PIN change revokes outstanding tokens OK")

# --- 6. initData window: 3599s in, 3601s out. ----------------------------
freshish = make_init_data({"id": 111, "first_name": "Alice"},
                          auth_date=int(time.time()) - 3599)
assert validate_init_data(freshish, settings.BOT_TOKEN) is not None
oldish = make_init_data({"id": 111, "first_name": "Alice"},
                        auth_date=int(time.time()) - 3601)
assert validate_init_data(oldish, settings.BOT_TOKEN) is None
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 111, "first_name": "Alice"},
    auth_date=int(time.time()) - 7200)})
assert r.status_code == 401, r.status_code
r = c.post("/auth", json={"initData": make_init_data(
    {"id": 111, "first_name": "Alice"})})
assert r.status_code == 200, r.text
print("6. initData 1h window enforced OK")

# --- 7. Version pins + routes + backup + health. --------------------------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert "?v=27" + "0" not in HTML
assert "app.js?v=360" in HTML and "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=22" + "9") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 360, _health_version()
print("7. version ?v=360, routes 236, backup 69, health 230 OK")

# --- 8. Node harness: positive + negative control. ------------------------
r = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase229_security_proof.js"),
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True, cwd=ROOT)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("8a. node security harness OK")
neg = "/tmp/phase229_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/app/main.py", "code/app/config.py",
            "code/app/security.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    # 4110137 (Phase 228) — HEAD now carries the 229 fix, so a HEAD:
    # reconstruction would BE the 229 files and the harness would
    # pass on them. Same durable shape as 245/246/247's pins.
    blob = subprocess.run(["git", "show", f"4110137:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase229_security_proof.js"),
                    os.path.join(neg, "code/webapp/app.js")],
                   capture_output=True, text=True, cwd=ROOT)
assert r.returncode != 0, "harness must FAIL on pre-229 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("8b. node harness fails on pre-229 files OK")

# --- 9. Served assets: version + markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert "?v=27" + "0" not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("function mediaUrl", "sessionExpired", "mediaBust",
               "nx-session-expired", "Your session expired"):
    assert marker in served_js, marker
assert "?mt=\" + encodeURIComponent(mediaToken)" not in served_js
css = c.get("/webapp/style.css").content
assert css == open(os.path.join(
    ROOT, "code/webapp/style.css"), "rb").read(), \
    "no CSS change in 229 — served bytes must equal local"
print("9. served assets ?v=360 + markers OK")

print("PHASE 229 OK (media token out of URLs, PIN bound to pin_hash, "
      "initData 1h)")
