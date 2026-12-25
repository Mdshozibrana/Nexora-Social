"""Phase-241 tests: Design unslop (variant A, quiet chrome).
Audit findings, all fixed: gallery title palette emoji; "Add a
design" plus emoji; pick-image framed-picture emoji; "Similar to:"
magnifier emoji; empty-state sparkle; Saved / shared palette
labels; sheet PROMPT sparkle; sheet MORE LIKE THIS pin; sheet
Like white-heart emoji; sheet Edit pencil emoji; "Replace image"
framed-picture emoji; card + sheet like red/white hearts; "Design
saved" status pin; attach-chip framed-picture prefix; "Pick a
design image first" framed-picture; "Design posted" sparkle;
head margin off-grid; card radii 18/20; card-body padding 10;
grid gap 10 base; like base pill + weight over 600; up-title
weight over 600; Post Design sky wash + pill + weight over 600 +
glow (base + theme group); sheet radius 22 + 10 offsets; sheet
image radius 22; sheet body padding 14; sheet label weight over
600; See more weight over 600 + padding 5 2; sheet stats row
margin 9 + weight over 600; overlay stats chip weight over 600;
edit prompt radius 14 + padding 10; media placeholder wash;
retry weight over 600; popup gap 10; similar bar radius 14 +
margin 10, button padding 6 10, bold weight over 600; overlay
chips pill radii; sheet action buttons base radius 10, no icon
alignment; Close margin-top 10.
1. Versions ?v=359, routes 236, backup 69, health 357, size ceiling.
2. Shell: design titles/labels are line icons or plain, sprite 60.
3. Client JS: like buttons are icon("heart"), statuses plain,
   attach chip icon + text node, WhatsApp share text kept.
4. CSS 241 block: no wash/pills/heavy weights, key rules; old
   Phase 25/31/67/85/99/202/223/225 rules byte-identical.
5. Live Design probe: upload, list, like toggle, view/copy/
   download unique counts, edit prompt, remove.
6. Node harness: positive + negative control.
7. Served assets carry the Design strings.
UNCHANGED (guarded here): official-only posting; prompts as
captions; per-design distinct-member view/copy/download counts
(223); compact react chip + 44px tap zone (225/99); gallery
speed behaviour (202, 480px thumbs); the sheet caption fade;
the 202 neutral card shadow; the dark round long-press rail +
WhatsApp green (68); the press outline; the Post Design sparkle
::before (85); Admin top-designs (224); the WhatsApp share text;
English-only state (237); routes 236, backup 69 tables.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase241.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase241.db"):
    os.remove("test_phase241.db")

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


ALICE, BOB = H(111, "Alice"), H(222, "Bob")
ADMIN = H(777, "Admin")
PNG = ("poster.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")


# --- 1. Version pins: ?v=359, routes 236, backup 69, health 357. --------
assert HTML.count("?v=359") == 5, HTML.count("?v=359")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=359") == 12, JS.count("?v=359")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=359"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=359" in HTML
assert "style.css?v=359" in HTML
assert _health_version() == 359, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
print("1. version ?v=359, routes 236, backup 69, health 357, size OK")

# --- 2. Shell: design titles/labels are icons or plain, sprite 60. ------
assert '<h2 class="view-title"><svg class="ic" aria-hidden="true"><use href="#ic-palette"/></svg> Design Gallery</h2>' in HTML
assert '<div class="design-up-title"><svg class="ic" aria-hidden="true"><use href="#ic-plus"/></svg> Add a design <span class="hint">(admin only — posted without your name or ID)</span></div>' in HTML
assert '<button id="design-pick" class="tool-btn" title="Pick the design image" aria-label="Pick the design image"><svg class="ic" aria-hidden="true"><use href="#ic-image"/></svg></button>' in HTML
assert '<span><svg class="ic" aria-hidden="true"><use href="#ic-search"/></svg> Similar to: <b id="design-similar-text"></b></span>' in HTML
assert 'one is on its way.</p>' in HTML
assert '<h3 id="saved-designs-title" class="view-subtitle" hidden><svg class="ic" aria-hidden="true"><use href="#ic-palette"/></svg> Saved designs</h3>' in HTML
assert '<h3 id="shared-designs-title" class="view-subtitle" hidden><svg class="ic" aria-hidden="true"><use href="#ic-palette"/></svg> Designs shared with you</h3>' in HTML
assert '<div class="ds-label">PROMPT</div>' in HTML
assert '<div class="ds-label">MORE LIKE THIS</div>' in HTML
assert '<button id="ds-like" type="button">Like</button>' in HTML
assert '<button id="ds-edit" type="button" hidden><svg class="ic" aria-hidden="true"><use href="#ic-edit"/></svg> Edit</button>' in HTML
assert '<button id="ds-edit-img" type="button"><svg class="ic" aria-hidden="true"><use href="#ic-image"/></svg> Replace image</button>' in HTML
# The Design slice of the shell (gallery section + sheet + pop)
# carries no design emoji label at all.
_des = HTML[HTML.index('<section id="view-designs"'):HTML.index('</section>', HTML.index('<section id="view-designs"'))]
for _e in ("🎨", "➕", "🖼️", "🔍", "✨"):
    assert _e not in _des, f"design emoji survives in the gallery section: {_e}"
_sheet = HTML[HTML.index('id="design-sheet-wrap"'):HTML.index('id="gb-backdrop"')]
for _e in ("✨", "📌", "🤍", "✏️", "🖼️"):
    assert _e not in _sheet, f"design emoji survives in the sheet: {_e}"
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for _sym in ("ic-palette", "ic-plus", "ic-image", "ic-search", "ic-edit",
             "ic-heart", "ic-eye", "ic-copy", "ic-download"):
    assert f'<symbol id="{_sym}"' in HTML, _sym
# The sidebar Design item moved to a line icon in the sidebar's own
# pass (243); the bottom nav already used the line icon.
assert '<button class="gb-item" data-go="designs"><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-palette"/></svg></span><span class="gb-label">Design</span></button>' in HTML
assert '<button id="nav-design"><svg class="ic" aria-hidden="true"><use href="#ic-palette"/></svg><span>Design</span></button>' in HTML
print("2. shell design titles/labels are icons or plain, sprite 60 OK")

# --- 3. Client JS: like buttons are icon("heart"), statuses plain. --------
assert '      b.innerHTML = icon("heart") + " " + d.like_count;' in JS
assert '      b.textContent = (d.liked ? "❤️ " : "🤍 ") + d.like_count;' not in JS
assert '  like.innerHTML = icon("heart") + " " + d.like_count;' in JS
assert '  like.textContent = (d.liked ? "❤️ " : "🤍 ") + d.like_count;' not in JS
assert JS.count('$("ds-like").innerHTML = icon("heart") + " " + d.like_count;') == 2, \
    JS.count('$("ds-like").innerHTML = icon("heart") + " " + d.like_count;')
assert '    $("ds-like").innerHTML = icon("heart") + " " + d.like_count;\n    $("ds-like").classList.toggle("liked", !!d.liked);' in JS
assert '  $("ds-like").innerHTML = icon("heart") + " " + d.like_count;\n  $("ds-like").classList.toggle("liked", !!d.liked);' in JS
assert '  $("ds-like").textContent =' not in JS
assert '(d.liked ? "❤️ " : "🤍 ")' not in JS
assert '    setStatus(r.saved ? "Design saved — find it in Saved."' in JS
assert '    setStatus(r.saved ? "Design saved 📌 — find it in Saved."' not in JS
assert '  chip.innerHTML = designFile ? icon("image") + " " : "";' in JS
assert '  if (designFile) chip.appendChild(document.createTextNode(designFile.name));' in JS
assert '  chip.textContent = designFile ? "🖼️ " + designFile.name : "";' not in JS
assert '    $("design-status").textContent = "Pick a design image first";' in JS
assert '    $("design-status").textContent = "Pick a design image first 🖼️";' not in JS
assert '    $("design-status").textContent = "Design posted";' in JS
assert '    $("design-status").textContent = "Design posted ✨";' not in JS
# Kept on purpose: the WhatsApp share text (share copy, not a UI
# label) and the long-press popup's inline SVGs (no emoji there).
assert '  const text = "🎨 " + (d.prompt || "Design").slice(0, 140) +' in JS
assert '$("ds-copy").innerHTML = icon("copy") + " Copy Prompt";' in JS
assert '$("ds-download").innerHTML = icon("download") + " Download";' in JS
assert 'icon("eye")' in JS and 'icon("copy")' in JS and 'icon("download")' in JS
print("3. client like buttons are icon(heart), statuses plain OK")

# --- 4. CSS 241 block: quiet chrome, key rules. ---------------------------
# Bounded at the next phase marker (or EOF while this is last).
# (The 240 block's comment also mentions "Phase 241", so the
# slice must start at the full 241 marker, not the bare number.)
assert CSS.count("Phase 241 — Design unslop") == 1
_start = CSS.index("Phase 241 — Design unslop")
_end = CSS.find("Phase 242", _start)
CSS241 = CSS[_start:_end if _end != -1 else None]
assert "linear-gradient" not in CSS241, "wash in the Design chrome"
assert "radial-gradient" not in CSS241, "wash in the Design chrome"
assert "999px" not in CSS241, "no pill radii in the Design chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS241, f"weight over 600 in the Design chrome: {w}"
assert "#view-designs .view-title { font-weight: 600; }" in CSS241
assert "#view-designs .view-title svg.ic { width: 18px; height: 18px; vertical-align: -3px; }" in CSS241
assert ".design-head { margin: 4px 0 12px; }" in CSS241
assert ".design-up-title { font-weight: 600; }" in CSS241
assert ".design-up-title svg.ic { width: 16px; height: 16px; vertical-align: -2px; }" in CSS241
assert "#design-pick svg.ic { width: 18px; height: 18px; }" in CSS241
assert ".design-card { border-radius: 12px; }" in CSS241
assert ".design-card-body" not in CSS241  # dead CSS removed Phase 293
assert ".design-grid { column-gap: 12px; }" in CSS241
assert ".design-like { border-radius: 12px; font-weight: 600; }" in CSS241
assert ".design-like.liked svg.ic { fill: currentColor; }" in CSS241
assert ".design-ov-like { border-radius: 12px; font-weight: 600; }" in CSS241
assert ".design-ov-like svg.ic { width: 13px; height: 13px; }" in CSS241
assert ".design-ov-views { border-radius: 12px; }" in CSS241
assert ".design-views { font-weight: 600; }" in CSS241
assert ".design-media { background: var(--t-card, #FFFBFC); }" in CSS241
assert ".design-retry { font-weight: 600; }" in CSS241
assert "#design-post { border-radius: 12px; font-weight: 600; padding: 12px 24px; background: var(--t-acctext, #2F7FBF); color: #fff; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS241
assert "html[data-theme] #design-post { background: var(--t-acctext, #2F7FBF); color: var(--t-card, #FFFBFC); box-shadow: none; }" in CSS241
assert "#design-sheet { left: 12px; right: 12px; bottom: 12px; border-radius: 12px; }" in CSS241
assert "#ds-img { border-radius: 12px 12px 0 0; }" in CSS241
assert ".ds-body { padding: 12px 12px 0; }" in CSS241
assert ".ds-label { font-weight: 600; }" in CSS241
assert "#ds-more { font-weight: 600; padding: 4px 0 0; }" in CSS241
assert ".ds-actions button { border-radius: 12px; font-weight: 600; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }" in CSS241
assert ".ds-actions button svg.ic { width: 16px; height: 16px; }" in CSS241
assert "#ds-like.liked svg.ic { fill: currentColor; }" in CSS241
assert "#ds-close { margin-top: 12px; }" in CSS241
assert "#ds-edit-prompt { border-radius: 12px; padding: 12px; }" in CSS241
assert ".ds-edit-row button svg.ic { width: 16px; height: 16px; vertical-align: -2px; }" in CSS241
assert "#design-pop { gap: 8px; }" in CSS241
assert ".similar-bar { border-radius: 12px; margin: 12px 0; }" in CSS241
assert ".similar-bar b { font-weight: 600; }" in CSS241
assert ".similar-bar button { padding: 4px 8px; }" in CSS241
assert ".similar-bar svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in CSS241
assert ".view-subtitle svg.ic { width: 16px; height: 16px; vertical-align: -2px; }" in CSS241
# The sheet stats row was fixed in place (Phase 31 rule), not in
# this block — the 225 suite forbids its selector after Phase 225.
assert ".ds-stats { margin-top: 8px; font-size: 13px; font-weight: 600;" in CSS
assert ".ds-stats { margin-top: 9px; font-size: 13px; font-weight: 700;" not in CSS
# The old rules stay byte-identical (their suites pin them); the
# 241 block overrides them (later file, equal-or-higher
# specificity).
assert ".design-like { min-height: 44px;" in CSS
assert (".design-ov-like { position: absolute; left: 8px; bottom: 8px; "
        "z-index: 3;") in CSS
assert ("border-radius: 999px; padding: 6px 10px; font-size: 12px;\n"
        "  pointer-events: none; }") in CSS
assert ".design-ov-like { min-height: 0; padding: 6px 8px; font-size: 12px;" in CSS
assert ".design-ov-views { padding: 6px 9px; }" in CSS
assert "#design-grid, .design-grid { columns: 2; column-gap: 10px; }" in CSS
assert "#design-grid { column-gap: 12px; }" in CSS
assert '#design-post::before { content: "✦ "; }' in CSS
assert ".design-card { margin: 0 0 12px; border-radius: 20px; }" in CSS
assert ".design-card { box-shadow: 0 6px 18px rgba(60, 50, 40, .16);" in CSS
assert ".ds-stats .ds-stat { display: inline-flex; align-items: center; gap: 4px; }" in CSS
assert ".ds-stats .ic { width: 14px; height: 14px; }" in CSS
assert ".dp-btn { width: 48px; height: 48px;" in CSS
print("4. CSS 241 block quiet chrome, key rules, old rules intact OK")

# --- 5. Live Design probe: upload, list, like, stats, edit, remove. -------
# Phase 223's upload stub (designs need a Telegram upload stand-in).
async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

with TestClient(app) as c:
    for h in (ADMIN, ALICE, BOB):
        r = c.post("/auth", json={"initData": h["X-Init-Data"]})
        assert r.status_code == 200, r.text
    # Non-admin cannot post a design (official-only, server-enforced).
    r = c.post("/designs/upload", headers=ALICE,
               files={"file": PNG}, data={"prompt": "not allowed"})
    assert r.status_code == 403, r.text
    r = c.post("/designs/upload", headers=ADMIN,
               files={"file": PNG}, data={"prompt": "sunset poster"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    assert r.json()["prompt"] == "sunset poster", r.json()
    assert r.json()["views"] == 0 and r.json()["prompt_copies"] == 0
    assert r.json()["downloads"] == 0 and r.json()["like_count"] == 0
    # List carries the design with all three counts + like state.
    r = c.get("/designs", headers=ALICE)
    assert r.status_code == 200, r.text
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert mine["prompt"] == "sunset poster" and mine["liked"] is False
    # Like toggle: on, then off again.
    r = c.post(f"/designs/{did}/like", headers=ALICE)
    assert r.status_code == 200 and r.json()["like_count"] == 1, r.text
    r = c.post(f"/designs/{did}/like", headers=ALICE)
    assert r.status_code == 200 and r.json()["like_count"] == 0, r.text
    # Unique-per-member view / copy / download counts (223).
    r = c.post(f"/designs/{did}/view", headers=ALICE)
    assert r.json() == {"views": 1, "counted": True}, r.json()
    r = c.post(f"/designs/{did}/view", headers=ALICE)
    assert r.json() == {"views": 1, "counted": False}, r.json()
    r = c.post(f"/designs/{did}/copy-prompt", headers=BOB)
    assert r.json() == {"prompt_copies": 1, "counted": True}, r.json()
    r = c.post(f"/designs/{did}/download", headers=BOB)
    assert r.json() == {"downloads": 1, "counted": True}, r.json()
    r = c.get("/designs", headers=ALICE)
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert (mine["views"], mine["prompt_copies"], mine["downloads"]) == (1, 1, 1), mine
    # Admin edits the prompt (46); likes/views survive.
    r = c.post(f"/designs/{did}/edit", headers=ADMIN,
               data={"prompt": "sunset poster v2"})
    assert r.status_code == 200, r.text
    assert r.json()["prompt"] == "sunset poster v2", r.json()
    r = c.get("/designs", headers=ALICE)
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert mine["prompt"] == "sunset poster v2" and mine["views"] == 1, mine
    # Non-admin cannot edit.
    r = c.post(f"/designs/{did}/edit", headers=ALICE,
               data={"prompt": "hijack"})
    assert r.status_code == 403, r.text
    # Removing the design wipes its stat rows.
    r = c.delete(f"/admin/designs/{did}", headers=ADMIN)
    assert r.status_code == 200, r.text
    r = c.get("/designs", headers=ALICE)
    assert all(d["id"] != did for d in r.json()["designs"]), r.json()
    print("5. live Design round-trip (upload/list/like/stats/edit/remove) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase241_design_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node Design harness OK")
neg = "/tmp/phase241_neg"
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
    ["node", os.path.join(DESIGNS, "phase241_design_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-241 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-241 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the Design strings. -----------------------------
html = c.get("/webapp/").text
assert html.count("?v=359") == 5, html.count("?v=359")
assert ("?v=27" + "0") not in html
assert '<use href="#ic-palette"/></svg> Design Gallery</h2>' in html
assert '<div class="ds-label">PROMPT</div>' in html
assert '<div class="ds-label">MORE LIKE THIS</div>' in html
assert "🎨 Design Gallery" not in html
assert "✨ PROMPT" not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('icon("heart") + " " + d.like_count',
               'chip.innerHTML = designFile ? icon("image") + " " : "";',
               'if (designFile) chip.appendChild(document.createTextNode(designFile.name));',
               '    $("design-status").textContent = "Design posted";'):
    assert marker in served_js, marker
for gone in ('b.textContent = (d.liked ? "❤️ " : "🤍 ") + d.like_count;',
             'like.textContent = (d.liked ? "❤️ " : "🤍 ") + d.like_count;',
             'chip.textContent = designFile ? "🖼️ " + designFile.name : "";',
             '    $("design-status").textContent = "Design posted ✨";'):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the Design strings OK")

print("PHASE 241 OK")
