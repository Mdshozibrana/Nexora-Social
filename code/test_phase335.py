"""Phase-335 tests: full code audit — provably dead code removed,
doubtful items kept; neighbours and flows unchanged."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase335.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = ""
if os.path.exists("test_phase335.db"):
    os.remove("test_phase335.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
from fastapi.testclient import TestClient
import app.main as main_mod
from app.main import app, _BACKUP_TABLES, _health_version
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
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

ADMIN = H(777, "Admin", "admin335")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=33" + "4") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 334 HEAD (cf876e91)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase335_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase335_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 dead code gone, exactly once each where kept
assert MAIN.count("CARD_DESIGN_IDS = (") == 1
assert len(main_mod.CARD_DESIGN_IDS) == 10
assert MAIN.count("card_design: str = Field") == 1
assert MAIN.count("card_phone: str = Field") == 1
assert "BannerItemIn" not in MAIN
assert not hasattr(main_mod, "BannerItemIn")
assert MAIN.count("class AnnouncementIn") == 1
assert MAIN.count("class BannerAnnouncementIn") == 1
for rule in (".entry-disc h1 { color: var(--ink); }",
             ".entry-row a { color: var(--ink-faint); }",
             ".reel-shade { padding-bottom: 96px; }",
             "#view-admin .admin-title { color: var(--ink); }",
             ".reel-side { gap: 12px; }"):
    assert CSS.count(rule) == 1, rule
print("3. dead code removed OK")

# 4 flows behind the touched models still work end to end
MEMBER = H(888, "Member", "member335")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/me/portfolio", headers=MEMBER,
           json={"about": "Audit", "role": "Tester", "enabled": True,
                 "card_design": "royal-crown", "card_phone": "123",
                 "card_email": "m@example.com",
                 "card_website": "example.com",
                 "card_address": "Tangail"})
assert r.status_code == 200, r.text
d = r.json()
assert d["card_design"] == "royal-crown" and d["card_phone"] == "123", d
r = c.post("/me/portfolio", headers=MEMBER,
           json={"enabled": True, "card_design": "not-a-design"})
assert r.status_code == 400, r.text
# AnnouncementIn (broadcast announcements) still validates
ann = main_mod.AnnouncementIn(title="Audit", message="phase 335")
assert ann.show_days == 7 and ann.is_active is True
ban = main_mod.BannerAnnouncementIn(text="x", on=True)
assert ban.banners is None and ban.clear_image is False
r = c.post("/admin/announcements", headers=ADMIN,
           json={"title": "Audit", "message": "phase 335",
                 "show_days": 1, "is_active": True})
assert r.status_code in (200, 201), r.text
# BannerAnnouncementIn (Feed banner) still validates + round-trips
r = c.post("/admin/announcement", headers=ADMIN,
           json={"text": "", "title": "", "link": "", "on": False,
                 "clear_image": False, "banners": []})
assert r.status_code == 200, r.text
r = c.get("/announcement", headers=MEMBER)
assert r.status_code == 200, r.text
print("4. portfolio/announcement/banner flows OK")

# 5 neighbours: banner carousel, mascot, sidebar, sheet, times
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
assert "async function openComments(p, onCount)" in JS
assert "function postTime(iso, full)" in JS
print("5. neighbours OK")
print("PHASE 335 ALL PASS")
