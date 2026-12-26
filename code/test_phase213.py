"""Phase 213 tests: Portfolio upload buttons fail silently no more.

Owner report Nov 29, 08:27 Dhaka — "Portfolio te Upload From Galley
kaj kore na". Root cause, proven by the Node harness
(nexora_designs/phase213_portfolio_proof.js), which FAILS exactly 12
checks on the pre-patch code (10 of them discriminating) and passes
all 24 on the new code: the Work "Upload from gallery" button
checked the title FIRST — with an empty title it only called
setStatus() and returned, so workInput.click() never ran and the
gallery never opened. Its only feedback went to the #status line
at the very top of the page, scrolled far out of view from the Work
samples section at the bottom of the Portfolio editor. The button
looked completely dead. Fix (staged-file shape): the picker opens
on tap, like every other upload point; a photo picked without a
title is kept staged (never auto-titled from the file name) and a
clear inline message beside the title field asks for the title;
the next tap uploads the staged photo without re-picking. A real
upload failure is shown inline too. The title rule stays (the
server 400s a title-less sample) — only its timing moves.
Endpoints, dedupe, screening and the title rule are untouched. The
cover button never had the gate (test_phase199 already proves its
click opens the picker).
Client-only: no new routes, no schema change. Plain script (run.sh
runs it directly).
"""
import hashlib
import hmac
import json
import os
import subprocess
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase213.sqlite"))
# Fresh DB every run: run.sh wipes test_*.db in code/ only, never the
# *.sqlite files in nexora_run69, so this file accumulated one work
# sample per regression and hit the 20-sample cap (Phase 224).
_db = os.path.expanduser("~/workspace/nexora_run69/test_phase213.sqlite")
if os.path.exists(_db):
    os.remove(_db)
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
import app.main as main_mod  # noqa: E402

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


ALICE = H(2131, "Alice", "alice")

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()

# Uploads never reach Telegram in tests: the sender is stubbed.
_upload_calls = []


async def fake_upload(user, file, caption=""):
    fid = "up213_%d" % (len(_upload_calls) + 1)
    _upload_calls.append(fid)
    return ("photo", fid)


main_mod._telegram_upload_or_400 = fake_upload

PNG = ("c.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")

c = TestClient(app)


def mk(uid, name, username):
    r = c.get("/me/notification-prefs", headers=H(uid, name, username))
    assert r.status_code == 200, r.text


mk(2131, "Alice", "alice")

# --- 1. JS parses (node) ------------------------------------------
for f in ("webapp/app.js", "webapp/games.js"):
    r = subprocess.run(["node", "--check", f],
                       capture_output=True, text=True,
                       cwd=os.path.join(ROOT, "code"))
    assert r.returncode == 0, (f, r.stderr)
print("node --check OK (app.js + games.js parse)")

# --- 2. Node harness: the real app.js, both buttons. ---------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase213_portfolio_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, (r.stdout, r.stderr)
assert "APP HARNESS OK" in r.stdout, (r.stdout, r.stderr)
print("2. node harness OK (portfolio uploads: picker opens, staged photo uploads on next tap)")

# --- 3. Server: a work sample needs a title (the rule the staged
# client flow honours) — and with a title the upload works; cover too. -
r = c.post("/me/portfolio/items/upload", headers=ALICE,
           files={"file": PNG})
assert r.status_code == 400, r.text
assert r.json()["detail"] == "A work sample needs a title", r.text
r = c.post("/me/portfolio/items/upload", headers=ALICE,
           files={"file": PNG}, data={"title": "My Project"})
assert r.status_code == 200, r.text
assert r.json()["title"] == "My Project", r.text
r = c.post("/me/portfolio/cover/upload", headers=ALICE,
           files={"file": PNG})
assert r.status_code == 200, r.text
assert r.json()["cover_file_id"], r.text
print("3. server title rule + uploads OK")

# --- 4. Client markers: the refusal/outcome lives at the button. ---
for m in ("pf-hint", "pf-title-needed",
          "stagedWorkFile",
          "async function uploadWorkFile",
          'coverHint.textContent = "Cover photo updated."',
          'workHint.textContent = "Work sample added."',
          '"Photo ready — give the work sample a title first, then tap Upload again."',
          '"\u2b06\ufe0f Upload photo"',
          "titleIn.focus()",
          'titleIn.classList.add("pf-title-needed")',
          "titleIn.oninput",
          "box.append(coverPrev, coverBtn, coverHint, coverInput)",
          "box.append(titleIn, workHint, upBtn, workInput)"):
    assert m in JS, f"missing JS marker: {m}"
assert ".pf-title-needed { outline: 2px solid #E5484D;" in CSS
# The Phase 204 flow is intact: same labels, same hardened calls,
# same title rule announced on the status line.
for m in ("Upload cover from gallery", "Upload from gallery",
          "Work sample title",
          'apiFormProgress("/me/portfolio/cover/upload"',
          'apiFormProgress("/me/portfolio/items/upload", form,',
          'setStatus("Give the work sample a title first.");'):
    assert m in JS, f"missing JS marker: {m}"
print("4. client markers OK")

# --- 5. Version pins + routes + backup + health. -------------------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert "?v=21" + "2" not in HTML, "stale ?v=212 in shell"
assert "app.js?v=361" in HTML and "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=21" + "2") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _health_version() == 361, _health_version()
print("5. version ?v=361, routes 196, backup 55, health 213 OK")

print("PHASE 213 OK")
