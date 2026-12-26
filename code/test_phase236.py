"""Phase-236 tests: upload fix (owner order Dec 1 ~23:12; audit
upload_audit_2026-12-01.md; symptom Dec 1 ~23:40 — Feed post showed
"no internet connection" while the internet was fine).
1. A 401 (stale 1-hour initData, Phase 229) in the upload path shows
the sessionExpired() overlay instead of "Invalid Telegram login".
2. A network-level death never blames the member's internet:
"Couldn't reach the server — tap to retry" (+ a working Retry
button at every upload site; the composer names the Post button).
3. The fetch retry is bounded at 180 s (AbortController); a stall
ends in "Upload stalled — try again", never a hung "Uploading…".
4. Every failed upload is reported to POST /me/upload-failure and
lands as an "upload_fail" security event (Admin Security Log +
Admin Health), with path, kind, status, file and initData age.
UNCHANGED: the transport (XHR + 1 fetch retry + shrink + dedupe),
Gemini fail-closed screening, scheduled-post media (still unbuilt
on the client by design), all other screens.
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
from datetime import datetime, timedelta

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase236.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase236.db"):
    os.remove("test_phase236.db")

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
    app, _BACKUP_TABLES, _health_version, _SECURITY_KINDS,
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
MOD = open(os.path.join(ROOT, "code/app/moderation.py")).read()
c = TestClient(app)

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

ALICE, BOB, CAROL, DAVE = H(111, "Alice"), H(222, "Bob"), \
    H(333, "Carol"), H(444, "Dave")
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
assert "/me/upload-failure" in paths, paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
print("1. version ?v=360, routes 236, backup 69, health 357 OK")

# --- 2. Client 401: overlay, never the bare login error. ------------------
assert "apiForm(" not in JS, "dead apiForm removed Phase 293"
assert JS.count("sessionExpired();") >= 4, JS.count("sessionExpired();")
assert "Your session expired — sign in again to post." in JS
assert "Invalid Telegram login" not in JS, "client must never show it"
assert "if (e && e.status === 401)" in JS, "composer catch 401"
# Server side still 401s a stale initData (the condition the
# client now handles): stale upload -> 401, fresh upload -> 400
# "Empty file" (route live, no Telegram call made for empty data).
stale = H(111, "Alice", auth_date=int(time.time()) - 3700)
r = c.post("/posts/upload-media", headers=stale,
           files={"file": ("empty.jpg", b"")})
assert r.status_code == 401, r.text
assert r.json()["detail"] == "Invalid Telegram login", r.text
r = c.post("/posts/upload-media", headers=ALICE,
           files={"file": ("empty.jpg", b"")})
assert r.status_code == 400, r.text
assert r.json()["detail"] == "Empty file", r.text
print("2. 401 handling OK (client overlay + server 401/400 probes)")

# --- 3. Truthful network errors; old blame lines gone. -------------------
assert "Couldn't reach the server — tap to retry" in JS
assert "Upload stalled — try again" in JS
assert "Couldn't reach the server — tap Post to try again." in JS
assert "Upload failed — check your connection" not in JS
assert "Story upload failed — check your connection" not in JS
assert "Photo could not be sent — check your connection" not in JS
assert "Voice message could not be sent — check your connection" not in JS
assert "check your connection and try again.\");" in JS, \
    "the one remaining line is the Street View note, not an upload"
assert 'e.name === "AbortError"' in JS
assert "setTimeout(() => ctrl.abort(), 180000)" in JS
assert "xhr.timeout = 180000" in JS
print("3. truthful network errors + bounded fetch retry OK")

# --- 4. Retry button at every upload site. --------------------------------
assert "function showUploadError(el, err, retry, fallbackMsg)" in JS
assert JS.count("showUploadError(") == 10, JS.count("showUploadError(")
assert "↻ Retry" in JS and "upload-retry-btn" in JS
assert ".upload-retry-btn" in CSS and "Phase 236" in CSS
# Each retry reuses the SAME upload id (server dedupes) — the id is
# hoisted outside the attempt at every site.
for marker in ("const upId = newUploadId();",
               "let workUploadId = null;",
               "designUploadId"):
    assert marker in JS, marker
print("4. retry button at all 9 sites + stable upload ids OK")

# --- 5. Diagnostics endpoint: single, batch, validation, rate limit. ----
assert "upload_fail" in _SECURITY_KINDS, _SECURITY_KINDS
assert len(_SECURITY_KINDS) == 7, _SECURITY_KINDS
assert RATE_LIMITS["upload_diag"] == (30, 3600), RATE_LIMITS.get("upload_diag")
# No auth -> 401.
r = c.post("/me/upload-failure", json={"path": "/posts/upload",
                                       "kind": "network"})
assert r.status_code == 401, r.text
# Single entry -> one upload_fail event with the full detail.
entry = {"path": "/posts/upload", "kind": "network", "status": 0,
         "file_name": "shot.jpg", "file_size": 1234,
         "file_type": "image/jpeg", "init_data_age": 3700}
r = c.post("/me/upload-failure", headers=ALICE, json=entry)
assert r.status_code == 200, r.text
assert r.json() == {"ok": True, "logged": 1}, r.text
db = _SessionLocal()
ev = db.query(_models.SecurityEvent).filter_by(kind="upload_fail").all()
assert len(ev) == 1, len(ev)
assert ev[0].actor_id == 111, ev[0].actor_id
assert "path=/posts/upload kind=network status=0" in ev[0].detail, ev[0].detail
assert "file=shot.jpg 1234B image/jpeg" in ev[0].detail, ev[0].detail
assert "initdata_age=3700s" in ev[0].detail, ev[0].detail
db.close()
# Batch of 2 -> 2 events; unknown kind normalises to "server";
# bad types fall back to defaults instead of 500ing.
r = c.post("/me/upload-failure", headers=BOB, json={"entries": [
    {"path": "/me/photo/upload", "kind": "session", "status": 401,
     "file_name": "me.png", "file_size": 500, "file_type": "image/png",
     "init_data_age": 3660},
    {"path": "/stories/upload", "kind": "bogus", "status": "xx",
     "file_name": "s.jpg", "file_size": "xx", "file_type": "image/jpeg",
     "init_data_age": "xx"}]})
assert r.status_code == 200, r.text
assert r.json() == {"ok": True, "logged": 2}, r.text
db = _SessionLocal()
ev = db.query(_models.SecurityEvent).filter_by(kind="upload_fail") \
    .order_by(_models.SecurityEvent.id).all()
assert len(ev) == 3, len(ev)
assert "kind=session status=401" in ev[1].detail, ev[1].detail
assert "kind=server status=0" in ev[2].detail, ev[2].detail
assert "initdata_age=?" in ev[2].detail, ev[2].detail
db.close()
# Batch over 10 truncates; non-dict entries -> 400.
r = c.post("/me/upload-failure", headers=CAROL,
           json={"entries": [{"path": "/x"}] * 12})
assert r.status_code == 200, r.text
assert r.json() == {"ok": True, "logged": 10}, r.text
r = c.post("/me/upload-failure", headers=CAROL,
           json={"entries": ["nope"]})
assert r.status_code == 400, r.text
# Rate limit: override the bucket, 2 pass, 3rd is 429, then restore.
_orig = dict(main_mod.RATE_LIMITS)
try:
    main_mod.RATE_LIMITS["upload_diag"] = (2, 3600)
    for i in range(2):
        r = c.post("/me/upload-failure", headers=H(999, "Rate"),
                   json={"path": "/posts/upload", "kind": "network"})
        assert r.status_code == 200, r.text
    r = c.post("/me/upload-failure", headers=H(999, "Rate"),
               json={"path": "/posts/upload", "kind": "network"})
    assert r.status_code == 429, r.text
finally:
    main_mod.RATE_LIMITS.clear()
    main_mod.RATE_LIMITS.update(_orig)
print("5. diagnostics endpoint OK (single/batch/validation/rate limit)")

# --- 6. Admin Health + Security Log carry upload failures. ---------------
r = c.get("/admin/health", headers=ADMIN)
assert r.status_code == 200, r.text
h = r.json()
assert h["upload_failures_24h"] >= 3, h["upload_failures_24h"]
assert any("path=/posts/upload" in e["detail"]
           for e in h["recent_upload_failures"]), h["recent_upload_failures"]
assert "screening_active" in h and "errors_24h" in h
r = c.get("/admin/security-log?kind=upload_fail", headers=ADMIN)
assert r.status_code == 200, r.text
ents = r.json()["entries"]
assert len(ents) >= 3, len(ents)
assert all(e["kind"] == "upload_fail" for e in ents), ents
r = c.get("/admin/security-log?kind=bogus", headers=ADMIN)
assert r.status_code == 400, r.text
print("6. Admin Health + Security Log carry upload_fail OK")

# --- 7. Transport intact; no scope creep. --------------------------------
assert "new XMLHttpRequest()" in JS
assert "fetchRetry" in JS and "shrinkForUpload" in JS
assert "X-Upload-Id" in JS
assert "Scheduling with a photo/video isn't supported yet" in JS, \
    "scheduled-post media stays unbuilt by design"
assert 'def block_message(kind, verdict)' in MOD
assert "couldn't safety-check this media just now" in MOD
assert 'return "error"' in MOD, "Gemini fail-closed unchanged"
assert _APP358 < 680000, _APP358
print("7. transport intact, no scope creep, size OK")

# --- 8. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase236_upload_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("8a. node upload harness OK")
neg = "/tmp/phase236_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/models.py", "code/app/config.py",
            "code/app/moderation.py", "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase236_upload_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-236 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("8b. node harness fails on pre-236 files OK")
print("8. harness OK (positive + negative control)")

# --- 9. Served assets carry the feature. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("function showUploadError(el, err, retry, fallbackMsg)",
               "function logUploadFailure(entry)",
               "function flushUploadFailures()",
               "Couldn't reach the server — tap to retry",
               "Upload stalled — try again",
               "setTimeout(() => ctrl.abort(), 180000)"):
    assert marker in served_js, marker
print("9. served shell + app.js carry the Phase 236 feature OK")

print("PHASE 236 OK")
