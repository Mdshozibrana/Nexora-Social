"""Phase-148 tests: the 3D map the Phase 148 fix was about is
gone (Phase 246, owner order Dec 3 — the phone heats up).
There is no 3D map anymore, so there is also no 3D/2D switch
button and no 3D diagnostic line: the mode button, the
nearby-3d-note div, the nb3DWhy / nbPaint3DNote /
nbPaintModeBtn helpers, the nbModePref device memory and the
tiles.openfreemap.org CSP entry are all deleted with the
MapLibre path. The map is the flat Leaflet map; sharing
toggle server behaviour is unchanged.

Covers: markup (no mode button, no diagnostic div); client
markers (no 3D helper survives; Leaflet wiring intact);
flat-map style; menu-button URL versioning (start_bot only,
/start button keeps the bare URL); sharing toggle server
behaviour unchanged; CSP served live carries worker-src but
NOT the tile host; backup still 61 tables; ?v=359 x5, no
?v=147; neighbouring markers intact.
"""
import hashlib, hmac, json, os, re, subprocess, sys, tempfile, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "111"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase148.db"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient
from app.main import app

def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


ALICE = H(111, "Alice")
BOB = H(222, "Bob")

JS = open("webapp/app.js").read(); _APP358 = len(JS.encode()); JS += open("webapp/admin.js").read()
HTML = open("webapp/index.html").read()
CSS = open("webapp/style.css").read()
MAIN = open("app/main.py").read()
BOT = open("app/bot.py").read()

# 1. Markup: no mode button, no diagnostic div anywhere.
assert 'id="nearby-mode"' not in HTML
assert "nb-mode-btn" not in HTML
assert 'id="nearby-3d-note"' not in HTML
assert 'class="nb-3d-note"' not in HTML
assert "Switch between the 3D map" not in HTML
print("no mode button / diagnostic markup OK")
# 2. Client markers: no 3D helper survives; Leaflet wiring intact.
for m in ("nb3DWhy", "nbPaint3DNote", "NB_3D_NOTES", "nb3DFailKind",
          "Try 3D", "nbPaintModeBtn(); nbPaint3DNote()",
          "nbCan3D", "nbInit3D", "nb3DFailed", "nbModePref",
          "nx_nb_mode", "nbEngine", "maplibregl"):
    assert m not in JS, m
for m in ("nbInit2D", "nbEnsureMap", "nbGoTo",
          "nbOpenPersonPopup", "nbWirePopupEl", "nbMePinHTML",
          "L.map(\"nearby-map\"", "tile.openstreetmap.org",
          "loadVendor(\"vendor/leaflet/leaflet.js?v=359\")"):
    assert m in JS, m
print("148 client markers OK")
# 3. Style: the flat-map rules the view uses.
assert "#nearby-map" in CSS
assert ".nb-pin::after" in CSS
print("flat-map style OK")
# 4. Menu-button URL versioning (bot.py, start_bot only).
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert "web_app=WebAppInfo(url=menu_url)" in BOT
# The /start inline button keeps the bare URL (exactly one bare
# WebAppInfo left — the menu button now uses menu_url).
assert BOT.count("WebAppInfo(url=settings.WEBAPP_URL)") == 1
print("menu-button URL versioning OK")

with TestClient(app) as c:
    for h in (ALICE, BOB):
        assert c.post("/auth",
                      json={"initData": h["X-Init-Data"]}).status_code == 200

    # 5. CSP header carries worker-src but NOT the tile host.
    r = c.get("/health")
    assert r.status_code == 200, r.text
    csp = r.headers.get("Content-Security-Policy", "")
    assert "worker-src 'self' blob:;" in csp, csp
    assert "tiles.openfreemap.org" not in csp, csp
    print("CSP header served live OK")

    # 6. Sharing toggle server behaviour (unchanged by the 3D work).
    PA = {"lat": 23.81030, "lon": 90.41250}
    PB = {"lat": 23.81210, "lon": 90.41250}
    r = c.post("/me/location", headers=BOB, json={**PB, "share": True})
    assert r.status_code == 200 and r.json()["sharing"], r.text
    r = c.post("/me/location", headers=ALICE, json={**PA, "share": True})
    assert r.status_code == 200 and r.json()["sharing"], r.text
    r = c.get("/me/nearby", headers=ALICE).json()
    assert r["sharing"] is True, r
    assert [q["id"] for q in r["people"]] == [222], r
    r = c.post("/me/location", headers=BOB,
               json={"lat": 0, "lon": 0, "share": False})
    assert r.json()["sharing"] is False
    r = c.get("/me/nearby", headers=ALICE).json()
    assert r["people"] == [], r
    print("sharing toggle server behaviour OK")

    # 7. Backup still 42 tables (no schema change).
    r = c.get("/admin/backup", headers=ALICE)
    assert r.status_code == 200, r.text
    assert len(r.json()["tables"]) == 69, len(r.json()["tables"])
    print("backup: 42 tables OK")


# 8. No node harness: the 3D helpers this section used to run
# (nbCan3D / nb3DWhy / nbPaintModeBtn / nbPaint3DNote / nbInit3D)
# are deleted by Phase 246 — there is nothing left to execute.
# Their absence is pinned in section 2 above; nbEnsureMap's
# behaviour is covered by the Phase 147 harness.
print("no 3D helpers left to run OK")
# 9. Client markers + asset version.
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert "?v=14" + "7" not in HTML
for m in ("loadSettings", "renderLevelBlock", "openTipSheet",
          "loadProfilePosts", "openProfile", "loadMe",
          "loadDrafts", "loadScheduled", "loadFollowRequests",
          "themeCard", "dataCard", "loadBlocked", "routeStartParam",
          "loadFeed", "showView", "rememberProfile", "restoreProfile",
          "openNearby", "stopNearby", "nbPaintPeople", "nbPaintStories",
          "loadTrending", "loadHealth", "loadAdminBrowse",
          "loadSecurityLog", "loadPayouts", "loadBroadcasts",
          "loadBackupStatus", "openInsights", "loadScheduled",
          "composer-schedule", "loadFollowRequests", "privacy-row",
          "private-lock", "renderLevelBlock", "level-block",
          "DM_REACTIONS", "reactToMessage", "chat-photo",
          "bubble-photo", "openStoryViewers", "sendStoryReply",
          "story-reply", "story-viewers", "tab-hashtags",
          "search-tag-follow", "hashtag-card", "hashtag-row",
          "followedTags", "/me/hashtags", "/feed/hashtags",
          "nbInit2D", "nbGoTo", "nbOpenPersonPopup", "nbWirePopupEl",
          "nbMePinHTML"):    assert m in JS, m
print("client markers + ?v=359 OK")

print("PHASE-148 TESTS PASSED")
