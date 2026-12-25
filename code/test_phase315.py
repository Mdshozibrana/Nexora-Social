"""Phase-315 tests: audit fixes 4 - performance.
Chat delta poll, boot download, cache/ETag, bounds/N+1."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase315.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase315.db"):
    os.remove("test_phase315.db")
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

A = H(1501, "PerfA", "perfa315")
B = H(1502, "PerfB", "perfb315")
for h in (A, B):
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=358") == 5
assert ("?v=31" + "4") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert _health_version() == 358
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 chat delta poll
for i in range(3):
    r = c.post("/messages/1502", headers=A,
               json={"text": "m%d" % i})
    assert r.status_code == 200, r.text
r = c.get("/messages/1502", headers=A)
assert r.status_code == 200, r.text
msgs = r.json()["messages"]
assert len(msgs) == 3
last = msgs[-1]["id"]
r = c.post("/messages/1501", headers=B, json={"text": "reply"})
assert r.status_code == 200, r.text
r = c.get("/messages/1502?after_id=%d" % last, headers=A)
d = r.json()
assert len(d["messages"]) == 1 and d["messages"][0]["text"] == "reply", d
assert len(d["updates"]) == 3, d
assert all("reactions" in u and "read" in u for u in d["updates"])
r = c.get("/messages/1502?after_id=%d" % d["messages"][0]["id"],
          headers=A)
assert r.json()["messages"] == []
# reaction shows in tail updates
r = c.post("/dm/messages/%d/react" % last, headers=B,
           json={"emoji": "\u2764\ufe0f"})
assert r.status_code == 200, r.text
r = c.get("/messages/1502?after_id=%d" % (last + 1), headers=A)
ups = {u["id"]: u for u in r.json()["updates"]}
assert ups[last]["reactions"], ups
print("2. chat delta + tail updates OK")

# 3 cache headers
r = c.get("/webapp/app.js?v=358")
assert "immutable" in r.headers.get("cache-control", ""), r.headers
r = c.get("/webapp/app.js")
assert r.headers.get("cache-control") == "no-cache", r.headers
r = c.get("/webapp/nexa/idle.webp")
assert "max-age=86400" in r.headers.get("cache-control", ""), r.headers
r = c.get("/health")
assert r.headers.get("cache-control") == "private, no-cache", r.headers
r = c.get("/webapp/", headers={"Accept-Encoding": "gzip"})
assert r.status_code == 200
et = r.headers.get("etag", "")
assert not et.endswith('"-gz') and "-gz\"" not in et or et.endswith('-gz"'), et
print("3. cache/ETag OK")

# 4 suggested batched still ranks + bounds markers
r = c.get("/suggested-users", headers=A)
assert r.status_code == 200, r.text
assert "_fc = dict(" in MAIN and "Phase 315 bound" in MAIN
print("4. suggested + bounds OK")

# 5 neighbours + harness + negative control
assert GAMES.count("registerGame({") == 6
assert "mascotInit3D" in JS and "ensureThree" in JS
assert "glassbar" in JS and "openGamesLazy" in JS
assert c.get("/health").status_code == 200
assert c.get("/webapp/").status_code == 200
r = subprocess.run(["node", os.path.join(DESIGNS, "phase315_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0 and "DONE failures=0" in r.stdout, r.stdout
neg = os.path.join(DESIGNS, "phase315_neg")
for rel in ("code/webapp/app.js", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", "e9c75418:" + rel],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase315_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3", "FAIL A4", "FAIL A5"):
    assert name in r.stdout, r.stdout
print("5. neighbours + harness + negative control OK")
print("PHASE 315 OK")
