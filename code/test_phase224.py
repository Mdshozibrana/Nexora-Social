"""Phase-224 tests: Admin dashboard additions.

Owner order (Nov 30, 14:52 Dhaka; "sabai" — all six
proposed additions, plus the Design admin summary):
DB meter on top (1 GB free, expires Dec 27, 2026),
7/30-day growth chart, Attention strip (open reports +
pending verifications + pending payouts, tap to jump),
this week's Top posts & Top members, scheduled-posts
list, section jump menu reaching every section, and the
Top-designs summary (Phase 223 distinct-member counts).

One new endpoint, GET /admin/overview, serves the three
widgets no existing endpoint covers; /admin/dashboard
gains 30-day series (14-day keys unchanged); the DB
meter reuses /admin/health and the Attention strip
reuses /admin/stats. No new tables; routes 198 -> 199.
The TOTP gate and all 15 sections are untouched."""

import hashlib, hmac, json, os, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "777"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase31.db"

import app.bot as bot_mod


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod


async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

from fastapi.testclient import TestClient
from app.main import app

JS = open("webapp/app.js").read(); _APP358 = len(JS.encode()); JS += open("webapp/admin.js").read()
CSS = open("webapp/style.css").read()
HTML = open("webapp/index.html").read()

import re

# --- client wiring (static contract) ---
assert "async function loadAdminOverview" in JS
assert "function paintAdminAttention" in JS
assert "function paintAdminDbMeter" in JS
assert "function paintAdminGrowth" in JS
assert "function paintAdminTopPosts" in JS
assert "function paintAdminTopMembers" in JS
assert "function paintAdminScheduled" in JS
assert "function paintAdminDesignTop" in JS
# Phase 265: the overview loader runs on FIRST expand of any of
# its three sections (top / scheduled / designs-top), not on
# panel open — loadAdmin no longer calls it.
assert '"cp-sec-top": [loadAdminOverview]' in JS
assert '"cp-sec-scheduled": [loadAdminOverview]' in JS
assert '"cp-sec-designs-top": [loadAdminOverview]' in JS
assert "paintAdminAttention(s);" in JS
assert "paintAdminDbMeter(h);" in JS
assert "paintAdminGrowth(d);" in JS
assert "ADMIN_DB_LIMIT_BYTES = 1073741824" in JS
assert 'ADMIN_DB_EXPIRES = "Dec 27, 2026"' in JS
for _id in ("admin-db-meter", "admin-attention", "dash-growth",
            "admin-growth-pills", "admin-top-posts", "admin-top-members",
            "admin-scheduled", "admin-designs-top",
            "cp-sec-db", "cp-sec-growth", "cp-sec-top", "cp-sec-scheduled",
            "cp-sec-designs-top", "cp-sec-dash", "cp-sec-official",
            "cp-sec-managed", "cp-sec-comments", "cp-sec-designs"):
    assert 'id="' + _id + '"' in HTML, _id
assert 'id="ic-database"' in HTML and 'id="ic-coins"' in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
# The jump menu reaches every section: 15 original + 10 new.
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
_targets = re.findall(r'data-target="([^"]+)"', _nav)
assert len(_targets) == 25, len(_targets)
_ids = set(re.findall(r'id="([^"]+)"', HTML))
assert all(t in _ids for t in _targets), [t for t in _targets if t not in _ids]
# The 15 original sections still exist, in order.
_fifteen = ["cp-sec-overview", "cp-sec-site", "cp-sec-backup",
            "cp-sec-earnings", "cp-sec-payouts", "cp-sec-reports",
            "cp-sec-members", "cp-sec-verifs", "cp-sec-verify",
            "cp-sec-content", "cp-sec-broadcast", "cp-sec-audit",
            "cp-sec-banned", "cp-sec-security", "cp-sec-health"]
_pos = [HTML.index('id="' + i + '"') for i in _fifteen]
assert _pos == sorted(_pos), "original sections missing or reordered"
assert "Phase 224" in CSS and "#view-admin .admin-attention" in CSS
assert "#view-admin .admin-db-track" in CSS
assert "#view-admin .admin-growth" in CSS
assert "#view-admin .admin-mini-row" in CSS
# TOTP gate untouched.
assert "if (await totpGateAdmin()) return;" in JS
assert "async function totpGateAdmin()" in JS
assert ".totp-glass" in CSS
print("client wiring OK")


def make_init_data(user):
    params = {"auth_date": str(int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, act_as=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if act_as:
        h["X-Act-As"] = str(act_as)
    return h


OWNER = H(777, "Owner")
OFFICIAL = H(777, "Owner", act_as=1)
A = H(801, "Ayesha")
B = H(802, "Bilal")
PNG = ("poster.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")

import re
import subprocess
import tempfile
from datetime import datetime, timedelta

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")

# Phase 223's upload stub (designs need a Telegram upload stand-in).
async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

with TestClient(app) as c:
    for h in (OWNER, A, B):
        c.post("/auth", json={"initData": h["X-Init-Data"]})

    # --- seed: a design with one view, two copies, two downloads ---
    r = c.post("/designs/upload", headers=OWNER,
               files={"file": PNG}, data={"prompt": "sunset poster"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    c.post(f"/designs/{did}/view", headers=A)
    c.post(f"/designs/{did}/copy-prompt", headers=A)
    c.post(f"/designs/{did}/copy-prompt", headers=B)
    c.post(f"/designs/{did}/download", headers=A)
    c.post(f"/designs/{did}/download", headers=B)

    # --- seed: two posts; the first earns 2 engagement, the second 0 ---
    r = c.post("/posts", headers=A, json={
        "type": "text", "caption": "top post this week"})
    assert r.status_code == 200, r.text
    p1 = r.json()["id"]
    r = c.post("/posts", headers=A, json={
        "type": "text", "caption": "quiet post this week"})
    assert r.status_code == 200, r.text
    p2 = r.json()["id"]
    r = c.post(f"/posts/{p1}/like", headers=B)
    assert r.status_code == 200, r.text
    r = c.post(f"/posts/{p1}/comments", headers=B,
               json={"text": "nice one"})
    assert r.status_code == 200, r.text

    # --- seed: one pending scheduled post (1h out) ---
    soon = (datetime.utcnow() + timedelta(hours=1)).isoformat()
    r = c.post("/scheduled-posts", headers=A, json={
        "text": "scheduled hello", "scheduled_at": soon})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending", r.json()

    # --- /admin/overview: shapes, ordering, counts ---
    r = c.get("/admin/overview", headers=OWNER)
    assert r.status_code == 200, r.text
    o = r.json()
    assert o["top_posts"][0]["id"] == p1, o["top_posts"]
    assert o["top_posts"][0]["like_count"] == 1, o["top_posts"][0]
    assert o["top_posts"][0]["comment_count"] == 1, o["top_posts"][0]
    assert [p["id"] for p in o["top_posts"]] == sorted(
        [p["id"] for p in o["top_posts"]],
        key=lambda _i: -(_i == p1)), o["top_posts"]
    assert p2 in [p["id"] for p in o["top_posts"]], o["top_posts"]
    # A posted twice (+10 each) — the only earner this week.
    assert o["top_members"][0]["telegram_id"] == 801, o["top_members"]
    assert o["top_members"][0]["earned"] == 20, o["top_members"]
    assert len(o["scheduled"]) == 1, o["scheduled"]
    assert o["scheduled"][0]["text"] == "scheduled hello", o["scheduled"][0]
    assert o["scheduled"][0]["status"] == "pending", o["scheduled"][0]
    assert o["designs"]["top_views"][0]["id"] == did, o["designs"]
    assert o["designs"]["top_views"][0]["views"] == 1, o["designs"]
    assert o["designs"]["top_copies"][0]["prompt_copies"] == 2, o["designs"]
    assert o["designs"]["top_downloads"][0]["downloads"] == 2, o["designs"]
    # Non-admins are refused.
    r = c.get("/admin/overview", headers=A)
    assert r.status_code == 403, r.status_code
    print("admin overview OK")

    # --- /admin/dashboard: 30-day series, 14-day keys intact ---
    r = c.get("/admin/dashboard", headers=OWNER)
    assert r.status_code == 200, r.text
    d = r.json()
    for k in ("signups_30d", "active_30d", "posts_30d"):
        assert len(d[k]) == 30, (k, len(d[k]))
    assert len(d["signups_14d"]) == 14 and len(d["active_14d"]) == 14
    assert sum(x["count"] for x in d["posts_30d"]) == 3, d["posts_30d"]
    # 3 = the official account's seeded "Welcome to Nexora Social"
    # post (users.py, created with the fresh DB) + the 2 posts above.
    assert sum(x["count"] for x in d["signups_30d"]) == 3, d["signups_30d"]
    print("dashboard 30-day series OK")

    # --- /admin/health: DB size for the meter; /admin/stats: attention ---
    r = c.get("/admin/health", headers=OWNER)
    assert r.status_code == 200, r.text
    assert isinstance(r.json()["db_size_bytes"], int), r.json()
    r = c.get("/admin/stats", headers=OWNER)
    assert r.status_code == 200, r.text
    assert r.json()["pending_payouts"] == 0, r.json()
    assert r.json()["pending_verifications"] == 0, r.json()
    print("health + stats OK")

    # --- version pins + routes + backup + health + sprite ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5, html.count("?v=361")
    assert ("?v=22" + "3") not in html
    assert "app.js?v=361" in html and "games.js?v=361" in html
    assert "style.css?v=361" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=361") == 12, js.count("?v=361")
    assert ("?v=22" + "3") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
    assert ("/?v=22" + "3") not in BOT
    assert html.count('<symbol id="ic-') == 60, html.count('<symbol id="ic-')
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert "/admin/overview" in paths, paths
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 361, main_mod._health_version()
    print("version pins + routes + backup + health + sprite OK")

    # --- app.js parses + the Node harness proves the panel ---
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp/app.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase224_admin_proof.js"),
                        os.path.join(ROOT, "code/webapp/app.js"),
                        os.path.join(ROOT, "code/webapp/style.css"),
                        os.path.join(ROOT, "code/webapp/index.html"),
                        os.path.join(ROOT, "code/app/main.py")],
                       capture_output=True, text=True)
    print(h.stdout)
    assert h.returncode == 0, h.stdout + h.stderr
    # Negative control: the harness must FAIL on the pre-224 files
    # (pinned to 1004958, "?v=22" + "3") — the checks are discriminating.
    tmp = tempfile.mkdtemp()
    for _rel in ("code/webapp/app.js", "code/webapp/style.css",
                 "code/webapp/index.html", "code/app/main.py"):
        _out = subprocess.run(["git", "show", "1004958:" + _rel], cwd=ROOT,
                              capture_output=True, text=True)
        assert _out.returncode == 0, _out.stderr
        _p = os.path.join(tmp, _rel)
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        open(_p, "w").write(_out.stdout)
    h_old = subprocess.run(["node",
                            os.path.join(DESIGNS, "phase224_admin_proof.js"),
                            os.path.join(tmp, "code/webapp/app.js"),
                            os.path.join(tmp, "code/webapp/style.css"),
                            os.path.join(tmp, "code/webapp/index.html"),
                            os.path.join(tmp, "code/app/main.py")],
                           capture_output=True, text=True)
    print(h_old.stdout)
    assert h_old.returncode != 0, "harness passes on pre-224 code (not discriminating)"
    assert "DONE failures=" in h_old.stdout
    _n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
    assert _n > 0, "negative control reports zero failures"
    print("node --check + admin harness OK (negative control fails as expected)")

print("PHASE 224 OK (Admin dashboard: DB meter, growth chart, attention strip, top posts/members, scheduled list, jump menu, design summary)")
