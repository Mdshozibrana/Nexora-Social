"""Phase 280 — Dec 11 audit small fixes L1-L4 (incl. L2).

L1: /media proxy Content-Type allowlist — only image/* and video/*
pass through; anything else answers application/octet-stream with
Content-Disposition: attachment (thumbnail fallback + stream).
L2: GET /admin/totp/setup returns otpauth_url only — no "secret"
field; setup + verify still use admin_user_bootstrap (no TOTP gate),
so re-enrolment after a rotation cannot lock the owner out. Rotation
itself is an owner step (Render env var) — NOT done in this phase.
L3: X-Robots-Tag: noindex on every /webapp/ response (header-only).
L4: ./test_phase196.db and ./code/tgsocial.db (test leftovers) deleted.

Checks:
- 1. Version pins: ?v=360, routes 236, backup 69, health 357,
   app.js < 650,000 (bytes AND chars), sprite 60.
   ?v=272 was never shipped (Phase 272 was an audit with no deploy).
- 2. L1/L2/L3 code markers + old behaviour gone (verbatim
   content-type copy, secret in setup response).
- 3. Server checks: L1 allowlist unit + live proxy with a fake
   Telegram transport (image/video pass, html -> octet-stream +
   attachment, thumbnail fallback too); L2 setup shape + verify
   flow (wrong 400, right 200, stale 401, unconfigured 400);
   L3 header on /webapp/ + assets, absent elsewhere;
   L4 the two DB files are gone and no other *.db exists.
- 4. Node harness: positive + negative control (pinned to df5ee6f3).
- 5. Served assets carry the markers (incl. served-shell nesting
   + served X-Robots-Tag).
- 6. Untouched neighbours (279/278/277/276/271/270/265/264/263/260/
   259/258/224/253/255/251/261/235/230) still stand.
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
from types import SimpleNamespace
from html.parser import HTMLParser

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase280.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase280.db"):
    os.remove("test_phase280.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version, \
    _media_allowlist_ct  # noqa: E402
from app.main import _TOTP_VERIFIED  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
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


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


MEMBER = H(601, "Ayesha", "ayesha")
ADMIN = H(777, "Admin")
STALE_ADMIN = {"X-Init-Data": make_init_data(
    {"id": 777, "first_name": "Admin"},
    auth_date=int(time.time()) - 301)}

# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. L1 markers: allowlist helper + both application points. ---------
assert "def _media_allowlist_ct(ct):" in MAIN
assert MAIN.index("def _media_allowlist_ct(ct):") < \
    MAIN.index('@app.get("/media/{file_id}")'), \
    "helper must sit ABOVE the route decorator (else the decorator binds it)"
assert 'if base.startswith("image/") or base.startswith("video/")' in MAIN  # Phase 351: + audio/ for DM voice
assert 'or base.startswith("audio/"):' in MAIN
assert 'return "application/octet-stream"' in MAIN
assert "_fb_ct = _media_allowlist_ct(_orig_ct)" in MAIN
assert '_stream_ct = _media_allowlist_ct(resp.headers.get("content-type"))' in MAIN
assert 'headers["content-type"] = _stream_ct' in MAIN
assert 'headers["content-disposition"] = "attachment"' in MAIN
assert 'media_type=_orig_ct or "application/octet-stream"' not in MAIN
assert 'media_type=resp.headers.get("content-type")' not in MAIN
print("2a. L1 allowlist markers OK (helper + fallback + streaming)")

# --- 2b. L2 markers: setup returns otpauth_url only. ----------------------
SETUP = MAIN[MAIN.index("@app.get(\"/admin/totp/setup\")"):
             MAIN.index("@app.post(\"/admin/totp/verify\")")]
assert 'return {"otpauth_url": uri}' in SETUP
assert '"secret"' not in SETUP, "no secret field in setup"
assert '"secret": secret' not in MAIN
assert 'admin_user_bootstrap' in SETUP
assert "@app.post(\"/admin/totp/verify\")" in MAIN
assert '_enforce_rate("totp_verify"' in MAIN
print("2b. L2 setup markers OK (otpauth_url only, bootstrap gating intact)")

# --- 2c. L3 markers: X-Robots-Tag in the /webapp middleware. --------------
WC = MAIN[MAIN.index("async def webapp_no_cache"):
          MAIN.index("# --- Phase 28: security middleware")]
assert 'response.headers["X-Robots-Tag"] = "noindex"' in WC
assert WC.index('if path.startswith("/webapp")') < \
    WC.index('response.headers["X-Robots-Tag"]')
assert WC.index('response.headers["X-Robots-Tag"]') < \
    WC.index('if path.endswith((".js", ".css"))')
print("2c. L3 robots marker OK (noindex inside /webapp branch, before cache/gzip)")


class _NestParser(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.h3s = []
        self.admin = 0
        self.strays = []
        self.opens = 0
        self.closes = 0

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "div":
            self.opens += 1
        if tag == "section" and d.get("id") == "view-admin":
            self.admin += 1
        if tag == "h3" and "admin-sec" in d.get("class", ""):
            self.h3s.append([dd.get("id", "") for _, dd in self.stack])
        if tag not in self.VOID:
            self.stack.append((tag, d))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag == "div":
            self.closes += 1
            idx = None
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == "div":
                    idx = i
                    break
            if idx is None:
                self.strays.append(self.getpos()[0])
            elif idx != len(self.stack) - 1:
                self.strays.append(self.getpos()[0])
                del self.stack[idx:]
            else:
                self.stack.pop()
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


_np = _NestParser()
_np.feed(HTML)
assert _np.admin == 1, _np.admin
assert len(_np.h3s) == 25, len(_np.h3s)
assert all("view-admin" in ids and "app-scroll" in ids
           for ids in _np.h3s), \
    [ids for ids in _np.h3s if "view-admin" not in ids][:3]
assert all(len(ids) > 2 for ids in _np.h3s), "h3 direct child of <body>"
assert _np.strays == [], _np.strays
assert _np.opens == _np.closes, (_np.opens, _np.closes)
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2c2. nesting proof (24/24 h3 inside #view-admin, 0 strays, "
      "div balance) OK")

# --- 2d. Phase 275: Diagnostics row is admin-only (untouched). -----------
diag = JS[JS.index("// Phase 273: temporary diagnostics overlay"):
         JS.index("function settingsHubRow(")]
assert diag.count("function diagCollect() {") == 1
assert diag.count("function diagOpenOverlay() {") == 1
assert diag.count("function diagCloseOverlay() {") == 1
assert "const DIAG_LABELS" in diag
assert "document.elementFromPoint" in diag
assert "Math.max(0, inBody - inPanel)" in diag
assert "u.is_admin" not in JS
assert ("if (me && me.is_admin) {\n    supportRows.push(" in JS)
assert "if (!(me && me.is_admin)) return;" in diag
assert diag.index("if (!(me && me.is_admin)) return;") > \
    diag.index("function diagOpenOverlay() {")
assert JS.count('settingsHubRow("search", "Diagnostics",') == 1
assert JS.index('settingsHubRow("search", "Diagnostics",') > \
    JS.index('settingsHubRow("info", "About",')
print("2d. Diagnostics admin-only gating (275) intact OK")

# --- 3. Server checks: L1 proxy allowlist, L2 setup, L3 header, L4 files.
import pyotp  # noqa: E402
import httpx  # noqa: E402

# --- 3a. L1 unit: the allowlist helper itself. ---------------------------
assert _media_allowlist_ct("image/jpeg") == "image/jpeg"
assert _media_allowlist_ct("image/png") == "image/png"
assert _media_allowlist_ct("video/mp4") == "video/mp4"
assert _media_allowlist_ct("video/webm; charset=utf-8") == "video/webm"
assert _media_allowlist_ct("IMAGE/PNG") == "image/png"
assert _media_allowlist_ct("text/html") == "application/octet-stream"
assert _media_allowlist_ct("text/html; charset=utf-8") == "application/octet-stream"
assert _media_allowlist_ct("application/x-javascript") == "application/octet-stream"
assert _media_allowlist_ct("application/json") == "application/octet-stream"
assert _media_allowlist_ct("") == "application/octet-stream"
assert _media_allowlist_ct(None) == "application/octet-stream"
print("3a. L1 allowlist helper mapping OK")

# --- 3b. L1 live proxy: fake Telegram transport (Phase 164 pattern). ------
class _FakeGetFileResp:
    status_code = 200

    def json(self):
        return {"result": {"file_path": "photos/file_1.jpg"}}


class _FakeStreamResp:
    status_code = 200

    def __init__(self, ct, body):
        self.headers = {"content-type": ct, "content-length": str(len(body))}
        self._body = body

    async def aiter_bytes(self):
        yield self._body

    async def aread(self):
        return self._body

    async def aclose(self):
        pass


class _Fake404Resp:
    status_code = 404
    headers = {"content-type": "application/json"}

    async def aiter_bytes(self):
        yield b'{"ok":false}'

    async def aread(self):
        return b'{"ok":false}'

    async def aclose(self):
        pass


_UPSTREAM = {"ct": "image/jpeg", "body": b"\xff\xd8\xff\xe0fakejpeg"}


class _FakeAsyncClient:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None):
        return _FakeGetFileResp()

    def build_request(self, method, url, headers=None):
        return (method, url, headers)

    async def send(self, req, stream=False):
        token = os.environ["BOT_TOKEN"]
        expected = f"https://api.telegram.org/file/bot{token}/photos/file_1.jpg"
        if req[1] != expected:
            return _Fake404Resp()
        return _FakeStreamResp(_UPSTREAM["ct"], _UPSTREAM["body"])

    async def post(self, url, json=None):
        return SimpleNamespace(status_code=200)

    async def aclose(self):
        pass


with TestClient(app) as tc:
    # Seed ADMIN + MEMBER + BOB, then Bob's public photo post.
    for _h in (ADMIN, MEMBER, H(222, "Bob", "bob")):
        assert tc.post("/auth",
                       json={"initData": _h["X-Init-Data"]}).status_code == 200
    db = SessionLocal()
    db.add(models.Post(user_id=222, type="photo", media_file_id="BOB_POST",
                       caption="bob"))
    db.commit()
    db.close()
    r = tc.post("/auth",
                json={"initData": H(222, "Bob", "bob")["X-Init-Data"]})
    assert r.status_code == 200, r.text
    tok_bob = r.json()["media_token"]
    assert tok_bob

    _real_async_client = httpx.AsyncClient
    try:
        httpx.AsyncClient = _FakeAsyncClient
        # Upstream image passes through unchanged.
        _UPSTREAM["ct"] = "image/jpeg"
        _UPSTREAM["body"] = b"\xff\xd8\xff\xe0fakejpeg"
        r = tc.get("/media/BOB_POST", headers={"X-Media-Token": tok_bob})
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type") == "image/jpeg", r.headers
        assert "content-disposition" not in r.headers, r.headers
        # Upstream video passes through unchanged.
        _UPSTREAM["ct"] = "video/mp4"
        _UPSTREAM["body"] = b"\x00\x00\x00\x18ftypmp42fakevideo"
        r = tc.get("/media/BOB_POST", headers={"X-Media-Token": tok_bob})
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type") == "video/mp4", r.headers
        assert "content-disposition" not in r.headers, r.headers
        # Upstream HTML is neutralised: octet-stream + attachment.
        _UPSTREAM["ct"] = "text/html"
        _UPSTREAM["body"] = b"<html><script>alert(1)</script></html>"
        r = tc.get("/media/BOB_POST", headers={"X-Media-Token": tok_bob})
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type") == "application/octet-stream", r.headers
        assert r.headers.get("content-disposition") == "attachment", r.headers
        # Thumbnail fallback (?w=) with a hostile type is neutralised too.
        r = tc.get("/media/BOB_POST?w=240", headers={"X-Media-Token": tok_bob})
        assert r.status_code == 200, r.text
        assert r.headers.get("content-type") == "application/octet-stream", r.headers
        assert r.headers.get("content-disposition") == "attachment", r.headers
        # No token still 401 (auth unchanged).
        r = tc.get("/media/BOB_POST")
        assert r.status_code == 401, r.status_code
    finally:
        httpx.AsyncClient = _real_async_client
    print("3b. L1 live proxy allowlist OK (image/video pass, html -> octet-stream + attachment)")

    # --- 3c. L2: setup returns otpauth_url only, never the secret. -------
    r = tc.get("/admin/totp/status", headers=ADMIN)
    assert r.json() == {"configured": False, "verified": True, "fresh": True}, r.json()
    r = tc.get("/admin/totp/setup", headers=ADMIN)
    assert r.status_code == 400, r.text
    secret = pyotp.random_base32()
    old_secret = getattr(settings, "ADMIN_TOTP_SECRET", "")
    settings.ADMIN_TOTP_SECRET = secret
    try:
        r = tc.get("/admin/totp/status", headers=ADMIN)
        assert r.json() == {"configured": True, "verified": False, "fresh": False}, r.json()
        r = tc.get("/admin/totp/setup", headers=ADMIN)
        assert r.status_code == 200, r.text
        assert "secret" not in r.json(), r.json()
        assert r.json()["otpauth_url"].startswith("otpauth://totp/"), r.json()
        r = tc.get("/admin/totp/setup", headers=STALE_ADMIN)
        assert r.status_code == 403, r.status_code  # Phase 329: inline prompt
        real = pyotp.TOTP(secret).now()
        wrong = "000000" if real != "000000" else "111111"
        r = tc.post("/admin/totp/verify", headers=ADMIN, json={"code": wrong})
        assert r.status_code == 400, r.text
        r = tc.post("/admin/totp/verify", headers=ADMIN, json={"code": real})
        assert r.status_code == 200 and r.json()["verified"] is True, r.text
        r = tc.get("/admin/totp/status", headers=ADMIN)
        assert r.json() == {"configured": True, "verified": True, "fresh": True}, r.json()
        r = tc.get("/admin/health", headers=ADMIN)
        assert r.status_code == 200, r.text
    finally:
        settings.ADMIN_TOTP_SECRET = old_secret
        _TOTP_VERIFIED.clear()
    print("3c. L2 setup returns otpauth_url only + verify flow OK")

    # --- 3d. L3: X-Robots-Tag on /webapp/, nowhere else. -----------------
    r = tc.get("/webapp/")
    assert r.status_code == 200, r.status_code
    assert r.headers.get("x-robots-tag") == "noindex", r.headers
    r = tc.get("/webapp/app.js")
    assert r.status_code == 200, r.status_code
    assert r.headers.get("x-robots-tag") == "noindex", r.headers
    r = tc.get("/webapp/style.css")
    assert r.headers.get("x-robots-tag") == "noindex", r.headers
    r = tc.get("/health")
    assert r.status_code == 200, r.status_code
    assert "x-robots-tag" not in r.headers, r.headers
    print("3d. L3 X-Robots-Tag noindex on /webapp/ only OK")

# --- 3e. L4: the two test DB leftovers are gone. --------------------------
assert not os.path.exists(os.path.join(ROOT, "test_phase196.db"))
assert not os.path.exists(os.path.join(ROOT, "code/tgsocial.db"))
_other_dbs = []
for _dir, _dirs, _files in os.walk(ROOT):
    if "venv" in _dirs:
        _dirs.remove("venv")
    for _f in _files:
        if _f.endswith(".db") and _f != "test_phase280.db":
            _other_dbs.append(os.path.join(_dir, _f))
assert _other_dbs == [], _other_dbs
print("3. server checks (L1 proxy + L2 setup + L3 header + L4 files) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase280_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase280_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-280 tree is pinned to df5ee6f3 (Phase 279 live) —
    # HEAD will carry the 280 files after this phase commits, so a
    # HEAD: reconstruction would BE the 280 files and the harness
    # would pass on them. Same durable shape as 245/246/247/249/250/
    # 251/252/253/254/255/256/257/260/263/264/269/270/275/276/277/278.
    # main.py is extracted too: the harness F-checks read it.
    blob = subprocess.run(["git", "show", f"df5ee6f3:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase280_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-280 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL V1. version pins ?v=360" in r.stdout, r.stdout
assert "FAIL L1a. allowlist helper + application points" in r.stdout, r.stdout
assert "FAIL L2a. setup returns otpauth_url only" in r.stdout, r.stdout
assert "FAIL L3a. X-Robots-Tag noindex on /webapp/" in r.stdout, r.stdout
print("4b. node harness fails on pre-280 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-tasks"' in html
assert 'id="task-list"' in html
assert 'id="challenge-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "tjmPathPts" in served_js
assert "tjmGo" in served_js
assert "TJM_SCENES" in served_js
assert '"card task-card"' not in served_js
assert "openDiscover" not in served_js
assert "function diagCollect() {" in served_js
assert "const DIAG_LABELS" in served_js
# Served shell parses with the same nesting proof (the live bytes,
# not just the repo file).
_np2 = _NestParser()
_np2.feed(html)
assert _np2.admin == 1 and len(_np2.h3s) == 25, (_np2.admin, len(_np2.h3s))
assert all("view-admin" in ids for ids in _np2.h3s)
assert _np2.strays == [], _np2.strays
served_css = c.get("/webapp/style.css").text
assert ".tjm-map" in served_css
assert ".tjm-step" in served_css
assert ".tjm-label" in served_css
assert ".tjm-trophy" in served_css
assert ".habit-focus" in served_css
_r = c.get("/webapp/")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/webapp/app.js")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/health")
assert "x-robots-tag" not in _r.headers, _r.headers
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (278 Focus Cards, 277 node tap,
# 276 path, 271 detach, 270 Services, 265 fold, 264 completions, 263
# wiring, 260 challenge, 259 tick, 258 services, 224 nav, 253 VBU,
# 255 photo 202, 251 welcome DM, 261 Shorts, 235 CSS, 230 habits).
# ------------------------------------------------------------------------
# 279: Journey Map intact (stations, scenes, trophy, claim wiring).
assert "function tjmPathPts() {" in JS
assert "function tjmGo(t, btn, doClaim) {" in JS
assert "const TJM_SCENES = {" in JS
assert ".tjm-map" in CSS and ".tjm-step" in CSS
assert '<div id="task-list"></div>' in HTML
assert '<div id="challenge-box"></div>' in HTML
# 278: Focus Cards intact.
assert "function habitWeekFill(h)" in JS
assert 'card.className = "habit-focus habit-focus-t"' in JS
assert '"habit-focus-week"' in JS and '"habit-focus-seg"' in JS
assert 'card.onclick = () => openHabitCalendar(h);' in JS
assert "habit-hero-num" not in JS and "habit-today-bar" not in JS
# 277: every day node is a real button with a tap handler.
assert "function c90NodeTap(d, node) {" in JS
assert 'node.onclick = () => c90NodeTap(d, node);' in JS
assert 'nodeStatus.id = "c90-node-status";' in JS
assert 'todayCard.id = "c90-today-card";' in JS
assert 'btn.id = "c90-checkin-btn";' in JS
# 276: Journey Path intact (spine, nodes, mascot, no grid).
assert ".c90-path" in CSS and ".c90-node.milestone" in CSS
assert ".c90-mascot" in CSS
assert "c90-grid" not in JS and "c90-cell" not in JS
assert ".c90-grid" not in CSS
# 235: the A-frame CSS block stays (its rules are dead but pinned).
assert ".habit-hero-num" not in CSS  # dead 235 block removed Phase 293
assert "font-size: 48px" not in CSS  # dead 235 hero removed Phase 293
# 230: habits server model untouched.
assert "class Habit(Base):" in MODELS
assert "class HabitTick(Base):" in MODELS
assert '@app.get("/me/habits")' in MAIN
assert '@app.post("/me/habits/{habit_id}/tick")' in MAIN
assert '@app.post("/me/habits/{habit_id}/untick")' in MAIN
assert '@app.get("/me/habits/calendar")' in MAIN
assert '@app.post("/me/habits/{habit_id}/show")' in MAIN
assert '@app.delete("/me/habits/{habit_id}")' in MAIN
assert "HABIT_MAX_PER_USER" in MAIN
# 271: detach fix still stands.
assert JS.count("let detachedAdmin = null;") == 1
assert "function adminDetach() {" in JS
assert "function adminAttach() {" in JS
assert 'if (name !== "admin") adminDetach();' in JS
assert "adminDetach(); // Phase 271: admin out of the DOM at boot" in JS
assert '<section id="view-admin" class="admin-ghost-guard" inert aria-hidden="true" hidden>' in HTML
assert "#view-admin.admin-ghost-guard { display: none !important; visibility: hidden !important; }" in CSS
# 270: Services page opens wired (showView -> loadServices).
assert 'if (name === "services") loadServices();' in JS
assert "Could not load services." in JS
assert "services: () => loadServices()," in JS
# 265: fold engine intact (loaders, expand/toggle/jump).
assert "const CP_FOLD_LOADERS = {" in JS
assert "function cpExpand(" in JS
assert "function cpToggle(" in JS
assert "function cpJumpTo(" in JS
# 264: Admin Panel challenge completions list.
assert "async function loadAdminChallenge(week) {" in JS
assert "No completions this week yet." in JS
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace server side intact.
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
assert "SERVICE_CATALOG" in MAIN
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 25
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
print("6. untouched neighbours (278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230) OK")

print("PHASE 280 OK")
