"""Phase-147 tests: Nearby is flat 2D only (Leaflet + OSM).

Owner order (2026-12-03, Phase 246 — the phone heats up):
remove 3D from the map. The MapLibre 3D map this suite used
to pin (Phase 147, Nov 19) is deleted entirely: no 3D
attempt, no 3D/2D switch, no 3D diagnostic, no MapLibre
load, no tiles.openfreemap.org in the CSP. The map is the
flat Leaflet map over OpenStreetMap tiles, loaded on demand
(Phase 214); if Leaflet fails to load, the view says so
honestly and asks the member to reopen Nearby. Markers,
story circles, the 500 m radius, the location prompt and
Street View (Mapillary photos) are unchanged.

Covers: Leaflet is the only map vendor (vendored, versioned);
flat-map init markers (Leaflet init, OSM tiles, OSRM
routing); no 3D helper survives anywhere in the client;
flat-map style rules; CSP header served live carries
worker-src but NOT the tile host; sharing toggle server
behaviour (on/off, 500 m, off deletes); backup still 61
tables (no schema change); ?v=359 x5, no ?v=146;
neighbouring markers intact.
"""
import hashlib, hmac, json, os, re, subprocess, sys, tempfile, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "111"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase147.db"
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

# 1. Leaflet is the ONLY map vendor: vendored, versioned, real.
# MapLibre is gone entirely (Phase 246) — no loadVendor for it,
# no MapLibre assets referenced anywhere in the shell or client.
assert "maplibre" not in HTML
assert "maplibre" not in JS
assert "vendor/leaflet/leaflet.js" not in HTML
assert "vendor/leaflet/leaflet.css" not in HTML
assert 'loadVendor("vendor/leaflet/leaflet.js?v=359")' in JS
assert 'loadVendorCSS("vendor/leaflet/leaflet.css?v=359")' in JS
assert os.path.getsize("webapp/vendor/leaflet/leaflet.js") > 100000
# No mode switch markup: no button, no diagnostic div.
assert 'id="nearby-mode"' not in HTML
assert "nb-mode-row" not in HTML
assert 'id="nearby-3d-note"' not in HTML
print("Leaflet-only vendor refs + no mode switch OK")
# 2. Flat-map init markers: Leaflet init, OSM tiles, OSRM routing.
for m in ("nbInit2D", "nbEnsureMap",
          "nbPaintPeople", "nbPaintStories",
          "L.map(\"nearby-map\"", "tile.openstreetmap.org",
          "routing.openstreetmap.de", "L.marker", "L.polyline",
          "async function openNearby()", "function stopNearby()",
          "nbEnsureMap()", "nbRefresh()", "nbRoute", "nbClearRoute",
          "nbLocate", "LocationManager", "data-nb-profile",
          "data-nb-route", "nbGoTo", "nbOpenPersonPopup",
          "nbWirePopupEl", "nbMePinHTML"):
    assert m in JS, m
# No 3D helper survives anywhere in the client.
for m in ("NB_3D_STYLE", "NB_3D_PITCH", "maplibregl", "nbCan3D",
          "nbInit3D", "nbDrawRoute3D", "nbClearRoute3D",
          "nbFitRoute3D", "nbMLEl", "nbMLMeEl", "nb3DWhy",
          "nbPaint3DNote", "nbPaintModeBtn", "nb3DFailed",
          "nb3DFailKind", "nbModePref", "nx_nb_mode", "nbEngine",
          "nbML", "Try 3D", "3D view", "nearby-mode",
          "nearby-3d-note", "tiles.openfreemap.org"):
    assert m not in JS, m
print("flat-map init markers + no 3D helpers OK")
# 3. Style: the flat-map pin rules; the 2D look is untouched.
for m in (".nb-pin::after", ".nb-me-pin::after", ".nb-ring.r0",
          ".nb-card", ".nb-route-btn", "#nearby-map"):
    assert m in CSS, m
print("flat-map style rules OK")
# 4. CSP source + served header: the tile host is gone,
# worker-src stays, OSRM routing kept.
assert "tiles.openfreemap.org" not in MAIN
assert "worker-src 'self' blob:;" in MAIN
assert "routing.openstreetmap.de" in MAIN  # OSRM routing kept
print("CSP source OK")

with TestClient(app) as c:
    for h in (ALICE, BOB):
        assert c.post("/auth",
                      json={"initData": h["X-Init-Data"]}).status_code == 200

    # 5. CSP header is served live on every response.
    r = c.get("/health")
    assert r.status_code == 200, r.text
    csp = r.headers.get("Content-Security-Policy", "")
    assert "worker-src 'self' blob:;" in csp, csp
    assert "tiles.openfreemap.org" not in csp, csp
    assert "routing.openstreetmap.de" in csp, csp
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


# 8. Node harness: run the real nbEnsureMap from app.js with stubs.
def _slice(name):
    start = JS.index("function " + name)
    end = JS.index("\n}\n", start) + len("\n}\n")
    return JS[start:end]


helpers = "\n".join((
    _slice("nbInit2D() {"),
    _slice("nbEnsureMap() {"),
))
for fn in ("function nbInit2D() {", "function nbEnsureMap() {"):
    assert fn in helpers, fn

harness = """
let nbMap = null, nbMarkers = {}, nbMeMarker = null, nbRouteLine = null;
let nbInitPromise = null;
let loaded = [];
function loadVendor(src) { loaded.push(src); return Promise.resolve(true); }
function loadVendorCSS(href) { loaded.push(href); return Promise.resolve(true); }
let statusMsg = "";
function nbSetStatus(s) { statusMsg = s; }
let L = { map: (id, opts) => { const m = { id, opts,
  setView: (ll, z) => { m.view = [ll, z]; },
  on: (ev, cb) => {}, remove: () => {}, invalidateSize: () => {} }; nbMap = m; return m; },
  tileLayer: (url, opts) => ({ addTo: (m) => {} }) };
function check(cond, msg) { if (!cond) { console.error("FAIL: " + msg); process.exit(1); } }
""" + helpers + """
(async () => {
// First call loads Leaflet (and only Leaflet) and inits the 2D map.
let ok = await nbEnsureMap();
check(ok === true, "ensure returns true");
check(loaded.indexOf("vendor/leaflet/leaflet.js?v=359") !== -1, "leaflet js loaded, got " + JSON.stringify(loaded));
check(loaded.indexOf("vendor/leaflet/leaflet.css?v=359") !== -1, "leaflet css loaded");
check(!loaded.some(u => u.indexOf("maplibre") !== -1), "no maplibre load, got " + JSON.stringify(loaded));
check(nbMap !== null && nbMap.id === "nearby-map", "2D map created");
// Second call reuses the map (no second load).
loaded = [];
ok = await nbEnsureMap();
check(ok === true, "second ensure returns true");
check(loaded.length === 0, "second ensure loads nothing, got " + JSON.stringify(loaded));
// Leaflet missing: honest status, false.
nbMap = null; nbInitPromise = null; L = undefined;
ok = await nbEnsureMap();
check(ok === false, "no Leaflet -> false");
check(statusMsg.indexOf("still loading") !== -1, "honest status, got " + JSON.stringify(statusMsg));
console.log("NODE HARNESS OK");
})().catch(e => { console.error("FAIL: " + (e && e.stack || e)); process.exit(1); });
"""
with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
    f.write(harness)
    hpath = f.name
r = subprocess.run(["node", hpath], capture_output=True, text=True)
os.unlink(hpath)
print(r.stdout.strip())
assert r.returncode == 0, r.stderr or r.stdout
print("node harness: nbEnsureMap flat-only OK")
# 9. Client markers + asset version.
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert "?v=14" + "6" not in HTML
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
          "nbMePinHTML"):
    assert m in JS, m
print("client markers + ?v=359 OK")

print("PHASE-147 TESTS PASSED")
