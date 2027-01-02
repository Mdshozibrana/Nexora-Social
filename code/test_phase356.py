"""Phase-356 tests: Portfolio matches approved mockup (owner Dec 25)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase356.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase356.db"):
    os.remove("test_phase356.db")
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

ADMIN = H(777, "Admin", "admin356")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=410") == 5
assert ("?v=35" + "5") not in HTML
assert JS.count("?v=410") == 19, JS.count("?v=410")
assert 'menu_url.rstrip("/") + "/?v=410"' in BOT
assert _health_version() == 410
assert len({r.path for r in app.routes}) == 260
assert len(_BACKUP_TABLES) == 74
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 27
print("1. version/routes/backup/ceiling OK")

# 2 mockup structure: cream sheet, arch hero, sections in order
for bit in ('"pf-card pf-card-profile pf356 pf404"','"pf-hero"','"pf-loc"',
            '"pf-avail"','"pf-share"','"✦ ABOUT ME"','"Services"',
            '"Selected Works"','"My Skills"','"Hire Me"','"pf-stats"',
            '"pf-chat"','"View All →"','Markerter'):
    assert bit in JS, bit
order=[JS.index(x) for x in ('"pf-hero"','"✦ ABOUT ME"','"Services"',
       '"Selected Works"','"My Skills"','"pf-stats"','"Hire Me"')]
assert order==sorted(order), order
for bit in ('Phase 356 Portfolio','#FFF6E9','#7FC8F8','#0B3C8C',
            '#view-profile .pf356{margin:0 -12px',
            'border-radius:999px 999px 26px 26px',
            'clamp(16px,4.8vw,26px)','white-space:nowrap',
            'text-overflow:ellipsis','grid-template-columns:1.12fr .88fr',
            'grid-template-columns:repeat(4,1fr)'):
    assert bit in CSS, bit
# theme independence: pf356 block uses no theme vars
blk=CSS[CSS.index('Phase 356 Portfolio'):]
assert 'var(--t-' not in blk and 'var(--ink' not in blk
print("2. mockup structure + theme independence OK")
# 3 real data only: no mockup fake claims anywhere in portfolio code
for fake in ('Top Rated','120+','Happy Clients','Design Awards',
             'Available for Work','Dhaka, Bangladesh','95%','85%'):
    assert fake not in JS, fake
MAIN=open(os.path.join(ROOT,"code/app/main.py")).read()
assert '"followers": db.query(models.Follow)' in MAIN
assert '"posts": db.query(models.Post)' in MAIN
assert '.replace("Markerter", "Marketer")' in MAIN
print("3. real stats + typo fix, no fake claims OK")
# 4 backend: portfolio out carries real counts + corrected role
u=H(3561,"Owner356","owner356")
assert c.post("/auth",headers=u,json={"initData":u["X-Init-Data"]}).status_code==200
r=c.post("/me/portfolio",headers=u,json={"about":"Professional Designer",
  "role":"Markerter, Designer, Developer","enabled":True})
assert r.status_code==200,r.text
d=r.json()
assert d["role"]=="Marketer, Designer, Developer",d["role"]
assert d["followers"]==0 and d["following_count"]==1 and d["posts"]==0,d
print("4. backend counts + role OK")
print("PHASE356 OK")
