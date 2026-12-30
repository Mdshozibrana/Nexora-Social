"""Phase-369 tests: Profile Completion design #3 recoloured to bot theme."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase369.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase369.db"):
    os.remove("test_phase369.db")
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
        return ("video", ("/tmp/cs369_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs369file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs369vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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

ADMIN = H(777, "Admin", "admin369")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text



# 1 version pins
assert HTML.count("?v=379") == 5
assert ("?v=36" + "5") not in HTML
assert JS.count("?v=379") == 18, JS.count("?v=379")
assert 'menu_url.rstrip("/") + "/?v=379"' in BOT
assert _health_version() == 379
assert len({r.path for r in app.routes}) == 254, len({r.path for r in app.routes})
assert len(_BACKUP_TABLES) == 71
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
assert len(JS.encode()) < 680000
print("1. version/routes/backup/sprite/admin OK")

# 2 client markers
for s in ("PC369", "PC367", "pc366-save", "pc367-card", "pc367-switch",
          "pc367-input", "pc367-save", "pc367-hero",
          "Complete Your Profile", "#FFF6E9", "#7FC8F8", "#0B3C8C",
          "Profile completion", "/me/personal-info",
          "Gmail (email)", "private by default", "pc366-bar"):
    assert s in JS or s in CSS, s
_pc = CSS[CSS.index("PC369"):]
for _bad in ("#e83e8c", "#7b2ff7", "#d62976", "#6d28d9", "#c026d3", "#ec4899", "#fb923c", "#ff7a45"):
    assert _bad not in _pc, _bad
print("2. client markers + bot theme only OK")

def reg(uid, name, username):
    h = H(uid, name, username)
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    return h

A = reg(369001, "Alice", "alice369")
B = reg(369002, "Bob", "bob369")

# 3 defaults: private, completion counts 13 items
r = c.get("/me/personal-info", headers=A); assert r.status_code == 200, r.text
d = r.json()
assert d["phone"] is None and d["email"] is None
assert d["show_phone"] is False and d["show_email"] is False
assert d["show_location"] is False and d["show_dob"] is False
comp = d["completion"]
assert comp["total"] == 13, comp
keys = [i["key"] for i in comp["items"]]
assert keys == ["photo","cover","name","bio","profession",
  "location","website","social_links","interests",
  "date_of_birth","language","phone","email"], keys
print("3. defaults private + 13 items OK", comp)

# 4 save all fields, toggles OFF -> stranger sees none of sensitive
r = c.post("/me/personal-info", headers=A, json={
  "phone": "+880 1712-345678", "email": "Alice@Gmail.com",
  "profession": "Designer", "location": "Dhaka, Bangladesh",
  "website": "https://alice.example.com",
  "social_links": "https://facebook.com/alice\nhttps://instagram.com/alice",
  "interests": "Photography, Coding",
  "date_of_birth": "1998-05-04", "language": "Bengali"})
assert r.status_code == 200, r.text
d = r.json()
assert d["phone"] == "+8801712345678" and d["email"] == "alice@gmail.com"
assert d["completion"]["done"] >= 10, d["completion"]
r = c.get("/users/369001", headers=B); assert r.status_code == 200
p = r.json()
assert p["profession"] == "Designer" and p["website"]
assert p["phone"] is None and p["email"] is None, p
assert p["location"] is None and p["date_of_birth"] is None, p
print("4. saved, sensitive hidden by default OK")

# 5 toggle phone+email on -> visible; location/dob stay hidden
r = c.post("/me/personal-info", headers=A,
           json={"show_phone": True, "show_email": True})
assert r.status_code == 200, r.text
p = c.get("/users/369001", headers=B).json()
assert p["phone"] == "+8801712345678" and p["email"] == "alice@gmail.com"
assert p["location"] is None and p["date_of_birth"] is None
# another member's own payload never carries Alice's contact
d2 = c.get("/me/personal-info", headers=B).json()
assert d2["phone"] is None and d2["email"] is None
print("5. per-field show toggles OK")

# 6 validation negative controls
for bad in ({"phone": "abc"}, {"phone": "123"},
            {"email": "not-an-email"},
            {"website": "alice.example.com"},
            {"social_links": "facebook.com/alice"},
            {"date_of_birth": "2999-01-01"},
            {"date_of_birth": "1998-02-30"}):
    r = c.post("/me/personal-info", headers=A, json=bad)
    assert r.status_code == 400, (bad, r.text)
assert c.get("/me/personal-info").status_code in (401, 403)
assert c.post("/me/personal-info", json={}).status_code in (401, 403)
print("6. validation + unauthenticated OK")

# 7 clear phone/email
r = c.post("/me/personal-info", headers=A,
           json={"phone": "", "email": ""})
assert r.status_code == 200 and r.json()["phone"] is None
print("7. clear OK")
print("ALL PHASE 369 TESTS PASS")
