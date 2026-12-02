"""Phase 214 tests: make the bot smooth and fast (performance only).

Owner order (Nov 29, 12:52 Dhaka): "bot kivabe ki korle smooth ar
druto response o loading druto kora jay. Koro."

Measured before the fix (warm service; curl from the sandbox, so
absolute TTFB includes the egress proxy + Render free tier):
- /health TTFB 0.46-0.78s for a trivial dict return — infra noise,
  not app code. Nothing to fix there.
- gzip ALREADY live since Phase 38: app.js 516,440 B -> 135,886 B.
- BUT every boot synchronously downloaded + parsed six scripts
  (~3.29 MB raw, ~846 KB gzip): app.js, games.js, three.min.js,
  maplibre 803 KB, mapillary 1,092 KB, leaflet 148 KB — the map
  libraries are used only when the member opens Nearby / Street
  View. And every feed photo / avatar / chat photo loaded
  FULL-size through the /media proxy, while the ?w=480 thumbnail
  path (Phase 202) was used only by the Design gallery.

Fixes pinned here (behaviour-preserving, mechanism assertions —
never wall-clock timings):
1. Map vendors load ON DEMAND (loadVendor/loadVendorCSS): Nearby
   fetches MapLibre/Leaflet when the map is first needed; Street
   View fetches MapillaryJS in parallel with its photo lookup.
   Boot JS drops ~846 KB -> ~320 KB gzip. Three.js stays eager
   (the 3D mascot renders on first paint).
2. Feed/profile photos, avatars, Nearby pins, DM bubble photos,
   story-reply chips, highlight covers and Portfolio work grids
   use the {thumb: true} 480px thumbnail. The full-size photo
   viewer, videos, covers and the full-screen story viewer keep
   full size.
3. telegram-web-app.js moves from <head> to just before app.js;
   app.js is preloaded from <head>. Shell versioned-asset count
   drops 10 -> 5.
Plain script (run.sh runs it with python directly).
"""
import os
import subprocess
import tempfile

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase214.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()

c = TestClient(app)

# --- 1. JS parses (node) ------------------------------------------
for f in ("webapp/app.js", "webapp/games.js"):
    r = subprocess.run(["node", "--check", f],
                       capture_output=True, text=True,
                       cwd=os.path.join(ROOT, "code"))
    assert r.returncode == 0, (f, r.stderr)
print("node --check OK (app.js + games.js parse)")

# --- 2. Performance harness on the real app.js: 15/15 ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase214_perf_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
assert "loadVendor resolves true on load" in r.stdout, r.stdout
assert "albumFrame image is a w=480 thumbnail" in r.stdout, r.stdout
assert "avatar image is a w=480 thumbnail" in r.stdout, r.stdout
print("perf harness OK (15/15 on patched app.js)")

# --- 3. Negative control: the harness must fail on pre-214 app.js --
# Pinned to the fixed Phase 213 commit c5650ac (NOT HEAD — HEAD moves
# every phase, so a HEAD-anchored control goes stale the next phase
# and starts testing the patched code against itself).
with tempfile.TemporaryDirectory() as td:
    old = subprocess.run(
        ["git", "show", "c5650ac:code/webapp/app.js"],
        capture_output=True, text=True, cwd=ROOT)
    assert old.returncode == 0, old.stderr
    open(os.path.join(td, "app.js"), "w").write(old.stdout)
    open(os.path.join(td, "style.css"), "w").write(
        open(os.path.join(ROOT, "code/webapp/style.css")).read())
    r = subprocess.run(
        ["node", os.path.join(DESIGNS, "phase214_perf_proof.js"),
         os.path.join(td, "app.js")],
        capture_output=True, text=True, timeout=60)
    assert r.returncode != 0, r.stdout + r.stderr
    assert "EVAL_THROW" in r.stdout or "FAIL" in r.stdout, r.stdout
print("negative control OK (harness fails on pre-patch app.js)")

# --- 4. Shell: no map vendors, telegram after <body>, preload ------
for vendor in ("vendor/maplibre/", "vendor/mapillary/",
               "vendor/leaflet/"):
    assert vendor not in HTML, vendor
assert "vendor/three/three.min.js?v=238" in HTML
assert HTML.count("telegram-web-app.js") == 1
assert HTML.index("telegram-web-app.js") > HTML.index("<body>")
assert HTML.index("telegram-web-app.js") < HTML.index(
    '<script src="app.js?v=238">')
assert '<link rel="preload" as="script" href="app.js?v=238">' in HTML
assert HTML.count("?v=238") == 5, HTML.count("?v=238")
assert ("?v=21" + "3") not in HTML
print("shell OK (no map vendors, telegram before app.js, preload, x5)")

# --- 5. On-demand loader: defs + await sites ------------------------
assert "function loadVendor(src) {" in JS
assert "function loadVendorCSS(href) {" in JS
assert "const _vendorPromises = {};" in JS
assert 'loadVendor("vendor/maplibre/maplibre-gl-4.7.1.js?v=238")' in JS
assert 'loadVendorCSS("vendor/maplibre/maplibre-gl-4.7.1.css?v=238")' in JS
assert 'loadVendor("vendor/leaflet/leaflet.js?v=238")' in JS
assert 'loadVendorCSS("vendor/leaflet/leaflet.css?v=238")' in JS
assert 'loadVendor("vendor/mapillary/mapillary.js?v=238")' in JS
assert 'loadVendorCSS("vendor/mapillary/mapillary.css?v=238")' in JS
assert "await svLib;" in JS
nb = JS.index("function nbEnsureMap()")
nb_block = JS[nb:nb + 2000]
assert "loadVendor(" in nb_block, "nbEnsureMap must load its engine"
print("loader OK (defs + Nearby + Street View await sites)")

# --- 6. Thumbnails on cards; full size kept where it matters -------
assert "img.src = mediaUrl(items[0].file_id, {thumb: true});" in JS
assert "img.src = mediaUrl(it.file_id, {thumb: true});" in JS
assert "img.src = mediaUrl(photoId, {thumb: true});" in JS
assert 'mediaUrl(q.photo_file_id, {thumb: true})' in JS
assert "img.src = mediaUrl(m.media_file_id, {thumb: true});" in JS
assert "th.src = mediaUrl(m.story.media_file_id, {thumb: true});" in JS
assert "img.src = mediaUrl(h.cover_media_file_id, {thumb: true});" in JS
assert JS.count("th.src = mediaUrl(it.image_file_id, {thumb: true});") == 2
# Full-size viewer, videos and covers are untouched.
assert '$("pv-img").src = mediaUrl(photoId);' in JS
assert "vid.src = mediaUrl(p.media_file_id);" in JS
assert "img.src = mediaUrl(pf.cover_file_id);" in JS
print("thumbnails OK (9 card sites thumb, viewer/video/cover full)")

# --- 7. Earlier speed work is intact (gzip + week cache) ------------
assert "public, max-age=604800" in MAIN
assert "gzip" in MAIN and "Content-Encoding" in MAIN
print("gzip + cache headers intact")

# --- 8. Health version ----------------------------------------------
# (the "version" field lives on /admin/health, which needs admin
# initData — the _health_version() pin reads the same first ?v=NN
# from the served shell, which is what the sweep bumps.)
assert _health_version() == 238, _health_version()
assert c.get("/health").status_code == 200
print("health version 214 OK")

print("PHASE 214 OK")
