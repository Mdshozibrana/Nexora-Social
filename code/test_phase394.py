"""Phase-377 tests: blue tick grant for username-less member + card wrap."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase394.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase394.db"):
    os.remove("test_phase394.db")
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
        return ("video", ("/tmp/cs394_fake.mp4", file.filename, "video/mp4"))
    return ("photo", f"cs394file_{_counter[0]}")
main_mod._telegram_upload_or_400 = fake_upload
async def fake_finish(author_id, send_chat_id, src, caption, category="General", stage_only=False, filename="video.mp4", content_type="video/mp4"):
    _counter[0]+=1
    return {"file_id": f"cs394vid_{_counter[0]}", "kind": "video", "thumb_file_id": None}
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






USER = H(780, "Member", "member394")
r = c.post("/auth", headers=USER, json={"initData": USER["X-Init-Data"]})
assert r.status_code == 200, r.text
assert HTML.count("?v=404") == 5 and ("?v=39" + "3") not in HTML
assert JS.count("?v=404") == 19
assert _health_version() == 404
assert len({r.path for r in app.routes}) == 259
from app.cache394 import cache_get, cache_set, cache_del
assert cache_set("nx394:test", {"a": 1}, ttl=30)
assert cache_get("nx394:test") == {"a": 1}
cache_del("nx394:test")
assert cache_get("nx394:test") is None
assert cache_set("private:x", 1) is False
# fake Upstash REST + fallback + negative control
import os, app.cache394 as c394
os.environ["UPSTASH_REDIS_REST_URL"] = "https://fake.upstash.io"
os.environ["UPSTASH_REDIS_REST_TOKEN"] = "fake-token"
store = {}
class _R:
    def __init__(self, v): self._v = v
    def raise_for_status(self): pass
    def json(self): return {"result": self._v}
import httpx as _hx
_orig = _hx.post
def _fake(url, json=None, timeout=None, headers=None):
    assert headers["Authorization"] == "Bearer fake-token"
    cmd = json
    if cmd[0] == "SET": store[cmd[1]] = cmd[2]; return _R("OK")
    if cmd[0] == "GET": return _R(store.get(cmd[1]))
    if cmd[0] == "DEL": store.pop(cmd[1], None); return _R(1)
    return _R(None)
_hx.post = _fake
try:
    assert c394.cache_set("nx394:fake", {"b": 2}, ttl=30)
    c394._mem.clear()
    assert c394.cache_get("nx394:fake") == {"b": 2}
    c394.cache_del("nx394:fake")
    assert c394.cache_get("nx394:fake") is None
    # negative: feed/personalized keys refused
    assert c394.cache_set("feed:user1", {}) is False
    assert c394.cache_get("feed:user1") is None
finally:
    _hx.post = _orig
    os.environ.pop("UPSTASH_REDIS_REST_URL", None)
    os.environ.pop("UPSTASH_REDIS_REST_TOKEN", None)
# fallback with no env still works
assert c394.cache_set("nx394:mem", [1], ttl=30)
assert c394.cache_get("nx394:mem") == [1]
print("ALL PHASE 394 TESTS PASS")
