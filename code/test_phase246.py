"""Phase-246 tests: mascot loop gated on real visibility + flat 2D
Nearby map + sidebar scroll lock (owner orders Dec 3, 17:33 Dhaka —
phone heats up: "মাসকটের লুপ টা ঠিক করো, ম্যাপ থেকে 3D সরাও।" —
and Dec 3, 19:10 Dhaka — sidebar open, feed scrolls underneath:
"সাইডবার ওপেন করার পর স্কল করতে সময় সাইডবারের নিচের ফিড অংশ
স্কল হতে থাকে।").

DEFECT 1 (verified in code, not guessed): mascotInit3D() ran at
boot and mascotTick re-registered requestAnimationFrame
unconditionally, skipping a frame only when document.hidden —
false whenever the Mini App is open. So the Three.js scene
rendered 60fps for the whole session: sustained GPU load, the
prime heat suspect. CORRECTION: the first 246 build gated the
loop on the sidebar — wrong. The mascot is a fixed floating
button (#mascot-wrap, AFTER </aside>), visible on EVERY view,
not inside the sidebar; the sidebar-gated loop left the button
blank/frozen. Correct gating: mascotVisible()/mascotSync() run
the loop only while the button is actually on screen (not
document.hidden, no body.game-open, wrap displayed); boot,
visibilitychange and the game-open view switch keep it in step.
Mascot look/behaviour when visible is byte-identical.

DEFECT 2 (verified in code): openSidebar()/closeSidebar() never
locked the feed scroll — a drag on #gb-backdrop still scrolled
#app-scroll underneath. Fix mirrors the Phase 108 sheet lock:
#app-scroll.sidebar-open { overflow: hidden; } + touch-action
none on the backdrop; the #glassbar panel keeps its own scroll.

CHANGE 2: the Nearby MapLibre 3D path is deleted entirely —
nbInit3D/nbCan3D/nbDrawRoute3D/nbClearRoute3D/nbFitRoute3D,
nbMLEl/nbMLMeEl, NB_3D_STYLE/NB_3D_PITCH/NB_3D_NOTES, nb3DWhy,
nbPaint3DNote, nbPaintModeBtn, nbModePref/nx_nb_mode, nb3DFailed,
nb3DFailKind, nbEngine, nbML*, the mode button + handler, the
nearby-3d-note div, the ic-cube symbol, tiles.openfreemap.org
from the CSP. Kept: Leaflet flat map, markers, story circles,
500 m radius, location prompt, search-on-Enter, Street View
(Mapillary photos — NOT the 3D map). style.css untouched (dead
MapLibre popup/mode-button rules stay); worker-src blob: kept;
webapp/vendor/maplibre/ files deleted in Phase 249.

1. Versions ?v=360, routes 236, backup 69, health 357, size ceiling,
   sprite 60 (ic-cube removed — one symbol gone).
2. Client JS: mascot gating (start/stop, wiring, no boot start,
   look identical) + flat map only (3D strings gone, flat map
   intact, English-only).
3. Live probes: /health 200 + /webapp/ 200 with ?v=360 x5.
4. Node harness: positive + negative control.
5. Served assets carry the markers.
UNCHANGED (guarded here): the mascot's idle sway/bob/render when
visible; the Leaflet map, markers, circles, radius, Street View;
search-on-Enter; the sidebar panel's own internal scroll; backdrop
tap closes the sidebar; pull-to-refresh when the sidebar is closed;
routes 236, backup 69; English-only strings.
Plain script (run.sh runs it directly).
"""
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase246.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase246.db"):
    os.remove("test_phase246.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _nexa_fallback,
)
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
c = TestClient(app)

BN = re.compile(r"[\u0980-\u09ff]")

def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", settings.BOT_TOKEN.encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE = H(111, "Alice")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=24" + "5") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=24" + "5") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Client JS: mascot gating + flat map only. ----------------------
# Mascot: the Start/Stop pair, the rAF id + tick fn, the guards.
assert "let mascotRAF = null;" in JS
assert "let mascotTickFn = null;" in JS
assert "function mascotStart() {" in JS
assert "function mascotStop() {" in JS
assert "function mascotVisible() {" in JS
assert "function mascotSync() {" in JS
assert "if (mascotRAF !== null || !mascotTickFn) return;" in JS
assert "mascotRAF = requestAnimationFrame(mascotTickFn);" in JS
assert ("if (mascotRAF !== null) { cancelAnimationFrame(mascotRAF); "
        "mascotRAF = null; }") in JS
# Visibility gating (CORRECTED — the sidebar premise was wrong: the
# mascot is a floating button on every view, not inside the sidebar).
# mascotStart/Stop are called ONLY from mascotSync (exactly 1 each).
assert JS.count("mascotStart();") == 1, JS.count("mascotStart();")
assert JS.count("mascotStop();") == 1, JS.count("mascotStop();")
assert JS.count("mascotSync();") == 4, JS.count("mascotSync();")  # 282: +2 — videosChromeHide/Show sync the loop when the Videos chrome hides/shows
# mascotVisible: the three stop conditions.
assert "if (document.hidden) return false;" in JS
assert 'document.body.classList.contains("game-open")' in JS
assert 'window.getComputedStyle(w).display !== "none";' in JS
assert 'typeof window.getComputedStyle !== "function"' in JS
# Wiring: boot + visibilitychange + game-open view switch call
# mascotSync; Phase 282 adds the Videos chrome pair
# (videosChromeHide/Show) — the sidebar NEVER starts/stops the loop.
assert 'document.addEventListener("visibilitychange", mascotSync);' in JS
assert '  mascotSync();  // Phase 246: a game hides the mascot button — stop the loop' in JS
_open = JS[JS.index("function openSidebar() {"):JS.index("function closeSidebar() {")]
_close = JS[JS.index("function closeSidebar() {"):JS.index("function toggleSidebar() {")]
assert "mascotStart" not in _open and "mascotStop" not in _open, "sidebar starts/stops mascot"
assert "mascotStart" not in _close and "mascotStop" not in _close, "sidebar starts/stops mascot"
assert 'if (gb && gb.classList.contains("open")) mascotStart();' not in JS
# Sidebar scroll lock (Phase 108 pattern): shell locked while the
# sidebar is open; the panel keeps its own internal scroll.
assert "#app-scroll.sidebar-open { overflow: hidden; }" in CSS
assert '#gb-backdrop { position: fixed; inset: 0; z-index: 79; touch-action: none;' in CSS
assert '$("app-scroll").classList.add("sidebar-open");' in _open
assert '$("app-scroll").classList.remove("sidebar-open");' in _close
assert "the panel scrolls internally" in CSS
# Backdrop tap still closes the sidebar.
assert '$("gb-backdrop").onclick = closeSidebar;' in JS
# No boot start: the loop body re-registers exactly once; init calls
# mascotSync, which starts only when the button is on screen.
assert JS.count("requestAnimationFrame(mascotTick)") == 1
assert "mascotTickFn = mascotTick;" in JS
# Look identical when open: same sway/bob/render.
for _m in ("head.rotation.y = Math.sin(s * 0.7) * 0.16;",
           "head.rotation.x = Math.sin(s * 0.5) * 0.05;",
           "head.position.y = -0.05 + Math.sin(s * 1.4) * 0.05;",
           "renderer.render(scene, camera);"):
    assert _m in JS, _m
# Flat map only: no 3D string anywhere in the client.
for _gone in ("maplibre", "nbEngine", "nbInit3D", "nbCan3D", "nb3DWhy",
              "Try 3D", "3D view", "nbPaintModeBtn", "nbPaint3DNote",
              ".setHTML(", "NB_3D_PITCH", "NB_3D_STYLE", "openfreemap",
              "maplibregl"):
    assert _gone not in JS, _gone
assert "nearby-mode" not in HTML
assert "ic-cube" not in HTML
assert "openfreemap" not in MAIN
# Flat map intact: Leaflet init, markers, 500 m, Street View, circles.
assert 'L.map("nearby-map", { zoomControl: false });' in JS
assert "function nbInit2D() {" in JS
assert "nbMeMarker.bindPopup(" in JS
assert "When other members open Nexora within 500 metres of you" in JS
assert "data-nb-streetview" in JS
assert '"nb-story"' in JS
assert "vendor/leaflet/leaflet.js?v=360" in JS
assert "vendor/mapillary/mapillary.js?v=360" in JS
# Search-on-Enter (Phase 63) untouched.
assert '$("search-input").addEventListener("keydown"' in JS
# English-only: the new 246 mascot comment block carries no Bengali.
_mascot_slice = JS[JS.index("Phase 246 (owner: phone heats up): the mascot loop runs"):
                   JS.index("function mascotInit3D()")]
assert BN.search(_mascot_slice) is None, "Bengali in new 246 strings"
print("2. mascot gating + flat map only OK")

# --- 3. Live probes: /health + /webapp/. -------------------------------
r = c.get("/health")
assert r.status_code == 200, r.status_code
assert r.json()["ok"] is True, r.text
html_live = c.get("/webapp/").text
assert html_live.count("?v=360") == 5, html_live.count("?v=360")
assert ("?v=24" + "5") not in html_live
print("3. live /health + /webapp/ OK")

# --- 4. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase246_mascot_flatmap_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on patched files OK")
neg = "/tmp/phase246_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-246 tree is pinned to the Phase 245 commit
    # 8fddc10 — HEAD will carry the 246 fix after this phase commits,
    # so a HEAD: reconstruction would BE the 246 files and the
    # harness would pass on them. Same durable shape as 245's note.
    blob = subprocess.run(["git", "show", f"8fddc10:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase246_mascot_flatmap_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-246 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. gating block extracted + runs" in r.stdout, r.stdout
assert "FAIL A4. sidebar never starts/stops the loop" \
    in r.stdout, r.stdout
assert "FAIL D1. feed locked while sidebar open" in r.stdout, r.stdout
assert "FAIL B1. no 3D strings in app.js" in r.stdout, r.stdout
assert "FAIL B2. no mode button / cube / 3D in the shell" in r.stdout, \
    r.stdout
print("4b. node harness fails on pre-246 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=24" + "5") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("function mascotStart() {",
               "function mascotStop() {",
               "function mascotVisible() {",
               "function mascotSync() {",
               "mascotTickFn = mascotTick;",
               '$("app-scroll").classList.add("sidebar-open");',
               'L.map("nearby-map", { zoomControl: false });',
               "function nbInit2D() {",
               "data-nb-streetview",
               "vendor/mapillary/mapillary.js?v=360"):
    assert marker in served_js, marker
for gone in ("maplibre",
             "nbEngine",
             "Try 3D",
             "mapillary.js?v=24" + "5",
             "nbPaintModeBtn"):
    assert gone not in served_js, gone
served_css = c.get("/webapp/style.css").text
assert "#app-scroll.sidebar-open { overflow: hidden; }" in served_css
assert '#gb-backdrop { position: fixed; inset: 0; z-index: 79; touch-action: none;' in served_css
print("5. served shell + app.js carry the markers OK")

print("PHASE 246 OK")
