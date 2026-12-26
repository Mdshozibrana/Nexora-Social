"""Phase-352 tests: Admin Liquid Glass + drip throttle (owner Dec 24)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase352.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase352.db"):
    os.remove("test_phase352.db")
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

ADMIN = H(777, "Admin", "admin352")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# Phase 352: Admin Dashboard Liquid Glass (C Cream Admin) +
# /health onboarding-drip throttle (at most once/hour).
import subprocess

import app.main as main_mod
import app.users as users_mod
from app import models
from app.db import SessionLocal

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=35" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 8290005e (Phase 351)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase352_neg"), 1)):
    if not os.path.isdir(root):
        continue
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase352_proof.js"),
                        root], capture_output=True, text=True)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 glass wiring: scoped, fallback, themes, targets, no mockup
blk = CSS[CSS.index("Phase 352"):CSS.index("Phase 356 Portfolio")]
for marker in ("--lg-cream: #FFF7E8",
               "--lg-glass: rgba(255, 255, 255, .92)",
               "--lg-glass: rgba(255, 255, 255, .72)",
               "@supports ((backdrop-filter: blur(1px))",
               "-webkit-backdrop-filter: blur(14px) saturate(1.5)",
               "prefers-reduced-transparency",
               'url("nexa/wave.webp")',
               '[data-aur="navy"] .aur-p1', "background: #2A4861",
               '[data-aur="wine"] .aur-p1', "background: #7D3E4C",
               "min-height: 52px", "min-height: 44px",
               ".cp-body .card,"):
    assert marker in blk, marker
for fake in ("24.8K", "8,450", "Blue Skies", "Growth Overview",
             "Premium Account", "Redeem"):
    assert fake not in blk and fake not in HTML, fake
# EOF-slice discipline inherited from 239/240/286/321/322
assert "gradient" not in blk and "999px" not in blk
assert "#FFFFFF" not in blk
import re as _re
assert not _re.search(r"font-weight:\s*[789]00", blk)
assert all(m.group(1).strip() in ("12px", "24px")
           for m in _re.finditer(r"border-radius:\s*([^;]+);", blk))
# every selector scoped to the admin view
for line in blk.split("\n"):
    s = line.strip()
    if s.startswith(("#view-admin", "html[data-theme] #view-admin")):
        continue
    assert not _re.match(r"^[.#][\w-]+[^{]*\{", s), s
print("3. glass wiring OK")

# 4 contrast >= 4.5 for every text pair (WCAG ratio)
def _lum(hexc):
    ch = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    ch = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
          for x in ch]
    return .2126 * ch[0] + .7152 * ch[1] + .0722 * ch[2]


def _ratio(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + .05) / (min(la, lb) + .05)


for fg, bg in (("#17324A", "#FFF7E8"), ("#3E5C74", "#FFF7E8"),
               ("#3E5C74", "#FFFFFF"), ("#1F6FAE", "#FFF7E8"),
               ("#175A8C", "#DCEFFB"), ("#FFFFFF", "#1F6FAE"),
               ("#FFFFFF", "#2A4861"), ("#FFFFFF", "#7D3E4C"),
               ("#1E3448", "#F7F1E3"), ("#40586E", "#FFFFFF"),
               ("#4A2430", "#FFF7E8"), ("#6B4250", "#FFFFFF"),
               ("#17324A", "#EAF4FB"), ("#C2255C", "#FFE0E6")):
    assert _ratio(fg, bg) >= 4.5, (fg, bg, _ratio(fg, bg))
print("4. contrast OK")

# 5 neighbours: 3-part layout, search, fold, TOTP, mascot,
# sidebar, banner — markers unchanged
for marker in ('mk("aur-p aur-p2","DASHBOARD")',
               'mk("aur-p aur-p3","ALL SECTIONS")',
               'search.placeholder="Search sections',
               "search.oninput", "cpToggle", "totpGateAdmin",
               "mascotInit3D", "auroraAdminTheme"):
    assert marker in JS, marker
assert "#glassbar:not(.open) { width: 52px; padding: 8px 6px;" in CSS
assert "max-height: 150px" in CSS
assert ".totp-glass {" in CSS
print("5. neighbours OK")

# 6 /health drip throttle behaviour
calls = []
_orig = users_mod.deliver_due_drips


def _counting(db, now=None, limit=50):
    calls.append(1)
    return 0


users_mod.deliver_due_drips = _counting
try:
    main_mod._DRIP_LAST_CHECK = -3600.0
    r = c.get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True
    assert len(calls) == 1, calls  # first ping checks
    r = c.get("/health")
    assert r.status_code == 200
    assert len(calls) == 1, calls  # within the hour: no DB work
    # after the hour it checks again
    main_mod._DRIP_LAST_CHECK -= 3601
    r = c.get("/health")
    assert r.status_code == 200 and len(calls) == 2, calls
    # a drip failure never takes /health down, and still
    # counts as the hourly check
    def _boom(db, now=None, limit=50):
        calls.append(1)
        raise RuntimeError("drip boom")
    users_mod.deliver_due_drips = _boom
    main_mod._DRIP_LAST_CHECK -= 3601
    r = c.get("/health")
    assert r.status_code == 200 and len(calls) == 3
    r = c.get("/health")
    assert r.status_code == 200 and len(calls) == 3
finally:
    users_mod.deliver_due_drips = _orig
assert main_mod._DRIP_CHECK_INTERVAL == 3600.0
print("6. drip throttle OK")

# 7 drip exactly-once + welcome DM unchanged (real delivery)
db = SessionLocal()
try:
    from datetime import datetime, timedelta
    uid = 352001
    h = H(uid, "New352", "new352")
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    welcome = db.query(models.Message).filter_by(
        recipient_id=uid).count()
    assert welcome == 1, welcome  # immediate welcome DM
    row = db.get(models.OnboardingDrip, uid)
    assert row is not None and row.next_index == 0
    row.next_due_at = datetime.utcnow() - timedelta(minutes=1)
    db.commit()
    assert users_mod.deliver_due_drips(db) == 1
    assert users_mod.deliver_due_drips(db) == 0  # exactly once
    db.expire_all()
    assert db.get(models.OnboardingDrip, uid).next_index == 1
    assert db.query(models.Message).filter_by(
        recipient_id=uid).count() == 2
finally:
    db.close()
print("7. drip exactly-once + welcome OK")
print("PHASE 352 OK")
