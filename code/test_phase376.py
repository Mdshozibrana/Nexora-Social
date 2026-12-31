"""Phase-376 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase376.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase376.db"):
    os.remove("test_phase376.db")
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
        return ("video", ("/tmp/cs376_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs376file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs376vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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





import io, zipfile, json as _json
USER = H(779, "Member", "member376")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=385") == 5 and ("?v=37" + "5") not in HTML
assert JS.count("?v=385") == 18
assert _health_version() == 385
assert len({r.path for r in app.routes}) == 254
FB = open(os.path.join(ROOT,"code/webapp/fb376.js")).read()
assert "fb376-card" in FB and "preview only" in FB
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w") as z:
    z.writestr("facebook-user/personal_information/profile_information.json",
        _json.dumps({"profile_v2": {"name": {"full_name": "Test Person"},
                     "bio": "Hello from Facebook",
                     "current_city": {"name": "Tangail"}}}))
    z.writestr("facebook-user/your_activity_across_facebook/posts/your_posts_1.json",
        _json.dumps([{"timestamp": 1700000000,
                      "data": [{"post": "My first imported post"}]},
                     {"timestamp": 1700000100,
                      "data": [{"post": "Second imported post"}]}]))
    z.writestr("facebook-user/connections/friends/friends.json",
        _json.dumps({"friends_v2": [{"name": "Friend One"},
                                    {"name": "Friend Two"}]}))
    z.writestr("facebook-user/photos/photo1.jpg", b"\xff\xd8fakejpg")
data = buf.getvalue()
r = c.post("/me/facebook-import/preview", headers=USER,
           files={"file": ("facebook-user.zip", data, "application/zip")})
assert r.status_code == 200, r.text
j = r.json()
assert j["posts_found"] == 2 and j["photos_found"] == 1, j
assert j["friends_found"] == 2 and j["profile"]["name"] == "Test Person", j
# no consent -> 400
r = c.post("/me/facebook-import", headers=USER,
           files={"file": ("facebook-user.zip", data, "application/zip")},
           data={"categories": "profile,posts", "consent": ""})
assert r.status_code == 400, r.text
r = c.post("/me/facebook-import", headers=USER,
           files={"file": ("facebook-user.zip", data, "application/zip")},
           data={"categories": "profile,posts", "consent": "yes"})
assert r.status_code == 200, r.text
j = r.json(); assert j["posts_imported"] == 2, j
assert "bio" in j["profile_updated"], j
# dedupe on second import
r = c.post("/me/facebook-import", headers=USER,
           files={"file": ("facebook-user.zip", data, "application/zip")},
           data={"categories": "posts", "consent": "yes"})
assert r.json()["posts_imported"] == 0
assert r.json()["posts_skipped_duplicate"] == 2
# HTML export as-is
html_doc = b"<html><body><div>My HTML exported post text here</div></body></html>"
r = c.post("/me/facebook-import/preview", headers=USER,
           files={"file": ("your_posts.html", html_doc, "text/html")})
assert r.status_code == 200 and r.json()["posts_found"] >= 1, r.text
# bad file
r = c.post("/me/facebook-import/preview", headers=USER,
           files={"file": ("x.exe", b"MZ", "application/octet-stream")})
assert r.status_code == 400
print("ALL PHASE 376 TESTS PASS")
