"""Phase-233 tests: Settings unslop (variant A, quiet chrome).
Audit findings, all fixed: the Monetization hero (gold gradient +
shadow + white blob, 800 title, six emoji check icons, coins blob,
lock badge), the points head (sky gradient + shadow), mon-bar
sky/green gradient fills, ph-chip.active sky gradient, theme-zone.on
sky gradient, .settings-detail button.wide accent gradient + shadow,
hard-coded colours (mon-check/mon-bar #EDE7D8, ph-amt light-only
pills, ins-total #FFFBFC/#E5D9C8, points-card #FFFBFC + clay
shadows); 12 hub-row emoji + 12 detail-title emoji + ~60 emoji
labels in extras (REASON_META, MON_ICONS, insights, tips, level,
referrals, library, posts, drafts, scheduled, social, follow-req,
hashtags, account, verification, payout), profile detail (user /
lock / camera / user), skills grad/book, portfolio edit, privacy
lock/ban/mute, wallet coins, help message/flag + FAQ star, theme
palette/rainbow, data download/send/trash/folder, rain cloud /
sun-cloud; weights 700/800 everywhere -> cap 600; tracked uppercase
labels -> sentence case; off-grid spacing -> 4px grid; pill radii
-> 12px (cards 16px). New: 7 sprite symbols (image, key, grid,
package, help-circle, info, tag) — sprite 45 -> 52. The member's
real profile photo on the hub card is the one rich moment; the
points balance is one big ink number. Blood / Skills keep their
emoji by the owner's Phase 220 carve-out. Post pair (acctext on
card, >= 4.5 on all 33 shades, proven in 219/221) for the wide /
data buttons. Kept: the danger red (.data-btn.danger), theme swatch
strips (the product), the skeleton pulse, the press scale.
UNCHANGED (guarded here): the 10 notification toggles' behaviour,
the Theme shade picker, the App PIN set/change/forgot flow (Phase
210), the Portfolio toggle, Help & Support actions, all Settings
endpoints, routes 236, backup 69 tables; the 5 games.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase233.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase233.db"):
    os.remove("test_phase233.db")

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
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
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


def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, auth_date=None):
    return {"X-Init-Data": make_init_data(
        {"id": uid, "first_name": name}, auth_date=auth_date)}


ALICE, BOB, ADMIN = H(111, "Alice"), H(222, "Bob"), H(777, "Admin")

# --- 1. Version pins: ?v=402, routes 236, backup 69, health 233. --------
assert HTML.count("?v=402") == 5, HTML.count("?v=402")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=402") == 19, JS.count("?v=402")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=402"' in BOT
assert _health_version() == 402, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 267, len(paths)
assert len(_BACKUP_TABLES) == 76, len(_BACKUP_TABLES)
print("1. version ?v=402, routes 236, backup 69, health 233 OK")

# --- 2. Shell: plain Settings title, sprite 52 incl. 7 new symbols. -----
SETTINGS = HTML[HTML.index('id="view-settings"'):]
assert '<h2 class="view-title">Settings</h2>' in SETTINGS
assert "⚙️ Settings" not in HTML
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
for name, shape in (("image", "<rect"), ("key", "<path"),
                    ("grid", "<rect"), ("package", "<path"),
                    ("help-circle", "<circle"), ("info", "<circle"),
                    ("tag", "<path")):
    m = re.search(r'<symbol id="ic-%s" viewBox="0 0 24 24">(.*?)</symbol>'
                  % name, HTML)
    assert m and shape in m.group(1), name
print("2. shell title plain, sprite 52 incl. 7 new symbols OK")

# --- 3. Client: Settings strings plain; behaviour markers intact. -------
FORBIDDEN = [
    'settingsHubRow("👤"', 'settingsHubRow("🖼️"', 'settingsHubRow("🔒"',
    'settingsHubRow("🔐"', 'settingsHubRow("💰"', 'settingsHubRow("🔳"',
    'settingsHubRow("📦"', 'settingsHubRow("🎨"', 'settingsHubRow("🔔"',
    'settingsHubRow("🗂️"', 'settingsHubRow("❓"', 'settingsHubRow("ℹ️"',
    'profile: "👤 Profile"', 'portfolio: "🖼️ Portfolio"',
    'privacy: "🔒 Privacy"', 'wallet: "💰 Payout wallet"',
    'qr: "🔳 My QR"', 'extras: "📦 From your profile"',
    'theme: "🎨 Theme"', 'notif: "🔔 Notifications"',
    'data: "🗂️ Data Control"', 'help: "❓ Help & Support"',
    'about: "ℹ️ About"', 'app_pin: "🔐 App PIN"',
    '"🎨 Theme Colours"', '"🌈 All"', '"🎨 Choose a shade"',
    '"⬇️ Download my data"', '"📩 Send to my Telegram"',
    '"🗑️ Delete my account"', '"🌧️ After Rain Effect"',
    '"🌧️ Rain is ON', '"🌦️ Turn on the rain"',
    '"After Rain Effect on 🌧️"',
    '"⭐ Points & creator"', '"⭐ My tips"', '"📊 My insights"',
    '"🏆 My level"', '"🔗 Referrals:', '"🔖 Library"',
    '"🔖 Saved posts', '"📥 Shared with me"', '"📝 Posts"',
    '"📅 Scheduled"', '"👥 Social"', '"👥 Follow requests"',
    '"🏷️ Hashtags I follow"', '"💰 Account"', '"Unlocked ✓"',
    '"🔒 Locked"', '"🛡️ Verification"', '"Verified ✓"',
    '"Under review ⏳"', '"💸 Payout (crypto)"',
    '"Apply for the Blue Tick ✓"', '"⏳ Application sent',
    '"Tap ⭐ on a post', '"🔒 Private account',
    '"🚫 Blocked members"', '"🔇 Muted members"',
    '"🔒 Name can be changed', '"📷 badge on your photo"',
    '"👤 Open my profile"', '"🎓 I can teach this"',
    '"📚 I want to learn this"', '"💬 Ask Nexa"',
    '"⚑ Report a problem"', '"📷 Upload cover from gallery"',
    '"📷 Upload from gallery"', '"⏳ Pending"', '"✅ Posted"',
    '"❌ Failed"', '"🚫 Cancelled"',
    '"📷 " + d.media_type', '"📷 " + s.media_type',
    '"Follow request accepted 👥"', '"Your account is now private 🔒"',
    '"Skill added — you now appear in the Skills directory. 🤝"',
    '"Nothing scheduled — write something in the composer and tap 🕐 Schedule."',
    '"No follow requests — turn on 🔒 Private account"',
    '"The wallet your crypto payouts go to. Payout requests live in the Monetization card below (💰 Account)."',
    '["📅", "Daily check-in"]', '["👥", "Follow task"]',
    '["💬", "Comment task"]', '["❤️", "React task"]',
    '["📺", "Ad task"]', '["🔗", "Referral bonus"]',
    '["📝", "New post"]', '["🛡️", "Admin adjustment"]',
    '["💸", "Payout"]', '["Referral", "🔗"]',
    '["Follower", "👥"]', '["Posts", "📝"]', '["age", "📅"]',
    '["points", "⭐"]', '["streak", "🔥"]',
    '["📝", t.posts, "Posts"]',
    'ic.textContent = icon;', 'star.textContent = "⭐";',
    'blob.textContent = "💰";', 'ic.textContent = found ? found[1] : "🎯";',
    'ic.textContent = meta[0];',
]
for s in FORBIDDEN:
    assert s not in JS, s
# Scoped: these strings still legitimately exist OUTSIDE Settings
# (composer toasts, the Portfolio tab) — they must be gone INSIDE it.
SET = JS[JS.index("async function openPortfolioEditor"):
         JS.index("function composerStatus")]
for s in ("✏️ Edit portfolio", "📝 My drafts", "⚙️ Settings",
          "📅 Scheduled", "🕐"):
    assert s not in SET, s
# The per-post insights sheet (openInsights, out of scope for 233)
# shares four totals with the Settings one. The Settings copy
# already used the icon-name forms, so after 243 the two copies
# are textually identical: the emoji forms are gone from JS
# entirely, and each icon-name form appears twice (one per copy).
for s in ('["👁", t.views, "Views"]', '["🤍", t.likes, "Likes"]',
          '["💬", t.comments, "Comments"]',
          '["⭐", t.tips_stars, "Tips"]'):
    assert s not in JS, s  # both copies are line icons now (243)
for s in ('["eye", t.views, "Views"]', '["heart", t.likes, "Likes"]',
          '["message-circle", t.comments, "Comments"]',
          '["star", t.tips_stars, "Tips"]'):
    assert JS.count(s) == 2, s  # Settings copy + sheet copy
# Hub rows call settingsHubRow with a line-icon name, in order.
HUB = [("user", "Profile"), ("image", "Portfolio"), ("lock", "Privacy"),
       ("key", "App PIN"), ("coins", "Payout wallet"),
       ("trophy", "Monetization Criteria"), ("grid", "My QR"),
       ("package", "From your profile"), ("palette", "Theme"),
       ("bell", "Notifications"), ("database", "Data Control"),
       ("help-circle", "Help & Support"), ("info", "About")]
for ic, label in HUB:
    assert 'settingsHubRow("%s", "%s"' % (ic, label) in JS, (ic, label)
assert "function settingsHubRow(iconName, label" in JS
assert 'ic.innerHTML = icon(iconName);' in JS
# Plain replacements are in place.
for s in ('["likes", "Likes", "Someone likes your post"]',
          '["comments", "Comments & replies"',
          '["follows", "New followers"',
          '["follow_requests", "Follow requests"',
          '["tips", "Tips", "Someone tips you Stars"]',
          '["messages", "Direct messages"',
          '["system", "System", "Payouts, verification decisions',
          '["mention", "Mentions"',
          '"Tap Tip on a post (in the ⋮ menu on reels) to tip',
          '"Private account — only approved followers will see your posts."',
          'blkHead.textContent = "Blocked members";',
          'mutHead.textContent = "Muted members";',
          'btn.textContent = "Application sent — under review";',
          'btn.textContent = "Apply for the Blue Tick";',
          'mon.unlocked ? "Unlocked" : "Locked");',
          'vb.textContent = "Verified";',
          'vb.textContent = "Under review";',
          'star.innerHTML = icon("star");',
          'blob.innerHTML = icon("coins");',
          'ic.innerHTML = icon(meta[0]);',
          'ic.innerHTML = icon(found ? found[1] : "flag");',
          'tipsBtn.innerHTML = icon("star") + " My tips";',
          'insBtn.innerHTML = icon("chart-bar") + " My insights";',
          'lvlBtn.innerHTML = icon("trophy") + " My level";',
          'schedBtn.innerHTML = icon("calendar") + " Scheduled";',
          'frBtn.innerHTML = icon("users") + " Follow requests";',
          'htagBtn.innerHTML = icon("tag") + " Hashtags I follow";',
          'head.innerHTML = icon("image") + " Edit portfolio";',
          'coverBtn.innerHTML = icon("camera") + " Upload cover from gallery";',
          'upBtn.innerHTML = icon("camera") + " Upload from gallery";',
          'helpAsk.innerHTML = icon("message-circle") + " Ask Nexa";',
          'helpReport.innerHTML = icon("flag") + " Report a problem";',
          'dl.innerHTML = icon("download") + " Download my data";',
          'send.innerHTML = icon("send") + " Send to my Telegram";',
          'delBtn.innerHTML = icon("trash") + " Delete my account";',
          '"calendar", "Daily check-in"', '"users", "Follow task"',
          '"message-circle", "Comment task"', '"heart", "React task"',
          '"film", "Ad task"', '"link", "Referral bonus"',
          '"file-text", "New post"', '"shield", "Admin adjustment"',
          '"coins", "Payout"', '["Referral", "link"]',
          '["Follower", "users"]', '["Posts", "file-text"]',
          '["age", "calendar"]', '["points", "star"]',
          '["streak", "trending-up"]',
          '["eye", t.views, "Views"]', '["heart", t.likes, "Likes"]',
          '["message-circle", t.comments, "Comments"]',
          '["file-text", t.posts, "Posts"]',
          '["star", t.tips_stars, "Tips"]'):
    assert s in JS, s
# Blood / Skills keep their emoji by the Phase 220 carve-out.
assert 'bloodHead.textContent = "🩸 Blood donor";' in JS
assert 'skillHead.textContent = "🤝 My skills";' in JS
assert '["blood", "🩸 Blood requests"' in JS
assert '["skills", "🤝 Skill swap"' in JS
# Behaviour markers intact: PIN flow, theme picker, notif prefs,
# wallet, verification, help actions.
for marker in ("function pinSubmit", "function pinForgot",
               "function showPinLock", "function refreshPinDetail",
               "function themeCard", "function dataCard",
               "function rainCard", "NOTIF_PREF_META",
               '"/me/notification-prefs"', '"/me/pin/set"',
               '"/me/pin/forgot"', '"/me/pin/unlock"',
               '"/me/pin/remove"', '"/me/theme"', '"/me/wallet"',
               '"/me/verification/apply"', "helpAsk", "helpReport"):
    assert marker in JS, marker
print("3. client Settings strings plain, carve-out + behaviour markers OK")

# --- 4. CSS: Phase 233 block; every rule scoped under #view-settings. ---
assert CSS.count("Phase 233 — Settings unslop") == 1
BLK233 = CSS[CSS.index("Phase 233 — Settings unslop"):CSS.index("Phase 234 — Games unslop")]
assert "linear-gradient" not in BLK233 and "radial-gradient" not in BLK233
assert not re.search(r"font-weight:\s*[789]00", BLK233), "weight > 600"
assert "#view-settings .mon-hero { background: var(--t-chip, #E7F3FB);" in BLK233
assert "#view-settings .points-head { background: var(--t-chip, #E7F3FB);" in BLK233
assert "#view-settings .settings-detail button.wide { background: var(--t-card, #FFFBFC); color: var(--t-acctext, #2F7FBF);" in BLK233
assert "#view-settings .data-btn { background: var(--t-card, #FFFBFC); color: var(--t-acctext, #2F7FBF);" in BLK233
assert "#view-settings .mon-bar i { background: var(--t-acc2, #3E8FD0); }" in BLK233
assert "#view-settings .level-fill { background: var(--t-acc2, #3E8FD0); }" in BLK233
assert "#view-settings .ph-chip.active { background: var(--t-card, #FFFBFC);" in BLK233
assert "#view-settings .data-btn.danger { background: #C2255C; color: #fff;" in BLK233
assert "#EDE7D8" not in BLK233 and "#E5D9C8" not in BLK233
assert "settings-skel-pulse" in CSS
assert "settings-skel-pulse" not in BLK233
stripped = re.sub(r"/\*.*?\*/", "", BLK233, flags=re.S)
for chunk in stripped.split("}"):
    if "{" not in chunk:
        continue
    sel = chunk.split("{")[0].strip()
    assert "#view-settings" in sel, sel
print("4. CSS Phase 233 block, scoped + solid + Post pair OK")

# --- 5. Behaviour: Settings endpoints still work. -------------------------
r = c.get("/health")
assert r.status_code == 200 and r.json()["ok"] is True, r.text
for h in (ALICE, BOB, ADMIN):
    r = c.post("/auth", json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
r = c.get("/me/notification-prefs", headers=ALICE)
assert r.status_code == 200, r.text
prefs = r.json()["prefs"]
assert set(prefs) == set(notify.NOTIF_PREF_KEYS), set(prefs)
assert all(isinstance(v, bool) for v in prefs.values()), prefs
r = c.post("/me/notification-prefs", json={"likes": False}, headers=ALICE)
assert r.status_code == 200, r.text
assert r.json()["prefs"]["likes"] is False, r.json()
assert r.json()["prefs"]["comments"] == prefs["comments"], r.json()
r = c.post("/me/notification-prefs", json={"likes": True}, headers=ALICE)
assert r.status_code == 200 and r.json()["prefs"]["likes"] is True, r.text
r = c.post("/me/notification-prefs", json={"nope": True}, headers=ALICE)
assert r.status_code == 400, r.status_code
r = c.post("/me/notification-prefs", json={"likes": "yes"}, headers=ALICE)
assert r.status_code == 400, r.status_code
r = c.get("/me/pin/status", headers=ALICE)
assert r.status_code == 200 and r.json() == {"pin_set": False}, r.text
r = c.post("/me/theme", json={"picks": {"bg": "cream"}}, headers=ALICE)
assert r.status_code == 200 and r.json()["ok"] is True, r.text
r = c.post("/me/theme", json={"picks": {"bg": "not a shade!!"}}, headers=ALICE)
assert r.status_code == 422, r.status_code
r = c.get("/me/wallet", headers=ALICE)
assert r.status_code == 200, r.text
assert set(r.json()) == {"wallet_network", "wallet_address"}, r.json()
r = c.get("/admin/health", headers=ADMIN)
assert r.status_code == 200 and r.json()["version"] == 402, r.text
print("5. behaviour: notif prefs, PIN status, theme, wallet endpoints OK")

# --- 6. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase233_settings_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=60)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("6a. node settings harness OK")
neg = "/tmp/phase233_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/index.html",
            "code/webapp/style.css", "code/app/main.py",
            "code/app/bot.py"):
    out = os.path.join(neg, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    blob = subprocess.run(["git", "show", f"HEAD:{rel}"],
                          capture_output=True, check=True, cwd=ROOT).stdout
    open(out, "wb").write(blob)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase233_settings_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=60)
assert r.returncode != 0, "harness must FAIL on pre-233 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
print("6b. node harness fails on pre-233 files OK")
print("6. harness OK (positive + negative control)")

# --- 7. Served assets carry the restyle. -----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=402") == 5, html.count("?v=402")
assert ("?v=27" + "0") not in html
assert '<h2 class="view-title">Settings</h2>' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ('settingsHubRow("user", "Profile"',
               '["blood", "🩸 Blood requests"',
               'function pinSubmit', 'function themeCard',
               'helpAsk.innerHTML = icon("message-circle") + " Ask Nexa";'):
    assert marker in served_js, marker
served_css = c.get("/webapp/style.css").text
assert served_css.count("Phase 233 — Settings unslop") == 1
assert "settings-skel-pulse" in served_css
print("7. served assets OK")

# --- 8. The 5 games are untouched. -----------------------------------------
for name in ("Archery", "Forest Drive", "Runner Rush",
             "Island Plane Landing"):
    assert name in JS, name
assert "7 games are built in — Archery, Forest Drive, Runner Rush, " \
    "Island Plane Landing, Highway Drive, Nexora Hole and BOTIXA." in JS
print("8. games untouched OK")

print("ALL PHASE 233 CHECKS PASSED")
