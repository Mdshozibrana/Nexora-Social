"""Phase-326 tests: banner dismiss is session-only."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase326.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase326.db"):
    os.remove("test_phase326.db")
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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)
def make_init_data(user):
    params = {"auth_date": str(int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(), hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


A = H(1603, "Banner326", "banner326")
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.status_code == 200, r.text
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()

# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=32" + "5") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 banner wiring: strip above composer, boot call, editor fields
assert HTML.index('id="announce-bar"') < HTML.index('class="composer card"')
for marker in ("announce-slots", "announce-on",
               "Feed notice banner"):
    assert marker in HTML, marker
for marker in ("loadAnnouncementBar();", "nbDismissed",
               "composer-compact", "/admin/banner-image",
               "Dismiss notice", "window.open(a.link", "nb-only", "nb-img-full", "clear_image"):
    assert marker in JS, marker
# link hidden: never rendered as text
assert "s.textContent = a.link" not in JS
assert "b.textContent = a.link" not in JS
blk = CSS[CSS.index("Phase 325"):CSS.index("Phase 356 Portfolio")]
assert ".nb-on-row" in blk and "width: 20px" in blk
assert "html[data-theme]" in blk
# Show/VBU handlers must not receive the click event as an arg
assert "as.onclick = () => saveAnnouncement(false);" in JS
assert "as.onclick = saveAnnouncement;" not in JS
assert "go.onclick = () => searchVbu();" in JS
assert "go.onclick = searchVbu;" not in JS
assert 'class="hint nb-on-row"' in HTML
# Phase 326: dismiss is in-memory only; legacy key only removed
assert 'let nbDismissed = "";' in JS
assert "nbDismissed === String(a.version)" in JS
assert "nbDismissed = String(a.version);" in JS
assert 'localStorage.getItem("nx_nb_seen")' not in JS
assert 'localStorage.setItem("nx_nb_seen"' not in JS
assert 'localStorage.removeItem("nx_nb_seen")' in JS
print("2. banner wiring OK")

# 3 proof harness + negative control on base 06d76836
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase326_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase326_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server: member cannot write, admin can, link validation, on/off
ADM = H(777, "Admin326", "admin326")
r = c.post("/auth", headers=ADM, json={"initData": ADM["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/admin/announcement", headers=A,
           json={"text": "hacked", "title": "x"})
assert r.status_code in (401, 403), (r.status_code, r.text)
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "Notice text", "title": "Big news",
                 "link": "https://example.com/x", "on": True})
assert r.status_code == 200, r.text
d = r.json()
assert d["text"] == "Notice text" and d["title"] == "Big news"
assert d["link"] == "https://example.com/x" and d["version"] != "0"
r = c.get("/announcement")
assert r.json()["title"] == "Big news"
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "t", "link": "javascript:alert(1)"})
assert r.status_code == 400, r.text
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "Notice text", "title": "Big news",
                 "link": "https://example.com/x", "on": False})
assert r.status_code == 200 and r.json()["text"] == ""
r = c.post("/admin/banner-image", headers=A,
           files={"file": ("x.png", b"123", "image/png")})
assert r.status_code in (401, 403), r.status_code
print("4. server admin-only OK")

# 4b image-only: image survives empty title/text, clear removes it
from app.db import SessionLocal
from app.main import _nb_set
db = SessionLocal(); _nb_set(db, "nb_img", "imgfile326"); db.commit(); db.close()
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "", "title": "", "link": "https://example.com/y", "on": True})
assert r.status_code == 200 and r.json()["image"] == "imgfile326", r.text
assert r.json()["text"] == "" and r.json()["title"] == ""
r = c.get("/announcement"); assert r.json()["image"] == "imgfile326"
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "", "title": "", "on": True, "clear_image": True})
assert r.status_code == 200 and r.json()["image"] == "", r.text
print("4b. image-only OK")

# 5 neighbours
for marker in ("mascotInit3D", "glassbar", "loadFeed",
               "composer-post", "totpInline"):
    assert marker in JS, marker
r = c.get("/health")
assert r.status_code == 200 and _health_version() == 359
print("5. neighbours OK")
print("PHASE 326 OK")
