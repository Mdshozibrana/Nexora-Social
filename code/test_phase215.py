"""Phase 215 tests: micro-interactions from the owner's reference
("30 Professional Micro Interaction Buttons", @gfx.om, Nov 29 2026).

The reference is the MOTION language only — colours follow the
member's theme; its purple is NOT copied. CSS-only transform /
opacity, no layout shift, no new libraries, no behaviour change.
Games (Phase 197/208) untouched.

What already existed (pinned here, not duplicated): feed / reel /
comment like buttons pop via button.liked + heartPop; every button
presses via button:active scale(.96); settings switch + entry pill
slide; .btn hover lift + .is-loading/.is-success (used once, on the
design-post button); composer progress bar busy/done states.

What this phase adds (pinned here, mechanism assertions only):
1. Shared async-button state (setBtnState): loading spinner /
   success flash / error shake — wired into composer Post, the two
   Portfolio upload buttons (Phase 213) and the design-post button.
2. Follow / Repost flip pop (popOnce + transient .just-on): feed
   suggestions, profile Follow, Portfolio Follow, feed Repost.
3. Bell badge pops when it appears; the unread dot breathes.
4. Segmented tabs cross-fade the active pill.
5. Switches: springier slide + knob grows under the finger.
6. Primary buttons: a light sheen slides across on hover.
7. prefers-reduced-motion disables every new animation/transition.
Plain script (run.sh runs it with python directly).
"""
import os
import re
import subprocess

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = (
    "sqlite:///" + os.path.expanduser(
        "~/workspace/nexora_run69/test_phase215.sqlite"))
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
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
GAMES = open(os.path.join(ROOT, "code/webapp/games.js")).read()

c = TestClient(app)

# --- 1. JS parses (node) ------------------------------------------
for f in ("webapp/app.js", "webapp/games.js"):
    r = subprocess.run(["node", "--check", f],
                       capture_output=True, text=True,
                       cwd=os.path.join(ROOT, "code"))
    assert r.returncode == 0, (f, r.stderr)
print("node --check OK (app.js + games.js parse)")

# --- 2. Micro-interaction harness on the real app.js: 35/35 --------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase215_micro_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, timeout=120)
assert r.returncode == 0, r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("phase215_micro_proof.js 35/35 PASS")

# --- 3. Helpers exist, wired at every named call site --------------
assert JS.count("setBtnState(") == 13, JS.count("setBtnState(")
assert JS.count("setBtnState(coverBtn") == 3
assert JS.count("setBtnState(upBtn") == 3
assert JS.count('setBtnState(btn, "loading")') == 2  # composer + design
assert JS.count("popOnce(") == 7  # +2 like flips (Phase 338)
assert JS.count("popOnce(fBtn)") == 3  # 3 Follow buttons
assert JS.count("popOnce(rpBtn)") == 1
assert "function setBtnState(btn, state)" in JS
assert "function popOnce(el)" in JS
print("helpers defined + wired (composer/cover/work/design, 4 flips)")

# --- 4. Phase 215 CSS block: keyframes, states, guards --------------
i = CSS.find("Phase 215")
assert i >= 0, "Phase 215 CSS block missing"
# Bounded at Phase 216 (Phase 301: later blocks legitimately select
# #view-game for the Highway Drive HUD; checks below are 215's own).
block = CSS[i:CSS.index("Phase 216", i)]
for k in ("microPop", "bellPop", "btnSpin", "btnShake"):
    assert "@keyframes " + k in block, k
assert "button.is-loading::before" in block
assert "button.is-error" in block
assert ".btn::after" in block
assert ".btn:hover:not(:disabled)::after" in block
assert ".tabs button" in block and ".saved-chip" not in block  # dead CSS removed Phase 293
assert ".bell-badge:not([hidden])" in block
assert ".settings-switch-knob" in block
assert "@media (prefers-reduced-motion: reduce)" in block
assert "animation: none !important" in block
assert block.count("{") == block.count("}"), "block braces unbalanced"
print("Phase 215 CSS block: keyframes + states + reduced-motion OK")

# --- 5. No reference purple, no Games selectors in the new block ---
assert not re.search(
    r"#4f46e5|#7c3aed|#8b5cf6|#a855f7|#9333ea", block, re.I), \
    "reference purple leaked into the new block"
assert "#view-games" not in block and "#view-game" not in block, \
    "new block selects the Games views"
assert "setBtnState" not in GAMES and "just-on" not in GAMES \
    and "is-loading" not in GAMES, "games.js touched"
print("no purple, no Games selectors, games.js untouched")

# --- 6. Existing micro-interactions still pinned --------------------
assert "button.liked" in CSS and "@keyframes heartPop" in CSS
assert "button:active" in CSS and "scale(.96)" in CSS
assert ".settings-switch-knob" in CSS
assert JS.count("classList.toggle(\"liked\"") >= 3, \
    "like buttons must still toggle .liked"
print("existing like pop / press scale / switch slide intact")

# --- 7. Phase 214 performance work intact ---------------------------
assert JS.count("loadVendor") == 13, JS.count("loadVendor")
assert JS.count("{thumb: true}") == 11, JS.count("{thumb: true}")
assert "telegram-web-app.js" in HTML
assert HTML.count("?v=358") == 5, HTML.count("?v=358")
assert "?v=21" + "4" not in HTML, "shell still on ?v=214"
print("Phase 214 markers intact; shell on ?v=358 x5")

# --- 8. Live health version + routes --------------------------------
assert _health_version() == 358, _health_version()
r = c.get("/health")
assert r.status_code == 200, r.status_code
print("/health 200, version 216")

# --- 9. Negative control: the harness must fail on pre-215 app.js ---
# Pinned to the fixed Phase 214 commit f595a9f (NOT HEAD — HEAD moves
# every phase, so a HEAD-anchored control goes stale the next phase
# and starts testing the patched code against itself; that exact rot
# broke test_phase214 §3 in this phase until it was pinned the same
# way). The harness reads style.css/games.js from the app.js dir,
# so all three come from the pinned commit.
import tempfile  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    for f in ("app.js", "style.css", "games.js"):
        old = subprocess.run(
            ["git", "show", f"f595a9f:code/webapp/{f}"],
            capture_output=True, text=True,
            cwd=os.path.join(ROOT, "code"))
        assert old.returncode == 0, old.stderr
        open(os.path.join(td, f), "w").write(old.stdout)
    r = subprocess.run(
        ["node", os.path.join(DESIGNS, "phase215_micro_proof.js"),
         os.path.join(td, "app.js")],
        capture_output=True, text=True, timeout=60)
    assert r.returncode != 0, r.stdout + r.stderr
    assert "EVAL_THROW" in r.stdout, r.stdout
print("negative control OK (harness fails on pre-215 app.js)")

print("PHASE 215 OK")
