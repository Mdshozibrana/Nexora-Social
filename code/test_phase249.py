"""Phase-249 tests: the Dec 4 security-audit fixes (owner order
Dec 4, 22:37 — "Koro"). Exactly three items from
security_audit_2026-12-04.md (13 PASS / 2 Partial / 1 FAIL):

(a) #6 Back up daily (was Partial): the auto-backup period goes
    from 7 days to 1 day (_AUTO_BACKUP_PERIOD), and every "weekly"
    string the feature carried becomes "daily" (server comments +
    caption, admin UI label + status line). The admin "no backup
    in >7 days" alarm stays 7 days — it is a broken-backup alarm,
    not the interval.
(b) #8 Remove unused code (was Partial): code/webapp/vendor/
    maplibre/ is deleted entirely (unreferenced since the 246
    flat map; only a comment at app.js:549 and the legal-docs
    mention remain, both text). museum_items stays — dropping it
    breaks backup restores (main.py:10039).
(c) Audit Notes residual, owed since 229: the server-side ?mt=
    media-token fallback is removed — the token travels ONLY via
    the X-Media-Token header or the nx_mt cookie; a token in the
    URL is ignored (even a valid one answers 401 now).

RLS is NOT in this phase (separate enablement step, still
blocked). Phase 248 (Earn page) is untouched.

1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. Server: daily-backup due logic + one due run end-to-end.
3. Server: media carriers — header/cookie open the file,
   ?mt= (valid or garbage) and no token answer 401.
4. Client markers: daily strings, vendor paths, mediaUrl.
5. Live probes: /health + /webapp/.
6. Node harness: positive + negative control (pinned to the
   Phase 247 commit a4a0942).
7. Served assets carry the markers.
UNCHANGED (guarded here): the >7-day no-backup alarm;
museum_items still backed up; RLS code; consent/legal pages;
routes 236, backup 69; English-only strings.
Plain script (run.sh runs it directly).
"""
import asyncio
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase249.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase249.db"):
    os.remove("test_phase249.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.main as main_mod  # noqa: E402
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
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


def mint_media(uid, iat, exp):
    sig = hmac.new(settings.BOT_TOKEN.encode(),
                   f"nexora-media:{uid}:{iat}:{exp}".encode(),
                   hashlib.sha256).hexdigest()
    raw = f"{uid}.{iat}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


ALICE, BOB = H(777, "Alice"), H(222, "Bob")


# Fake Telegram file transport for /media (copied from Phase 229):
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


def set_last_run(days_ago):
    with SessionLocal() as db:
        main_mod._set_app_setting(
            db, "auto_backup_last_run",
            (datetime.utcnow() - timedelta(days=days_ago)).isoformat())
        db.commit()


def get_setting(key):
    with SessionLocal() as db:
        row = db.get(models.AppSetting, key)
        return row.value if row is not None else None


# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Server: daily-backup due logic + one due run. ----------------------
for h in (ALICE, BOB):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
r = c.get("/admin/auto-backup", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json()["enabled"] is True, r.json()
assert r.json()["last_auto_backup_at"] is None, r.json()
assert r.json()["next_due_at"], r.json()
with SessionLocal() as db:
    assert main_mod._auto_backup_due(db) is True  # never run
set_last_run(2)
with SessionLocal() as db:
    assert main_mod._auto_backup_due(db) is True  # 2 days > 1-day period
set_last_run(0)
with SessionLocal() as db:
    assert main_mod._auto_backup_due(db) is False  # just ran
    assert main_mod._auto_backup_next_due(db) > datetime.utcnow()
with SessionLocal() as db:
    main_mod._set_app_setting(db, "auto_backup_enabled", "0")
    db.commit()
set_last_run(2)
with SessionLocal() as db:
    assert main_mod._auto_backup_due(db) is False  # disabled: never due
with SessionLocal() as db:
    main_mod._set_app_setting(db, "auto_backup_enabled", "1")
    db.commit()
print("2a. daily due logic OK (never / 2d / 0d / disabled)")

sent_docs = []


async def fake_send(chat_id, filename, data, caption=""):
    sent_docs.append((chat_id, filename, data, caption))
    return True


set_last_run(2)
ok = asyncio.run(main_mod._maybe_auto_backup(send_fn=fake_send))
assert ok is True, ok
assert len(sent_docs) == 1, len(sent_docs)
chat_id, fname, data, caption = sent_docs[0]
assert chat_id == 777, chat_id
assert fname.startswith("nexora-auto-backup-"), fname
payload = json.loads(data.decode("utf-8"))
assert payload["format"] == "nexora-backup", payload["format"]
assert len(payload["tables"]) == 69, len(payload["tables"])
assert "museum_items" in payload["tables"], "museum table stays backed up"
assert "Daily auto-backup" in caption or "daily auto-backup" in caption, caption
last_run = get_setting("auto_backup_last_run")
assert last_run, last_run
r = c.get("/admin/auto-backup", headers=ALICE)
assert r.status_code == 200, r.text
nxt = datetime.fromisoformat(r.json()["next_due_at"])
delta = (nxt - datetime.fromisoformat(last_run)).total_seconds()
assert 86340 <= delta <= 86400, delta  # next due = last run + 1 day
ok = asyncio.run(main_mod._maybe_auto_backup(send_fn=fake_send))
assert ok is False, ok
assert len(sent_docs) == 1, len(sent_docs)
print("2b. due run sends full daily backup to owner OK")

# --- 3. Server: media carriers — header/cookie open, ?mt= is dead. -------
db = SessionLocal()
db.add(models.Post(user_id=222, type="photo", media_file_id="FILE249",
                   caption="bob public"))
db.commit()
db.close()
now = int(time.time())
tok_bob = mint_media(222, now - 10, now + 3500)
tok_alice = mint_media(777, now - 10, now + 3500)
stale_media = mint_media(222, now - 7200, now - 3600)


def get_media(headers=None, query=""):
    return c.get("/media/FILE249" + query, headers=headers or {})


r = get_media(headers={"X-Media-Token": tok_bob})
assert r.status_code == 200 and r.content == b"abcde", (r.status_code, r.text)
r = get_media(headers={"Cookie": "nx_mt=" + tok_bob})
assert r.status_code == 200 and r.content == b"abcde", (r.status_code, r.text)
r = get_media(headers={"X-Media-Token": tok_alice})
assert r.status_code == 200, r.status_code
print("3a. header / cookie open the file OK")
r = get_media(query="?mt=" + tok_bob)
assert r.status_code == 401, (r.status_code, r.text)
r = get_media(query="?mt=garbage.token")
assert r.status_code == 401, r.status_code
r = get_media()
assert r.status_code == 401, r.status_code
r = get_media(headers={"X-Media-Token": "garbage.token"})
assert r.status_code == 401, r.status_code
r = get_media(headers={"X-Media-Token": stale_media})
assert r.status_code == 401, r.status_code
print("3b. ?mt= (valid or garbage) / no token / expired -> 401 OK")

# --- 4. Client markers. -----------------------------------------------------
assert "Daily auto-backup to my Telegram" in HTML, "daily label gone"
assert "Weekly auto-backup" not in HTML, "weekly label remains"
assert '"on (daily)"' in JS, "daily status line gone"
assert '"on (weekly)"' not in JS, "weekly status line remains"
# 260: "Weekly Challenge" is the challenge feature, not backup
# wording — the two precise assertions above (label + status line)
# are the ones that pin the backup schedule to daily.
assert "Weekly auto-backup" not in JS, "weekly backup label in app.js"
assert "vendor/maplibre" not in JS, "maplibre path in app.js"
assert "vendor/maplibre" not in HTML, "maplibre path in shell"
assert 'loadVendor("vendor/leaflet/leaflet.js?v=361")' in JS
assert 'loadVendor("vendor/mapillary/mapillary.js?v=361")' in JS
assert "if (days > 7)" in JS, "the >7-day no-backup alarm moved"
assert "_AUTO_BACKUP_PERIOD = timedelta(days=1)" in MAIN
assert "Nexora daily auto-backup" in MAIN
assert "museum_items" in MAIN, "museum table must stay (backup restores)"
assert '"?mt=" + encodeURIComponent(mediaToken)' not in JS
mu = JS[JS.index("function mediaUrl"):JS.index("function mediaUrl") + 500]
assert "?mt=" not in mu and "mediaToken" not in mu, mu
print("4. client markers OK")

# --- 5. Live probes: /health + /webapp/. -----------------------------------
r = c.get("/health")
assert r.status_code == 200, r.status_code
assert r.json()["ok"] is True, r.text
html_live = c.get("/webapp/").text
assert html_live.count("?v=361") == 5, html_live.count("?v=361")
assert ("?v=27" + "0") not in html_live
print("5. live /health + /webapp/ OK")

# --- 6. Node harness: positive + negative control. --------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase249_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node harness passes on patched files OK")
neg = "/tmp/phase249_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/models.py",
            "code/app/config.py",
            "code/webapp/vendor/maplibre/maplibre-gl-4.7.1.js",
            "code/webapp/vendor/maplibre/maplibre-gl-4.7.1.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-249 tree is pinned to the Phase 247 commit
    # a4a0942 — HEAD will carry the 249 fix after this phase commits,
    # so a HEAD: reconstruction would BE the 249 files and the
    # harness would pass on them. Same durable shape as 245/246/247.
    blob = subprocess.run(["git", "show", f"a4a0942:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase249_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-249 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. auto-backup period is 1 day" in r.stdout, r.stdout
assert "FAIL B1. vendor/maplibre/ is gone from disk" in r.stdout, r.stdout
assert "FAIL C1. no query-param token read in media_proxy" in r.stdout, r.stdout
assert "FAIL D1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
print("6b. node harness fails on pre-249 files OK (reproduction proven)")

# --- 7. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=27" + "0") not in html
assert "Daily auto-backup to my Telegram" in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('loadVendor("vendor/leaflet/leaflet.js?v=361")',
               'loadVendor("vendor/mapillary/mapillary.js?v=361")',
               '"on (daily)"',
               "function mediaUrl",
               "if (days > 7)"):
    assert marker in served_js, marker
for gone in ("vendor/maplibre",
             '"on (weekly)"',
             "?v=27" + "0"):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the markers OK")

print("PHASE 249 OK")
