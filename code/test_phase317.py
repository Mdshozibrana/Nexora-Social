"""Phase-317 tests: audit fixes 5 — a11y/CSS polish + remaining."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase317.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
if os.path.exists("test_phase317.db"):
    os.remove("test_phase317.db")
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



ADMIN = H(777, "Admin317", "admin317")
A = H(1701, "PolishA", "polisha317")
for hdrs in (ADMIN, A):
    r = c.post("/auth", headers=hdrs, json={"initData": hdrs["X-Init-Data"]})
    assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=358") == 5
assert ("?v=31" + "6") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert _health_version() == 358
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness, negative control on base a635f977
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase317_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase317_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness OK")

# 3 tips endpoint requires auth now
r = c.get("/users/1701/tips")
assert r.status_code == 401, r.status_code
r = c.get("/users/1701/tips", headers=A)
assert r.status_code == 200, r.text
print("3. tips auth OK")

# 4 banned-word enforcement on edit / draft publish / profile
r = c.post("/admin/banned-words", headers=ADMIN, json={"word": "zqxbad"})
assert r.status_code == 200, r.text
r = c.post("/posts", headers=A,
           json={"type": "text", "caption": "clean caption here"})
assert r.status_code == 200, r.text
pid = r.json()["id"]
r = c.post(f"/posts/{pid}/edit", headers=A,
           json={"caption": "now with zqxbad inside"})
assert r.status_code == 400, r.text
r = c.post(f"/posts/{pid}/edit", headers=A,
           json={"caption": "still clean caption"})
assert r.status_code == 200, r.text
r = c.post("/drafts", headers=A, json={"text": "draft zqxbad text"})
if r.status_code == 200:
    did = r.json().get("id") or r.json().get("draft_id")
    r = c.post(f"/drafts/{did}/publish", headers=A)
    assert r.status_code == 400, r.text
else:
    # draft create itself may reject; either way it cannot publish
    assert r.status_code == 400, r.text
r = c.post("/me/profile", headers=A, json={"bio": "zqxbad bio"})
assert r.status_code == 400, r.text
r = c.post("/me/profile", headers=A, json={"bio": "clean bio"})
assert r.status_code == 200, r.text
print("4. banned-word paths OK")

# 5 backup fail-closed on malformed key
import app.main as main_mod
from app.main import _backup_pack
from fastapi import HTTPException as _HE
_old = main_mod.settings.BACKUP_ENCRYPTION_KEY
try:
    main_mod.settings.BACKUP_ENCRYPTION_KEY = "not-a-fernet-key"
    try:
        _backup_pack({"tables": {}})
        raise AssertionError("plaintext backup produced")
    except _HE as e:
        assert e.status_code == 500, e.status_code
    main_mod.settings.BACKUP_ENCRYPTION_KEY = ""
    data, fname, enc = _backup_pack({"tables": {}})
    assert enc is False and fname.endswith(".json")
finally:
    main_mod.settings.BACKUP_ENCRYPTION_KEY = _old
print("5. backup fail-closed OK")

# 6 neighbours intact
for marker in ("mascotInit3D", "glassbar", "openGamesLazy",
               '"aurora-navy"', '"aurora-wine"'):
    assert marker in JS, marker
print("6. neighbours OK")
print("PHASE 317 OK")
