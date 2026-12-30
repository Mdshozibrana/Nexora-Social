"""Phase-368 tests: Funny QR stamp (owner reference style)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase368.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase368.db"):
    os.remove("test_phase368.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
import app.main as main_mod
_counter=[0]
async def fake_upload(user, file, caption=""):
    _counter[0]+=1
    kind="video" if (file.filename or "").endswith(".mp4") else "photo"
    if kind=="video":
        return ("video", ("/tmp/cs366_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs366file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs366vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
main_mod._finish_video_post = fake_finish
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

ADMIN = H(777, "Admin", "admin368")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text



# 1 version pins
assert HTML.count("?v=378") == 5
assert ("?v=36" + "6") not in HTML
assert JS.count("?v=378") == 17, JS.count("?v=378")
assert 'menu_url.rstrip("/") + "/?v=378"' in BOT
assert _health_version() == 378
assert len({r.path for r in app.routes}) == 254, len({r.path for r in app.routes})
assert len(_BACKUP_TABLES) == 71
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")

# 2 markers
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for s in ("FQR368", "_fqr368_animal", "_fqr368_square", "_fqr368_face",
          "ERROR_CORRECT_H", '"scan me"', "qr-img-funny368"):
    assert s in MAIN or s in JS or s in CSS, s
# rest unchanged: download card + share + copy still wired
for s in ('cardUrl = qrUrl.replace("/me/qr?", "/me/qr-card?")',
          "shareQrLink", "Scan to open my profile"):
    assert s in JS, s
print("2. markers + rest-unchanged OK")

# 3 deterministic animal per member, all 8 reachable
from app.main import _fqr368_animal, _FQR368_ANIMALS, _build_profile_qr_png
def link(uid): return f"https://t.me/NexoraSocial_bot?start=profile_{uid}"
animals = [_fqr368_animal(link(1000 + i)) for i in range(8)]
assert animals == list(_FQR368_ANIMALS), animals
assert _fqr368_animal(link(6398367372)) == _fqr368_animal(link(6398367372))
assert _fqr368_animal(link(1)) != _fqr368_animal(link(2))
print("3. deterministic different animal per member OK", animals)

# 4 stamp PNG: size, transparent perforated corners, scan me, grid exact
import io
from PIL import Image
import qrcode as _qr
for uid in (1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007, 6398367372):
    png = _build_profile_qr_png(link(uid))
    img = Image.open(io.BytesIO(png)).convert("RGBA")
    assert img.size == (760, 980), img.size
    for (x, y) in ((2, 2), (757, 2), (2, 977), (757, 977)):
        assert img.getpixel((x, y))[3] == 0, (uid, x, y)
    q = _qr.QRCode(error_correction=_qr.constants.ERROR_CORRECT_H, border=0)
    q.add_data(link(uid)); q.make(fit=True)
    m = q.modules; n = len(m)
    size, pad = 620, 620 * 0.045
    cell = (size - 2 * pad) / n
    gray = img.convert("L")
    def _corner(r, cc):
        for fr, fc in ((0, 0), (0, n - 7), (n - 7, 0)):
            if fr <= r < fr + 7 and fc <= cc < fc + 7:
                return (r - fr) in (0, 6) and (cc - fc) in (0, 6)
        return False
    for r in range(n):
        for cc in range(n):
            if _corner(r, cc):
                continue  # rounded finder corner
            px = gray.getpixel((int(70 + pad + (cc + 0.5) * cell),
                                int(66 + pad + (r + 0.5) * cell)))
            assert (px < 128) == bool(m[r][cc]), (uid, r, cc, px)
    dark = sum(1 for y in range(850, 920) for x in range(60, 320)
               if gray.getpixel((x, y)) < 128)
    assert dark > 100, dark
print("4. stamp grid exact for all animals + owner id OK")

# 5 live routes: token gate + per-member bytes differ (negative controls)
def reg(uid, name, username):
    h = H(uid, name, username)
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    return h
A = reg(368001, "Alice", "alice368")
B = reg(368002, "Bob", "bob368")
tok_a = c.get("/me/qr-token", headers=A).json()["token"]
r = c.get("/me/qr?qt=" + tok_a)
assert r.status_code == 200 and r.headers["content-type"] == "image/png"
tok_b = c.get("/me/qr-token", headers=B).json()["token"]
r2 = c.get("/me/qr?qt=" + tok_b)
assert r2.content != r.content
assert c.get("/me/qr").status_code == 401
assert c.get("/me/qr?qt=" + tok_a[:-2] + "xx").status_code == 401
card = c.get("/me/qr-card?qt=" + tok_a)
assert card.status_code == 200
assert Image.open(io.BytesIO(card.content)).size == (1080, 1500)
print("5. routes + token gate + card OK")
print("ALL PHASE 368 TESTS PASS")
