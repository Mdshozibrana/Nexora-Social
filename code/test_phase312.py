"""Phase-312 tests: audit fixes 1 — money + account integrity.
TON replay/memo binding, complete account deletion, PIN server
enforcement, TOTP on act-as/design/moderator, rejected videos
never publish. Plain script."""
import base64, hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.abspath("test_phase312.db")
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase312.db"):
    os.remove("test_phase312.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
from fastapi.testclient import TestClient
import app.main as main_mod
from app.main import app, _BACKUP_TABLES, _health_version, _wipe_member
from app import models
from app.db import SessionLocal
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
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
MEMBER = H(701, "Alice", "alice312")
VICTIM = H(702, "Vic", "vic312")
OTHER = H(703, "Carol", "carol312")
ADMIN = H(777, "Admin", "admin312")
MOD = H(888, "Mod", "mod312")
for h in (MEMBER, VICTIM, OTHER, ADMIN, MOD):
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=31" + "1") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 PIN server enforcement
r = c.post("/me/pin/set", headers=MEMBER, json={"pin": "1234"})
assert r.status_code == 200, r.text
r = c.get("/me/services", headers=MEMBER)
assert r.status_code == 403 and "PIN required" in r.text, r.text
r = c.post("/auth", headers=MEMBER, json={"initData": MEMBER["X-Init-Data"]})
assert r.json().get("pin_required") is True, r.text
r = c.post("/me/pin/unlock", headers=MEMBER, json={"pin": "1234"})
assert r.status_code == 200, r.text
PINH = {**MEMBER, "X-Pin-Token": r.json()["pin_token"]}
r = c.get("/me/services", headers=PINH)
assert r.status_code == 200, r.text
# upload path header wiring marker
assert JS.count("X-Pin-Token") >= 4
print("2. PIN enforced server-side, unlock token works OK")

# 3 TON memo binding + replay
WALLET = main_mod.NEXORA_TON_WALLET
HEX1, HEX2 = "ab" * 32, "cd" * 32
B64 = {h: base64.b64encode(bytes.fromhex(h)).decode() for h in (HEX1, HEX2)}
TON = {"memo": "", "hash": HEX1, "value": str(50 * 10 ** 9)}
class FakeResp:
    status_code = 200
    def json(self):
        tx = {"transaction_id": {"hash": B64[TON["hash"]]},
              "in_msg": {"destination": WALLET, "value": TON["value"],
                         "source": "UQsender312", "message": TON["memo"]}}
        return {"result": [tx]}
class FakeTon:
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False
    async def get(self, url, params=None): return FakeResp()
main_mod.httpx.AsyncClient = FakeTon
def svc(h):
    r = c.post("/services/request", headers=h, json={
        "service": "uiux", "pay_method": "ton",
        "details": {"url": "https://example.com"}})
    assert r.status_code == 200, r.text
    return r.json()
s1, s2 = svc(PINH), svc(PINH)
assert s1["ton_memo"] == f"nexora-svc-{s1['id']}"
# wrong memo -> unverified, not paid
TON["memo"] = "nexora-svc-999999"
r = c.post(f"/services/{s1['id']}/ton-tx", headers=PINH, json={"tx_hash": HEX1})
assert r.json()["status"] == "tx_unverified", r.text
# right memo -> paid, sender recorded
TON["memo"] = s1["ton_memo"]
r = c.post(f"/services/{s1['id']}/ton-tx", headers=PINH, json={"tx_hash": HEX1})
assert r.json()["status"] == "paid", r.text
assert r.json()["ton_sender"] == "UQsender312", r.text
# replay same hash on second request -> 400 (hex and b64 forms)
TON["memo"] = s2["ton_memo"]
r = c.post(f"/services/{s2['id']}/ton-tx", headers=PINH, json={"tx_hash": HEX1})
assert r.status_code == 400 and "already used" in r.text, r.text
r = c.post(f"/services/{s2['id']}/ton-tx", headers=PINH, json={"tx_hash": B64[HEX1]})
assert r.status_code == 400, r.text
print("3. TON memo binding + replay guard OK")

# 4 TOTP gates: moderator route, act-as write, design upload
r = c.get("/admin/posts", headers=MOD)
assert r.status_code == 200, r.text          # pure moderator: freshness only
r = c.get("/admin/posts", headers=ADMIN)
assert r.status_code == 403, r.text          # admin: TOTP required
r = c.get("/feed", headers={**ADMIN, "X-Act-As": "1"})
assert r.status_code == 200, r.text          # act-as read stays open
r = c.post("/posts", headers={**ADMIN, "X-Act-As": "1"},
           json={"type": "text", "caption": "official hello"})
assert r.status_code == 403, r.text          # act-as write needs TOTP
vid = {"file": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, "video/mp4")}
r = c.post("/designs/upload", headers=ADMIN, files=vid, data={"prompt": "x"})
assert r.status_code == 403, r.text          # design upload needs TOTP
# verify TOTP, then gates open
import pyotp
r = c.post("/admin/totp/verify", headers=ADMIN,
           json={"code": pyotp.TOTP(TOTP_SECRET).now()})
assert r.status_code == 200, r.text
r = c.get("/admin/posts", headers=ADMIN)
assert r.status_code == 200, r.text
r = c.post("/posts", headers={**ADMIN, "X-Act-As": "1"},
           json={"type": "text", "caption": "official hello"})
assert r.status_code == 200, r.text
# admin ton-verify cannot replay either
r = c.post(f"/admin/services/{s2['id']}/ton-verify", headers=ADMIN,
           json={"tx_hash": HEX1})
assert r.status_code == 400 and "already used" in r.text, r.text
print("4. TOTP gates (moderator/act-as/design) OK")

# 5 rejected videos never publish (story + design)
db = SessionLocal(); before = db.query(models.Post).count(); db.close()
r = c.post("/stories/upload", headers=OTHER, files=vid)
assert r.status_code == 400, r.text
r = c.post("/designs/upload", headers=ADMIN, files=vid, data={"prompt": "x"})
assert r.status_code == 400, r.text
db = SessionLocal()
assert db.query(models.Post).count() == before
assert db.query(models.Story).count() == 0
db.close()
assert len(main_mod._video_jobs) == 0
print("5. rejected story/design videos publish nothing OK")

# 6 complete wipe under enforced FKs
db = SessionLocal()
from sqlalchemy import text as _text
db.execute(_text("PRAGMA foreign_keys=ON"))
vic = db.get(models.User, 702); oth = db.get(models.User, 703)
p1 = models.Post(user_id=702, type="text", caption="vic post")
p2 = models.Post(user_id=703, type="text", caption="carol post")
db.add_all([p1, p2]); db.flush()
db.add_all([
    models.Post(user_id=703, type="repost", caption="", repost_of_id=p1.id),
    models.Comment(post_id=p1.id, user_id=703, text="hi"),
    models.Comment(post_id=p2.id, user_id=702, text="yo"),
    models.Like(post_id=p2.id, user_id=702),
    models.Draft(user_id=702, text="d"),
    models.Mute(muter_id=702, muted_id=703),
    models.Mute(muter_id=703, muted_id=702),
    models.FollowRequest(requester_id=702, target_id=703),
    models.ProfileView(profile_id=703, viewer_id=702),
    models.ProfileView(profile_id=702, viewer_id=703),
    models.ServiceRequest(user_id=702, service="uiux", pay_method="ton",
                          amount_stars=1500, amount_ton=25),
    models.Tip(from_user_id=703, to_user_id=702, post_id=p1.id, amount_stars=10),
    models.Challenge90Ledger(user_id=702, kind="reward", amount_milli=5),
    models.ScheduledPost(user_id=702, text="later", scheduled_at=__import__("datetime").datetime.utcnow()),
    models.Story(user_id=702, media_file_id="sf1"),
    models.Message(sender_id=702, recipient_id=703, text="dm"),
    models.Habit(user_id=702, name="run"),
    models.SkillEntry(user_id=702, kind="teach", skill="code"),
    models.BloodRequest(author_id=702, blood_group="O+", hospital="H", city="Dhaka"),
    models.DesignSave(design_id=1, user_id=702),
])
# design row for the save FK
db.add(models.Design(id=1, image_file_id="d1", prompt="p"))
db.flush()
hl = models.StoryHighlight(user_id=702, title="hl"); db.add(hl); db.flush()
st = db.query(models.Story).filter_by(user_id=702).first()
db.add(models.HighlightStory(highlight_id=hl.id, story_id=st.id))
msg = db.query(models.Message).filter_by(sender_id=702).first()
db.add(models.MessageReaction(message_id=msg.id, user_id=703, emoji="x"))
db.commit()
_wipe_member(db, vic)
db.commit()
assert db.get(models.User, 702) is None
assert db.get(models.User, 703) is not None
for table in models.Base.metadata.sorted_tables:
    if table.name in ("users", "admin_audit_logs", "security_events"):
        continue
    for col in table.columns:
        for fk in col.foreign_keys:
            if fk.column.table.name == "users":
                n = db.execute(table.select().where(col == 702)).fetchall()
                assert not n, f"{table.name}.{col.name} still has victim rows"
db.close()
print("6. wipe complete under FK enforcement OK")

# 7 neighbours + harness + negative control
assert GAMES.count("registerGame({") == 6
assert c.get("/health").status_code == 200
assert c.get("/webapp/").status_code == 200
r = subprocess.run(["node", os.path.join(DESIGNS, "phase312_proof.js")],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0 and "PROOF 312 OK" in r.stdout, r.stdout
neg = os.path.join(DESIGNS, "phase312_neg")
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    blob = subprocess.run(["git", "show", f"ed76a7b1:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(["node", os.path.join(DESIGNS, "phase312_proof.js"), neg],
                   capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, r.stdout
for name in ("FAIL A1", "FAIL A2", "FAIL A3", "FAIL A4"):
    assert name in r.stdout, r.stdout
print("7. neighbours + harness + negative control OK")
print("PHASE 312 OK")
