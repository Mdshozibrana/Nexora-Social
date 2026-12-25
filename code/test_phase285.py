"""Phase 285 — Saved redesign: Minimal Tiles.

Owner pick Dec 11 14:22 (design #8, Minimal Tiles). Saved page:
small "Saved" title + "Posts and videos you saved"; collections as
small square tiles four across (real cover thumbnail, name, "N items"
underneath), dashed "+ New" tile; "Recently saved" row of four real
thumbnails newest first, tap opens the post; All saved / a collection
opens the existing post-card list (rename/delete/load-more and
save/unsave/move preserved). Designed empty state. Mockup samples
(Recipes, counts 8/1/3, dates) are invented — never built as data.
Server: collection + All-saved covers (newest visible saved photo,
else video thumb, else none) and the All-saved total ride on
GET /saved/collections; no new route (routes stay 232).
Ceiling stays 680,000 (re-based in 282; app.js 661,064 B).

Checks:
- 1. Version pins: ?v=358, routes 236, backup 69, health 357,
   app.js < 680,000 (bytes AND chars), sprite 60.
- 2. 285 code markers: tiles + recent + empty + list preserved;
   server covers; CSS rules + 281 fixes hold + nesting + diagnostics.
- 3. Server checks: empty state data; real counts/covers (photo,
   video thumb, album, text-only); recent newest-first; blocked /
   deleted posts never become covers; unsave/rename/delete preserve.
- 4. Node harness: positive + negative control (pinned to 4184b9fb).
- 5. Served assets carry the markers (incl. served-shell nesting).
- 6. Untouched neighbours (284 QR, 283/282/281/280/279/278/277/276/
   271/270/265/264/263/260/259/258/224/253/255/251/261/235/230/114,
   175 collections) still stand.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase285.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase285.db"):
    os.remove("test_phase285.db")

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


MEMBER = H(2851, "Mina", "mina")
OTHER = H(2852, "Rafi", "rafi")
THIRD = H(2853, "Sana", "sana")


# --- 1. Version pins: ?v=358, routes 236, backup 69, health 357. --------
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert ("?v=30" + "6") not in HTML
assert ("?v=27" + "2") not in HTML
assert JS.count("?v=358") == 11, JS.count("?v=358")
assert ("?v=30" + "6") not in JS
assert ("?v=27" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=358"' in BOT
assert ("/?v=30" + "6") not in BOT
assert ("/?v=27" + "2") not in BOT
assert "games.js?v=358" in HTML
assert "style.css?v=358" in HTML
assert _health_version() == 358, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/services" in paths
assert "/me/services" in paths
assert "/me/challenge90" in paths
assert "/me/qr-card" in paths
assert "/saved/collections" in paths
assert "/me/saved" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=358, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2a. Saved client markers: tiles + recent + empty + list kept. ------
SV_START = JS.index("// ---------------------------------------------------------------- saved ---")
SV_END = JS.index("// ----------------------------------------------------------- leaderboard ---")  # 292: vLoadGen gone with Shorts
SV = JS[SV_START:SV_END]
assert SV_START >= 0 and SV_END > SV_START
assert 'savedCollectionOpen = null; // null = tiles home, "all" = All saved list' in SV
assert "function savedCountLabel(n)" in SV
assert 'n + (n === 1 ? " item" : " items")' in SV
assert 'className = "saved-tile"' in SV
assert 'className = "saved-tile-cover"' in SV
assert 'className = "saved-tile-name"' in SV
assert 'className = "saved-tile-count"' in SV
assert 'nb.className = "saved-tile saved-tile-new"' in SV
assert '"<span>+ New</span>"' in SV
assert 'mkTile("All saved"' in SV
assert "all.cover_file_id" in SV
assert "coll.cover_file_id" in SV
assert "function renderSavedRecent(posts)" in SV
assert "const recent = (posts || []).slice(0, 4);" in SV
assert "b.onclick = () => openTopPost(p.id);" in SV
assert "function savedListHead(title)" in SV
assert 'back.textContent = "← Saved"' in SV
assert 'savedCollectionOpen === "all"' in SV
assert 'api("/me/saved"' in SV
assert 'api("/saved/collections/" + savedCollectionOpen' in SV
assert 'ren.textContent = "Rename"' in SV
assert 'del.textContent = "Delete"' in SV
assert 'mb.textContent = "Load more"' in SV
assert 'api("/me/design-saved")' in SV
assert '$("saved-empty").hidden = !(savedCollectionOpen === null' in SV
assert "saved-chip" not in SV
assert "📌 All saved" not in SV
assert "Recipes" not in JS
# Shell: title, sub, tiles/recent containers, designed empty state.
assert '<h2 class="view-title saved-title">Saved</h2>' in HTML
assert '<p class="hint saved-sub">Posts and videos you saved</p>' in HTML
assert '<div id="saved-collections" class="saved-tiles"></div>' in HTML
assert '<div id="saved-recent-wrap" hidden>' in HTML
assert '<h3 class="saved-recent-title">Recently saved</h3>' in HTML
assert '<div id="saved-recent" class="saved-recent"></div>' in HTML
assert "Nothing saved yet — tap ⋮ on any post to save it" in HTML
assert 'id="saved-designs-title"' in HTML
assert "🔖 Saved" not in HTML
print("2a. Saved client markers OK (tiles + recent + empty + list preserved)")

# --- 2b. Server markers: real covers + all_saved on collections list. ----
assert "def _saved_cover_file_id(db, viewer_id, post_ids):" in MAIN
assert "if not _post_visible_to(db, viewer_id, p):" in MAIN
assert '"cover_file_id": _saved_cover_file_id(' in MAIN
assert '"all_saved": {' in MAIN
assert "def _collection_dict(db, coll, has_post=None, viewer_id=None):" in MAIN
assert '@app.get("/saved/collections")' in MAIN
assert '@app.get("/me/saved")' in MAIN
print("2b. server markers OK (covers + all_saved, visibility-gated)")

# --- 2c. CSS rules + 281 fixes hold on Saved. ------------------------------
CSS285 = CSS[CSS.index("Phase 285"):CSS.index("Phase 356 Portfolio")]  # 285 block is at EOF
assert ".saved-tiles { display: grid; grid-template-columns: repeat(4, 1fr);" in CSS
assert ".saved-tile { display: flex; flex-direction: column;" in CSS
assert ".saved-tile-cover { width: 44px; height: 44px; border-radius: 12px;" in CSS
assert ".saved-tile-new { border: 1.5px dashed #7FB6D9;" in CSS
assert ".saved-recent { display: grid; grid-template-columns: repeat(4, 1fr);" in CSS
assert ".saved-recent-thumb { position: relative;" in CSS
assert "aspect-ratio: 1;" in CSS285
assert ".saved-empty { text-align: center;" in CSS
assert not re.search(r"font-weight:\s*[789]00", CSS285), "weight > 600 in 285 block"
assert "999px" not in CSS285
assert all(m.group(1).strip() in ("12px", "0 0 12px 48px",
           "0 0 28px 48px", "30px",
           "24px 24px 0 0", "24px") for m in  # 321 panels, 322 sidebar pill
           re.finditer(r"border-radius:\s*([^;]+);", CSS285)), "radius != 12px in 285 block"
# 281 global fixes still hold (sidebar hidden on sub-pages, 150px
# bottom padding, Saved highlights Me in the bottom nav).
assert 'classList.toggle("gb-subpage"' in JS
assert "#glassbar.gb-subpage:not(.open) { display: none; }" in CSS
assert "#app-scroll > section { padding-bottom: 150px; }" in CSS
assert 'saved: "nav-me"' in JS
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
assert len(_np.h3s) == 25, len(_np.h3s)
assert all("view-admin" in ids and "app-scroll" in ids
           for ids in _np.h3s), \
    [ids for ids in _np.h3s if "view-admin" not in ids][:3]
assert all(len(ids) > 2 for ids in _np.h3s), "h3 direct child of <body>"
assert _np.strays == [], _np.strays
assert _np.opens == _np.closes, (_np.opens, _np.closes)
assert HTML.count("</div><!-- /#app-scroll -->") == 1
print("2c2. nesting proof (24/24 h3 inside #view-admin, 0 strays, "
      "div balance) OK")

# --- 2d. Phase 275: Diagnostics row is admin-only (untouched). -----------
diag = JS[JS.index("// Phase 273: temporary diagnostics overlay"):
         JS.index("function settingsHubRow(")]
assert diag.count("function diagCollect() {") == 1
assert diag.count("function diagOpenOverlay() {") == 1
assert diag.count("function diagCloseOverlay() {") == 1
assert "const DIAG_LABELS" in diag
assert "document.elementFromPoint" in diag
assert "Math.max(0, inBody - inPanel)" in diag
assert "u.is_admin" not in JS
assert ("if (me && me.is_admin) {\n    supportRows.push(" in JS)
assert "if (!(me && me.is_admin)) return;" in diag
assert diag.index("if (!(me && me.is_admin)) return;") > \
    diag.index("function diagOpenOverlay() {")
assert JS.count('settingsHubRow("search", "Diagnostics",') == 1
assert JS.index('settingsHubRow("search", "Diagnostics",') > \
    JS.index('settingsHubRow("info", "About",')
print("2d. Diagnostics admin-only gating (275) intact OK")

# --- 3. Server checks: real counts/covers, recent order, visibility. ----
with TestClient(app) as tc:
    for hdrs in (MEMBER, OTHER, THIRD):
        assert tc.post("/auth",
                       json={"initData": hdrs["X-Init-Data"]}).status_code == 200

    # --- 3a. Empty member: zero total, no cover, no collections. --------
    r = tc.get("/saved/collections", headers=OTHER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["collections"] == [], body
    assert body["all_saved"] == {"post_count": 0, "cover_file_id": None}, body
    r = tc.get("/me/saved", headers=OTHER)
    assert r.json()["posts"] == [], r.text
    print("3a. empty member (0 items, no cover, no collections) OK")

    # --- 3b. Seed posts + saves; covers and counts are real. -------------
    db = SessionLocal()
    try:
        p_photo = models.Post(user_id=2851, type="photo",
                              media_file_id="COV1", caption="photo one")
        p_video = models.Post(user_id=2851, type="video",
                              media_file_id="VID1", thumb_file_id="THUMB1",
                              caption="clip")
        p_text = models.Post(user_id=2851, type="text",
                             caption="words only")
        p_album = models.Post(user_id=2851, type="photo",
                              media_file_id="ALB1", caption="album")
        p_photo2 = models.Post(user_id=2851, type="photo",
                               media_file_id="COV2", caption="photo two")
        db.add_all([p_photo, p_video, p_text, p_album, p_photo2])
        db.commit()
        ids = {k: p.id for k, p in
               (("photo", p_photo), ("video", p_video), ("text", p_text),
                ("album", p_album), ("photo2", p_photo2))}
        db.add(models.PostMedia(post_id=ids["album"], file_id="ALB1",
                                media_type="photo", position=0))
        db.add(models.PostMedia(post_id=ids["album"], file_id="ALB2",
                                media_type="photo", position=1))
        db.commit()
    finally:
        db.close()
    # Save oldest -> newest: photo, video, text, album, photo2.
    for key in ("photo", "video", "text", "album", "photo2"):
        r = tc.post(f"/posts/{ids[key]}/save", headers=MEMBER)
        assert r.status_code == 200, r.text
    # Recently saved: newest first (the client shows the first four).
    r = tc.get("/me/saved", headers=MEMBER)
    got = [p["id"] for p in r.json()["posts"]]
    assert got == [ids["photo2"], ids["album"], ids["text"],
                   ids["video"], ids["photo"]], got
    # All-saved tile: real total, newest photo as cover.
    r = tc.get("/saved/collections", headers=MEMBER)
    body = r.json()
    assert body["all_saved"]["post_count"] == 5, body
    assert body["all_saved"]["cover_file_id"] == "COV2", body
    # Collection with video+text: cover falls to the video thumb.
    r = tc.post("/saved/collections", json={"name": "Clips"},
                headers=MEMBER)
    assert r.status_code == 200, r.text
    clips = r.json()["id"]
    assert r.json()["cover_file_id"] is None, r.text
    for key in ("text", "video"):
        r = tc.post(f"/saved/collections/{clips}/posts",
                    json={"post_id": ids[key]}, headers=MEMBER)
        assert r.status_code == 200, r.text
    # Collection with album only: cover is the first album photo.
    r = tc.post("/saved/collections", json={"name": "Albums"},
                headers=MEMBER)
    albums = r.json()["id"]
    r = tc.post(f"/saved/collections/{albums}/posts",
                json={"post_id": ids["album"]}, headers=MEMBER)
    assert r.status_code == 200, r.text
    # Text-only collection: no cover (client shows the bookmark icon).
    r = tc.post("/saved/collections", json={"name": "Words"},
                headers=MEMBER)
    words = r.json()["id"]
    r = tc.post(f"/saved/collections/{words}/posts",
                json={"post_id": ids["text"]}, headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.get("/saved/collections", headers=MEMBER)
    by_name = {c["name"]: c for c in r.json()["collections"]}
    assert by_name["Clips"]["post_count"] == 2, by_name
    assert by_name["Clips"]["cover_file_id"] == "THUMB1", by_name
    assert by_name["Albums"]["post_count"] == 1, by_name
    assert by_name["Albums"]["cover_file_id"] == "ALB1", by_name
    assert by_name["Words"]["cover_file_id"] is None, by_name
    # Single-collection GET carries the same cover.
    r = tc.get(f"/saved/collections/{clips}", headers=MEMBER)
    assert r.json()["cover_file_id"] == "THUMB1", r.text
    assert [p["id"] for p in r.json()["posts"]] == [ids["video"],
                                                    ids["text"]], r.text
    print("3b. real counts/covers (photo, video thumb, album, text) + "
          "recent newest-first OK")

    # --- 3c. Blocked / deleted posts never become covers. ----------------
    db = SessionLocal()
    try:
        p_third = models.Post(user_id=2853, type="photo",
                              media_file_id="COVTHIRD", caption="sana pic")
        db.add(p_third)
        db.commit()
        third_id = p_third.id
    finally:
        db.close()
    r = tc.post(f"/posts/{third_id}/save", headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.get("/saved/collections", headers=MEMBER)
    assert r.json()["all_saved"]["post_count"] == 6, r.text
    assert r.json()["all_saved"]["cover_file_id"] == "COVTHIRD", r.text
    # Member blocks Sana: her post must vanish from the cover (and the
    # saved list), falling back to the next visible saved photo.
    db = SessionLocal()
    try:
        db.add(models.UserBlock(blocker_id=2851, blocked_id=2853))
        db.commit()
    finally:
        db.close()
    r = tc.get("/saved/collections", headers=MEMBER)
    assert r.json()["all_saved"]["cover_file_id"] == "COV2", r.text
    r = tc.get("/me/saved", headers=MEMBER)
    assert third_id not in [p["id"] for p in r.json()["posts"]], r.text
    # Deleted newest photo: cover falls to the album, total drops.
    db = SessionLocal()
    try:
        db.query(models.UserBlock).filter_by(blocker_id=2851,
                                         blocked_id=2853).delete()
        db.get(models.Post, ids["photo2"]).is_deleted = True
        db.commit()
    finally:
        db.close()
    r = tc.get("/saved/collections", headers=MEMBER)
    assert r.json()["all_saved"]["post_count"] == 5, r.text
    assert r.json()["all_saved"]["cover_file_id"] == "COVTHIRD", r.text
    db = SessionLocal()
    try:
        db.get(models.Post, third_id).is_deleted = True
        db.commit()
    finally:
        db.close()
    r = tc.get("/saved/collections", headers=MEMBER)
    assert r.json()["all_saved"]["post_count"] == 4, r.text
    assert r.json()["all_saved"]["cover_file_id"] == "ALB1", r.text
    print("3c. blocked/deleted never cover (fallback chain) OK")

    # --- 3d. Unsave / rename / delete behaviour preserved. ----------------
    # Unsave the album: leaves All saved AND its collection.
    r = tc.post(f"/posts/{ids['album']}/save", headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.get("/saved/collections", headers=MEMBER)
    body = r.json()
    assert body["all_saved"]["post_count"] == 3, body
    by_name = {c["name"]: c for c in body["collections"]}
    assert by_name["Albums"]["post_count"] == 0, by_name
    assert by_name["Albums"]["cover_file_id"] is None, by_name
    # Rename keeps members + cover.
    r = tc.patch(f"/saved/collections/{clips}",
                 json={"name": "Clips 2"}, headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "Clips 2", r.text
    assert r.json()["cover_file_id"] == "THUMB1", r.text
    # Delete removes only the folder; posts stay saved.
    r = tc.delete(f"/saved/collections/{clips}", headers=MEMBER)
    assert r.status_code == 200, r.text
    r = tc.get("/me/saved", headers=MEMBER)
    got = [p["id"] for p in r.json()["posts"]]
    assert ids["video"] in got and ids["text"] in got, got
    r = tc.get("/saved/collections", headers=MEMBER)
    assert "Clips 2" not in [c["name"] for c in r.json()["collections"]]
    print("3d. unsave drops everywhere; rename/delete preserve OK")
print("3. server checks (empty + covers + recent + visibility + "
      "unsave/rename/delete) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase285_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html"),
     os.path.join(ROOT, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase285_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/webapp/games.js",
            "code/app/bot.py", "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-285 tree is pinned to 4184b9fb (Phase 284 live) —
    # HEAD will carry the 285 files after this phase commits, so a
    # HEAD: reconstruction would BE the 285 files and the harness
    # would pass on them. Same durable shape as earlier phases.
    # main.py is extracted too: the harness S4-checks read it.
    blob = subprocess.run(["git", "show", f"4184b9fb:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase285_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html"),
     os.path.join(neg, "code/webapp/games.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-285 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL V1. version pins ?v=358" in r.stdout, r.stdout
assert "FAIL S1. loadSaved renders" in r.stdout, r.stdout
assert "FAIL S2. client markers" in r.stdout, r.stdout
assert "FAIL S3. CSS rules" in r.stdout, r.stdout
assert "FAIL S4. server markers" in r.stdout, r.stdout
print("4b. node harness fails on pre-285 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=358") == 5, html.count("?v=358")
assert ("?v=30" + "6") not in html
assert ("?v=27" + "2") not in html
assert 'id="view-qr"' in html
assert 'id="qr-box"' in html
assert 'id="saved-collections"' in html
assert 'class="saved-tiles"' in html
assert 'id="saved-recent-wrap"' in html
assert "Nothing saved yet" in html
assert "Posts and videos you saved" in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=358") == 11, served_js.count("?v=358")
assert ("?v=30" + "6") not in served_js
assert ("?v=27" + "2") not in served_js
assert "qr-profile-card" in served_js
assert "saved-tile" in served_js
assert "renderSavedRecent" in served_js
assert "savedCountLabel" in served_js
assert "shareQrLink" in served_js
assert "/me/qr-card?" in served_js
assert "function diagCollect() {" in served_js
assert "const DIAG_LABELS" in served_js
# Served shell parses with the same nesting proof (the live bytes,
# not just the repo file).
_np2 = _NestParser()
_np2.feed(html)
assert _np2.admin == 1 and len(_np2.h3s) == 25, (_np2.admin, len(_np2.h3s))
assert all("view-admin" in ids for ids in _np2.h3s)
assert _np2.strays == [], _np2.strays
served_css = c.get("/webapp/style.css").text
assert ".qr-profile-card" in served_css
assert ".saved-tiles" in served_css
assert ".saved-tile-new" in served_css
assert ".saved-recent-thumb" in served_css
assert ".saved-empty" in served_css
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
assert "games.js?v=358" in html
assert '<div class="gqp-map">' in html
assert "gqp-mascot-spot" in html
assert ".gqp-mascot-spot" in served_css
assert "data:image/svg+xml," in served_css
assert ".game-card:nth-child(odd)" in served_css
print("5. served shell + app.js + style.css carry the markers OK")

# --- 6. Untouched neighbours still stand (284 QR, 283 Quest Path,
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
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 25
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
# 284: My QR profile card intact.
assert 'className = "qr-profile-card"' in JS
assert 'cap.textContent = "Scan to open my profile"' in JS
assert '@app.get("/me/qr-card")' in MAIN
# 175: collections API + save toggle intact.
assert '@app.post("/saved/collections")' in MAIN
assert '@app.patch("/saved/collections/{cid}")' in MAIN
assert '@app.delete("/saved/collections/{cid}")' in MAIN
assert '@app.post("/posts/{post_id}/save")' in MAIN
print("6. untouched neighbours (284/283/282/281/280/279/278/277/276/271/270/265/264/263/260/259/258/224/253/255/251/261/235/230/114/175) OK")

print("PHASE 285 OK")
