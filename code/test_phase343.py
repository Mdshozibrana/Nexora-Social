"""Phase-343 tests: Highway Drive big buses."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase343.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase343.db"):
    os.remove("test_phase343.db")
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

ADMIN = H(777, "Admin", "admin343")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=386") == 5
assert ("?v=34" + "1") not in HTML
assert JS.count("?v=386") == 18, JS.count("?v=386")
assert 'menu_url.rstrip("/") + "/?v=386"' in BOT
assert _health_version() == 386
assert len({r.path for r in app.routes}) == 254
assert len(_BACKUP_TABLES) == 71
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 342 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase343_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase343_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 buses wiring
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
assert "const BUS_STYLES = [" in GAMES
for _s in ("sky","coral","sun","double","royal","orange","luxury","pink"):
    assert f'name: "{_s}"' in GAMES, _s
assert "double: true" in GAMES and "navy: true" in GAMES
assert "mint double-decker upper deck" in GAMES
assert "const buildBus = (h) => {" in GAMES
assert 'if (kind === "bus") return buildBus(h);' in GAMES
assert 'const kind = spawnSeq % 4 === 0 ? "bus"' in GAMES
assert 'kind === "bus" ? 19 +' in GAMES
assert "len: 10.6" in GAMES and "addWheels(grp" in GAMES
assert "tLen > 8 ? 2.25 : 1.95" in GAMES
assert 'v.kind === "bus" ? 4.1 : 5.3' in GAMES
assert "big buses" in GAMES and "Pods, cars & big buses" in GAMES
assert "trafficState: () => []" in GAMES  # Phase 370: Forest has no traffic
print("3. buses wiring OK")

# 4 neighbours: banner, mascot, sidebar, sheet, Hole, desktop,
# upload bar, fullscreen gate, highway wallet/drift/horn
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "height: 70%" in CSS and ".cmt-handle" in CSS
assert "function loadDeskRails()" in JS
assert 'id: "nexora-hole"' in GAMES
assert GAMES.count("registerGame({") == 6
assert "function upBar(pct, label, cls)" in JS
assert "innerWidth >= 1024" in JS
assert "nx_highway_garage" in GAMES and "hornYieldTarget" in GAMES
assert "hwCollide(lateral, absZ, vLat, v.z, v.len)" in GAMES
print("4. neighbours OK")

# 5 upload landed-post proof (owner bug Dec 21 22:24)
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
for bit in ("_shielded_upload", "_pending_mark", "_MemUpload",
            "/posts/upload-status/{upload_id}"):
    assert bit in MAIN, bit
for bit in ("const fresh = () => { const f = new FormData();",
            '"/posts/upload-status/" + uploadId',
            'prog(null, "posting")',
            "await file.arrayBuffer()",
            'fill.style.width = (pct !== null ? pct : cls ? 100 : 0)'):
    assert bit in JS, bit
assert "if (file.size <= 700 * 1024) return file;" not in JS
from app import tgupload as _tg
import app.main as _main
async def _fake_up(chat_id, filename, data, content_type):
    assert len(data) > 1_000_000, len(data)
    return ("photo", "fileid_big_png", None)
_tg.upload_media = _fake_up
# real large PNG (1080x2400 noise, multi-MB like a screenshot)
import io as _io, random as _rnd
from PIL import Image as _Img
_rnd.seed(7)
_img = _Img.frombytes("RGB", (1080, 2400),
                      _rnd.randbytes(1080 * 2400 * 3))
_buf = _io.BytesIO(); _img.save(_buf, "PNG")
_big = _buf.getvalue()
assert len(_big) > 1_000_000, len(_big)
_h = dict(ADMIN); _h["X-Upload-Id"] = "up-343-bigpng"
_r = c.post("/posts/upload", headers=_h,
            files={"file": ("1000029842.png", _big, "image/png")},
            data={"caption": "big png landed"})
assert _r.status_code == 200, _r.text
assert _r.json()["caption"] == "big png landed", _r.json()
_feed = c.get("/feed", headers=ADMIN).json()["posts"]
assert any(x["caption"] == "big png landed" for x in _feed)
_st = c.get("/posts/upload-status/up-343-bigpng", headers=ADMIN)
assert _st.status_code == 200 and _st.json()["state"] == "done", _st.text
assert _st.json()["body"]["id"] == _r.json()["id"]
_st2 = c.get("/posts/upload-status/nope-343", headers=ADMIN)
assert _st2.status_code == 404 and _st2.json()["state"] == "missing"
# pending state + shield survives handler cancellation
_main._pending_mark(777, "up-343-pend")
_st3 = c.get("/posts/upload-status/up-343-pend", headers=ADMIN)
assert _st3.json()["state"] == "pending", _st3.text
_main._pending_clear(777, "up-343-pend")
import asyncio as _aio
async def _shield_check():
    done = []
    async def _job():
        await _aio.sleep(0.05); done.append(1); return "landed"
    task = _aio.create_task(
        _main._shielded_upload(777, "up-343-shield", _job()))
    await _aio.sleep(0.01); task.cancel()
    try:
        await task
    except _aio.CancelledError:
        pass
    await _aio.sleep(0.1)
    assert done == [1], done
_aio.run(_shield_check())
print("5. upload landed-post + recovery poll OK")
print("PHASE 343 ALL PASS")
