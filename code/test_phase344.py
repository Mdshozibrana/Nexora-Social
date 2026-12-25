"""Phase-344 tests: Photo Studio."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase344.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase344.db"):
    os.remove("test_phase344.db")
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

ADMIN = H(777, "Admin", "admin344")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=358") == 5
assert ("?v=34" + "1") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert _health_version() == 358
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 343 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase344_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase344_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 studio wiring
STUDIO = open(os.path.join(ROOT, "code/webapp/studio.js")).read()
for bit in ("window.openPhotoStudio", "window.__nxStudio",
            "function filterCss", "function cropRect",
            "function freshState", "render(out, 2048)",
            '"image/jpeg", 0.92', "nexa/idle.webp",
            "dblclick", "setPointerCapture",
            "Cancel", "Apply ✓", "Photo Studio"):
    assert bit in STUDIO, bit
for k in ("film", "vivid", "warm", "cool", "mono", "fade"):
    assert k + ":" in STUDIO, k
for tab in ("Filters", "Tune", "Crop", "Stickers", "Text", "Frame"):
    assert '"' + tab + '"' in STUDIO, tab
for ratio in ('"1:1"', '"4:5"', '"16:9"', '"9:16"', "↻ Rotate"):
    assert ratio in STUDIO, ratio
# original preserved until apply; cancel keeps original
assert "function close()" in STUDIO
assert "if (cb) cb(file);" in STUDIO  # unreadable: keep original
# composer Edit button + lazy load + apply path
for bit in ('ed.className = "attach-edit"',
            "ed.onclick = () => openStudio()",
            'loadVendor("studio.js?v=358")',
            "composerFile = f; composerFiles = [f];",
            "Photo Studio could not load — tap Edit to retry."):
    assert bit in JS, bit
# video attachments get no Edit button
assert 'if (!composerFile.type.startsWith("video"))' in JS
print("3. studio wiring OK")

# 4 themed CSS, EOF-quiet (weight<=600, radius 12, no gradient)
tail = CSS[CSS.index("/* Phase 344: Photo Studio"):CSS.index("Phase 356 Portfolio")]
for bit in (".nxst {", "html[data-theme] .nxst-btn",
            "html[data-theme] .nxst-chip.on",
            "html[data-theme] .attach-edit",
            "z-index: 88", "min-height: 44px"):
    assert bit in tail, bit
import re as _re
assert not _re.search(r"font-weight: [789]00", tail)
assert "999px" not in tail and "gradient" not in tail
print("4. studio CSS OK")

# 5 neighbours: banner, mascot, sidebar, sheet, Hole, desktop,
# upload bar/recovery, fullscreen gate, buses
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "height: 70%" in CSS and ".cmt-handle" in CSS
assert "function loadDeskRails()" in JS
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
assert 'id: "nexora-hole"' in GAMES
assert GAMES.count("registerGame({") == 6
assert "const BUS_STYLES = [" in GAMES
assert "function upBar(pct, label, cls)" in JS
assert "/posts/upload-status/" in JS
assert "innerWidth >= 1024" in JS
print("5. neighbours OK")
print("PHASE 344 ALL PASS")
