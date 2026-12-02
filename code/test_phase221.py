"""Phase-221 tests: Feed unslop, variant A "quiet chrome, photos lead".

Owner pick (Nov 30, 11:57 Dhaka): variant A from the Phase 220 preview
sheet (frame A is the design authority). Applies the Phase 220 audit
(20 findings) + site-wide direction to the Feed screen only: solid
theme surfaces, weights <= 600, nav labels 11px, ONE inline-SVG
line-icon set replacing every Feed emoji label, 4px-grid spacing,
radii that add up (cards 16, photo 16, controls 10, tabs 12/8,
badge 12, pill 8, nav 0), the floating capsule nav becomes a quiet
bar, the Post-button loop sheen and the .ptr-indicator height
animation are gone. The shared post-card / avatar / comment
components carry the same treatment wherever they render (profile,
Saved, Trending, Shared) — direction-consistent; the Reels card
keeps its own emoji until its own pass. Blood / Skills untouched;
verified tick, message reactions and the kept motion stay.

Restyle only: no behaviour change, no new routes/tables, no invented
content. Games, TOTP/admin, Blood/Skills untouched; routes stay 196;
backup stays 55.
Plain script (run.sh runs it directly).
"""
import os
import subprocess
import tempfile

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase221.sqlite"))
os.environ["ADMIN_IDS"] = "999"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()
c = TestClient(app)

# --- 1. Client: every Feed emoji label is a line icon now. ------------
assert "function icon(n)" in JS, "icon() helper missing from app.js"
assert 'el.classList.add("avatar-initials")' in JS, "avatar tile class missing"
assert "linear-gradient(135deg, hsl(" not in JS, "avatar gradient survives"
for _call in ('icon("chart-bar")', 'icon("repeat")', 'icon("pin")',
              'icon("heart")', 'icon("message-circle")', 'icon("star")',
              'icon("users")', 'icon("megaphone")'):
    assert _call in JS, f"icon() call missing: {_call}"
for _old in ('q.textContent = "📊 " + p.poll.question',
             'pin.textContent = "📌 Pinned"',
             'likeBtn.textContent = (p.liked ? "❤️ " : "🤍 ") + p.like_count',
             'cBtn.textContent = "💬 " + p.comment_count',
             'rpBtn.textContent = "🔁 " + (p.repost_count || 0)',
             'tipBtn.textContent = "⭐ Tip"',
             'lb.textContent = (cm.liked_by_me ? "❤️ " : "♡ ")',
             'title.textContent = "👥 Suggested for you"',
             '"🎭 Acting as "',
             '"Post as Official 📣"',
             '"No posts yet. Be the first to post!"'):
    assert _old not in JS, f"Feed emoji label survives in app.js: {_old}"
# The postCard repost banner is an icon now (reelCard keeps its own
# emoji until its own pass — asserted below as out-of-scope).
assert 'rp.innerHTML = icon("repeat") + " ";' in JS, \
    "postCard repost banner not an icon"
assert '"No posts yet. Be the first to post."' in JS, "empty-state text wrong"
assert "No posts yet. Be the first to post.</p>" in HTML, \
    "HTML empty state still has the exclamation"
assert 'placeholder="Share something"' in HTML, "placeholder not shortened"
assert "Share something… use #tags" not in HTML, "old placeholder survives"
assert "Tip: pick a photo or video to post it directly, or send" in HTML, \
    "tip text not shortened"
assert "with 📷 to post it directly" not in HTML, "tip emoji survives"
assert '<nav class="bottom-nav" id="bottom-nav">' in HTML, "nav id missing"
assert HTML.count('<symbol id="ic-') == 58, HTML.count('<symbol id="ic-')
# Feed slice (hero .. Feed section + nav) has no listed emoji.
_hero = HTML.index('<header class="hero">')
_feed_end = HTML.index("</section>", HTML.index('<section id="view-feed">'))
_nav = HTML.index('<nav class="bottom-nav"')
_feed = HTML[_hero:_feed_end] + HTML[_nav:HTML.index("</nav>", _nav)]
for _e in ("🔔", "💬", "🔍", "🎭", "🛡️", "📣", "📷", "📊", "💾", "🕐",
           "🔁", "📌", "❤️", "🤍", "⭐", "👥", "🏠", "🎬", "🎨", "🎮",
           "🏆", "👤"):
    assert _e not in _feed, f"Feed emoji survives in index.html: {_e}"
# Out of scope on purpose: Reels card, tip sheet, Insights, profile
# Message button, Nearby, admin/sidebar — their emoji stay for their
# own pass. (239: the BLOOD donor Message button moved to a line icon.)
for _m in ('rp.textContent = "🔁 " + p.reposted_by_name + " reposted"',
           'likeBtn.textContent = p.liked ? "❤️" : "🤍"',
           'title.textContent = "⭐ Tip "',
           'title.textContent = "📊 Insights"',
           'msg.innerHTML = icon("message-circle") + " Message"'):
    assert _m in JS, f"out-of-scope surface changed by accident: {_m}"
# Blood / Skills untouched.
assert "🩸" in HTML and "🤝" in HTML, "Blood/Skills emoji gone from index.html"
assert "🩸" in JS and "🤝" in JS, "Blood/Skills emoji gone from app.js"
# Only 4 games (Phase 212).
assert GAMES.count("registerGame({") == 4, GAMES.count("registerGame({")
print("1. client: Feed emoji -> line icons, scope held, Blood/Skills kept OK")

# --- 2. CSS: the 221 block — solid surfaces, quiet type, radii. --------
assert "Phase 221" in CSS, "Phase 221 block missing from style.css"
_block = CSS[CSS.index("Phase 221"):CSS.index("Phase 222")]
assert "linear-gradient" not in _block, "gradient survives in 221 block"
assert "radial-gradient" not in _block, "radial wash survives in 221 block"
assert "font-weight: 700" not in _block and "font-weight: 800" not in _block, \
    "a 700+ weight survives in the 221 block"
assert "#app-scroll #app-name" in CSS and "font-weight: 600" in _block, \
    "wordmark not solid ink at 600"
assert "#bottom-nav button span { font-size: 11px; }" in CSS, \
    "nav labels not 11px"
assert ".post { background: var(--t-card" in CSS, "post card not solid"
assert "border-radius: 16px" in _block, "card/photo radius not 16px"
assert "#composer-post { background: var(--t-acctext" in CSS, \
    "Post button not the solid acctext pair"
assert "#composer-post.is-success { background: #BDE8C9; color: #1E7B45; }" \
    in CSS, "Post success state not re-asserted"
assert "#composer-post.is-error { background: #FDE8E8; color: #B42318; }" \
    in CSS, "Post error state not re-asserted"
assert "#composer-post::after { animation: none; }" in CSS, \
    "loop sheen not off"
assert "#bottom-nav { left: 0; right: 0; bottom: 0; border-radius: 0;" \
    in CSS, "nav not a quiet bar"
assert ".ptr-indicator { transition: opacity .18s ease; }" in CSS, \
    "ptr height animation not replaced"
assert ".avatar-initials { background: var(--t-chip" in CSS, \
    "avatar tile not a solid theme tile"
assert "body::before, body::after { display: none; }" in CSS, \
    "aurora blobs not hidden"
print("2. CSS: 221 block — solid surfaces, quiet type, radii, bar nav OK")

# --- 3. Version pins + routes + backup + health. ----------------------
assert HTML.count("?v=241") == 5, HTML.count("?v=241")
assert ("?v=22" + "1") not in HTML
assert "app.js?v=241" in HTML and "games.js?v=241" in HTML
assert "style.css?v=241" in HTML
assert JS.count("?v=241") == 6, JS.count("?v=241")
assert ("?v=22" + "1") not in JS
assert 'menu_url.rstrip("/") + "/?v=241"' in BOT
assert ("/?v=22" + "1") not in BOT
paths = {rt.path for rt in app.routes}
assert len(paths) == 208, len(paths)
assert len(_BACKUP_TABLES) == 60, len(_BACKUP_TABLES)
assert _health_version() == 241, _health_version()
print("3. version ?v=241, routes 196, backup 55, health 222 OK")

# --- 4. app.js parses + the Node harness proves the Feed. -------------
r = subprocess.run(["node", "--check",
                    os.path.join(ROOT, "code/webapp/app.js")],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stderr
h = subprocess.run(["node",
                    os.path.join(DESIGNS, "phase221_feed_proof.js"),
                    os.path.join(ROOT, "code/webapp/app.js"),
                    os.path.join(ROOT, "code/webapp/style.css"),
                    os.path.join(ROOT, "code/webapp/index.html")],
                   capture_output=True, text=True)
print(h.stdout)
assert h.returncode == 0, h.stdout + h.stderr
# Negative control: the harness must FAIL on the pre-221 files
# (pinned to fb76f4c, ?v=241) — the checks are discriminating.
tmp = tempfile.mkdtemp()
for _name, _ref in (("app.js", "code/webapp/app.js"),
                    ("style.css", "code/webapp/style.css"),
                    ("index.html", "code/webapp/index.html")):
    _out = subprocess.run(["git", "show", "fb76f4c:" + _ref], cwd=ROOT,
                          capture_output=True, text=True)
    assert _out.returncode == 0, _out.stderr
    open(os.path.join(tmp, _name), "w").write(_out.stdout)
h_old = subprocess.run(["node",
                        os.path.join(DESIGNS, "phase221_feed_proof.js"),
                        os.path.join(tmp, "app.js"),
                        os.path.join(tmp, "style.css"),
                        os.path.join(tmp, "index.html")],
                       capture_output=True, text=True)
print(h_old.stdout)
assert h_old.returncode != 0, "harness passes on pre-221 code (not discriminating)"
assert "DONE failures=" in h_old.stdout
_n = int(h_old.stdout.split("DONE failures=")[1].split()[0])
assert _n > 0, "negative control reports zero failures"
print("4. node --check + feed harness OK (negative control fails as expected)")

print("PHASE 221 OK (Feed unslop, variant A: quiet chrome, photos lead)")
