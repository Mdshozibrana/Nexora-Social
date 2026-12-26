"""Phase-342 tests: upload progress bar until done."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase342.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase342.db"):
    os.remove("test_phase342.db")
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

ADMIN = H(777, "Admin", "admin342")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=34" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 341 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase342_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase342_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 smooth-2 wiring
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
assert 'if (opts && opts.feed) u += "?w=1080";' in JS
assert JS.count("{feed: true}") == 3, JS.count("{feed: true}")
assert JS.count("{thumb: true}") == 11, JS.count("{thumb: true}")
assert '$("pv-img").src = mediaUrl(photoId);' in JS
assert "240 <= thumb_w <= 1440" in MAIN
assert "quality=88 if thumb_w >= 1080 else 78" in MAIN
assert "_THUMB_CACHE" in MAIN and "48_000_000" in MAIN
assert "function feedCachePaint()" in JS
assert "function feedCacheSave(posts, cursor)" in JS
assert 'sessionStorage.removeItem("nx_feed_cache")' in JS
assert "idle-preload Games assets" in JS
assert "let vidPreload = null;" in JS
assert "function haptic(kind)" in JS
assert 'window.nxHaptic("win")' in GAMES
assert "tg.requestFullscreen && !tg.isFullscreen" in JS
assert JS.index("tg.expand();") < JS.index("tg.requestFullscreen();")
print("3. smooth-2 wiring OK")

# 4 neighbours: banner, mascot, sidebar, sheet, Hole, desktop
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "height: 70%" in CSS and ".cmt-handle" in CSS
assert ".skel-card" in CSS and "heartBurst(likeBtn)" in JS
assert "function loadDeskRails()" in JS
assert 'id: "nexora-hole"' in GAMES
assert GAMES.count("registerGame({") == 6
print("4. neighbours OK")
print("PHASE 342 ALL PASS")

# 9 fullscreen desktop/wide only (Phase 341)
assert "innerWidth >= 1024" in JS
assert "/desktop|macos|web/.test(tg.platform" in JS
assert "phone as before" in JS
print("9. fullscreen gate OK")

# 10 upload progress + lighten + auto-retry (Phase 342)
assert "function upBar(pct, label, cls)" in JS
assert 'upBar(0, "Preparing…", "busy")' in JS
assert 'upBar(pct, "Uploading… " + pct + "%")' in JS
assert '"Connection cut — retrying…"' in JS
assert 'upBar(null, "Not posted — tap Post to try again", "err")' in JS
assert 'apiFormProgress("/posts/upload-media", form, () => {}' not in JS
assert "MAX = 1920" in JS and "0.88" in JS
assert "const isPng = /png/i.test(file.type) && alpha;" in JS
assert "if (scale >= 1) return file;" not in JS
assert "let tries = 0;" in JS and "else if (tries < 2) fetchRetry();" in JS
assert 'prog(null, "retry");' in JS
assert "#composer-progress-fill.err" in CSS
assert "html[data-theme] .up-progress" in CSS
assert "html[data-theme] #composer-progress-label" in CSS
print("10. upload progress OK")
