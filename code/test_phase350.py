"""Phase-350 tests: personalized feed (owner Dec 24)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase350.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase350.db"):
    os.remove("test_phase350.db")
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

ADMIN = H(777, "Admin", "admin350")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# 1 version pins
assert HTML.count("?v=359") == 5
assert ("?v=34" + "8") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert _health_version() == 359
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on a64b6e91 (Phase 349)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase350_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase350_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 wiring markers
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
assert "def _personalized_feed(" in MAIN
assert "def _feed_signals(" in MAIN
assert 'tab != "following" and type != "video"' in MAIN
assert "Explore · For you" in HTML
assert 'id="tab-following">Following<' in HTML
assert 'id="tab-hashtags">Hashtags<' in HTML
print("3. wiring OK")

# 4 behaviour: seeded signals rank Explore; cold start, Following,
# Hashtags and Videos keep their order; hidden authors stay hidden.
from datetime import datetime, timedelta
from app import models
from app.db import SessionLocal

V, F, S, L, B, M, P, COLD = (350001, 350002, 350003, 350004,
                             350005, 350006, 350007, 350008)
headers = {}
for uid, name in ((V, "Viewer"), (F, "Followed"), (S, "Stranger"),
                  (L, "Liked"), (B, "Blocked"), (M, "Muted"),
                  (P, "Private"), (COLD, "Cold")):
    h = H(uid, name, "u%d" % uid)
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    headers[uid] = h

NOW = datetime.utcnow()


def mkpost(db, uid, hours_ago, category="General", hashtags="",
           type_="text", caption="p350"):
    p = models.Post(user_id=uid, type=type_, caption=caption,
                    category=category, hashtags=hashtags,
                    created_at=NOW - timedelta(hours=hours_ago))
    db.add(p)
    db.flush()
    return p.id


db = SessionLocal()
try:
    # Signal seed: viewer liked + commented a Tech #dhaka post by L.
    sig_post = mkpost(db, L, 72, category="Tech", hashtags="dhaka")
    db.add(models.Like(post_id=sig_post, user_id=V))
    db.add(models.Comment(post_id=sig_post, user_id=V, text="nice"))
    db.add(models.Follow(follower_id=V, following_id=F))
    db.add(models.Follow(follower_id=V, following_id=B))
    db.add(models.Follow(follower_id=V, following_id=M))
    db.add(models.HashtagFollow(user_id=V, tag="travel"))
    db.add(models.UserBlock(blocker_id=V, blocked_id=B))
    db.add(models.Mute(muter_id=V, muted_id=M))
    priv = db.get(models.User, P)
    priv.is_private = True
    # Candidates (score order worked out in the brief formula):
    p_followed_old = mkpost(db, F, 20)
    p_blocked = mkpost(db, B, 0)          # followed but blocked
    p_muted = mkpost(db, M, 0)            # followed but muted
    p_private = mkpost(db, P, 0, category="Tech")  # private, unfollowed
    p_tech = mkpost(db, S, 5, category="Tech")
    p_liked_author = mkpost(db, L, 5)
    p_travel = mkpost(db, S, 5, hashtags="travel")
    p_followed = mkpost(db, F, 5)
    p_new_stranger = mkpost(db, S, 1)
    p_video = mkpost(db, F, 0, type_="video", caption="vid350")
    p_video_new = mkpost(db, S, 0, type_="video", caption="vid350b")
    db.commit()
finally:
    db.close()


def feed_ids(h, url="/feed"):
    r = c.get(url, headers=h)
    assert r.status_code == 200, r.text
    j = r.json()
    return [p["id"] for p in j["posts"]], j["next_cursor"]


# 4a ranked order: followed > followed-tag > liked author >
# engaged category > newest stranger; hidden authors absent.
ids, cur = feed_ids(headers[V])
# Relative order of the seeded candidates (the official welcome
# post is fresh and legitimately interleaves by recency).
want = [p_followed, p_followed_old, p_travel, p_liked_author,
        p_tech, p_new_stranger, sig_post]
assert [ids.index(i) for i in want] == sorted(
    ids.index(i) for i in want), ids
assert ids[0] == p_followed, ids
for hidden_id in (p_blocked, p_muted, p_private, p_video):
    assert hidden_id not in ids
print("4a. ranked Explore order + blocked/muted/private excluded OK")

# 4b cold start: only the mandatory official follow -> exact
# chronological (id desc) order, legacy int cursor semantics.
ids_cold, _ = feed_ids(headers[COLD])
assert ids_cold == sorted(ids_cold, reverse=True), ids_cold
assert p_new_stranger in ids_cold and p_blocked in ids_cold
print("4b. cold start chronological OK")

# 4c Following stays chronological (followed authors only,
# blocked/muted still excluded).
ids_fol, _ = feed_ids(headers[V], "/feed?tab=following")
# Followed F posts first (newest first); the mandatory official
# follow's post rides along last — chronological throughout.
assert ids_fol[:2] == [p_followed, p_followed_old], ids_fol
assert ids_fol == sorted(ids_fol, reverse=True), ids_fol
print("4c. Following chronological OK")

# 4d Videos Explore unchanged: chronological, newest first.
ids_vid, _ = feed_ids(headers[V], "/feed?type=video&tab=explore")
assert ids_vid == [p_video_new, p_video], ids_vid
print("4d. Videos Explore unchanged OK")

# 4e Hashtags tab unchanged: only followed-tag posts.
ids_tag, _ = feed_ids(headers[V], "/feed/hashtags")
assert ids_tag == [p_travel], ids_tag
print("4e. Hashtags tab unchanged OK")

# 5 pagination: bulk older posts push the pool past 200 so the
# ranked pages hand over to the chronological tail; a post created
# between pages must not dup/skip (snapshot anchor).
db = SessionLocal()
try:
    bulk = [mkpost(db, S, 200 + i, caption="bulk350")
            for i in range(230)]
    db.commit()
finally:
    db.close()

page1, cur = feed_ids(headers[V])
assert len(page1) == 20 and str(cur).startswith("r:"), cur
db = SessionLocal()
try:
    late = mkpost(db, F, 0, caption="late350")
    db.commit()
finally:
    db.close()

seen, cursors = list(page1), []
while cur is not None:
    page, cur = feed_ids(headers[V], "/feed?cursor=%s" % cur)
    assert page, "empty page with non-null cursor"
    seen += page
    if cur is not None:
        cursors.append(str(cur))
assert len(seen) == len(set(seen)), "duplicate ids across pages"
assert late not in seen, "snapshot anchor leaked a new post"
assert set(bulk) <= set(seen), "tail posts missing from walk"
assert any(x.startswith("t:") for x in cursors), cursors
# Fresh load sees the late followed post at the top.
fresh, _ = feed_ids(headers[V])
assert fresh[0] == late, fresh[:3]
print("5. pagination no dup/skip, snapshot + tail OK")

# 6 legacy plain-int cursor still pages chronologically.
legacy, _ = feed_ids(headers[V], "/feed?cursor=%d" % p_new_stranger)
assert legacy and all(i < p_new_stranger for i in legacy), legacy
assert legacy == sorted(legacy, reverse=True), legacy
print("6. legacy cursor OK")
print("PHASE 350 ALL OK")
