"""Phase-334 tests: post/comment date+time on every card; comments open a full-screen Instagram-like sheet."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase334.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase334.db"):
    os.remove("test_phase334.db")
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

ADMIN = H(777, "Admin", "admin334")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=360") == 5
assert ("?v=33" + "3") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert _health_version() == 360
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness (real clicks) + negative control on 333 HEAD
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase334_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase334_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 display paths: one postCard behind every surface, reel mirrors
assert JS.count("postCard(p)") >= 8, JS.count("postCard(p)")
assert JS.count("sub.textContent = postSub(p);") == 2
assert JS.count('cBtn.onclick = () => openComments(p,') == 2
assert "cBox" not in JS and "commentsLoaded" not in JS
for marker in ("function postTime(iso, full)", "function postSub(p)",
               "async function openComments(p, onCount)",
               "function closeComments()", '"cmt-sheet"',
               '"comment-time"', "return !!cmtSheetEl",
               "else if (cmtSheetEl) closeComments();",
               'goFeedToFirstComment'):
    assert marker in JS, marker
eof = CSS[CSS.index("Phase 334"):CSS.index("Phase 356 Portfolio")]
assert ".cmt-sheet { position: fixed; inset: 0; z-index: 86;" in eof
assert ".cmt-list { flex: 1; min-height: 0; overflow-y: auto;" in eof
assert ".cmt-sheet .comment-form { flex: none;" in eof
assert "html[data-theme] .cmt-sheet {" in eof
assert "html[data-theme] .cmt-panel" in eof  # 336 bottom sheet
assert ".mention-drop { z-index: 95; }" in eof
assert "linear-gradient" not in eof and "999px" not in eof
print("3. display paths + sheet CSS OK")

# 4 API carries created_at; comment/reply/like flow intact
MEMBER = H(888, "Member", "member334")
r = c.post("/auth", headers=MEMBER,
           json={"initData": MEMBER["X-Init-Data"]})
assert r.status_code == 200, r.text
r = c.post("/posts", headers=MEMBER,
           json={"type": "text", "caption": "time check #phase334"})
assert r.status_code == 200, r.text
post = r.json()
assert post["created_at"], post
r = c.get("/feed?tab=explore", headers=MEMBER)
card = next(p for p in r.json()["posts"] if p["id"] == post["id"])
assert card["created_at"] == post["created_at"], card
r = c.get("/users/888/posts", headers=MEMBER)
assert any(p["id"] == post["id"] and p["created_at"]
           for p in r.json()["posts"])
r = c.get("/search?q=%23phase334", headers=MEMBER)
assert any(p["id"] == post["id"] and p["created_at"]
           for p in r.json()["posts"]), r.json()
r = c.post("/posts/%d/comments" % post["id"], headers=ADMIN,
           json={"text": "first comment"})
assert r.status_code == 200, r.text
cm = r.json()
assert cm["created_at"], cm
r = c.post("/posts/%d/comments" % post["id"], headers=MEMBER,
           json={"text": "a reply", "parent_id": cm["id"]})
assert r.status_code == 200 and r.json()["created_at"], r.text
r = c.post("/posts/%d/comments/%d/like" % (post["id"], cm["id"]),
           headers=MEMBER)
assert r.status_code == 200 and r.json()["like_count"] == 1, r.text
r = c.get("/posts/%d/comments" % post["id"], headers=MEMBER)
comments = r.json()["comments"]
assert len(comments) == 1 and comments[0]["created_at"]
assert len(comments[0]["replies"]) == 1
assert comments[0]["replies"][0]["created_at"]
print("4. created_at everywhere + comment flow OK")

# 5 neighbours: banner carousel, mascot, sidebar untouched
bar = JS[JS.index("async function loadAnnouncementBar"):
         JS.index("// --- Phase 258: Services")]
assert "}, 3000);" in bar and "nb-track" in bar
assert "mascotInit3D" in JS and "glassbar" in JS
assert "#glassbar:not(.open) { width: 52px" in CSS
assert "aspect-ratio: 8 / 3" in CSS and "max-height: 150px" in CSS
print("5. neighbours OK")
print("PHASE 334 ALL PASS")
