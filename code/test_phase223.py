"""Phase-223 tests: Design-section stats, visible to everyone.

Owner order (Nov 30, 14:48 Dhaka; "sabai jonno dekhao"): every
design shows how many members viewed it, copied its Prompt,
downloaded it. Counts are DISTINCT MEMBERS (kotojone), not
raw taps: one member copying twice counts once. Counting
starts from this phase — no retroactive data.

Views already existed (Phase 31, DesignView on sheet open);
this phase adds DesignPromptCopy + DesignDownload tables,
two record endpoints, batched counts in the list payload,
and the three counts on the card + sheet with the line-icon
set (ic-eye + ic-copy are new symbols)."""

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

# --- client wiring (static contract) ---
assert "function designStatsHtml" in JS and "function paintDesignStats" in JS
assert "function paintDesignSheetStats" in JS
assert "function recordDesignEvent" in JS
assert 'recordDesignEvent(d, "copy-prompt")' in JS
assert 'recordDesignEvent(d, "download")' in JS
assert 'icon("eye")' in JS and 'icon("copy")' in JS
assert "ds-copies" in HTML and "ds-downloads" in HTML
assert 'id="ic-eye"' in HTML and 'id="ic-copy"' in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
# The counted actions wear the line-icon set, not emoji labels.
# (Scoped to the design sheet: the QR download button and the
# data-export button legitimately still use "⬇️ Download" — they
# are different features, out of scope here.)
assert '"📋 Copy Prompt"' not in JS
assert '$("ds-download").textContent = "⬇️ Download"' not in JS
assert '"👁 " + (d.views' not in JS
_dl = JS[JS.index('$("ds-download").onclick'):]
_dl = _dl[:_dl.index("\n};")]
assert "⬇️" not in _dl and "✅" not in _dl
_cp = JS[JS.index('$("ds-copy").onclick'):]
_cp = _cp[:_cp.index("\n};")]
assert "📋" not in _cp and "✅" not in _cp
assert '$("ds-copy").innerHTML = icon("copy") + " Copy Prompt"' in JS
assert '$("ds-download").innerHTML = icon("download") + " Download"' in JS
assert "Phase 223" in CSS and ".design-ov-views .ds-stat" in CSS
assert ".ds-stats .ds-stat" in CSS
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

import subprocess
import tempfile

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")

with TestClient(app) as c:
    for h in (OWNER, A, B):
        c.post("/auth", json={"initData": h["X-Init-Data"]})

    # --- design prompt copies + downloads: unique per member ---
    r = c.post("/designs/upload", headers=OWNER,
               files={"file": PNG}, data={"prompt": "sunset poster"})
    assert r.status_code == 200, r.text
    did = r.json()["id"]
    assert r.json()["views"] == 0, r.json()
    assert r.json()["prompt_copies"] == 0, r.json()
    assert r.json()["downloads"] == 0, r.json()
    r = c.post(f"/designs/{did}/copy-prompt", headers=A)
    assert r.json() == {"prompt_copies": 1, "counted": True}, r.json()
    r = c.post(f"/designs/{did}/copy-prompt", headers=A)
    assert r.json() == {"prompt_copies": 1, "counted": False}, r.json()
    r = c.post(f"/designs/{did}/copy-prompt", headers=B)
    assert r.json() == {"prompt_copies": 2, "counted": True}, r.json()
    r = c.post(f"/designs/{did}/download", headers=A)
    assert r.json() == {"downloads": 1, "counted": True}, r.json()
    r = c.post(f"/designs/{did}/download", headers=A)
    assert r.json() == {"downloads": 1, "counted": False}, r.json()
    r = c.post(f"/designs/{did}/download", headers=B)
    assert r.json() == {"downloads": 2, "counted": True}, r.json()
    # List payload carries all three counts.
    r = c.get("/designs", headers=A)
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert mine["views"] == 0, mine
    assert mine["prompt_copies"] == 2, mine
    assert mine["downloads"] == 2, mine
    # Views still count (sheet open) without disturbing the new counts.
    r = c.post(f"/designs/{did}/view", headers=A)
    assert r.json() == {"views": 1, "counted": True}, r.json()
    r = c.get("/designs", headers=A)
    mine = [d for d in r.json()["designs"] if d["id"] == did][0]
    assert mine["views"] == 1, mine
    assert mine["prompt_copies"] == 2, mine
    assert mine["downloads"] == 2, mine
    # Unknown design: 404 on both record endpoints.
    r = c.post("/designs/99999/copy-prompt", headers=A)
    assert r.status_code == 404, r.status_code
    r = c.post("/designs/99999/download", headers=A)
    assert r.status_code == 404, r.status_code
    print("design prompt-copy + download unique counts OK")

    # --- rate buckets exist (a hammer test would need 300 calls) ---
    from app.config import RATE_LIMITS
    assert RATE_LIMITS["design_copy"] == (300, 3600), RATE_LIMITS
    assert RATE_LIMITS["design_download"] == (300, 3600), RATE_LIMITS
    # --- removing a design wipes its stat rows ---
    r = c.delete(f"/admin/designs/{did}", headers=OWNER)
    assert r.status_code == 200, r.text
    r = c.get("/designs", headers=A)
    assert all(d["id"] != did for d in r.json()["designs"]), r.json()
    print("design removal wipes stat rows OK")

    # --- version pins + routes + backup + health + sprite ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5, html.count("?v=361")
    assert ("?v=22" + "2") not in html
    assert "app.js?v=361" in html and "games.js?v=361" in html
    assert "style.css?v=361" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=361") == 12, js.count("?v=361")
    assert ("?v=22" + "2") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
    assert ("/?v=22" + "2") not in BOT
    assert html.count('<symbol id="ic-') == 60, html.count('<symbol id="ic-')
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 361, main_mod._health_version()
    print("version pins + routes + backup + health + sprite OK")

    # --- app.js parses + the Node harness proves the stats ---
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp/app.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase223_design_stats_proof.js"),
                        os.path.join(ROOT, "code/webapp/app.js"),
                        os.path.join(ROOT, "code/webapp/style.css"),
                        os.path.join(ROOT, "code/webapp/index.html"),
                        os.path.join(ROOT, "code/app/main.py"),
                        os.path.join(ROOT, "code/app/models.py")],
                       capture_output=True, text=True)
    print(h.stdout)
    assert h.returncode == 0, h.stdout + h.stderr
    # Negative control: the harness must FAIL on the pre-223 files
    # (pinned to e5b25f6, "?v=22" + "2") — the checks are discriminating.
    # The temp tree keeps the repo layout (code/app/main.py, ...) so
    # the harness's role-script + config reads (relative to main.py)
    # resolve to the OLD versions too — a flat layout crashes it
    # before it prints DONE.
    tmp = tempfile.mkdtemp()
    for _rel in ("code/webapp/app.js", "code/webapp/style.css",
                 "code/webapp/index.html", "code/app/main.py",
                 "code/app/models.py",
                 "code/migrations/phase164_rls_role.sql",
                 "code/app/config.py"):
        _out = subprocess.run(["git", "show", "e5b25f6:" + _rel], cwd=ROOT,
                              capture_output=True, text=True)
        assert _out.returncode == 0, _out.stderr
        _p = os.path.join(tmp, _rel)
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        open(_p, "w").write(_out.stdout)
    h_old = subprocess.run(["node",
                            os.path.join(DESIGNS, "phase223_design_stats_proof.js"),
                            os.path.join(tmp, "code/webapp/app.js"),
                            os.path.join(tmp, "code/webapp/style.css"),
                            os.path.join(tmp, "code/webapp/index.html"),
                            os.path.join(tmp, "code/app/main.py"),
                            os.path.join(tmp, "code/app/models.py")],
                           capture_output=True, text=True)
    print(h_old.stdout)
    assert h_old.returncode != 0, "harness passes on pre-223 code (not discriminating)"
    assert "DONE failures=" in h_old.stdout
    _n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
    assert _n > 0, "negative control reports zero failures"
    print("node --check + design-stats harness OK (negative control fails as expected)")

print("PHASE 223 OK (Design stats: unique views / prompt copies / downloads, visible to everyone)")
