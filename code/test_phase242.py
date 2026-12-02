"""Phase-242 tests: Nearby unslop (variant A, quiet chrome).
Audit findings, all fixed: view title pin emoji; mode button cube
emoji (3D view / Try 3D) + map emoji (2D view); privacy note lock
emoji; diagnostic notes "Tap cube Try 3D" (x2); mode button cube /
map labels; popup meta compass prefix; "View profile" person
emoji; "Show route" walking emoji; "Street View" camera emoji
(member popup + 2x "You are here" popups); route bar "Walking
route" walking emoji; share card radius 24 + padding 14/16 +
heavy shadow + inset, margin 10; share title weight over 600;
switch-on wash, off track dead pastel tint; map box radius 24 +
margin 10 + dead pastel bg + heavy shadow; popup button weight
over 600 + wash + margin-top 6, no icon alignment; alt button
solid blue aligned to the Post pair; route bar amber wash +
border + text, radius 16, padding 10/12, margin 8; route clear
pastel chip, radius 10, padding 3/9, weight over 600, amber text;
member card radius 20 + padding 10/12 + gap 11 + heavy shadow;
route button wash + weight over 600 + pill radius + padding 9/18;
stories head margin 14/2; stories title weight over 600; online
chip green wash + weight over 600 + pill radius + padding 4/11;
stories gap 14 + padding 10/2/12; story gap 3; story name weight
over 600; mode row margin 2; mode button weight over 600 + pill
radius + padding 7/13 + glow shadow, no icon alignment;
diagnostic margin 8/2; privacy note margin-top 10; empty padding
8/2; map popup content radius 16 + padding 12/14 + heavy shadow;
Street View head/note/credit paddings off-grid. New symbols
ic-cube + ic-map — sprite 58 -> 60.
1. Versions ?v=244, routes 208, backup 60, health 244, size ceiling.
2. Shell: Nearby title/mode button/note are line icons, sprite 61.
3. Client JS: diagnostic notes plain, mode button innerHTML icons,
   popup buttons icons or plain, route bar plain, vendor URLs ?v=244.
4. CSS 242 block: no wash/pills/heavy weights, key rules; old
   Phase 78/80/147/149 rules byte-identical; story rings + me-pin
   wash kept by design.
5. Live Nearby probe: sharing on, people within 500 m with
   distance + bearing, sharing off clears.
6. Node harness: positive + negative control.
7. Served assets carry the Nearby strings.
UNCHANGED (guarded here): story circles (rings + invite circle +
plus — owner-picked Sample F, Phase 80); avatar initial identity
colours; me-pin + bubble pins + blue dots (map-world markers);
3D route glow + core; Street View dark overlay chrome; switch
pill track (functional toggle shape); 3D map itself (MapLibre +
OpenFreeMap); Street View via Mapillary; 500 m radius; always-
visible Try 3D button + diagnostic; location prompt behaviour;
vendor lazy-loading (214); English-only state (237); grid-nav
Nearby item + Blood hint line (other screens' passes); composer
photo statuses (composer sheets are the next phase); routes 208,
backup 60 tables.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase242.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase242.db"):
    os.remove("test_phase242.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify  # noqa: E402


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _NEXA_SYSTEM, _nexa_fallback,
    _looks_phone_like,
)
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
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


ALICE, BOB = H(111, "Alice"), H(222, "Bob")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=244, routes 208, backup 60, health 244. --------
assert HTML.count("?v=244") == 5, HTML.count("?v=244")
assert ("?v=24" + "2") not in HTML
assert JS.count("?v=244") == 6, JS.count("?v=244")
assert ("?v=24" + "2") not in JS
assert 'menu_url.rstrip("/") + "/?v=244"' in BOT
assert ("/?v=24" + "2") not in BOT
assert "games.js?v=244" in HTML
assert "style.css?v=244" in HTML
assert _health_version() == 244, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 208, len(paths)
assert len(_BACKUP_TABLES) == 60, len(_BACKUP_TABLES)
assert len(JS) < 565000, len(JS)
print("1. version ?v=244, routes 208, backup 60, health 244, size OK")

# --- 2. Shell: Nearby title/mode button/note are icons, sprite 61. ------
assert '<h2 class="view-title"><svg class="ic" aria-hidden="true"><use href="#ic-pin"/></svg> Nearby</h2>' in HTML
assert '<button id="nearby-mode" class="nb-mode-btn" title="Switch between the 3D map and the flat 2D map"><svg class="ic" aria-hidden="true"><use href="#ic-cube"/></svg> 3D view</button>' in HTML
assert '<p class="muted nb-note"><svg class="ic" aria-hidden="true"><use href="#ic-lock"/></svg> Your location is shared only while this is on and the app is open.' in HTML
# The Nearby section carries no Nearby emoji label at all.
_nb = HTML[HTML.index('<section id="view-nearby"'):HTML.index('</section>', HTML.index('<section id="view-nearby"'))]
for _e in ("📍", "🧊", "🗺", "🔒"):
    assert _e not in _nb, f"nearby emoji survives in the section: {_e}"
assert HTML.count('<symbol id="ic-') == 61, HTML.count('<symbol id="ic-')
for _sym in ("ic-pin", "ic-cube", "ic-map", "ic-lock", "ic-user", "ic-camera"):
    assert f'<symbol id="{_sym}"' in HTML, _sym
# The sidebar Nearby item moved to a line icon in the sidebar's own
# pass (243); the Blood hint line is Blood's screen, not Nearby's.
assert '<button class="gb-item" data-go="nearby"><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-pin"/></svg></span><span class="gb-label">Nearby</span></button>' in HTML
assert '<span><svg class="ic" aria-hidden="true"><use href="#ic-pin"/></svg> Turn on location to see how far each donor is.' in HTML
print("2. shell Nearby titles/labels are icons, sprite 61 OK")

# --- 3. Client JS: notes plain, mode button + popups are icons. -----------
assert 'Tap Try 3D to try again.' in JS
assert 'Tap 🧊 Try 3D to try again.' not in JS
assert '  if (nbEngine === "3d") b.innerHTML = icon("cube") + " 3D view";' in JS
assert '  else if (nb3DWhy()) b.innerHTML = icon("cube") + " Try 3D";' in JS
assert '  else b.innerHTML = icon("map") + " 2D view";' in JS
assert 'b.textContent = "🧊 3D view"' not in JS
assert 'b.textContent = "🧊 Try 3D"' not in JS
assert 'b.textContent = "🗺 2D view"' not in JS
assert "      '<div class=\"nb-pop-meta\">' + nbDir(q.bearing) + \" · \" +" in JS
assert "      '<div class=\"nb-pop-meta\">🧭 ' + nbDir(q.bearing)" not in JS
assert "      '\">' + icon(\"user\") + ' View profile</button>' +" in JS
assert "'\">👤 View profile</button>'" not in JS
assert "      '\">Show route</button>' +" in JS
assert "'\">🚶 Show route</button>'" not in JS
assert "      '\">' + icon(\"camera\") + ' Street View</button></div>';" in JS
assert JS.count('" + icon("camera") + " Street View</button>') == 2, \
    JS.count('" + icon("camera") + " Street View</button>')
assert '  bar.innerHTML = "Walking route to <b>" + nbEsc(q.name) + "</b>: " +' in JS
assert '  bar.innerHTML = "🚶 Walking route to <b>"' not in JS
assert '// Tapping Street View in a member popup' in JS
assert '// Tapping 📷 Street View in a member popup' not in JS
# The Nearby JS slice (Phase 78 marker .. NAV_IDS) carries no
# Nearby emoji at all. (The composer photo statuses live outside
# this slice — composer sheets are Phase 243, not this one.)
_js_nb = JS[JS.index("// ---------- Phase 78: Nearby"):JS.index("const NAV_IDS")]
for _e in ("🧊", "🗺", "🧭", "🚶", "📷", "👤"):
    assert _e not in _js_nb, f"nearby emoji survives in the client: {_e}"
# Vendor URLs ride the new version (6: MapLibre x2, Leaflet x2,
# Mapillary x2); vendor loading itself is untouched (214).
for _u in ("vendor/maplibre/maplibre-gl-4.7.1.js?v=244",
           "vendor/maplibre/maplibre-gl-4.7.1.css?v=244",
           "vendor/leaflet/leaflet.js?v=244",
           "vendor/leaflet/leaflet.css?v=244",
           "vendor/mapillary/mapillary.js?v=244",
           "vendor/mapillary/mapillary.css?v=244"):
    assert _u in JS, _u
print("3. client notes plain, mode button + popups are icons OK")

# --- 4. CSS 242 block: quiet chrome, key rules, old rules intact. ---------
# Bounded at the next phase marker (or EOF while this is last).
assert CSS.count("Phase 242 — Nearby unslop") == 1
_start = CSS.index("Phase 242 — Nearby unslop")
_end = CSS.find("Phase 243", _start)
CSS242 = CSS[_start:_end if _end != -1 else None]
assert "linear-gradient" not in CSS242, "wash in the Nearby chrome"
assert "radial-gradient" not in CSS242, "wash in the Nearby chrome"
assert "999px" not in CSS242, "no pill radii in the Nearby chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS242, f"weight over 600 in the Nearby chrome: {w}"
assert "#view-nearby .view-title { font-weight: 600; }" in CSS242
assert "#view-nearby .view-title svg.ic { width: 18px; height: 18px; vertical-align: -3px; }" in CSS242
assert ".nb-share { border-radius: 12px; padding: 12px 16px; background: var(--t-card, #FFFBFC); box-shadow: 0 2px 8px rgba(60, 120, 160, .06); margin: 8px 0; }" in CSS242
assert ".nb-share-title { font-weight: 600; }" in CSS242
assert ".nb-switch { background: rgba(128, 128, 128, .35); }" in CSS242
assert ".nb-switch.on { background: var(--t-acctext, #2F7FBF); }" in CSS242
assert "#nearby-map { border-radius: 12px; margin: 8px 0; background: var(--t-card, #FFFBFC); box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS242
assert "#nearby-map .maplibregl-popup-content { background: var(--t-card, #FFFBFC); border-radius: 12px; padding: 12px; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS242
assert ".nb-pop-btn { margin-top: 8px; font-weight: 600; background: var(--t-acctext, #2F7FBF); display: inline-flex; align-items: center; justify-content: center; gap: 6px; }" in CSS242
assert ".nb-pop-btn svg.ic { width: 14px; height: 14px; }" in CSS242
assert ".nb-pop-btn.alt { background: var(--t-acctext, #2F7FBF); }" in CSS242
assert ".nb-route { background: var(--t-card, #FFFBFC); border: 1px solid var(--t-line, rgba(0, 0, 0, .08)); color: inherit; border-radius: 12px; padding: 12px; margin: 8px 0; }" in CSS242
assert ".nb-route-x { background: transparent; color: inherit; border-radius: 12px; padding: 4px 8px; font-weight: 600; }" in CSS242
assert ".nb-card { gap: 12px; background: var(--t-card, #FFFBFC); border-radius: 12px; padding: 12px; margin: 8px 0; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS242
assert ".nb-route-btn { font-weight: 600; padding: 8px 16px; border-radius: 12px; background: var(--t-acctext, #2F7FBF); }" in CSS242
assert ".nb-stories-head { margin: 12px 0 0; }" in CSS242
assert ".nb-stories-title { font-weight: 600; }" in CSS242
assert ".nb-online { background: #2FA84F; font-weight: 600; padding: 4px 8px; border-radius: 12px; }" in CSS242
assert ".nb-stories { gap: 12px; padding: 8px 0 12px; }" in CSS242
assert ".nb-story { gap: 4px; }" in CSS242
assert ".nb-story-name { font-weight: 600; }" in CSS242
assert ".nb-mode-row { margin: 4px 0 0; }" in CSS242
assert ".nb-mode-btn { font-weight: 600; background: var(--t-card, #FFFBFC); border-radius: 12px; padding: 8px 12px; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); display: inline-flex; align-items: center; gap: 6px; }" in CSS242
assert ".nb-mode-btn svg.ic { width: 14px; height: 14px; }" in CSS242
assert ".nb-3d-note { margin: 8px 0 0; }" in CSS242
assert ".nb-note { margin-top: 12px; }" in CSS242
assert ".nb-note svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in CSS242
assert ".nb-empty { padding: 8px 0; }" in CSS242
assert ".sv-head { padding: 12px; }" in CSS242
assert ".sv-note { padding: 12px; }" in CSS242
assert ".sv-credit { padding: 8px 12px 12px; }" in CSS242
# The old rules stay byte-identical (their suites pin them); the
# 242 block overrides them (later file, equal specificity).
assert ".nb-share { display: flex; align-items: center; gap: 12px;" in CSS
assert ".nb-share-title { font-weight: 800; color: #3A2E33; }" in CSS
assert ".nb-switch.on { background: linear-gradient(135deg, #8ED4F7, #3E8FD0); }" in CSS
assert "#nearby-map { height: 46vh; min-height: 280px; border-radius: 24px;" in CSS
assert ".nb-pop-btn { display: block; width: 100%; margin-top: 6px; border: none;" in CSS
assert "  background: linear-gradient(135deg, #8ED4F7, #3E8FD0); }" in CSS
assert ".nb-route { background: #FFF3E0; border: 1px solid #FFCC80;" in CSS
assert ".nb-card { display: flex; align-items: center; gap: 11px;" in CSS
assert ".nb-route-btn { flex: none; border: none; cursor: pointer;" in CSS
assert ".nb-stories-title { font-size: 19px; font-weight: 800; color: #3A2E33; }" in CSS
assert ".nb-online { background: linear-gradient(135deg, #4CC778, #2FA84F);" in CSS
assert ".nb-mode-btn { border: none; cursor: pointer; font-weight: 800;" in CSS
# Kept by design: story rings + me-pin wash (map-world / owner pick).
assert ".nb-ring.r0 { background: conic-gradient(from 210deg," in CSS
assert ".nb-me-pin { width: 46px; height: 46px; border-radius: 50%;\n  background: linear-gradient(135deg, #8ED4F7, #3E8FD0);" in CSS
assert ".nb-ring.invite { background: #DCE7DE; }" in CSS
print("4. CSS 242 block quiet chrome, key rules, old rules intact OK")

# --- 5. Live Nearby probe: sharing on, people within 500 m. --------------
with TestClient(app) as c:
    for h in (ADMIN, ALICE, BOB):
        r = c.post("/auth", json={"initData": h["X-Init-Data"]})
        assert r.status_code == 200, r.text
    PA = {"lat": 23.81030, "lon": 90.41250}
    PB = {"lat": 23.81210, "lon": 90.41250}
    r = c.post("/me/location", headers=BOB, json={**PB, "share": True})
    assert r.status_code == 200 and r.json()["sharing"], r.text
    r = c.post("/me/location", headers=ALICE, json={**PA, "share": True})
    assert r.status_code == 200 and r.json()["sharing"], r.text
    r = c.get("/me/nearby", headers=ALICE).json()
    assert r["sharing"] is True, r
    assert [q["id"] for q in r["people"]] == [222], r
    q = r["people"][0]
    # Non-mutual: the shown spot is fuzzed 50-100 m (Phase 78/182),
    # so the shown distance from the ~200 m true distance lands in
    # [90, 310]; bearing is degrees, which the client renders via
    # nbDir().
    assert 90 <= q["distance_m"] <= 310, q
    assert q["mutual"] is False, q
    assert isinstance(q["bearing"], int) and 0 <= q["bearing"] < 360, q
    # Sharing off clears the person from the other's view.
    r = c.post("/me/location", headers=BOB,
               json={"lat": 0, "lon": 0, "share": False})
    assert r.json()["sharing"] is False
    r = c.get("/me/nearby", headers=ALICE).json()
    assert r["people"] == [], r
    print("5. live Nearby round-trip (share on/off, 500 m, bearing) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase242_nearby_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node Nearby harness OK")
neg = "/tmp/phase242_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/models.py", "code/app/config.py",
            "code/app/moderation.py", "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase242_nearby_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-242 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-242 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the Nearby strings. -----------------------------
html = c.get("/webapp/").text
assert html.count("?v=244") == 5, html.count("?v=244")
assert ("?v=24" + "2") not in html
assert '<use href="#ic-pin"/></svg> Nearby</h2>' in html
assert '<use href="#ic-cube"/></svg> 3D view</button>' in html
assert '<use href="#ic-lock"/></svg> Your location is shared' in html
assert "📍 Nearby</h2>" not in html
assert "🧊 3D view</button>" not in html
served_js = c.get("/webapp/app.js").text
for marker in ('b.innerHTML = icon("cube") + " 3D view";',
               'b.innerHTML = icon("map") + " 2D view";',
               "      '\">' + icon(\"user\") + ' View profile</button>' +",
               '  bar.innerHTML = "Walking route to <b>" + nbEsc(q.name) + "</b>: " +',
               "vendor/maplibre/maplibre-gl-4.7.1.js?v=244",
               "vendor/mapillary/mapillary.js?v=244"):
    assert marker in served_js, marker
for gone in ('b.textContent = "🧊 3D view";',
             'b.textContent = "🗺 2D view";',
             "'\">👤 View profile</button>'",
             '  bar.innerHTML = "🚶 Walking route to <b>"',
             "maplibre-gl-4.7.1.js?v=241",
             "mapillary.js?v=241"):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the Nearby strings OK")

print("PHASE 242 OK")
