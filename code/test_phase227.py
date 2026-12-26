"""Phase-227 tests: Nexa unslop, variant A (quiet chrome).

Owner order (Nov 30, 09:12 Dhaka): the full unslop treatment for
the WHOLE site; variant A picked Nov 30, 11:57. Feed (221) and
Me+Profile (222) are done; Nexa is next in the Phase 220 ranked
order. The audit (19 items, in the patch docstring) is fixed by
this phase: pink stage wash + blob radius + looping bob gone;
me bubble and Send use the Post-button pair (acctext on card,
>= 4.5 on all 33 shades, proved by the Node harness from the
real deriveTheme()); chips carry line icons, not emoji; copy is
one plain sentence; weights <= 600; 4px grid; 12px radii.
Behaviour unchanged: text-only, 25 s Gemini budget, 30 s client
abort, the 4 unbuilt activities stay unbuilt, mascot kept, no
new routes or tables, sprite stays 39."""

import hashlib, hmac, json, os, re, time, urllib.parse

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

EMOJI_RE = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF]")

# --- 1. CSS: the Phase 227 block (bounded slice). ----------------------
_b227 = CSS[CSS.index("Phase 227"):CSS.index("Phase 356 Portfolio")]
_b227 = _b227[:_b227.index("Phase 70: no long-press menus anywhere")]
assert "Phase 69: Nexa, the AI assistant" not in CSS, "old block title survives"
assert ".nexa-stage.blob" not in CSS, "blob rule survives"
assert ".blob {" in CSS, "generic blob rule lost (suggest-card uses it)"
# The new theme mapping (exact literals from the 227 block).
assert "#view-assistant .view-title { font-weight: 600; }" in _b227
assert ".nexa-stage { text-align: center; border-radius: 16px;" in _b227
assert ".nexa-stage {" in _b227 and \
    "background: var(--t-card, #FFFBFC);" in _b227 and \
    "border: 1px solid var(--t-line, rgba(58, 46, 51, .12));" in _b227
assert "#nexa-img { height: 232px; max-width: 78%; object-fit: cover;\n  border-radius: 12px; }" in _b227
assert ".nexa-name { font-weight: 600; font-size: 20px;" in _b227
assert ".nexa-status { font-size: 12px; color: var(--ink-dim, #8A6D7B);" in _b227
assert ".nexa-msg { max-width: 82%; padding: 8px 12px; border-radius: 16px;\n  font-size: 14px;" in _b227
assert ".nexa-msg.me { align-self: flex-end; color: var(--t-card, #FFFBFC);\n  font-weight: 600; background: var(--t-acctext, #2F7FBF);" in _b227
assert ".nexa-msg.bot { align-self: flex-start; background: var(--t-card, #FFFBFC);\n  border: 1px solid var(--t-line, rgba(58, 46, 51, .12));" in _b227
assert ".nexa-chip { display: inline-flex; align-items: center; gap: 6px;\n  padding: 8px 12px; border-radius: 12px;" in _b227
assert ".nexa-chip svg.ic { width: 14px; height: 14px; }" in _b227
assert "#nexa-input { flex: 1; min-width: 0; padding: 12px 16px;\n  border-radius: 12px;" in _b227
assert ".nexa-sendbtn { padding: 12px 16px; border-radius: 12px;\n  border: none; font-weight: 600;" in _b227
assert ".nexa-sendbtn {" in _b227 and \
    "color: var(--t-card, #FFFBFC);\n  background: var(--t-acctext, #2F7FBF); }" in _b227
assert ".gb-nexa-sub { font-size: 11px; font-weight: 600;\n  color: var(--ink-dim, #8A6D7B); }" in _b227
# Nothing slop-shaped survives in the block.
for _bad in ("gradient", "box-shadow", "animation", "@keyframes",
             "font-style: italic", "font-weight: 800", "font-weight: 700",
             "999px", "#FFE4F0", "#B03072", "#F6C9DC", "#C2438B", "#FFE3F0",
             "nexaBob", "nexaTalk", "nexa-voicebtn", "nexa-hear",
             "12.5px", "14.5px", "9px 13px", "7px 13px", "18px 10px",
             "21px", "border-radius: 24px", "border-radius: 22px",
             "border-radius: 18px", "margin-bottom: 10px",
             "margin-bottom: 6px", "margin-top: 10px"):
    assert _bad not in _b227, f"slop survives in Nexa block: {_bad}"
# Theme-var discipline: every hex in the block sits inside a var()
# fallback — strip comments and var(...) spans, then no hex
# colour remains. (ID selectors like #view-assistant contain a #
# too — match hex digits only, not bare #.)
_nocom = re.sub(r"/\*[\s\S]*?\*/", "", _b227)
_stripped = re.sub(r"var\([^)]*\)", "var()", _nocom)
assert not re.search(r"#[0-9A-Fa-f]{3,8}\b", _stripped), _stripped
print("1. CSS: Phase 227 Nexa block OK")


# --- 2. JS: the Nexa region (Phase 69 -> Phase 70). --------------------
_js69 = JS[JS.index("// ---------- Phase 69:"):]
_js69 = _js69[:_js69.index("// ---------- Phase 70:")]
# Life statuses are plain sentences now (poses kept).
for _plain in ("Nexa is working", "Nexa is cooking", "Nexa is studying",
               "Nexa is at the gym", "Nexa is cleaning her room",
               "Nexa is out running", "Nexa is watering her plants",
               "Nexa is painting", "Nexa is playing guitar",
               "Nexa is doing yoga"):
    assert _plain in _js69, f"life status lost: {_plain}"
for _emo in ("💻", "🍳", "📚", "🏋️", "🧹", "🏃", "🌿", "🎨", "🎸", "🧘"):
    assert _emo not in _js69, f"life emoji survives: {_emo}"
assert EMOJI_RE.search(_js69) is None, "emoji survives in Nexa JS region"
# Greeting: one plain sentence, no greeting headline.
assert "Hi! I'm Nexa" not in JS, "old greeting survives"
assert '"Ask me about posts, points, tasks or designs "' in JS
# Behaviour unchanged: /assistant/chat, 30 s client budget, honest
# slow state, poses switch.
assert '"/assistant/chat"' in _js69
assert "timeoutMs: 30000" in _js69
assert '"Nexa is slow right now' in _js69
assert '"nexa/" + p + ".webp"' in _js69
# Text-only: no voice anywhere near Nexa.
assert "nexa-voice" not in JS and "voicebtn" not in JS
assert "voicebtn" not in CSS
# The 4 unbuilt activities stay unbuilt (test_phase74 pattern).
for img in ("life-dance", "life-dancing", "life-kitten", "life-cycle",
            "life-cycling", "life-tea"):
    assert img not in JS, f"unbuilt activity present: {img}"
for word in ("dancing", "kitten", "cycling"):
    assert word not in JS, f"unbuilt activity word present: {word}"
# The mascot signature is untouched.
assert "MASCOT_TIPS_GENERAL" in JS and "MASCOT_TIPS_BY_VIEW" in JS
assert 'id="mascot-btn"' in HTML and 'id="mascot-canvas"' in HTML
print("2. JS: Nexa region plain + behaviour guards OK")


# --- 3. HTML: the assistant section + sidebar card. --------------------
_sec = HTML[HTML.index('<section id="view-assistant"'):]
_sec = _sec[:_sec.index("</section>") + len("</section>")]
assert EMOJI_RE.search(_sec) is None, "emoji survives in assistant section"
assert "Nexa · AI Assistant</h2>" in _sec
assert 'class="nexa-stage"' in _sec and "nexa-stage blob" not in _sec
for _ic in ("#ic-message-circle", "#ic-star", "#ic-camera", "#ic-coins"):
    assert _ic in _sec, f"chip icon missing: {_ic}"
for _label in ("Say hi</button>", "Points?</button>",
               "Posting?</button>", "Monetization?</button>"):
    assert _label in _sec, f"chip label lost: {_label}"
assert "Chat with me</span>" in HTML
assert "Chat with me 💬" not in HTML
print("3. HTML: assistant section + sidebar card OK")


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
    # --- version pins + routes + backup + health + sprite ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5, html.count("?v=361")
    assert ("?v=27" + "0") not in html
    assert "app.js?v=361" in html and "games.js?v=361" in html
    assert "style.css?v=361" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=361") == 12, js.count("?v=361")
    assert ("?v=27" + "0") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
    assert ("/?v=22" + "9") not in BOT
    assert html.count('<symbol id="ic-') == 60, html.count('<symbol id="ic-')
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 361, main_mod._health_version()
    # Text-only, server side: the voice routes are gone (Phase 183).
    assert "/assistant/reply" not in paths
    assert "/assistant/speak" not in paths
    assert "/assistant/chat" in paths and "/assistant/status" in paths
    print("version pins + routes + backup + health + sprite OK")

    # --- app.js parses + the Node harness proves the unslop ---
    r = subprocess.run(["node", "--check",
                        os.path.join(ROOT, "code/webapp/app.js")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    h = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase227_nexa_proof.js"),
                        os.path.join(ROOT, "code/webapp/app.js"),
                        os.path.join(ROOT, "code/webapp/style.css"),
                        os.path.join(ROOT, "code/webapp/index.html")],
                       capture_output=True, text=True)
    print(h.stdout)
    assert h.returncode == 0, h.stdout + h.stderr
    # Negative control: the harness must FAIL on the pre-227 files
    # (pinned to 2f6d205, "?v=25" + "8") — the checks are discriminating.
    tmp = tempfile.mkdtemp()
    for _rel in ("code/webapp/app.js", "code/webapp/style.css",
                 "code/webapp/index.html"):
        _out = subprocess.run(["git", "show", "2f6d205:" + _rel], cwd=ROOT,
                              capture_output=True, text=True)
        assert _out.returncode == 0, _out.stderr
        _p = os.path.join(tmp, _rel)
        os.makedirs(os.path.dirname(_p), exist_ok=True)
        open(_p, "w").write(_out.stdout)
    h_old = subprocess.run(["node",
                            os.path.join(DESIGNS, "phase227_nexa_proof.js"),
                            os.path.join(tmp, "code/webapp/app.js"),
                            os.path.join(tmp, "code/webapp/style.css"),
                            os.path.join(tmp, "code/webapp/index.html")],
                           capture_output=True, text=True)
    print(h_old.stdout)
    assert h_old.returncode != 0, "harness passes on pre-227 code (not discriminating)"
    assert "DONE failures=" in h_old.stdout
    _n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
    assert _n > 0, "negative control reports zero failures"
    print("node --check + nexa harness OK (negative control fails as expected)")

print("PHASE 227 OK (Nexa unslop, variant A)")
