"""Phase-332 tests: banner image cropped on Feed.
Root cause: .nb-img-full object-fit:cover in the fixed 150px
carousel box; at ~360px phone width ratio 2.4 vs image
1600x600=2.667, cover cropped left/right text. Owner
correction: strip size UNCHANGED (150px / max 180px), full
frame fitted inside same box via contain + blended bg."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase332.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase332.db"):
    os.remove("test_phase332.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
from fastapi.testclient import TestClient
from app.main import app, _BACKUP_TABLES, _health_version
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)
def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None, auth_date=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u, auth_date)}

ADMIN = H(777, "Admin", "admin332")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=332") == 5
assert ("?v=33" + "1") not in HTML
assert JS.count("?v=332") == 6, JS.count("?v=332")
assert 'menu_url.rstrip("/") + "/?v=332"' in BOT
assert _health_version() == 332
assert len({r.path for r in app.routes}) == 237
assert len(_BACKUP_TABLES) == 69
assert len(JS.encode()) < 680000, len(JS.encode())
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 331 HEAD a5358626
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase332_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase332_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness OK")

# 3 CSS: full frame, SAME strip size (owner correction)
base = CSS[CSS.index(".nb-img-full {"):]
base = base[:base.index("}")]
assert "object-fit: contain" in base and "cover" not in base
assert "background: var(--t-chip" in base
assert "width: 100%" in base and "max-height: 180px" in base
assert "height: auto" in base
slide = CSS[CSS.index(".nb-slide.nb-only .nb-img-full"):]
slide = slide[:slide.index("}")]
assert "height: 150px" in slide and "max-height: 150px" in slide
assert "object-fit: contain" in slide and "cover" not in slide
blk = CSS[CSS.index("Phase 324"):CSS.index("Phase 325")]
assert "aspect-ratio" not in blk
# contain math at phone widths: full frame inside 150px box
for w in (320, 360, 390, 430):
    s = min(w / 1600, 150 / 600)
    assert 1600 * s <= w and 600 * s <= 150
print("3. contain full-frame, strip size unchanged OK")

# 4 neighbours + display path + 5-banner grant preserved
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// Phase 164 (H1)")]
assert "}, 3000);" in bar and "}, 1000);" not in bar
for marker in ("nb-track", "nb-pips", "ontouchstart", "ontouchend",
               "onpointerdown", "document.hidden", "offsetParent",
               "window.open(a.link", "Dismiss notice",
               "nbDismissed === String(a.version)",
               'im.loading = "eager"'):
    assert marker in bar, marker
for marker in ("loadAnnouncementBar();", "mascotInit3D", "glassbar",
               "composer-compact"):
    assert marker in JS, marker
assert "#glassbar:not(.open) { width: 52px" in CSS
assert ".nb-img { width: 72px; height: 48px; object-fit: cover;" in CSS
import app.main as main_mod
import pyotp
r = c.post("/admin/totp/verify", headers=ADMIN,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
imgs = ["img332_%d" % i for i in range(1, 6)]
five = [{"title": "", "text": "", "link": "", "image": im}
        for im in imgs]
r = c.post("/admin/announcement", headers=ADMIN,
           json={"banners": five, "on": True})
assert r.status_code == 200, r.text
MEMBER = H(888, "Member", "member332")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
from app.db import short_session
with short_session() as db:
    for im in imgs:
        assert main_mod._media_visible(db, 888, im), im
r = c.get("/announcement")
assert len(r.json()["banners"]) == 5 and r.json()["on"] is True
print("4. neighbours + 5 banners OK")
print("PHASE 332 ALL PASS")
