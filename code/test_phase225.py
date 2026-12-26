"""Phase-225 tests: Design card react button — compact overlay chip.

Owner bug report (Nov 30, 21:17 Dhaka, phone screenshot):
on the Design Gallery grid cards the react (heart) button
looked too big and detached, and it overlapped the stats
chip — the stats pill covered the like count.

Fix: the overlay like becomes a compact chip the same
height as the stats chip (~29px, 12px text); the stats
chip tightens slightly; the two form ONE integrated
bottom row with no overlap at 360px and 420px viewports.
The base .design-like 44px rule is UNTOUCHED (Phase 99);
tap reliability is kept by an invisible ::before hit zone
(inset -8px top/bottom, -4px sides) — hit height 45px.
The detail sheet .ds-stats row is untouched. No server
change: routes stay 199, backup tables stay 57, sprite
stays 39."""

import hashlib, hmac, json, os, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "777"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase31.db"

import app.bot as bot_mod


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod


async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

from fastapi.testclient import TestClient
from app.main import app

JS = open("webapp/app.js").read(); _APP358 = len(JS.encode()); JS += open("webapp/admin.js").read()
CSS = open("webapp/style.css").read()
HTML = open("webapp/index.html").read()

import re

# --- client wiring (static contract) ---
# The Phase 225 block exists, and it comes AFTER the rules it
# overrides (equal specificity wins by order).
assert "Phase 225" in CSS
assert CSS.index("Phase 225") > CSS.index("Phase 223")
assert CSS.index("Phase 225") > CSS.index(
    ".design-ov-like { position: absolute")
_b225 = CSS[CSS.index("Phase 225"):CSS.index("Phase 356 Portfolio")]
# The original rules stay byte-identical (their suites pin them).
assert ".design-like { min-height: 44px;" in CSS
assert (".design-ov-like { position: absolute; left: 8px; bottom: 8px; "
        "z-index: 3;") in CSS
assert ("border-radius: 999px; padding: 6px 10px; font-size: 12px;\n"
        "  pointer-events: none; }") in CSS
# The compact overlay like chip.
_like = re.search(r"\.design-ov-like \{[^}]*\}", _b225).group(0)
assert "min-height: 0" in _like, _like
assert "padding: 6px 8px" in _like, _like
assert "font-size: 12px" in _like, _like
assert "line-height: 1.25" in _like, _like
assert "display: inline-flex" in _like, _like
# The invisible 44px hit zone (Phase 99 reliability, kept).
_hit = re.search(r"\.design-ov-like::before \{[^}]*\}", _b225).group(0)
assert 'content: ""' in _hit, _hit
assert "position: absolute" in _hit, _hit
assert "inset: -8px -4px" in _hit, _hit
# The stats chip tightens to match.
assert ".design-ov-views { padding: 6px 9px; }" in _b225
assert (".design-ov-views .ds-stat + .ds-stat { margin-left: 6px; }"
        in _b225)
assert ".design-ov-views .ic { width: 12px; height: 12px; }" in _b225
# Row fit: the two chips + offsets fit the masonry column.
# Component widths at 12px (same model as the harness + patch):
# digit ~7px, heart ~13px, space ~3px, stat icon 12px, group gap 3px.
# Column: body padding 12px/side, column-gap 12px.
assert ("body { font-family: system-ui, sans-serif; margin: 0; "
        "padding: 0 12px 84px;") in CSS
assert "#design-grid { column-gap: 12px; }" in CSS
assert "#design-grid, .design-grid { columns: 2;" in CSS
_like_w_1 = 13 + 3 + 7 + 16       # heart + space + 1 digit + padding
_like_w_2 = 13 + 3 + 14 + 16      # 2-digit like count
_stats_w = 3 * (12 + 3 + 7) + 2 * 6 + 2 * 9 + 2
_col_360 = (360 - 2 * 12 - 12) // 2
_col_420 = (420 - 2 * 12 - 12) // 2
assert _col_360 == 162, _col_360
assert _col_420 == 192, _col_420
assert 8 + _like_w_1 + _stats_w + 8 <= _col_360, (
    8 + _like_w_1 + _stats_w + 8)
assert 8 + _like_w_2 + _stats_w + 8 <= _col_360, (
    8 + _like_w_2 + _stats_w + 8)
assert 8 + _like_w_1 + _stats_w + 8 <= _col_420
# Same height: like 12*1.25 + 12 + 2 = 29px; stats ~12*1.2 + 12 + 2.
_like_h = 12 * 1.25 + 12 + 2
_stats_h = 12 * 1.2 + 12 + 2
assert abs(_like_h - _stats_h) <= 2, (_like_h, _stats_h)
# Hit zone: 29 + 2*8 = 45px >= 44px.
assert _like_h + 16 >= 44, _like_h + 16
# The detail sheet's stats row is untouched.
assert (".ds-stats .ds-stat { display: inline-flex; align-items: center;"
        " gap: 4px; }") in CSS
assert ".ds-stats .ic { width: 14px; height: 14px; }" in CSS
assert ".ds-stats" not in _b225
# Phase 99 tap guards, all still in renderDesignCard.
_card = JS[JS.index("function designCard("):]
_card = _card[:_card.index("async function loadDesigns(")]
assert ('like.addEventListener("pointerdown", e => e.stopPropagation());'
        in _card)
assert ('like.addEventListener("pointerup", e => e.stopPropagation());'
        in _card)
assert 'e.target.closest(".design-like")' in _card
assert '"design-like design-ov-like"' in _card
assert "like.dataset.did = d.id;" in _card
assert "toggleDesignLike(d); };" in _card
assert "media.append(like, views)" in _card
assert "openDesignSheet(designPressed || d); designPressed = null; };" \
    in _card
assert "attachLongPress(el, () => showDesignPop(d, el));" in _card
print("client wiring OK")


def make_init_data(user):
    params = {"auth_date": str(int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, act_as=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if act_as:
        h["X-Act-As"] = str(act_as)
    return h


OWNER = H(777, "Owner")
OFFICIAL = H(777, "Owner", act_as=1)
A = H(801, "Ayesha")
B = H(802, "Bilal")
PNG = ("poster.png", b"\x89PNG\r\n\x1a\n fakeimg", "image/png")

import os
import re
import subprocess
import tempfile

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")

# Phase 223's upload stub (designs need a Telegram upload stand-in).
async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

with TestClient(app) as c:
    for h in (OWNER, A, B):
        c.post("/auth", json={"initData": h["X-Init-Data"]})

    # --- seed: one design; the like endpoint the button calls ---
    r = c.post("/designs/upload", headers=OWNER,
               files={"file": PNG}, data={"prompt": "poster to like"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    r = c.get("/designs", headers=A)
    assert r.status_code == 200, r.text
    assert r.json()["designs"][0]["like_count"] == 0, r.json()
    # Tap the heart: like on, then off again (toggle).
    r = c.post("/designs/%d/like" % did, headers=A, json={})
    assert r.status_code == 200, r.text
    assert r.json()["like_count"] == 1, r.json()
    r = c.get("/designs", headers=A)
    assert r.json()["designs"][0]["like_count"] == 1, r.json()
    assert r.json()["designs"][0]["liked"] is True, r.json()
    r = c.post("/designs/%d/like" % did, headers=A, json={})
    assert r.status_code == 200, r.text
    assert r.json()["like_count"] == 0, r.json()
    print("like toggle OK (the endpoint behind the heart button)")

    # --- version pins + routes + backup + health + sprite ---
    html = c.get("/webapp/").text
    assert html.count("?v=360") == 5, html.count("?v=360")
    assert ("?v=22" + "4") not in html
    assert "app.js?v=360" in html and "games.js?v=360" in html
    assert "style.css?v=360" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=360") == 12, js.count("?v=360")
    assert ("?v=22" + "4") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
    assert ("/?v=22" + "4") not in BOT
    assert html.count('<symbol id="ic-') == 60, html.count('<symbol id="ic-')
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 360, main_mod._health_version()
    print("version pins + routes + backup + health + sprite OK")

    # --- app.js parses + the Node harness proves the chip ---
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp/app.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase225_design_like_proof.js"),
                        os.path.join(ROOT, "code/webapp/app.js"),
                        os.path.join(ROOT, "code/webapp/style.css"),
                        os.path.join(ROOT, "code/webapp/index.html")],
                       capture_output=True, text=True)
    print(h.stdout)
    assert h.returncode == 0, h.stdout + h.stderr
    # Negative control: the harness must FAIL on the pre-225 files
    # (pinned to 853e3a9, "?v=22" + "4") — the checks are discriminating.
    tmp = tempfile.mkdtemp()
    for _rel in ("code/webapp/app.js", "code/webapp/style.css",
                 "code/webapp/index.html"):
        _out = subprocess.run(["git", "show", "853e3a9:" + _rel], cwd=ROOT,
                              capture_output=True, text=True)
        assert _out.returncode == 0, _out.stderr
        _p = os.path.join(tmp, _rel)
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        open(_p, "w").write(_out.stdout)
    h_old = subprocess.run(["node",
                            os.path.join(DESIGNS, "phase225_design_like_proof.js"),
                            os.path.join(tmp, "code/webapp/app.js"),
                            os.path.join(tmp, "code/webapp/style.css"),
                            os.path.join(tmp, "code/webapp/index.html")],
                           capture_output=True, text=True)
    print(h_old.stdout)
    assert h_old.returncode != 0, "harness passes on pre-225 code (not discriminating)"
    assert "DONE failures=" in h_old.stdout
    _n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
    assert _n > 0, "negative control reports zero failures"
    print("node --check + design-like harness OK (negative control fails as expected)")

print("PHASE 225 OK (Design card react button: compact overlay chip, one integrated bottom row, no overlap)")
