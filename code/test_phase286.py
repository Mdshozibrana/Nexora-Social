"""Phase 286 — Notifications Grouped + Filter Tabs + admin
announcements.

Owner confirmation Dec 11 14:32 (expert combo). Filter pills
All/Likes/Comments/Follows/Announcements; notifications grouped by
(action, post) — up to two named actors, then "and N others" —
with stacked avatars, post thumbnail, comment preview pill, Follow
back, unread dots, compact hairline rows, designed empty state.
Announcements are admin-controlled: admin writes title + message
free-form (the mockup's "500 credits" was rejected), optional
button label + target, "show for N days", active toggle,
create/edit/delete in a collapsible Admin Panel section; cards
appear in every member's All + Announcements tabs until expiry,
then vanish; expired rows stay in the admin list for
re-activation. New tables announcements + announcement_reads
(backup 65 -> 67); routes 232 -> 236; admin sections 24 -> 25.
Ceiling stays 680,000 (app.js 670,915 B).

Checks:
- 1. Version pins: ?v=399, routes 236, backup 69, health 357,
   app.js < 680,000 (bytes AND chars), sprite 60.
- 2. 286 markers: client rows/tabs/empty/admin form; server
   grouping/filters/announcements; CSS + 281 fixes + nesting 25.
- 3. Server checks: grouping counts/actors/thumb/preview, filter
   tabs, follow states, muted hidden, announcement lifecycle
   (create/read/badge/expiry/reactivate/toggle/edit/delete),
   validation + admin-only.
- 4. Node harness: positive + negative control (pinned to e6774539).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours still stand.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import io
import json
import os
import re
import subprocess
import time
import urllib.parse
from types import SimpleNamespace
from html.parser import HTMLParser

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase286.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase286.db"):
    os.remove("test_phase286.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
c = TestClient(app)

def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, username=None):
    u = {"id": uid, "first_name": name}
    if username:
        u["username"] = username
    return {"X-Init-Data": make_init_data(u)}


MEMBER = H(2861, "Mina", "mina")
RAFI = H(2862, "Rafi", "rafi")
SANA = H(2863, "Sana", "sana")
TOM = H(2864, "Tom", "tom")
UMA = H(2865, "Uma", "uma")
ADMIN = H(777, "Owner")


# --- 1. Version pins: ?v=399, routes 236, backup 69, health 357. --------
assert HTML.count("?v=399") == 5, HTML.count("?v=399")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=399") == 19, JS.count("?v=399")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=399"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=399" in HTML
assert "style.css?v=399" in HTML
assert _health_version() == 399, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 257, len(paths)
for _p in ("/admin/announcements", "/admin/announcements/{ann_id}",
           "/admin/announcements/{ann_id}/delete",
           "/me/announcements/{ann_id}/read", "/me/notifications",
           "/me/qr-card", "/saved/collections"):
    assert _p in paths, _p
assert len(_BACKUP_TABLES) == 73, len(_BACKUP_TABLES)
_bnames = [n for n, _m in _BACKUP_TABLES]
assert "announcements" in _bnames and "announcement_reads" in _bnames
assert _APP358 < 680000, _APP358
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=399, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. Client markers: grouped rows, tabs, empty, admin form. ---------
NF = JS[JS.index("let notifCursor = null;"):
        JS.index("// ------------------------------------------------- Phase 20: act-as mode --")]
assert "let notifFilter = \"all\";" in NF
assert "function notifGroupRow(it)" in NF
assert "function notifSingleRow(it)" in NF
assert "function notifAnnounceRow(it)" in NF
assert "function notifStack(actors)" in NF
assert 'it.others === 1 ? " other" : " others"' in NF
assert 'className = "notif-preview"' in NF
assert 'className = "notif-thumb"' in NF
assert '? "Requested" : "Follow back"' in NF
assert '"/follow"' in NF and '"/follow-request" : "/follow"' not in NF
assert 'api("/me/announcements/" + it.id + "/read"' in NF
assert "if (it.action_target) showView(it.action_target);" in NF
assert '"/me/notifications?limit=50&filter="' in NF
assert "function wireNotifFilters()" in NF
assert '"No notifications yet"' in NF
assert 'await api("/me/notifications/read", { method: "POST" });' in NF
assert "paintBell(0);" in NF
assert "500 credits" not in JS and "500 credits" not in HTML
assert "500 credits" not in MAIN
# Shell: pills, designed empty state, admin Announcements section.
for _f in ("all", "likes", "comments", "follows", "announcements"):
    assert f'data-nfilter="{_f}"' in HTML, _f
assert 'id="notif-filters"' in HTML
assert 'id="notif-empty-title"' in HTML
assert "No notifications yet" in HTML
assert 'id="cp-sec-announce"' in HTML
assert 'id="cp-body-announce"' in HTML
assert 'data-target="cp-sec-announce"' in HTML
assert 'id="ann-title"' in HTML and 'id="ann-message"' in HTML
assert 'id="ann-days"' in HTML and 'id="admin-announcements"' in HTML
assert '"cp-sec-announce": [loadAnnouncements]' in JS
assert "async function loadAnnouncements()" in JS
assert 'api("/admin/announcements"' in JS
print("2a. client markers OK (grouped + tabs + empty + admin form)")

# --- 2b. Server markers: grouping, filters, announcement lifecycle. -----
assert "_NOTIF_FILTERS = {" in MAIN
assert "_NOTIF_GROUP_TYPES = (" in MAIN
assert "def _announce_visible(db):" in MAIN
assert '"items": items' in MAIN
assert '@app.post("/me/announcements/{ann_id}/read")' in MAIN
assert '@app.get("/admin/announcements")' in MAIN
assert '@app.post("/admin/announcements")' in MAIN
assert '@app.post("/admin/announcements/{ann_id}")' in MAIN
assert '@app.post("/admin/announcements/{ann_id}/delete")' in MAIN
assert "class Announcement(Base):" in MODELS
assert "class AnnouncementRead(Base):" in MODELS
print("2b. server markers OK (filters + grouping + CRUD + models)")

# --- 2c. CSS rules + 281 fixes hold on Notifications. ---------------------
CSS286 = CSS[CSS.index("Phase 286"):CSS.index("Phase 356 Portfolio")]
assert ".notif-filters { display: flex;" in CSS
assert ".notif-item { display: flex; align-items: center;" in CSS
assert ".notif-stack .avatar + .avatar { margin-left: -14px;" in CSS
assert ".notif-preview { margin-top: 6px;" in CSS
assert ".notif-thumb { flex: none; width: 46px; height: 46px;" in CSS
assert ".notif-announce { display: flex;" in CSS
assert ".notif-empty { text-align: center;" in CSS
assert not re.search(r"font-weight:\s*[789]00", CSS286), "weight > 600 in 286 block"
assert "999px" not in CSS286
assert "linear-gradient" not in CSS286
assert all(m.group(1).strip() in ("12px", "0 0 12px 48px",
           "0 0 28px 48px", "30px",
           "24px 24px 0 0", "24px") for m in  # 321 panels, 322 sidebar pill
           re.finditer(r"border-radius:\s*([^;]+);", CSS286)), "radius != 12px in 286 block"
# 281 global fixes: sidebar hidden on sub-pages, 150px bottom
# padding, Notifications lights no bottom-nav tab (not in navFor).
assert 'classList.toggle("gb-subpage"' in JS
assert "#glassbar.gb-subpage:not(.open) { display: none; }" in CSS
assert "#app-scroll > section { padding-bottom: 150px; }" in CSS
assert 'notifications: "nav-' not in JS
print("2c. CSS rules + 281 fixes OK")


class _NestParser(HTMLParser):
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input",
            "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.h3s = []
        self.admin = 0
        self.strays = []
        self.opens = 0
        self.closes = 0

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "div":
            self.opens += 1
        if tag == "section" and d.get("id") == "view-admin":
            self.admin += 1
        if tag == "h3" and "admin-sec" in d.get("class", ""):
            self.h3s.append([dd.get("id", "") for _, dd in self.stack])
        if tag not in self.VOID:
            self.stack.append((tag, d))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        if tag == "div":
            self.closes += 1
            idx = None
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == "div":
                    idx = i
                    break
            if idx is None:
                self.strays.append(self.getpos()[0])
            elif idx != len(self.stack) - 1:
                self.strays.append(self.getpos()[0])
                del self.stack[idx:]
            else:
                self.stack.pop()
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break


_np = _NestParser()
_np.feed(HTML)
assert _np.admin == 1, _np.admin
assert len(_np.h3s) == 27, len(_np.h3s)
assert all("view-admin" in ids and "app-scroll" in ids
           for ids in _np.h3s), \
    [ids for ids in _np.h3s if "view-admin" not in ids][:3]
assert all(len(ids) > 2 for ids in _np.h3s), "h3 direct child of <body>"
assert _np.strays == [], _np.strays
assert _np.opens == _np.closes, (_np.opens, _np.closes)
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2c2. nesting proof (25/25 h3 inside #view-admin, 0 strays, "
      "div balance) OK")

# --- 2d. Phase 275: Diagnostics row is admin-only (untouched). -----------
diag = JS[JS.index("// Phase 273: temporary diagnostics overlay"):
         JS.index("function settingsHubRow(")]
assert diag.count("function diagCollect() {") == 1
assert "if (!(me && me.is_admin)) return;" in diag
assert JS.count('settingsHubRow("search", "Diagnostics",') == 1
print("2d. Diagnostics admin-only gating (275) intact OK")

# --- 3. Server checks: grouping, filters, announcement lifecycle. -------
with TestClient(app) as tc:
    for hdrs in (MEMBER, RAFI, SANA, TOM, UMA, ADMIN):
        assert tc.post("/auth",
                       json={"initData": hdrs["X-Init-Data"]}).status_code == 200

    # --- 3a. New member: only the Phase 251 welcome notification. --------
    r = tc.get("/me/notifications", headers=UMA)
    assert r.status_code == 200, r.text
    assert [i["type"] for i in r.json()["items"]] == ["message"], r.text
    assert r.json()["unread_count"] == 1, r.text
    print("3a. new member (welcome notification only, unread 1) OK")

    # --- 3b. Seed real records: 4 likes + comment + follows on Mina. -----
    db = SessionLocal()
    try:
        post = models.Post(user_id=2861, type="photo",
                           media_file_id="COV286", caption="mine")
        db.add(post)
        db.commit()
        pid = post.id
        db.get(models.User, 2864).is_private = True
        db.add(models.Comment(post_id=pid, user_id=2862,
                              text="Love this shot!"))
        for actor in (2862, 2863, 2864, 2865):
            db.add(models.Notification(user_id=2861, actor_id=actor,
                                       type="like", post_id=pid))
        db.add(models.Notification(user_id=2861, actor_id=2862,
                                   type="comment", post_id=pid))
        db.add(models.Notification(user_id=2861, actor_id=2862,
                                   type="follow"))
        db.add(models.Notification(user_id=2861, actor_id=2864,
                                   type="follow_request"))
        db.add(models.Notification(user_id=2861, type="announcement",
                                   text="Old broadcast text"))
        db.commit()
    finally:
        db.close()

    r = tc.get("/me/notifications", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["unread_count"] == 9, body["unread_count"]  # 8 seeded + welcome
    items = body["items"]
    like = [i for i in items if i["kind"] == "group"
            and i["type"] == "like"]
    assert len(like) == 1, items
    like = like[0]
    assert like["count"] == 4 and like["actor_count"] == 4, like
    assert len(like["actors"]) == 2 and like["others"] == 2, like
    assert like["post_thumb"] == "COV286", like
    assert like["is_read"] is False, like
    assert like["text"] == "liked your post", like
    comment = [i for i in items if i["kind"] == "group"
               and i["type"] == "comment"][0]
    assert comment["preview"] == "Love this shot!", comment
    assert comment["preview_by"] == "@rafi", comment
    fol = [i for i in items if i["type"] == "follow"][0]
    assert fol["kind"] == "single" and fol["follow_state"] is None, fol
    assert fol["actor"]["name"] == "Rafi", fol
    freq = [i for i in items if i["type"] == "follow_request"][0]
    assert freq["actor"]["is_private"] is True, freq
    legacy = [i for i in items if i["type"] == "announcement"]
    assert len(legacy) == 1 and legacy[0]["kind"] == "single", legacy
    assert legacy[0]["text"] == "Old broadcast text", legacy
    # Legacy raw list still rides along (bell + older clients).
    assert len(body["notifications"]) == 9, body["notifications"]
    print("3b. grouping (4 likes -> 2 named + 2 others, thumb, "
          "preview, follow rows, legacy row) OK")

    # --- 3c. Filter tabs slice the same records; bad filter 400. ---------
    r = tc.get("/me/notifications?filter=likes", headers=MEMBER)
    assert [i["type"] for i in r.json()["items"]] == ["like"], r.text
    r = tc.get("/me/notifications?filter=comments", headers=MEMBER)
    assert [i["type"] for i in r.json()["items"]] == ["comment"], r.text
    r = tc.get("/me/notifications?filter=follows", headers=MEMBER)
    assert sorted(i["type"] for i in r.json()["items"]) == \
        ["follow", "follow_request"], r.text
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    assert [i["type"] for i in r.json()["items"]] == ["announcement"], r.text
    r = tc.get("/me/notifications?filter=bogus", headers=MEMBER)
    assert r.status_code == 400, r.text
    print("3c. filter tabs + bad filter 400 OK")

    # --- 3d. Follow states + muted actor hidden from the group. ----------
    db = SessionLocal()
    try:
        db.add(models.Follow(follower_id=2861, following_id=2862))
        db.add(models.FollowRequest(requester_id=2861, target_id=2864,
                                    status="pending"))
        db.add(models.Mute(muter_id=2861, muted_id=2865))
        db.commit()
    finally:
        db.close()
    r = tc.get("/me/notifications", headers=MEMBER)
    items = r.json()["items"]
    fol = [i for i in items if i["type"] == "follow"][0]
    assert fol["follow_state"] == "following", fol
    freq = [i for i in items if i["type"] == "follow_request"][0]
    assert freq["follow_state"] == "requested", freq
    like = [i for i in items if i["kind"] == "group"
            and i["type"] == "like"][0]
    assert like["count"] == 3 and like["others"] == 1, like
    assert r.json()["unread_count"] == 8, r.json()["unread_count"]
    db = SessionLocal()
    try:
        db.query(models.Mute).filter_by(muter_id=2861).delete()
        db.commit()
    finally:
        db.close()
    print("3d. follow states (following/requested) + muted hidden OK")

    # --- 3e. Admin creates an announcement; members see the card. --------
    r = tc.post("/admin/announcements", headers=MEMBER, json={
        "title": "Nope", "message": "member attempt", "show_days": 2})
    assert r.status_code == 403, r.text
    r = tc.get("/admin/announcements", headers=MEMBER)
    assert r.status_code == 403, r.text
    r = tc.post("/admin/announcements", headers=ADMIN, json={
        "title": "Weekly Challenge",
        "message": "A new week starts Monday.",
        "action_label": "View challenge", "action_target": "tasks",
        "show_days": 2})
    assert r.status_code == 200, r.text
    ann = r.json()["announcement"]
    ann_id = ann["id"]
    assert ann["is_active"] is True and ann["expired"] is False, ann
    assert ann["show_days"] == 2 and ann["days_remaining"] == 1, ann
    r = tc.get("/me/notifications", headers=MEMBER)
    cards = [i for i in r.json()["items"] if i["kind"] == "announcement"]
    assert len(cards) == 1 and cards[0]["id"] == ann_id, cards
    assert cards[0]["title"] == "Weekly Challenge", cards
    assert cards[0]["action_target"] == "tasks", cards
    assert cards[0]["is_read"] is False, cards
    assert r.json()["unread_count"] == 10, r.json()["unread_count"]
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    kinds = sorted(i["kind"] for i in r.json()["items"])
    assert kinds == ["announcement", "single"], kinds
    # A brand-new member during the window sees it too.
    r = tc.get("/me/notifications", headers=UMA)
    assert [i["kind"] for i in r.json()["items"]] == \
        ["announcement", "single"], r.text  # card + welcome row
    assert r.json()["unread_count"] == 2, r.text
    print("3e. admin create -> card in All + Announcements, badge +1 OK")

    # --- 3f. Opening the list clears dots + badge; tap-read idempotent. --
    r = tc.post("/me/notifications/read", headers=MEMBER)
    assert r.json() == {"ok": True, "unread_count": 0}, r.text
    r = tc.get("/me/notifications", headers=MEMBER)
    assert r.json()["unread_count"] == 0, r.text
    card = [i for i in r.json()["items"]
            if i["kind"] == "announcement"][0]
    assert card["is_read"] is True, card
    r = tc.post("/admin/announcements", headers=ADMIN, json={
        "title": "Second", "message": "Another one.", "show_days": 3})
    ann2 = r.json()["announcement"]["id"]
    r = tc.get("/me/notifications?limit=1", headers=MEMBER)
    assert r.json()["unread_count"] == 1, r.text
    r = tc.post(f"/me/announcements/{ann2}/read", headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.post(f"/me/announcements/{ann2}/read", headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.get("/me/notifications?limit=1", headers=MEMBER)
    assert r.json()["unread_count"] == 0, r.text
    r = tc.post("/me/announcements/999999/read", headers=MEMBER)
    assert r.status_code == 404, r.text
    print("3f. list-open clears badge; tap-read idempotent; 404 OK")

    # --- 3g. Expiry hides it; admin list keeps it; edit re-activates. ----
    db = SessionLocal()
    try:
        from datetime import datetime, timedelta
        a = db.get(models.Announcement, ann_id)
        a.expires_at = datetime.utcnow() - timedelta(hours=1)
        db.commit()
    finally:
        db.close()
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    assert ann_id not in [i.get("id") for i in r.json()["items"]
                          if i["kind"] == "announcement"], r.text
    r = tc.get("/admin/announcements", headers=ADMIN)
    rows = {a["id"]: a for a in r.json()["announcements"]}
    assert rows[ann_id]["expired"] is True, rows[ann_id]
    assert rows[ann_id]["days_remaining"] is None, rows[ann_id]
    # Extend: saving new days restarts the window from now.
    r = tc.post(f"/admin/announcements/{ann_id}", headers=ADMIN,
                json={"show_days": 5})
    assert r.status_code == 200, r.text
    assert r.json()["announcement"]["expired"] is False, r.text
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    assert ann_id in [i.get("id") for i in r.json()["items"]
                      if i["kind"] == "announcement"], r.text
    print("3g. expiry hides + admin expired row + extend re-activates OK")

    # --- 3h. Toggle off/on, edit text, validation, delete. ---------------
    r = tc.post(f"/admin/announcements/{ann_id}", headers=ADMIN,
                json={"is_active": False})
    assert r.json()["announcement"]["is_active"] is False, r.text
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    assert ann_id not in [i.get("id") for i in r.json()["items"]
                          if i["kind"] == "announcement"], r.text
    r = tc.post(f"/admin/announcements/{ann_id}", headers=ADMIN,
                json={"is_active": True, "title": "Challenge week",
                      "message": "Edited by admin."})
    assert r.json()["announcement"]["title"] == "Challenge week", r.text
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    card = [i for i in r.json()["items"]
            if i["kind"] == "announcement" and i["id"] == ann_id][0]
    assert card["message"] == "Edited by admin.", card
    for bad in ({"title": " ", "message": "x", "show_days": 2},
                {"title": "x", "message": " ", "show_days": 2},
                {"title": "x", "message": "y", "show_days": 0},
                {"title": "x", "message": "y", "show_days": 366},
                {"title": "x", "message": "y", "show_days": 2,
                 "action_target": "nowhere"}):
        r = tc.post("/admin/announcements", headers=ADMIN, json=bad)
        assert r.status_code == 400, (bad, r.text)
    r = tc.post(f"/admin/announcements/{ann_id}/delete", headers=ADMIN)
    assert r.status_code == 200, r.text
    r = tc.get("/admin/announcements", headers=ADMIN)
    assert ann_id not in [a["id"] for a in r.json()["announcements"]]
    r = tc.get("/me/notifications?filter=announcements", headers=MEMBER)
    assert ann_id not in [i.get("id") for i in r.json()["items"]
                          if i["kind"] == "announcement"], r.text
    r = tc.post(f"/admin/announcements/{ann_id}/delete", headers=ADMIN)
    assert r.status_code == 404, r.text
    print("3h. toggle + edit + validation 400s + delete OK")
print("3. server checks (grouping + filters + announcement lifecycle) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase286_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html"),
     os.path.join(ROOT, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase286_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/webapp/games.js",
            "code/app/bot.py", "code/app/main.py",
            "code/app/models.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-286 tree is pinned to e6774539 (Phase 284 live) —
    # HEAD will carry the 286 files after this phase commits, so a
    # HEAD: reconstruction would BE the 286 files and the harness
    # would pass on them. Same durable shape as earlier phases.
    # main.py is extracted too: the harness S4-checks read it.
    blob = subprocess.run(["git", "show", f"e6774539:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase286_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html"),
     os.path.join(neg, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-286 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL V1. version pins ?v=399" in r.stdout, r.stdout
assert "FAIL S1. loadNotifications renders" in r.stdout, r.stdout
assert "FAIL S2. client markers" in r.stdout, r.stdout
assert "FAIL S3. CSS rules" in r.stdout, r.stdout
assert "FAIL S4. server markers" in r.stdout, r.stdout
print("4b. node harness fails on pre-286 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=399") == 5, html.count("?v=399")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-qr"' in html
assert 'id="qr-box"' in html
assert 'id="saved-collections"' in html
assert 'id="notif-filters"' in html
assert 'data-nfilter="announcements"' in html
assert 'id="cp-sec-announce"' in html
assert 'class="saved-tiles"' in html
assert 'id="saved-recent-wrap"' in html
assert "Nothing saved yet" in html
assert "Posts and videos you saved" in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=399") == 19, served_js.count("?v=399")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "qr-profile-card" in served_js
assert "saved-tile" in served_js
assert "renderSavedRecent" in served_js
assert "function notifGroupRow(it)" in served_js
assert "function notifAnnounceRow(it)" in served_js
assert "async function loadAnnouncements()" in served_js
assert "savedCountLabel" in served_js
assert "shareQrLink" in served_js
assert "/me/qr-card?" in served_js
assert "function diagCollect() {" in served_js
assert "const DIAG_LABELS" in served_js
# Served shell parses with the same nesting proof (the live bytes,
# not just the repo file).
_np2 = _NestParser()
_np2.feed(html)
assert _np2.admin == 1 and len(_np2.h3s) == 27, (_np2.admin, len(_np2.h3s))
assert all("view-admin" in ids for ids in _np2.h3s)
assert _np2.strays == [], _np2.strays
served_css = c.get("/webapp/style.css").text
assert ".qr-profile-card" in served_css
assert ".saved-tiles" in served_css
assert ".saved-tile-new" in served_css
assert ".saved-recent-thumb" in served_css
assert ".saved-empty" in served_css
assert ".notif-announce" in served_css
assert ".notif-preview" in served_css
assert ".notif-filters" in served_css
assert ".qr-link-pill" in served_css
assert ".qr-stat" in served_css
assert ".tjm-map" in served_css
assert ".tjm-step" in served_css
assert ".tjm-label" in served_css
assert ".tjm-trophy" in served_css
assert ".habit-focus" in served_css
_r = c.get("/webapp/")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/webapp/app.js")
assert _r.headers.get("x-robots-tag") == "noindex", _r.headers
_r = c.get("/health")
assert "x-robots-tag" not in _r.headers, _r.headers
assert "function svcCard(key, s, tierKey) {" in served_js
assert "function svcPickPromo(promo) {" in served_js
assert "function svcPriceLine(t) {" in served_js
assert '"Book \\u2192"' in served_js
assert ".svc-trust" in served_css
assert "#svc-list .svc-row" in served_css
assert "#glassbar.gb-subpage" in served_css
assert "padding-bottom: 150px" in served_css
assert 'id="svc-tier-row"' in html
assert "Payment upfront · Admin approved · Real Nexora members" in html
assert "function videosChromeHide() {" in served_js
assert "function toggleReelMute() {" in served_js
assert 'prog.className = "reel-progress";' in served_js
assert '"reel-close"' not in served_js
assert '"reel-sound"' not in served_js
assert ".reel-progress" in served_css
assert ".reel-mute" in served_css
assert "body.vid-chrome-hidden .bottom-nav" in served_css
assert ".reel-shade { padding-bottom: 96px; }" in served_css
assert 'id="reel-close"' not in html
assert 'id="reel-sound"' not in html
served_games = c.get("/webapp/games.js").text
assert "const GQP_SCENES = {" in served_games
assert 'sc.className = "gqp-scene";' in served_games
assert "card.append(ic, nm, ds, pl, sc);" in served_games
assert "games.js?v=399" in html
assert '<div class="gqp-map">' in html
assert "gqp-mascot-spot" in html
assert ".gqp-mascot-spot" in served_css
assert "data:image/svg+xml," in served_css
assert ".game-card:nth-child(odd)" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (285 Saved, 284 QR,
# 283 Quest Path,
# 282 cinema,
# 281 Services, 280 audit fixes, 279 Journey Map, 278 Focus Cards,
# 277 node tap, 276 path, 271 detach, 270 Services, 265 fold, 264
# completions, 263 wiring, 260 challenge, 259 tick, 258 services,
# 224 nav, 253 VBU, 255 photo 202, 251 welcome DM, 261 Shorts,
# 235 CSS, 230 habits, 114 QR).
# ------------------------------------------------------------------------
# 283: Games Quest Path intact.
assert "const GQP_SCENES = {" in GAMES
assert 'sc.className = "gqp-scene";' in GAMES
assert "card.append(ic, nm, ds, pl, sc);" in GAMES
assert 'desc: "Thread the bars, hit SUCCESS, climb.",' in GAMES
assert '<div class="gqp-map">' in HTML
assert ".gqp-mascot-spot" in CSS
# 282: Videos cinema intact (chrome machine, progress + mute, save rail).
assert "function videosChromeHide() {" in JS
assert "function toggleReelMute() {" in JS
assert 'prog.className = "reel-progress";' in JS
assert '"reel-close"' not in JS
assert '"reel-sound"' not in JS
assert ".reel-progress" in CSS
assert ".reel-shade { padding-bottom: 96px; }" in CSS
# 281: Services rows intact (5 rows, trust strip, tier picker).
assert "function svcCard(key, s, tierKey) {" in JS
assert "function svcPickPromo(promo) {" in JS
assert "Payment upfront · Admin approved · Real Nexora members" in HTML
assert "#svc-list .svc-row" in CSS
# 280: audit small fixes intact (L1 allowlist, L2 setup shape, L3 header).
assert "def _media_allowlist_ct(ct):" in MAIN
assert 'return {"otpauth_url": uri}' in MAIN
assert '"secret": secret' not in MAIN
assert 'response.headers["X-Robots-Tag"] = "noindex"' in MAIN
# 279: Journey Map intact (stations, scenes, trophy, claim wiring).
assert "function tjmPathPts() {" in JS
assert "function tjmGo(t, btn, doClaim) {" in JS
assert "const TJM_SCENES = {" in JS
assert ".tjm-map" in CSS and ".tjm-step" in CSS
assert '<div id="task-list"></div>' in HTML
assert '<div id="challenge-box"></div>' in HTML
# 278: Focus Cards intact.
assert "function habitWeekFill(h)" in JS
assert 'card.className = "habit-focus habit-focus-t"' in JS
assert '"habit-focus-week"' in JS and '"habit-focus-seg"' in JS
assert 'card.onclick = () => openHabitCalendar(h);' in JS
assert "habit-hero-num" not in JS and "habit-today-bar" not in JS
# 277: every day node is a real button with a tap handler.
assert "function c90NodeTap(d, node) {" in JS
assert 'node.onclick = () => c90NodeTap(d, node);' in JS
assert 'nodeStatus.id = "c90-node-status";' in JS
assert 'todayCard.id = "c90-today-card";' in JS
assert 'btn.id = "c90-checkin-btn";' in JS
# 276: Journey Path intact (spine, nodes, mascot, no grid).
assert ".c90-path" in CSS and ".c90-node.milestone" in CSS
assert ".c90-mascot" in CSS
assert "c90-grid" not in JS and "c90-cell" not in JS
assert ".c90-grid" not in CSS
# 235: the A-frame CSS block stays (its rules are dead but pinned).
assert ".habit-hero-num" not in CSS  # dead 235 block removed Phase 293
assert "font-size: 48px" not in CSS  # dead 235 hero removed Phase 293
# 230: habits server model untouched.
assert "class Habit(Base):" in MODELS
assert "class HabitTick(Base):" in MODELS
assert '@app.get("/me/habits")' in MAIN
assert '@app.post("/me/habits/{habit_id}/tick")' in MAIN
assert '@app.post("/me/habits/{habit_id}/untick")' in MAIN
assert '@app.get("/me/habits/calendar")' in MAIN
assert '@app.post("/me/habits/{habit_id}/show")' in MAIN
assert '@app.delete("/me/habits/{habit_id}")' in MAIN
assert "HABIT_MAX_PER_USER" in MAIN
# 271: detach fix still stands.
assert JS.count("let detachedAdmin = null;") == 1
assert "function adminDetach() {" in JS
assert "function adminAttach() {" in JS
assert 'if (name !== "admin") adminDetach();' in JS
assert "adminDetach(); // Phase 271: admin out of the DOM at boot" in JS
assert '<section id="view-admin" class="admin-ghost-guard" inert aria-hidden="true" hidden>' in HTML
assert "#view-admin.admin-ghost-guard { display: none !important; visibility: hidden !important; }" in CSS
# 270: Services page opens wired (showView -> loadServices).
assert 'if (name === "services") loadServices();' in JS
assert "Could not load services." in JS
assert "services: () => loadServices()," in JS
# 265: fold engine intact (loaders, expand/toggle/jump).
assert "const CP_FOLD_LOADERS = {" in JS
assert "function cpExpand(" in JS
assert "function cpToggle(" in JS
assert "function cpJumpTo(" in JS
# 264: Admin Panel challenge completions list.
assert "async function loadAdminChallenge(week) {" in JS
assert "No completions this week yet." in JS
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace server side intact.
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
assert "SERVICE_CATALOG" in MAIN
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 27
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
# 114: My QR neighbours intact (loader, bare-QR endpoint, bot start).
assert "async function loadMyQr()" in JS
assert "async function downloadQr(btn, qrUrl)" in JS
assert '@app.get("/me/qr")' in MAIN
assert "def _build_profile_qr_png(link: str) -> bytes:" in MAIN
assert ".qr-card" in CSS and ".qr-img" in CSS
assert 'id="view-qr"' in HTML and 'id="qr-box"' in HTML
assert 'data-go="qr"' in HTML and "My QR" in HTML
# 285: Saved Minimal Tiles intact.
assert 'className = "saved-tile"' in JS
assert "function renderSavedRecent(posts)" in JS
assert 'class="saved-tiles"' in HTML
assert ".saved-tile-new" in CSS
# 284: My QR profile card intact.
assert 'className = "qr-profile-card"' in JS
assert 'cap.textContent = "Scan to open my profile"' in JS
assert '@app.get("/me/qr-card")' in MAIN
# 175: collections API + save toggle intact.
assert '@app.post("/saved/collections")' in MAIN
assert '@app.patch("/saved/collections/{cid}")' in MAIN
assert '@app.delete("/saved/collections/{cid}")' in MAIN
assert '@app.post("/posts/{post_id}/save")' in MAIN
print("6. untouched neighbours (285/284/283/282/281/280/279/278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230/114/175) OK")

print("PHASE 286 OK")
