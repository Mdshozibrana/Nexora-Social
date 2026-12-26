"""Phase-327 tests: banner carousel up to 5, auto-slide 1s."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase327.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase327.db"):
    os.remove("test_phase327.db")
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
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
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


A = H(1604, "Banner327", "banner327")
r = c.post("/auth", headers=A, json={"initData": A["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=32" + "6") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 carousel + editor wiring
assert HTML.index('id="announce-bar"') < HTML.index('class="composer card"')
for marker in ("announce-slots", "announce-on", "Feed notice banner",
               "Image only works too", 'class="hint nb-on-row"'):
    assert marker in HTML, marker
for marker in ("loadAnnouncementBar();", "nbDismissed",
               "composer-compact", "/admin/banner-image",
               "Dismiss notice", "window.open(a.link", "nb-only",
               "nb-img-full", "clear_image", "nb-track", "nb-pips",
               "nb-pip", "renderBannerSlots", "collectBannerSlots",
               "uploadBannerImage", "ontouchstart", "ontouchend",
               "onpointerdown", "document.hidden", "offsetParent",
               "}, 3000);", "translateX("):
    assert marker in JS, marker
assert "s.textContent = a.link" not in JS
assert "b.textContent = a.link" not in JS
# Show/Clear handlers must not receive the click event as an arg
assert "as.onclick = () => saveAnnouncement(false);" in JS
assert "ac.onclick = () => saveAnnouncement(true);" in JS
assert "as.onclick = saveAnnouncement;" not in JS
# session-only dismiss kept (Phase 326)
assert 'let nbDismissed = "";' in JS
assert "nbDismissed === String(a.version)" in JS
assert 'localStorage.getItem("nx_nb_seen")' not in JS
assert 'localStorage.setItem("nx_nb_seen"' not in JS
blk = CSS[CSS.index("Phase 327"):CSS.index("Phase 356 Portfolio")]
assert ".nb-track" in blk and "transition: transform" in blk
assert "html[data-theme]" in blk and ".nb-pip" in blk
assert "#FFFFFF" not in CSS[CSS.index("Phase 323"):CSS.index("Phase 356 Portfolio")]
import re
assert not re.search(r"font-weight: [7-9]00", blk)
assert not re.search(r"border-radius: (?!12px|24px)", blk)  # 336 sheet 24px
assert "nb_banners" in MAIN and "At most 5 banners" in MAIN
print("2. carousel wiring OK")

# 3 proof harness + negative control on base 899e152f
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase327_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase327_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("3. proof harness OK")

# 4 server: member cannot write; migration; 5-slot limit; links
ADM = H(777, "Admin327", "admin327")
r = c.post("/auth", headers=ADM, json={"initData": ADM["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/admin/announcement", headers=A,
           json={"banners": [{"title": "hacked"}]})
assert r.status_code in (401, 403), (r.status_code, r.text)
r = c.post("/admin/banner-image", headers=A,
           files={"file": ("x.png", b"123", "image/png")},
           data={"slot": "1"})
assert r.status_code in (401, 403), r.status_code
# existing live Welcome banner (legacy keys only) = banner 1
from app.db import SessionLocal
from app.main import _nb_set
db = SessionLocal(); _nb_set(db, "nb_img", "welcome327"); db.commit(); db.close()
r = c.get("/announcement"); d = r.json()
assert d["banners"] == [{"title": "", "text": "", "link": "",
                         "image": "welcome327"}], d
assert d["image"] == "welcome327"
# save 3 banners with per-banner hidden links
three = [{"title": "One", "text": "a",
          "link": "https://example.com/1", "image": "welcome327"},
         {"title": "", "text": "", "link": "https://example.com/2",
          "image": "img327b"},
         {"title": "Three", "text": "c", "link": "", "image": ""}]
r = c.post("/admin/announcement", headers=ADM,
           json={"banners": three, "on": True})
assert r.status_code == 200, r.text
d = r.json()
assert d["banners"] == three, d
assert d["title"] == "One" and d["text"] == "a"
assert d["link"] == "https://example.com/1"
assert d["image"] == "welcome327" and d["version"] != "0"
# 6 banners refused; non-https link in any slot refused
r = c.post("/admin/announcement", headers=ADM,
           json={"banners": three + three})
assert r.status_code == 400, r.text
bad = [dict(three[0]), dict(three[1], link="javascript:alert(1)")]
r = c.post("/admin/announcement", headers=ADM, json={"banners": bad})
assert r.status_code == 400, r.text
r = c.get("/announcement")
assert r.json()["banners"] == three  # refused saves changed nothing
# exactly 5 accepted
five = three + [{"title": "Four", "text": "", "link": "", "image": ""},
                {"title": "Five", "text": "", "link": "", "image": ""}]
r = c.post("/admin/announcement", headers=ADM,
           json={"banners": five, "on": True})
assert r.status_code == 200 and len(r.json()["banners"]) == 5, r.text
# legacy single-banner save updates slot 1, keeps slots 2-5
r = c.post("/admin/announcement", headers=ADM,
           json={"text": "new", "title": "First",
                 "link": "https://example.com/first", "on": True})
d = r.json()
assert d["banners"][0]["title"] == "First", d
assert d["banners"][0]["image"] == "welcome327", d
assert len(d["banners"]) == 5 and d["banners"][4]["title"] == "Five"
# on/off + clear all
r = c.post("/admin/announcement", headers=ADM,
           json={"banners": five, "on": False})
assert r.status_code == 200 and r.json()["on"] is False
assert r.json()["text"] == "" and len(r.json()["banners"]) == 5
r = c.post("/admin/announcement", headers=ADM,
           json={"banners": [], "on": True, "clear_image": True})
d = r.json()
assert d["banners"] == [] and d["image"] == "" and d["text"] == ""
# bad slot refused before upload
r = c.post("/admin/banner-image", headers=ADM,
           files={"file": ("x.png", b"123", "image/png")},
           data={"slot": "9"})
assert r.status_code == 400, r.text
print("4. server carousel OK")

# 5 neighbours
for marker in ("mascotInit3D", "glassbar", "loadFeed",
               "composer-post", "totpInline"):
    assert marker in JS, marker
assert "#glassbar:not(.open) { width: 52px" in CSS
r = c.get("/health")
assert r.status_code == 200 and _health_version() == 360
print("5. neighbours OK")
print("PHASE 327 OK")
