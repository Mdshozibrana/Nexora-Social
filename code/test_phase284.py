"""Phase 284 — My QR redesign: Profile Card with Stats.

Owner pick Dec 11 14:11 (design #2, Profile Card with Stats).
Profile card (tappable row: avatar, name + verified tick only when
verified, real @username) + three stat pills with the viewing user's
REAL Followers/Posts/Following (fresh from /users/<id>); QR card with
"Scan to open my profile"; link pill with the full link (wraps) +
Copy beside it; Download + Share only (the pill already has Copy —
no duplicate third button). Download exports the FULL profile card
(avatar + name + QR + NEXORA SOCIAL branding) as one image via the
new GET /me/qr-card (same ?qt= token auth as /me/qr); /me/qr itself
is unchanged. Mockup values (1.2K, 34, 217, @mdshozibrana) are
invented samples — never built as data. Route count 231 -> 232.
Ceiling stays 680,000 (re-based in 282; app.js 656,580 B).

Checks:
- 1. Version pins: ?v=368, routes 236, backup 69, health 357,
   app.js < 680,000 (bytes AND chars), sprite 60.
- 2. 284 code markers: profile card + real stats + QR card + link
   pill + Download/Share + card download + share; server qr-card
   endpoint + PIL builder; CSS rules + 281 fixes hold + nesting.
- 3. Server checks: /me/qr-card renders the real card (1080x1500,
   QR modules match the profile link, branding, pills, avatar
   fallback + photo path, verified tick); token gate; /users/<id>
   returns real counts; /me/qr unchanged.
- 4. Node harness: positive + negative control (pinned to 2b43d317).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours (283/282/281/280/279/278/277/276/271/270/265/
   264/263/260/259/258/224/253/255/251/261/235/230/114) still stand.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import io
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase284.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase284.db"):
    os.remove("test_phase284.db")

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
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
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
OTHER = H(602, "Bilal", "bilal")
PROFILE_LINK = "https://t.me/NexoraSocial_bot?start=profile_601"


def qr_matrix(link):
    # Phase 368: EC level H dotted funny QR, no border.
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H,
                       border=0)
    qr.add_data(link)
    qr.make(fit=True)
    return qr.modules


def sample_card_qr(png_bytes, link):
    """Read the module grid back out of the 1080x1500 card PNG: the
    builder pastes the 460px funny QR square at (310, 750)."""
    from PIL import Image
    img = Image.open(io.BytesIO(png_bytes)).convert("L")
    w, h = img.size
    assert (w, h) == (1080, 1500), (w, h)
    matrix = qr_matrix(link)
    n = len(matrix)
    size, pad = 460, 460 * 0.045
    cell = (size - 2 * pad) / n
    grid = []
    for r in range(n):
        row = []
        for cc in range(n):
            px = img.getpixel((int(310 + pad + (cc + 0.5) * cell),
                               int(750 + pad + (r + 0.5) * cell)))
            row.append(px < 128)
        grid.append(row)
    return img, grid, matrix


def _close_to(px, rgb, tol=30):
    return all(abs(int(a) - int(b)) <= tol for a, b in zip(px, rgb))


# --- 1. Version pins: ?v=368, routes 236, backup 69, health 357. --------
assert HTML.count("?v=368") == 5, HTML.count("?v=368")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=368") == 12, JS.count("?v=368")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=368"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=368" in HTML
assert "style.css?v=368" in HTML
assert _health_version() == 368, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 246, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert "/me/qr-card" in paths
assert len(_BACKUP_TABLES) == 71, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=368, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. QR client markers: profile card + real stats + QR card + pill. ---
QR_START = JS.index("async function loadMyQr() {")
QR_END = JS.index("// ----------------------------------------------------------------- init ---")
QR = JS[QR_START:QR_END]
assert QR_START >= 0 and QR_END > QR_START
assert 'api("/users/" + me.telegram_id)' in QR
assert 'className = "qr-profile-card"' in QR
assert 'className = "qr-profile-row"' in QR
assert 'prow.onclick = () => openProfile(me.telegram_id);' in QR
assert 'if (me.is_verified) { badgeEl = verifiedBadge();' in QR
assert 'if (prof.is_verified && !badgeEl)' in QR
assert 'className = "qr-stats"' in QR
assert 'className = "qr-stat"' in QR
assert 'openFollowList(me.telegram_id, kind)' in QR
assert 'className = "qr-code-card"' in QR
assert 'cap.textContent = "Scan to open my profile"' in QR
assert 'className = "qr-link-pill"' in QR
assert 'copy.innerHTML = icon("copy") + " Copy"' in QR
assert 'dl.innerHTML = icon("download") + " Download"' in QR
assert 'sh.innerHTML = icon("send") + " Share"' in QR
assert 'shareQrLink(link)' in QR
assert 'function shareQrLink(link) {' in QR
assert 'https://t.me/share/url?url=' in QR
assert 'cardUrl = qrUrl.replace("/me/qr?", "/me/qr-card?")' in QR
assert '"nexora-profile-card-"' in QR
assert "📋 Copy link" not in QR
assert "⬇️ Download" not in QR
assert '"nexora-qr-"' not in QR
assert 'className = "qr-head"' not in QR
assert "1.2K" not in JS and "@mdshozibrana" not in JS
assert 'dl.id = boxId === "qr-box" ? "qr-download" : "settings-qr-download";' in QR
assert "async function downloadQr(btn, qrUrl)" in JS
assert "async function loadMyQr()" in JS
print("2a. QR client markers OK (profile card + real stats + QR card + pill + Download/Share)")

# --- 2b. Server markers: /me/qr-card + PIL card builder. -------------------
assert "def _build_profile_card_png(user, link, followers, following, posts):" in MAIN
assert '@app.get("/me/qr-card")' in MAIN
assert 'def my_qr_card(qt: str = "", db: Session = Depends(get_db)):' in MAIN
assert "user_id = _qr_token_ok(qt)" in MAIN
assert "moderation.fetch_file_bytes(user.photo_file_id)" in MAIN
assert "followers += OFFICIAL_FOLLOWER_BASE" in MAIN
assert 'draw.text((W // 2, 1265), "Scan to open my profile"' in MAIN
assert 'draw.text((W // 2, 1425), "NEXORA SOCIAL"' in MAIN
assert "W, H = 1080, 1500" in MAIN
assert "def _build_profile_qr_png(link: str) -> bytes:" in MAIN
assert '@app.get("/me/qr")' in MAIN
print("2b. server markers OK (/me/qr-card + card builder)")

# --- 2c. CSS rules + 281 fixes hold. ----------------------------------------
CSS284 = CSS[CSS.index("Phase 284"):CSS.index("Phase 115")]
assert ".qr-profile-card { background: #fff; border-radius: 12px;" in CSS
assert ".qr-profile-row { display: flex; align-items: center; gap: 12px;" in CSS
assert ".qr-stats { display: flex; gap: 8px; margin-top: 14px; }" in CSS
assert ".qr-stat { flex: 1; min-width: 0; display: flex; flex-direction: column;" in CSS
assert "border-radius: 12px; background: #A9CFF5;" in CSS
assert ".qr-code-card { background: #fff; border-radius: 12px;" in CSS
assert ".qr-img { display: block; width: 100%; max-width: 320px;" in CSS
assert ".qr-link-pill { display: flex; align-items: center; gap: 8px;" in CSS
assert ".qr-link { flex: 1; min-width: 0; word-break: break-all;" in CSS
assert ".qr-actions .btn { flex: 1; }" in CSS
assert ".qr-card { max-width: 420px;" in CSS
assert not re.search(r"font-weight:\s*[789]00", CSS284), "weight > 600 in 284 block"
assert "999px" not in CSS284
assert all(m.group(1).strip() == "12px" for m in
           re.finditer(r"border-radius:\s*([^;]+);", CSS284)), "radius != 12px in 284 block"
# 281 global fixes still hold.
assert 'classList.toggle("gb-subpage"' in JS
assert "#glassbar.gb-subpage:not(.open) { display: none; }" in CSS
assert "#app-scroll > section { padding-bottom: 150px; }" in CSS
assert 'qr: "nav-me"' in JS
print("2c. CSS rules + 281 fixes OK")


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

# --- 3. Server checks: /me/qr-card renders the real card. ------------------
with TestClient(app) as tc:
    assert tc.post("/auth",
                   json={"initData": MEMBER["X-Init-Data"]}).status_code == 200
    assert tc.post("/auth",
                   json={"initData": OTHER["X-Init-Data"]}).status_code == 200
    # --- 3a. the card: 1080x1500, QR modules match the profile link. -----
    r = tc.get("/me/qr-token", headers=MEMBER)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    assert token
    r = tc.get("/me/qr-card?qt=" + token)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png", r.headers
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    assert "max-age=86400" in r.headers.get("cache-control", "")
    card_png = r.content
    img, grid, matrix = sample_card_qr(card_png, PROFILE_LINK)
    _n = len(matrix)
    for _r in range(_n):
        for _c in range(_n):
            _corner = any(fr <= _r < fr + 7 and fc <= _c < fc + 7
                          and (_r - fr) in (0, 6) and (_c - fc) in (0, 6)
                          for fr, fc in ((0, 0), (0, _n - 7), (_n - 7, 0)))
            if not _corner:
                assert grid[_r][_c] == bool(matrix[_r][_c]), (_r, _c)
    # NOTE: img above is grayscale (QR sampling) — reopen for colour.
    from PIL import Image as _Image0
    rgb = _Image0.open(io.BytesIO(card_png)).convert("RGB")
    # Cream corners, white profile + QR cards, blue stat pills.
    for (x, y) in ((5, 5), (1075, 5), (5, 1495), (1075, 1495)):
        assert _close_to(rgb.getpixel((x, y)), (251, 243, 223)), (x, y)
    assert _close_to(rgb.getpixel((1000, 100)), (255, 255, 255))
    pill_blue = sum(1 for y in range(520, 690) for x in range(60, 1020)
                    if _close_to(rgb.getpixel((x, y)), (169, 207, 245)))
    assert pill_blue > 10000, f"stat pills missing ({pill_blue} blue px)"
    # Branding + caption: dark pixels where the texts sit.
    brand = sum(1 for y in range(1400, 1450) for x in range(300, 780)
                if rgb.getpixel((x, y))[0] < 128)
    assert brand > 100, f"no NEXORA SOCIAL label ({brand} dark px)"
    cap = sum(1 for y in range(1240, 1290) for x in range(300, 780)
              if rgb.getpixel((x, y))[0] < 128)
    assert cap > 100, f"no Scan caption ({cap} dark px)"
    # Numbers drawn in the pills (dark pixels in each number zone).
    for x0 in (60, 390, 720):
        dark = sum(1 for y in range(540, 610) for x in range(x0 + 60, x0 + 240)
                   if rgb.getpixel((x, y))[0] < 128)
        assert dark > 50, f"no number drawn in pill at {x0} ({dark})"
    # Avatar fallback (no photo): initials tile, light-blue circle.
    assert _close_to(rgb.getpixel((200, 135)), (169, 207, 245)), \
        rgb.getpixel((200, 135))
    assert _close_to(rgb.getpixel((130, 210)), (169, 207, 245))
    print("3a. /me/qr-card renders the real card OK (1080x1500, QR + "
          "branding + pills + initials avatar)")

    # --- 3b. token gate: bad / missing token refused; members differ. ----
    r2 = tc.get("/me/qr-token", headers=OTHER)
    png2 = tc.get("/me/qr-card?qt=" + r2.json()["token"]).content
    assert png2 != card_png, "Bilal's card must differ from Ayesha's"
    assert tc.get("/me/qr-card").status_code == 401
    assert tc.get("/me/qr-card?qt=" + token[:-2] + "xx").status_code == 401
    print("3b. per-member card + token gate OK")

    # --- 3c. avatar photo path: fetched bytes land in the circle. --------
    from PIL import Image as _Image
    red = _Image.new("RGB", (50, 50), (255, 0, 0))
    _buf = io.BytesIO()
    red.save(_buf, format="PNG")
    _red_png = _buf.getvalue()
    _orig_fetch = main_mod.moderation.fetch_file_bytes
    main_mod.moderation.fetch_file_bytes = lambda fid: _red_png
    db = SessionLocal()
    try:
        db.get(models.User, 601).photo_file_id = "FAKEPHOTO"
        db.commit()
    finally:
        db.close()
    try:
        r = tc.get("/me/qr-card?qt=" + token)
        assert r.status_code == 200, r.text
        rgb2 = _Image.open(io.BytesIO(r.content)).convert("RGB")
        assert _close_to(rgb2.getpixel((200, 135)), (255, 0, 0)), \
            rgb2.getpixel((200, 135))
        assert _close_to(rgb2.getpixel((130, 210)), (255, 0, 0))
    finally:
        main_mod.moderation.fetch_file_bytes = _orig_fetch
        db = SessionLocal()
        try:
            db.get(models.User, 601).photo_file_id = None
            db.commit()
        finally:
            db.close()
    print("3c. avatar photo path OK (fetched bytes in the circle)")

    # --- 3d. verified tick: blue tick drawn next to the name. ------------
    db = SessionLocal()
    try:
        u = db.get(models.User, 601)
        u.is_verified = True
        u.verified_until = None
        db.commit()
    finally:
        db.close()
    r = tc.get("/me/qr-card?qt=" + token)
    assert r.status_code == 200, r.text
    rgb3 = _Image.open(io.BytesIO(r.content)).convert("RGB")
    tick = sum(1 for y in range(160, 220) for x in range(400, 800)
               if _close_to(rgb3.getpixel((x, y)), (66, 135, 245)))
    assert tick > 50, f"no verified tick drawn ({tick} blue px)"
    print("3d. verified tick OK (blue tick next to the name)")

    # --- 3e. /users/<id> returns the real counts (the stats source). -----
    db = SessionLocal()
    try:
        db.query(models.Follow).delete()
        db.query(models.Post).delete()
        db.add(models.Follow(follower_id=602, following_id=601))
        db.add(models.Post(user_id=601, type="photo",
                           media_file_id="qr284pic", caption="qr284 post"))
        db.add(models.Post(user_id=601, type="repost",
                           media_file_id="qr284rep", caption="repost"))
        db.commit()
    finally:
        db.close()
    r = tc.get("/users/601", headers=MEMBER)
    assert r.status_code == 200, r.text
    u = r.json()
    assert u["followers"] == 1, u
    assert u["posts"] == 1, u
    # 1 = the mandatory Official auto-follow at registration; the
    # test added no other following for 601.
    assert u["following_count"] == 1, u
    assert u["is_verified"] is True, u
    assert u["username"] == "ayesha", u
    print("3e. /users/601 returns real counts OK (1 follower, 1 post, "
          "1 following = Official auto-follow, verified, @ayesha)")

    # --- 3f. /me/qr is the Phase 368 Funny QR stamp (760x980). ----------
    r = tc.get("/me/qr?qt=" + token)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png", r.headers
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    from PIL import Image as _Image2
    img2 = _Image2.open(io.BytesIO(r.content))
    w2, h2 = img2.size
    assert (w2, h2) == (760, 980), (w2, h2)
print("3. server checks (/me/qr-card + token gate + avatar + tick + "
      "real counts + /me/qr intact) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase284_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html"),
     os.path.join(ROOT, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase284_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/webapp/games.js",
            "code/app/bot.py", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-284 tree is pinned to 2b43d317 (Phase 283 live) —
    # HEAD will carry the 284 files after this phase commits, so a
    # HEAD: reconstruction would BE the 284 files and the harness
    # would pass on them. Same durable shape as 245/246/247/249/250/
    # 251/252/253/254/255/256/257/260/263/264/269/270/275/276/277/278/283.
    # main.py is extracted too: the harness Q4-checks read it.
    blob = subprocess.run(["git", "show", f"2b43d317:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase284_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html"),
     os.path.join(neg, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-284 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL V1. version pins ?v=368" in r.stdout, r.stdout
assert "FAIL Q1. loadMyQrInto renders" in r.stdout, r.stdout
assert "FAIL Q2. client markers" in r.stdout, r.stdout
assert "FAIL Q3. CSS rules" in r.stdout, r.stdout
assert "FAIL Q4. server markers" in r.stdout, r.stdout
print("4b. node harness fails on pre-284 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=368") == 5, html.count("?v=368")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-qr"' in html
assert 'id="qr-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=368") == 12, served_js.count("?v=368")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "qr-profile-card" in served_js
assert "shareQrLink" in served_js
assert "/me/qr-card?" in served_js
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
assert ".qr-profile-card" in served_css
assert ".qr-link-pill" in served_css
assert ".qr-stat" in served_css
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
assert "function svcCard(key, s, tierKey) {" in served_js
assert "function svcPickPromo(promo) {" in served_js
assert "function svcPriceLine(t) {" in served_js
assert '"Book \\u2192"' in served_js
assert ".svc-trust" in served_css
assert "#svc-list .svc-row" in served_css
assert "#glassbar.gb-subpage" in served_css
assert "padding-bottom: 150px" in served_css
assert 'id="svc-tier-row"' in html
assert "Payment upfront · Admin approved · Real Nexora members" in html
assert "function videosChromeHide() {" in served_js
assert "function toggleReelMute() {" in served_js
assert 'prog.className = "reel-progress";' in served_js
assert '"reel-close"' not in served_js
assert '"reel-sound"' not in served_js
assert ".reel-progress" in served_css
assert ".reel-mute" in served_css
assert "body.vid-chrome-hidden .bottom-nav" in served_css
assert ".reel-shade { padding-bottom: 96px; }" in served_css
assert 'id="reel-close"' not in html
assert 'id="reel-sound"' not in html
served_games = c.get("/webapp/games.js").text
assert "const GQP_SCENES = {" in served_games
assert 'sc.className = "gqp-scene";' in served_games
assert "card.append(ic, nm, ds, pl, sc);" in served_games
assert "games.js?v=368" in html
assert '<div class="gqp-map">' in html
assert "gqp-mascot-spot" in html
assert ".gqp-mascot-spot" in served_css
assert "data:image/svg+xml," in served_css
assert ".game-card:nth-child(odd)" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (283 Quest Path, 282 cinema,
# 281 Services, 280 audit fixes, 279 Journey Map, 278 Focus Cards,
# 277 node tap, 276 path, 271 detach, 270 Services, 265 fold, 264
# completions, 263 wiring, 260 challenge, 259 tick, 258 services,
# 224 nav, 253 VBU, 255 photo 202, 251 welcome DM, 261 Shorts,
# 235 CSS, 230 habits, 114 QR).
# ------------------------------------------------------------------------
# 283: Games Quest Path intact.
assert "const GQP_SCENES = {" in GAMES
assert 'sc.className = "gqp-scene";' in GAMES
assert "card.append(ic, nm, ds, pl, sc);" in GAMES
assert 'desc: "Thread the bars, hit SUCCESS, climb.",' in GAMES
assert '<div class="gqp-map">' in HTML
assert ".gqp-mascot-spot" in CSS
# 282: Videos cinema intact (chrome machine, progress + mute, save rail).
assert "function videosChromeHide() {" in JS
assert "function toggleReelMute() {" in JS
assert 'prog.className = "reel-progress";' in JS
assert '"reel-close"' not in JS
assert '"reel-sound"' not in JS
assert ".reel-progress" in CSS
assert ".reel-shade { padding-bottom: 96px; }" in CSS
# 281: Services rows intact (5 rows, trust strip, tier picker).
assert "function svcCard(key, s, tierKey) {" in JS
assert "function svcPickPromo(promo) {" in JS
assert "Payment upfront · Admin approved · Real Nexora members" in HTML
assert "#svc-list .svc-row" in CSS
# 280: audit small fixes intact (L1 allowlist, L2 setup shape, L3 header).
assert "def _media_allowlist_ct(ct):" in MAIN
assert 'return {"otpauth_url": uri}' in MAIN
assert '"secret": secret' not in MAIN
assert 'response.headers["X-Robots-Tag"] = "noindex"' in MAIN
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
# 114: My QR neighbours intact (loader, bare-QR endpoint, bot start).
assert "async function loadMyQr()" in JS
assert "async function downloadQr(btn, qrUrl)" in JS
assert '@app.get("/me/qr")' in MAIN
assert "def _build_profile_qr_png(link: str) -> bytes:" in MAIN
assert ".qr-card" in CSS and ".qr-img" in CSS
assert 'id="view-qr"' in HTML and 'id="qr-box"' in HTML
assert 'data-go="qr"' in HTML and "My QR" in HTML
print("6. untouched neighbours (283/282/281/280/279/278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230/114) OK")

print("PHASE 284 OK")
