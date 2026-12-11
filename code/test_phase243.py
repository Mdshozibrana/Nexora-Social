"""Phase-243 tests: composer sheets unslop (variant A, quiet chrome).
The LAST screen in the unslop queue — this closes the programme.
Audit findings, all fixed: sidebar glass menu, 19 emoji labels
(search, home, videos, trending, design, games, nearby, messages,
notifications, daily tasks, leaderboard, saved, shared, profile,
settings, My QR, admin, act-as-official, log out); no log-out
symbol (new ic-log-out, sprite 60 -> 61); attach chip photo /
video prefixes; composer status lines (photo prompt x2, clock x3,
chart x4, floppy draft hint, memo + gear + calendar pointers,
video x3); reelCard rail (repost line, like hearts, comment,
repost, tip star, views eye); Tip sheet star title / chips / done
title; Insights chart title + eye / heart / comment / repost /
star totals; follow-list people / user titles; mascot tip star /
heart / comment references; composer card padding 10, Feed card
radius 16, tool button radius 10, attach-chip radius 8, Post
radius 10, act-as button radius 8 + padding 6/10, generic composer
button wash + weight over 600 + glow shadows, schedule-send rides
the wash, tool button dark slate pill, toggle-on wash, attach-chip
pastel tint + pill, status padding 6/4/0, poll gap 6 + inputs
padding 8/10 radius 10, progress pill radius, progress busy
repeating wash stripes; sheet radius 18 / 30 + heavy shadow +
padding 8/12/16, sheet title weight over 600 + padding 8/6/2,
sheet row padding 13/6, pick row gap 10 + padding 9/6, pick-send
pill + weight over 600 + wash, saved-new gap 6 + input padding
6/8 radius 8, edit textarea radius 14 + padding 10/12 + margin
2/0/10 + pink focus, draft row padding 8/10 + margin-top 6 +
button padding 5/8; tip chip padding 10/14 + pill + weight over
600, active chip dark ink, custom input padding 10/12; insights
totals margin 10/0, total cell radius 14 + padding 10/6, number
weight over 600, label margin-top 2, chart gap 3 + padding 0/2,
bar wash, day margin-top 3, table margin 10/0 + cell padding 5/6;
reels side gap 16, act gap 2, 50px circles with no icon centring,
liked pink/red vs the Post pair, author name weight over 600,
shade padding 12/78/20/12, comments radius 16 / 26; sidebar panel
wash bg + radius 30 + heavy shadow + inset + padding 12/7, open
radius 28 + padding 16/12, collapsed padding 10/7, logo wash +
weight over 600 + radius 14 + glow shadow, dot wash, brand name
weight over 600, section label weight over 600 + margin 13/10/5,
toggle weight over 600 + shadow, head gap 9 + margin-bottom 10,
item pill + padding 10/9 + margin 2, active white wash + shadow +
inset + weight over 600, badge wash + weight over 600 + pill +
padding 2/6, search white wash, foot margin-top 14 + padding
10/8/4, foot name weight over 600; mascot button shadow, bubble
radius 14 + padding 10/30/10/12 + heavy shadow. New symbol
ic-log-out — sprite 60 -> 61.
1. Versions ?v=283, routes 231, backup 65, health 283, size ceiling.
2. Shell: sidebar items are line icons, Blood/Skills stay, sprite 60.
3. Client JS: composer statuses plain, attach chip + reelCard +
   Tip / Insights / follow-list titles are icons, mascot tips plain,
   vendor URLs ?v=283.
4. CSS 243 block: no wash/pills/heavy weights, key rules; old
   Phase 143/150/221 rules byte-identical; kept items stay.
5. Live composer probe: draft save/list/delete + schedule
   create/list (behaviour unchanged).
6. Node harness: positive + negative control.
7. Served assets carry the composer strings.
UNCHANGED (guarded here): Blood + Skills emoji everywhere; plain-
text check marks (Attached / Scheduled / Posted / Draft saved /
Sent / Following); close / menu / share text symbols; the reel
shade wash (video legibility, functional); the 50px reel circles
(touch targets); the sidebar blur (owner's P39 reference); the
mascot fallback sky fill; the heart-pop feedback; the composer-row
wrap fix (143) + label sizes (150); status-line wording (emoji
dropped, meaning kept); the 236 upload retry + 401 handling;
English-only state (237); entry-screen, Trending, Saved, Shared,
Tasks, QR, Leaderboard, Admin + story-viewer emoji (other
screens' passes); the reel-sound button (Videos view chrome, not
the card); Help "Ask Nexa" (already a line icon, 233); the drafts
box (already a line icon, 123); the share picker (already plain);
the options sheet (already icon rows); routes 231, backup 65.
Plain script (run.sh runs it directly).
"""
import datetime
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase243.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase243.db"):
    os.remove("test_phase243.db")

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


# --- 1. Version pins: ?v=283, routes 231, backup 65, health 283. --------
assert HTML.count("?v=283") == 5, HTML.count("?v=283")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=283") == 4, JS.count("?v=283")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=283"' in BOT
assert ("/?v=24" + "4") not in BOT
assert "games.js?v=283" in HTML
assert "style.css?v=283" in HTML
assert _health_version() == 283, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 231, len(paths)
assert len(_BACKUP_TABLES) == 65, len(_BACKUP_TABLES)
assert len(JS) < 680000, len(JS)
print("1. version ?v=283, routes 231, backup 65, health 283, size OK")

# --- 2. Shell: sidebar items are line icons, sprite 60. ------------------
_gb = HTML[HTML.index('<aside id="glassbar">'):HTML.index("</aside>", HTML.index('<aside id="glassbar">'))]
# The sidebar slice carries no sidebar emoji label at all — only the
# Blood + Skills carve-outs stay.
for _e in ("🔍", "🏠", "▶", "🔥", "🎨", "🎮", "📍", "💬", "🔔", "⭐",
           "🏆", "🔖", "📥", "👤", "⚙", "🔳", "🛡", "📣", "🚪"):
    assert _e not in _gb, f"sidebar emoji survives: {_e}"
assert "🩸" in _gb and "🤝" in _gb, "Blood/Skills carve-out gone from sidebar"
for _go, _ic in (
        ("search", "search"), ("feed", "home"), ("videos", "play"),
        ("trending", "trending-up"), ("designs", "palette"),
        ("games", "gamepad"), ("nearby", "pin"),
        ("messages", "message-circle"), ("notifications", "bell"),
        ("tasks", "star"), ("leaderboard", "trophy"),
        ("saved", "bookmark"), ("shared", "download"),
        ("profile", "user"), ("settings", "settings"),
        ("qr", "grid")):
    assert (f'data-go="{_go}"><span class="gb-ic"><svg class="ic" '
            f'aria-hidden="true"><use href="#ic-{_ic}"/></svg></span>') in HTML, _go
assert '<button class="gb-item" id="gb-admin" data-go="admin" hidden><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-shield"/></svg></span><span class="gb-label">Admin Panel</span></button>' in HTML
assert '<button class="gb-item" id="gb-official" hidden><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-megaphone"/></svg></span><span class="gb-label">Act as Official</span></button>' in HTML
assert '<button class="gb-item" id="gb-logout"><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-log-out"/></svg></span><span class="gb-label">Log out</span></button>' in HTML
# Blood + Skills keep their emoji; Habits was already a line icon.
assert '<button class="gb-item" data-go="blood"><span class="gb-ic">🩸</span><span class="gb-label">Blood</span></button>' in HTML
assert '<button class="gb-item" data-go="skills"><span class="gb-ic">🤝</span><span class="gb-label">Skills</span></button>' in HTML
assert '<button class="gb-item" data-go="habits"><span class="gb-ic"><svg class="ic" aria-hidden="true"><use href="#ic-check"/></svg></span><span class="gb-label">Habits</span></button>' in HTML
# Nexa rail item is an image, untouched.
assert 'class="gb-item gb-nexa" data-go="assistant"><img class="gb-nexa-img" src="nexa/idle.webp" alt="Nexa">' in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for _sym in ("ic-search", "ic-home", "ic-play", "ic-trending-up",
             "ic-palette", "ic-gamepad", "ic-pin", "ic-message-circle",
             "ic-bell", "ic-star", "ic-trophy", "ic-bookmark",
             "ic-download", "ic-user", "ic-settings", "ic-grid",
             "ic-shield", "ic-megaphone", "ic-log-out"):
    assert f'<symbol id="{_sym}"' in HTML, _sym
assert '<symbol id="ic-log-out" viewBox="0 0 24 24"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></symbol>' in HTML
print("2. shell sidebar items are icons, Blood/Skills stay, sprite 60 OK")

# --- 3. Client JS: statuses plain, chips/rails/sheets are icons. --------
# Attach chip: icon span + text node (the file name stays a text node).
assert '  chip.textContent = "";' in JS
assert '  ic.innerHTML = icon(composerFiles.length > 1' in JS
assert '    : composerFile.type.startsWith("video") ? "film" : "image");' in JS
assert '  chip.append(ic, document.createTextNode(' in JS
assert 'chip.textContent = "🖼 " + composerFiles.length + " photos ";' not in JS
assert 'composerFile.type.startsWith("video") ? "🎬 " : "🖼 "' not in JS
# Composer status lines: wording kept, emoji dropped (the check
# marks are plain-text marks, not emoji labels — they stay).
assert 'composerStatus("Write something first, then save it as a draft");' in JS
assert 'composerStatus("Draft saved ✓ — find it under My drafts in Settings.");' in JS
assert 'composerStatus("Write something or attach a photo/video first");' in JS
assert 'composerStatus("Scheduling with a photo/video isn\'t supported yet — post it now, or remove the attachment to schedule the text");' in JS
assert 'composerStatus("Polls can\'t be scheduled — post it now, or clear the poll");' in JS
assert 'composerStatus("Pick a date and time first");' in JS
assert 'composerStatus("Pick a time at least 5 minutes from now");' in JS
assert '". See Scheduled in Settings.");' in JS
assert 'composerStatus("A poll needs a question and at least 2 options");' in JS
assert 'composerStatus("Posted without the poll — polls only go with text posts");' in JS
# Phase 255: the 202 branch now serves photos too — one ternary
# picks the photo or the video wording (video wording unchanged).
assert 'const isPhoto = res.kind === "photo";' in JS
assert 'lab.textContent = isPhoto ? "Processing photo…" : "Processing video…";' in JS
assert ': "Video received! It\'s being processed — the bot will message you when it\'s live in Videos.");' in JS
assert ': "Video received — the bot will message you when it\'s live in Videos.");' in JS
assert '? "Photo received! It\'s being processed — the bot will message you when it\'s live in the Feed."' in JS
for _old in ('composerStatus("Write something or attach a photo/video first 📷");',
             'composerStatus("Write something first, then save it as a draft 💾");',
             'composerStatus("Draft saved ✓ — find it under 📝 My drafts in ⚙️ Settings.");',
             'composerStatus("Polls can\'t be scheduled — post it now, or clear the poll 📊");',
             'composerStatus("A poll needs a question and at least 2 options 📊");',
             'composerStatus("Posted without the poll — polls only go with text posts 📊");',
             'lab.textContent = "🎬 Processing video…";',
             'setStatus("🎬 Video received! It\'s being processed — the bot " +',
             'composerStatus("🎬 Video received — the bot will message " +',
             '". See 📅 Scheduled in ⚙️ Settings.");',
             'composerStatus("Pick a date and time first 🕐");',
             'composerStatus("Pick a time at least 5 minutes from now 🕐");',
             'composerStatus("Scheduling with a photo/video isn\'t supported yet — post it now, or remove the attachment to schedule the text 🕐");',
             '// (question + 2–4 options, hidden until 📊 is tapped) and',
             '// 💾 Draft, which keeps the text for later.'):
    assert _old not in JS, f"composer emoji survives: {_old}"
# The composer slice (composerStatus .. the Post handler) carries no
# composer emoji at all.
_js_c = JS[JS.index("function composerStatus"):JS.index('$("composer-post").onclick')]
for _e in ("🖼", "🎬", "📷", "🕐", "📊", "💾", "📝", "⚙️", "📅"):
    assert _e not in _js_c, f"composer emoji survives in the slice: {_e}"
# reelCard rail: icons (the Feed card's own like/comment/repost
# buttons keep their own code — these pins are the reel ones).
assert '    rpIc.innerHTML = icon("repeat");' in JS
assert '    rp.append(rpIc, document.createTextNode(" " + p.reposted_by_name + " reposted"));' in JS
assert '    likeBtn.innerHTML = icon("heart");' in JS
assert '  cBtn.innerHTML = icon("message-circle");' in JS
assert '    rBtn.innerHTML = icon("repeat");' in JS
assert '    sBtn.innerHTML = icon("bookmark");' in JS  # 282: rail tip star -> save bookmark
assert '  vBtn.innerHTML = icon("eye");' in JS
for _old in ('    rp.textContent = "🔁 " + p.reposted_by_name + " reposted";',
             '    likeBtn.textContent = p.liked ? "❤️" : "🤍";',
             '  cBtn.textContent = "💬";',
             '    rBtn.textContent = "🔁";',
             '  tBtn.textContent = "⭐";',
             '  vBtn.textContent = "👁";',
             "  // Phase 118: repost — same toggle as the Feed's 🔁 button.",
             "  // Phase 31: the 👁 unique-view count, under comments."):
    assert _old not in JS, f"reelCard emoji survives: {_old}"
# The reelCard slice carries no reel emoji at all.
_js_r = JS[JS.index("function reelCard(p)"):JS.index("// ------------------------------------------------------- options sheet ---")]
for _e in ("🔁", "❤️", "🤍", "💬", "⭐", "👁"):
    assert _e not in _js_r, f"reelCard emoji survives in the slice: {_e}"
# Tip sheet: star title / chips / done title are icons.
assert '  tic.innerHTML = icon("star");' in JS
assert '  title.append(tic, document.createTextNode(" Tip " + (target.name || "this creator")));' in JS
assert '    b.innerHTML = n + " " + icon("star");' in JS
assert '      done.innerHTML = icon("star") + " Invoice sent — pay in the bot chat";' in JS
assert '  title.textContent = "⭐ Tip " + (target.name || "this creator");' not in JS
assert '    b.textContent = n + " ⭐";' not in JS
assert '      done.textContent = "⭐ Invoice sent — pay in the bot chat";' not in JS
# Insights sheet: chart title + icon totals.
assert '  title.innerHTML = icon("chart-bar") + " Insights";' in JS
assert '    [["eye", t.views, "Views"], ["heart", t.likes, "Likes"],' in JS
assert '     ["message-circle", t.comments, "Comments"], ["repeat", t.reposts, "Reposts"],' in JS
assert '     ["star", t.tips_stars, "Tips"]].forEach(([ic, n, label]) => {' in JS
assert '      v.innerHTML = icon(ic) + " " + n;' in JS
assert '  title.textContent = "📊 Insights";' not in JS
assert '    [["👁", t.views, "Views"], ["🤍", t.likes, "Likes"],' not in JS
assert '      v.textContent = ic + " " + n;' not in JS
# Follow-list sheet: people / user titles are icons.
assert '  title.innerHTML = kind === "followers" ? icon("users") + " Followers"' in JS
assert '    : icon("user") + " Following";' in JS
assert '  title.textContent = kind === "followers" ? "👥 Followers"' not in JS
# Mascot tips: star / heart / comment references are words now;
# the Skills handshake tip stays (carve-out).
assert JS.count('  "Tap the star on any post to tip its author with Stars — tips start at 10 Stars.",') == 2, \
    JS.count('  "Tap the star on any post to tip its author with Stars — tips start at 10 Stars.",')
assert '    "The rail on the right is for liking and commenting — tap the heart or comment button.",' in JS
assert '  "Tap the ⭐ on any post to tip its author with Stars — tips start at 10 Stars.",' not in JS
assert '    "The rail on the right is for liking and commenting — tap ❤️ or 💬.",' not in JS
assert '"Tap 🤝 Connect on a card — the member is notified and a DM opens to arrange the swap.",' in JS
# Vendor URLs ride the new version (4: Leaflet x2, Mapillary x2);
# vendor loading itself is untouched (214).
for _u in ("vendor/leaflet/leaflet.js?v=283",
           "vendor/leaflet/leaflet.css?v=283",
           "vendor/mapillary/mapillary.js?v=283",
           "vendor/mapillary/mapillary.css?v=283"):
    assert _u in JS, _u
print("3. client statuses plain, chips/rails/sheets are icons OK")

# --- 4. CSS 243 block: quiet chrome, key rules, old rules intact. ---------
# Bounded at the next phase marker (or EOF while this is last).
assert CSS.count("Phase 243 — Composer sheets unslop") == 1
_start = CSS.index("Phase 243 — Composer sheets unslop")
_end = CSS.find("Phase 244", _start)
CSS243 = CSS[_start:_end if _end != -1 else None]
assert "linear-gradient" not in CSS243, "wash in the composer chrome"
assert "radial-gradient" not in CSS243, "wash in the composer chrome"
assert "999px" not in CSS243, "no pill radii in the composer chrome"
for w in ("font-weight: 700", "font-weight: 800", "font-weight: 900"):
    assert w not in CSS243, f"weight over 600 in the composer chrome: {w}"
assert ".composer { padding: 12px; }" in CSS243
assert "#view-feed .composer { border-radius: 12px; }" in CSS243
assert "#view-feed .composer .tool-btn { border-radius: 12px; }" in CSS243
assert ".composer button { background: var(--t-acctext, #2F7FBF); color: #fff; font-weight: 600; box-shadow: none; border-radius: 12px; }" in CSS243
assert "#composer-post { border-radius: 12px; }" in CSS243
assert "#composer-sched-send { background: var(--t-acctext, #2F7FBF); color: #fff; font-weight: 600; border-radius: 12px; box-shadow: none; }" in CSS243
assert "#view-feed .composer-as button { border-radius: 12px; padding: 8px 12px; }" in CSS243
assert "#view-feed .attach-chip { border-radius: 12px; }" in CSS243
assert ".attach-chip svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in CSS243
assert ".composer-status { padding: 8px 4px 0; }" in CSS243
assert ".composer-poll { gap: 8px; }" in CSS243
assert ".composer-poll input { padding: 8px 12px; border-radius: 12px; }" in CSS243
assert ".tool-btn.on { background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS243
assert ".up-progress { border-radius: 12px; }" in CSS243
assert "#composer-progress-fill.busy { background: var(--t-acctext, #2F7FBF); }" in CSS243
assert "#reel-sheet { border-radius: 12px 12px 0 0; padding: 12px; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
assert ".sheet-title { font-weight: 600; padding: 8px 8px 4px; }" in CSS243
assert ".sheet-title svg.ic { width: 16px; height: 16px; vertical-align: -3px; margin-right: 4px; }" in CSS243
assert ".sheet-row { padding: 12px 8px; }" in CSS243
assert ".pick-row { gap: 8px; padding: 8px; }" in CSS243
assert ".pick-send { border-radius: 12px; padding: 8px 16px; font-weight: 600; background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS243
assert ".saved-new-row { gap: 8px; }" in CSS243
assert ".saved-new-row input { padding: 8px; border-radius: 12px; }" in CSS243
assert ".sheet-edit-ta { border-radius: 12px; padding: 12px; margin: 4px 0 12px; }" in CSS243
assert ".sheet-edit-ta:focus { border-color: var(--t-acctext, #2F7FBF); }" in CSS243
assert ".draft-row { margin-top: 8px; padding: 8px 12px; }" in CSS243
assert ".draft-row button { padding: 4px 8px; }" in CSS243
assert ".tip-chip { padding: 8px 12px; border-radius: 12px; font-weight: 600; }" in CSS243
assert ".tip-chip svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in CSS243
assert ".tip-chip.active { background: var(--t-acctext, #2F7FBF); color: #fff; }" in CSS243
assert ".tip-custom { padding: 12px; }" in CSS243
assert ".ins-totals { margin: 12px 0; }" in CSS243
assert ".ins-total { border-radius: 12px; padding: 12px 8px; }" in CSS243
assert ".ins-num { font-weight: 600; }" in CSS243
assert ".ins-num svg.ic { width: 14px; height: 14px; vertical-align: -2px; }" in CSS243
assert ".ins-label { margin-top: 4px; }" in CSS243
assert ".ins-chart { gap: 4px; padding: 0; }" in CSS243
assert ".ins-bar { background: var(--t-acctext, #2F7FBF); }" in CSS243
assert ".ins-day { margin-top: 4px; }" in CSS243
assert ".ins-table { margin: 12px 0; }" in CSS243
assert ".ins-table th, .ins-table td { padding: 8px; }" in CSS243
assert ".reel-side { gap: 12px; }" in CSS243
assert ".reel-act { gap: 4px; }" in CSS243
assert ".reel-act button { display: flex; align-items: center; justify-content: center; }" in CSS243
assert ".reel-act button svg.ic { width: 22px; height: 22px; }" in CSS243
assert ".reel-act button.liked { background: var(--t-acctext, #2F7FBF); }" in CSS243
assert ".reel-repost svg.ic { width: 12px; height: 12px; vertical-align: -1px; margin-right: 4px; }" in CSS243
assert ".reel-author .post-name { font-weight: 600; }" in CSS243
assert ".reel .comments { border-radius: 12px 12px 0 0; }" in CSS243
assert ".reel-shade { padding: 12px 76px 20px 12px; }" in CSS243
assert "#glassbar { border-radius: 12px; padding: 12px 8px; background: var(--t-card, #FFFBFC); border: 1px solid var(--t-line, rgba(0, 0, 0, .08)); box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
assert "#glassbar.open { border-radius: 12px; padding: 12px; }" in CSS243
assert "#glassbar:not(.open) { padding: 8px; }" in CSS243
assert ".gb-head { gap: 8px; margin-bottom: 8px; }" in CSS243
assert ".gb-logo { font-weight: 600; border-radius: 12px; background: var(--t-acctext, #2F7FBF); box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
assert "#gb-dot { background: var(--t-acctext, #2F7FBF); }" in CSS243
assert ".gb-name { font-weight: 600; }" in CSS243
assert ".gb-sec { font-weight: 600; margin: 12px 8px 4px; }" in CSS243
assert "#gb-toggle { font-weight: 600; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
assert ".gb-item { padding: 8px 12px; margin: 4px 0; border-radius: 12px; }" in CSS243
assert ".gb-item.active { background: var(--t-card, #FFFBFC); box-shadow: 0 2px 8px rgba(60, 120, 160, .06); font-weight: 600; color: #3A2E33; }" in CSS243
assert ".gb-ic svg.ic { width: 18px; height: 18px; vertical-align: -3px; }" in CSS243
assert ".gb-badge { background: var(--t-acctext, #2F7FBF); font-weight: 600; border-radius: 12px; padding: 4px 8px; }" in CSS243
assert ".gb-search { background: transparent; }" in CSS243
assert ".gb-foot { margin-top: 12px; padding: 12px 8px 4px; }" in CSS243
assert "#gb-foot-name { font-weight: 600; }" in CSS243
assert "#mascot-btn { box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
assert "#mascot-bubble { border-radius: 12px; padding: 12px 32px 12px 12px; box-shadow: 0 2px 8px rgba(60, 120, 160, .06); }" in CSS243
# The old rules stay byte-identical (their suites pin them); the
# 243 block overrides them (later file, equal specificity).
assert ".composer { display: flex; flex-direction: column; gap: 8px; padding: 10px; }" in CSS
assert ".composer .tool-btn { background: #334155; color: #F1F5F9;" in CSS
assert ".composer button { background: linear-gradient(135deg, #4f46e5, #7c3aed);" in CSS
assert ".composer button { background: #EC4899; color: #121212; font-weight: 700; }" in CSS
assert ".composer button { background: linear-gradient(145deg, #8ED4F7, #3E8FD0);" in CSS
assert ".attach-chip { background: #E7F3FB; border: 1px solid rgba(62,143,208,.25);" in CSS
assert ".tool-btn.on { background: #8ED4F7; }" in CSS
assert ".sheet-title { font-weight: 700; font-size: 16px; padding: 8px 6px 2px; }" in CSS
assert ".tip-chip { padding: 10px 14px; border-radius: 999px; border: 1px solid #E5D9C8; background: #FFFBFC; font-weight: 700; }" in CSS
assert "background: linear-gradient(180deg, #8ED4F7, #3E8FD0); min-height: 2px; }" in CSS
assert ".reel-act button.liked { background: #d81b60; }" in CSS
assert ".gb-logo { flex: none; width: 40px; height: 40px; border-radius: 14px;" in CSS
assert "  border: none; border-radius: 999px; background: transparent;" in CSS
assert ".gb-item.active { background: rgba(255, 255, 255, .8);" in CSS
assert ".gb-badge { flex: none; min-width: 20px; text-align: center;" in CSS
assert "#composer-post::after { animation: none; }" in CSS
assert ".composer-row { flex-wrap: wrap; min-width: 0; }" in CSS
assert ".composer-row #composer-draft, .composer-row #composer-schedule-toggle { font-size: 13px; padding: 7px 12px; }" in CSS
# Kept by design: the reel shade wash (video legibility), the 50px
# reel circles, the mascot fallback sky fill, the sidebar blur.
assert "  background: linear-gradient(transparent, rgba(0,0,0,.62));" in CSS
assert ".reel-act button { width: 50px; height: 50px; border-radius: 50%;" in CSS
assert "#mascot-fallback { position: absolute; inset: 0; background: #8ED4F7; border-radius: 50%; }" in CSS
assert "#glassbar { position: fixed; left: 8px; top: 50%; z-index: 80;" in CSS
assert "  backdrop-filter: blur(18px) saturate(1.5);" in CSS
print("4. CSS 243 block quiet chrome, key rules, old rules intact OK")

# --- 5. Live composer probe: draft + schedule round-trip. ----------------
with TestClient(app) as c:
    r = c.post("/auth", json={"initData": ALICE["X-Init-Data"]})
    assert r.status_code == 200, r.text
    r = c.post("/drafts", headers=ALICE, json={"text": "243 draft probe"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["text"] == "243 draft probe", d
    r = c.get("/drafts", headers=ALICE).json()
    assert [x["id"] for x in r["drafts"]] == [d["id"]], r
    r = c.delete(f"/drafts/{d['id']}", headers=ALICE)
    assert r.status_code == 200, r.text
    r = c.get("/drafts", headers=ALICE).json()
    assert r["drafts"] == [], r
    at = (datetime.datetime.now(datetime.timezone.utc) +
          datetime.timedelta(hours=1)).isoformat()
    r = c.post("/scheduled-posts", headers=ALICE,
               json={"text": "243 schedule probe", "scheduled_at": at})
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["status"] == "pending" and row["posted_post_id"] is None, row
    r = c.get("/scheduled-posts", headers=ALICE).json()
    assert [x["id"] for x in r["scheduled_posts"]] == [row["id"]], r
    r = c.delete(f"/scheduled-posts/{row['id']}", headers=ALICE)
    assert r.status_code == 200 and r.json()["status"] == "cancelled", r.text
    print("5. live draft + schedule round-trip (behaviour unchanged) OK")

# --- 6. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase243_composer_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node composer harness OK")
neg = "/tmp/phase243_neg"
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
    ["node", os.path.join(DESIGNS, "phase243_composer_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-243 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-243 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the composer strings. -------------------------
html = c.get("/webapp/").text
assert html.count("?v=283") == 5, html.count("?v=283")
assert ("?v=27" + "0") not in html
assert '<use href="#ic-log-out"/></svg></span><span class="gb-label">Log out</span></button>' in html
assert '<use href="#ic-search"/></svg></span><span class="gb-label">Search pages</span></button>' in html
assert '<span class="gb-ic">🔍</span>' not in html
assert '<span class="gb-ic">🚪</span>' not in html
assert '<span class="gb-ic">🩸</span><span class="gb-label">Blood</span>' in html
assert '<span class="gb-ic">🤝</span><span class="gb-label">Skills</span>' in html
served_js = c.get("/webapp/app.js").text
for marker in ('    likeBtn.innerHTML = icon("heart");',
               '  cBtn.innerHTML = icon("message-circle");',
               '    sBtn.innerHTML = icon("bookmark");',
               '  vBtn.innerHTML = icon("eye");',
               '      done.innerHTML = icon("star") + " Invoice sent — pay in the bot chat";',
               '  title.innerHTML = icon("chart-bar") + " Insights";',
               '  title.innerHTML = kind === "followers" ? icon("users") + " Followers"',
               'composerStatus("Write something first, then save it as a draft");',
               'composerStatus("Draft saved ✓ — find it under My drafts in Settings.");',
               "vendor/mapillary/mapillary.js?v=283"):
    assert marker in served_js, marker
for gone in ('    likeBtn.textContent = p.liked ? "❤️" : "🤍";',
             '  cBtn.textContent = "💬";',
             '  tBtn.textContent = "⭐";',
             '  title.textContent = "📊 Insights";',
             '  title.textContent = kind === "followers" ? "👥 Followers"',
             'composerStatus("Write something first, then save it as a draft 💾");',
             "maplibre",
             "mapillary.js?v=24" + "2"):
    assert gone not in served_js, gone
print("7. served shell + app.js carry the composer strings OK")

print("PHASE 243 OK")
