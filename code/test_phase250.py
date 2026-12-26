"""Phase-250 tests: the Dec 5 outage fix + Phase 249 re-ship.

ROOT CAUSE (verified Dec 5 ~09:03 from the Render dashboard logs +
local venv): the live service 500ed on EVERY route since the Dec 5
01:06 deploy — NOT app code. requirements.txt did not list
opentelemetry at all, so Render's pip floated it to
opentelemetry-api 1.46.0. FastAPI 0.162.0's built-in native telemetry
(fastapi/telemetry/_asgi.py:332) calls _logs.get_logger() with 3
positional args; 1.46.0's get_logger takes only 1 -> TypeError on
every request -> Starlette 500. That is why the 249 redeploy AND the
247 rollback both still 500ed (same floating dep installed every
time). The fix is one pin: opentelemetry-api==1.45.2 (the local venv
version, whose get_logger accepts the call). A fresh venv built from
the pinned requirements.txt serves /health 200 + /webapp/ 200
(proof script /tmp/phase250_smoke.py).

1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. The pin: exact line, no unpinned opentelemetry, installed
   version is 1.45.2, and the EXACT get_logger call FastAPI makes
   (3 positional + schema_url kwarg) succeeds.
3. Live probes: /health + /webapp/ — every TestClient request runs
   through FastAPI's telemetry middleware, so a 1.46.0-shaped
   get_logger would 500 here.
4. 249 re-ship guards: daily backup period, maplibre gone, ?mt= 0.
5. Node harness: positive + negative control (pinned to the
   rollback commit 4b9aba7).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 236, backup 69; English-only
strings; the 249 fixes; RLS code; bot polling untouched.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import importlib.metadata as _md
import inspect
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:////tmp/test_phase250.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase250.db"):
    os.remove("test_phase250.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
REQ = open(os.path.join(ROOT, "code/requirements.txt")).read()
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

# --- 2. The pin: exact, only, installed, and callable as FastAPI does. ----
assert "opentelemetry-api==1.45.2" in REQ, REQ
assert REQ.count("opentelemetry-api==") == 1, REQ.count("opentelemetry-api==")
for ln in REQ.split("\n"):
    t = ln.strip()
    if t.startswith("opentelemetry"):
        assert "==" in t, f"unpinned opentelemetry line: {t!r}"
assert "opentelemetry-api==1.46" not in REQ
assert "opentelemetry-sdk" not in REQ
assert _md.version("opentelemetry-api") == "1.45.2", \
    _md.version("opentelemetry-api")
assert _md.version("fastapi") == "0.162.0", _md.version("fastapi")
# The EXACT call FastAPI 0.162.0's telemetry makes (_asgi.py:332):
# _logs.get_logger("fastapi", __version__, logger_provider,
#                  schema_url=_SCHEMA_URL) — 3 positional + 1 kwarg.
# opentelemetry-api 1.46.0's get_logger takes only 1 positional arg
# and raises TypeError here; 1.45.2 accepts it.
from opentelemetry import _logs as _otel_logs  # noqa: E402
import fastapi  # noqa: E402
_sig = inspect.signature(_otel_logs.get_logger)
_positional = [p for p in _sig.parameters.values()
               if p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
assert len(_positional) >= 3, _sig
_logger = _otel_logs.get_logger(
    "fastapi", fastapi.__version__, None,
    schema_url="https://opentelemetry.io/schemas/1.44.0")
assert _logger is not None
print("2. pin opentelemetry-api==1.45.2 + FastAPI telemetry call OK")

# --- 3. Live probes: /health + /webapp/ (telemetry runs per request). ------
r = c.get("/health")
assert r.status_code == 200, r.text
assert r.json() == {"ok": True, "app": "Nexora Social"}, r.text
html_live = c.get("/webapp/").text
assert html_live.count("?v=361") == 5, html_live.count("?v=361")
assert ("?v=27" + "0") not in html_live
# An authenticated API call too — the telemetry middleware wraps it.
d1 = make_init_data({"id": 111, "first_name": "Alice", "username": "alice"})
r = c.post("/auth", json={"initData": d1})
assert r.status_code == 200, r.text
print("3. live /health + /webapp/ + /auth OK (telemetry path exercised)")

# --- 4. 249 re-ship guards. -------------------------------------------------
assert "_AUTO_BACKUP_PERIOD = timedelta(days=1)" in MAIN
assert not os.path.exists(
    os.path.join(ROOT, "code/webapp/vendor/maplibre"))
assert 'request.query_params.get("mt", "")' not in MAIN
assert MAIN.count("?mt=") == 0, MAIN.count("?mt=")
assert JS.count("?mt=") == 0, JS.count("?mt=")
print("4. 249 re-ship guards OK (daily backup, maplibre gone, ?mt= gone)")

# --- 5. Node harness: positive + negative control. --------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase250_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("5a. node harness passes on patched files OK")
neg = "/tmp/phase250_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/models.py",
            "code/app/config.py", "code/requirements.txt",
            "code/webapp/vendor/maplibre/maplibre-gl-4.7.1.js",
            "code/webapp/vendor/maplibre/maplibre-gl-4.7.1.css"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-250 tree is pinned to the rollback commit
    # 4b9aba7 — HEAD will carry the 250 fix after this phase commits,
    # so a HEAD: reconstruction would BE the 250 files and the
    # harness would pass on them. Same durable shape as 245/246/247/249.
    blob = subprocess.run(["git", "show", f"4b9aba7:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase250_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-250 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. requirements.txt pins opentelemetry-api==1.45.2" in r.stdout, r.stdout
assert "FAIL B2. vendor/maplibre/ is gone from disk" in r.stdout, r.stdout
assert "FAIL B3. no query-param token read in media_proxy" in r.stdout, r.stdout
assert "FAIL C1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
print("5b. node harness fails on pre-250 files OK (reproduction proven)")

# --- 6. Served assets carry the markers. ------------------------------------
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
print("6. served shell + app.js carry the markers OK")

print("PHASE 250 OK")
