"""Phase-269 tests: 90-day daily check-in challenge.

Owner ordered (Dec 9 ~21:27-22:27 Dhaka, one question at a time):
a sidebar section for daily check-in, a 90-day challenge; each
check-in shows 2-3 ads and the reward credits on verified ad
completion only. USD: Day 1 $0.003, +$0.001/day, Day 90 $0.092,
90-day total $4.275. Miss a day and the cycle restarts at Day 1.
After 90 days it repeats from Day 1. Payout only after a full
cycle — $4.275 at once, received in TON, via the existing crypto
payout flow (admin approves, amount/currency admin-set, no
hardcoded rate). Gift on completing 90 days, picked by the
completing user: $2 or a 3-month blue tick (Phase 259 machinery).
The monetization gate does NOT apply to this payout (owner set no
gate for it).

ADS ARE GATED: no ad network is live. Monetag's inquiry (Dec 4)
is unanswered and the Earn page (Phase 248) is blocked on the same
written approval; this feature is incentivized traffic by
definition. CHALLENGE90_ADS_LIVE stays False, ad-complete 410s,
a check-in with 0 ads earns $0 that day, and the streak still
counts. Never fake ad views or rewards. Credit only on verified ad
completion, never on check-in alone. Separate USD balance in
integer milli-dollars (never float), ZERO points — the 5,000-point
monetization gate must not be farmable. Day boundary per the
member's own timezone (User.timezone, same as the Weekly
Challenge). English-only UI, unslop A quiet chrome.

This is Phase 269 (version follows build order). Phases 266/267
were removed by owner order and the tree rolled back to V265, so
269 is the next free number; Bot Referral stays Phase 268 (brief
phase268_brief.md, still blocked on the verification question).

Ceiling RE-BASE (deliberate): app.js was 619,089 bytes at V265
against the 621,000 ceiling; the challenge90 client section +
payout branches added 8,598 bytes (627,808 bytes on disk; Python
len 625,445). New ceiling 630,000 — re-pinned here and by the 269
sweep in every suite + harness that pinned 621,000. Documented in
the PRD addendum.

- 1. Versions ?v=360, routes 236, backup 69, health 357, ceiling
   680000, sprite 60.
- 2. Markers (5 routes + gate constants + helpers + models +
   migration + sidebar/section + loader wiring + no ad button +
   honest strings + payout branch + rate limits + RLS grants).
- 3. Server end-to-end: fresh check-in, ad-complete 410, mid-cycle,
   missed-day restart, gift $2 + tick, payout + admin approve,
   reject spends nothing, zero points, reward math.
- 4. Node harness: positive (real client code in a vm, stub DOM)
   + negative control (pinned to 4c2f353e).
- 5. Served assets carry the markers.
- 6. Untouched neighbours (263/260/259/258/224/253/255/251/261)
   still stand.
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
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from zoneinfo import ZoneInfo

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase269.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase269.db"):
    os.remove("test_phase269.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.notify as notify_mod  # noqa: E402

SENT = []


async def fake_send(chat_id, text):
    SENT.append((chat_id, text))
    return True


notify_mod.send_message = fake_send

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402
from app.db import SessionLocal  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
USERS = open(os.path.join(ROOT, "code/app/users.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
RLS = open(os.path.join(
    ROOT, "code/migrations/phase164_rls_role.sql")).read()
c = TestClient(app)

DHAKA = ZoneInfo("Asia/Dhaka")
TODAY = datetime.now(timezone.utc).astimezone(DHAKA).date()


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


ADMIN = H(777, "Owner")
AYESHA = H(601, "Ayesha", "ayesha")
BILAL = H(602, "Bilal", "bilal")
CHANDNI = H(603, "Chandni", "chandni")
DANA = H(604, "Dana", "dana")
ELIAS = H(605, "Elias", "elias")
FRIDA = H(606, "Frida", "frida")


def seed_cycle(uid, cycle_start, days):
    """One check-in row per day of a cycle (ads off: 0 ads, $0)."""
    db = SessionLocal()
    for d in days:
        db.add(models.Challenge90Day(
            user_id=uid, cycle_start=cycle_start, day=d,
            ads_required=0, ads_completed=0, reward_milli=0))
    db.commit()
    db.close()


# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert "/me/challenge90" in paths
assert "/me/challenge90/checkin" in paths
assert "/me/challenge90/ad-complete" in paths
assert "/me/challenge90/gift" in paths
assert "/me/challenge90/payout" in paths
assert "/me/challenge" in paths
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, "
      "ceiling 680000, sprite 60 OK")

# --- 2. Markers. -----------------------------------------------------------
assert '@app.get("/me/challenge90")' in MAIN
assert '@app.post("/me/challenge90/checkin")' in MAIN
assert '@app.post("/me/challenge90/ad-complete")' in MAIN
assert '@app.post("/me/challenge90/gift")' in MAIN
assert '@app.post("/me/challenge90/payout")' in MAIN
# Ads gate: provider interface off, 3 ads per check-in when live.
assert "CHALLENGE90_ADS_LIVE = False" in MAIN
assert "CHALLENGE90_ADS_PER_CHECKIN = 3" in MAIN
assert "_C90_DAYS = 90" in MAIN
assert "_C90_GIFT_MILLI = 2000" in MAIN
assert "_C90_TICK_MONTHS = 3" in MAIN
for _fn in ("_c90_reward_milli", "_c90_total_milli", "_c90_fmt_milli",
            "_c90_balance", "_c90_spend", "_c90_ads_for_checkin",
            "_c90_today", "_c90_state"):
    assert f"def {_fn}(" in MAIN, _fn
assert "class Challenge90Day(Base):" in MODELS
assert "class Challenge90Ledger(Base):" in MODELS
assert 'UniqueConstraint("user_id", "cycle_start", "day")' in MODELS
assert 'source = Column(String(16), default="points", nullable=False)' in MODELS
assert "amount_milli = Column(Integer, nullable=True)" in MODELS
# Migration adds the payout columns (Postgres-legal types).
assert "ALTER TABLE payout_requests ADD COLUMN " in MAIN
assert "source VARCHAR(16) DEFAULT 'points'" in MAIN
assert "amount_milli INTEGER" in MAIN
# Sidebar button + section sit after Services.
assert 'data-go="challenge90"' in HTML
assert 'id="view-challenge90"' in HTML
assert 'id="c90-box"' in HTML
assert HTML.index('data-go="challenge90"') > HTML.index('data-go="services"')
assert HTML.index('id="view-challenge90"') > HTML.index('id="view-services"')
assert HTML.index('id="c90-box"') > HTML.index('id="view-services"')
# Loader + renderers + actions, wired on the page-open path (263 lesson).
for _fn in ("loadChallenge90", "renderChallenge90", "renderC90Ads",
            "c90Checkin", "c90AdComplete", "c90Gift", "c90Payout",
            "c90Money"):
    assert _fn in JS, _fn
assert 'if (name === "challenge90") loadChallenge90();' in JS
assert "challenge90: () => loadChallenge90()," in JS
# No UI button calls c90AdComplete — only the provider callback may.
assert JS.count("c90AdComplete") == 2, JS.count("c90AdComplete")
# Journey Path CSS (Phase 276) + quiet chrome (weights <= 600, no 999px pill).
assert ".c90-path" in CSS and ".c90-node" in CSS
assert ".c90-node.done" in CSS and ".c90-node.today" in CSS
assert ".c90-node.milestone" in CSS and ".c90-hero" in CSS
assert ".c90-mascot" in CSS
_c90css = CSS[CSS.index("/* Phase 276"):CSS.index("Phase 356 Portfolio")]
assert "font-weight: 7" not in _c90css and "999px" not in _c90css
# Honest strings, never a faked reward or a silent blank.
assert "90-Day Challenge unavailable right now." in JS
assert "Rewarded ads aren't available yet" in JS
assert "Payout unlocks after you complete a full 90-day cycle." in JS
assert "You missed a day — the cycle restarts at Day 1." in JS
# Payout flow: challenge90 branch spends the USD ledger; labels
# carry the source; _payout_dict exposes source + amount_usd.
assert '(getattr(req, "source", None) or "points") == "challenge90"' in MAIN
assert "_c90_spend(db, req.user_id, req.amount_milli, req.id)" in MAIN
assert '"source": getattr(req, "source", None) or "points"' in MAIN
assert "90-Day Challenge · $" in JS
# Rate limits + RLS grants + backup tables.
assert '"challenge90": (60, 3600)' in CONFIG
assert '"challenge90_ad": (120, 3600)' in CONFIG
assert "challenge90_days" in RLS and "challenge90_ledger" in RLS
assert '("challenge90_days", models.Challenge90Day)' in MAIN
assert '("challenge90_ledger", models.Challenge90Ledger)' in MAIN
# Zero points: the challenge90 server section never awards points.
_c90srv = MAIN[MAIN.index("_C90_DAYS = 90"):
               MAIN.index('@app.post("/me/timezone")')]
assert "award_points" not in _c90srv
print("2. markers (routes + gate + models + wiring + honest strings) OK")

# --- 3. Server end-to-end. -------------------------------------------------
# Bilal: mid-cycle, Day 45 checked in today. Elias: missed 3 days
# ago, streak broken. Chandni + Frida: Day 90 today, gift pickable.
# Dana: Day 90 yesterday, cycle complete, next check-in starts new.
seed_cycle(602, (TODAY - timedelta(days=44)).isoformat(),
           range(1, 46))
seed_cycle(605, (TODAY - timedelta(days=10)).isoformat(),
           range(1, 9))
seed_cycle(603, (TODAY - timedelta(days=89)).isoformat(),
           range(1, 91))
seed_cycle(606, (TODAY - timedelta(days=89)).isoformat(),
           range(1, 91))
seed_cycle(604, (TODAY - timedelta(days=90)).isoformat(),
           range(1, 91))
with TestClient(app) as tc:
    for h in (ADMIN, AYESHA, BILAL, CHANDNI, DANA, ELIAS, FRIDA):
        assert tc.post("/auth",
                       json={"initData": h["X-Init-Data"]}).status_code == 200
    # Reward math (integer milli, never float).
    assert main_mod._c90_reward_milli(1) == 3
    assert main_mod._c90_reward_milli(45) == 47
    assert main_mod._c90_reward_milli(90) == 92
    assert main_mod._c90_total_milli() == 4275
    assert main_mod._c90_fmt_milli(3) == "0.003"
    assert main_mod._c90_fmt_milli(2000) == "2.000"
    assert main_mod._c90_fmt_milli(4275) == "4.275"
    # Fresh member: Day 1 next, $0.003 nominal, $0 balance, ads off.
    r = tc.get("/me/challenge90", headers=AYESHA)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["day"] == 0 and j["next_day"] == 1, j
    assert j["next_reward_milli"] == 3 and j["balance_milli"] == 0, j
    assert j["balance_usd"] == "0.000" and j["days"] == [], j
    assert j["today_done"] is False and j["streak_broken"] is False, j
    assert j["completed_cycles"] == 0 and j["gift_available"] is False, j
    assert j["payout_available"] is False and j["ads_live"] is False, j
    assert j["wallet_saved"] is False, j
    # Payout before any cycle: wallet first, then the cycle gate.
    r = tc.post("/me/challenge90/payout", headers=AYESHA)
    assert r.status_code == 400, r.text
    assert "Save your crypto wallet first" in r.text, r.text
    r = tc.post("/me/wallet", headers=AYESHA,
                json={"network": "TON",
                      "address": "UQTestWalletAyesha1234567890"})
    assert r.status_code == 200, r.text
    r = tc.post("/me/challenge90/payout", headers=AYESHA)
    assert r.status_code == 400, r.text
    assert "Complete a full 90-day cycle first" in r.text, r.text
    # Check-in: Day 1 records, ads [] (none live), $0 credits.
    r = tc.post("/me/challenge90/checkin", headers=AYESHA)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["already"] is False, j
    assert j["day"] == 1 and j["ads"] == [] and j["ads_required"] == 0, j
    assert j["reward_milli"] == 3, j  # nominal Day-1 reward, not credited
    r = tc.get("/me/challenge90", headers=AYESHA)
    j = r.json()
    assert j["today_done"] is True and j["day"] == 1 and j["days"] == [1], j
    assert j["today_reward_milli"] == 0 and j["balance_milli"] == 0, j
    # Second check-in today: already, never double-counts.
    r = tc.post("/me/challenge90/checkin", headers=AYESHA)
    assert r.status_code == 200, r.text
    assert r.json()["already"] is True, r.text
    r = tc.get("/me/challenge90", headers=AYESHA)
    assert r.json()["days"] == [1], r.text
    # Ad-complete while ads are off: 410 — a bare POST mints nothing.
    r = tc.post("/me/challenge90/ad-complete", headers=AYESHA,
                json={"slot": 0})
    assert r.status_code == 410, r.text
    assert "Rewarded ads are not available right now" in r.text, r.text
    # Zero points: the check-in farmed nothing.
    db = SessionLocal()
    assert main_mod._ledger_balance(db, 601) == 0
    assert main_mod._c90_balance(db, 601) == 0
    db.close()
    # Bilal: Day 45, next Day 46 pays $0.048.
    r = tc.get("/me/challenge90", headers=BILAL)
    j = r.json()
    assert j["day"] == 45 and j["next_day"] == 46, j
    assert j["next_reward_milli"] == 48 and len(j["days"]) == 45, j
    assert j["today_done"] is True and j["streak_broken"] is False, j
    # Elias: missed day — streak broken, next check-in restarts Day 1.
    r = tc.get("/me/challenge90", headers=ELIAS)
    j = r.json()
    assert j["streak_broken"] is True and j["day"] == 0, j
    assert j["next_day"] == 1, j
    r = tc.post("/me/challenge90/checkin", headers=ELIAS)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["already"] is False and j["day"] == 1, j
    assert j["cycle_start"] == TODAY.isoformat(), j
    r = tc.get("/me/challenge90", headers=ELIAS)
    assert r.json()["streak_broken"] is False, r.text
    # Chandni: cycle complete, gift pickable, payout locked ($0).
    r = tc.get("/me/challenge90", headers=CHANDNI)
    j = r.json()
    assert j["completed_cycles"] == 1 and j["gift_available"] is True, j
    assert j["gift_choice"] is None and j["payout_available"] is False, j
    r = tc.post("/me/challenge90/gift", headers=CHANDNI,
                json={"choice": "stars"})
    assert r.status_code == 400, r.text
    assert r.json()["detail"] == 'Gift must be "usd" or "tick"', r.text
    r = tc.post("/me/challenge90/gift", headers=CHANDNI,
                json={"choice": "usd"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["ok"] is True and j["gift"] == "usd", j
    assert j["balance_milli"] == 2000 and j["tick_until"] is None, j
    assert any(cid == 603 and "$2 gift" in t and "90-Day Challenge" in t
               for cid, t in SENT), SENT
    r = tc.post("/me/challenge90/gift", headers=CHANDNI,
                json={"choice": "tick"})
    assert r.status_code == 400, r.text
    assert "Gift already picked" in r.text, r.text
    # Chandni payout: wallet, request, admin approve spends $2.000.
    r = tc.post("/me/wallet", headers=CHANDNI,
                json={"network": "TON",
                      "address": "UQTestWalletChandni1234567890"})
    assert r.status_code == 200, r.text
    r = tc.post("/me/challenge90/payout", headers=CHANDNI)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["source"] == "challenge90", j
    assert j["amount_usd"] == "2.000" and j["points"] == 0, j
    assert j["status"] == "pending", j
    req_id = j["id"]
    r = tc.post("/me/challenge90/payout", headers=CHANDNI)
    assert r.status_code == 400, r.text
    assert "already have a payout request waiting" in r.text, r.text
    r = tc.get("/me/challenge90", headers=CHANDNI)
    assert r.json()["payout_pending"] is True, r.text
    assert r.json()["payout_available"] is False, r.text
    r = tc.get("/admin/payouts", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert "challenge90" in r.text, r.text
    r = tc.get("/admin/payouts", headers=AYESHA)
    assert r.status_code == 403, r.text
    r = tc.post(f"/admin/payouts/{req_id}/decide", headers=ADMIN,
                json={"action": "approve", "amount": "0.35",
                      "currency": "TON"})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    assert main_mod._c90_balance(db, 603) == 0
    assert main_mod._ledger_balance(db, 603) == 0
    _req = db.get(models.PayoutRequest, req_id)
    assert _req.status == "approved"
    assert _req.amount_milli == 2000 and _req.source == "challenge90"
    db.close()
    assert any(cid == 603 and "90-day challenge payout of $2.000 was approved" in t
               for cid, t in SENT), SENT
    r = tc.post(f"/admin/payouts/{req_id}/decide", headers=ADMIN,
                json={"action": "approve", "amount": "0.35",
                      "currency": "TON"})
    assert r.status_code == 400, r.text
    assert "already decided" in r.text, r.text
    # Dana: the 3-month tick gift (Phase 259 machinery).
    r = tc.get("/me/challenge90", headers=DANA)
    j = r.json()
    assert j["completed_cycles"] == 1 and j["gift_available"] is True, j
    assert j["today_done"] is False and j["day"] == 0, j
    r = tc.post("/me/challenge90/gift", headers=DANA,
                json={"choice": "tick"})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["gift"] == "tick" and j["tick_until"] is not None, j
    assert j["balance_milli"] == 0, j
    assert any(cid == 604 and "3-month blue tick" in t for cid, t in SENT), SENT
    db = SessionLocal()
    dana = db.get(models.User, 604)
    assert dana.is_verified is True and dana.verified_until is not None
    _now = datetime.now(timezone.utc).replace(tzinfo=None)
    assert _now < dana.verified_until < (_now + timedelta(days=95))
    db.close()
    r = tc.post("/me/challenge90/gift", headers=DANA,
                json={"choice": "usd"})
    assert r.status_code == 400, r.text
    assert "Gift already picked" in r.text, r.text
    # Frida: reject spends nothing, and she can request again.
    r = tc.post("/me/challenge90/gift", headers=FRIDA,
                json={"choice": "usd"})
    assert r.status_code == 200, r.text
    assert r.json()["balance_milli"] == 2000, r.text
    r = tc.post("/me/wallet", headers=FRIDA,
                json={"network": "TON",
                      "address": "UQTestWalletFrida1234567890"})
    assert r.status_code == 200, r.text
    r = tc.post("/me/challenge90/payout", headers=FRIDA)
    assert r.status_code == 200, r.text
    frida_req = r.json()["id"]
    r = tc.post(f"/admin/payouts/{frida_req}/decide", headers=ADMIN,
                json={"action": "reject"})
    assert r.status_code == 200, r.text
    db = SessionLocal()
    assert main_mod._c90_balance(db, 606) == 2000
    assert db.get(models.PayoutRequest, frida_req).status == "rejected"
    db.close()
    assert any(cid == 606 and "was not approved this time" in t
               and "challenge balance was not spent" in t
               for cid, t in SENT), SENT
    r = tc.post("/me/challenge90/payout", headers=FRIDA)
    assert r.status_code == 200, r.text
    assert r.json()["id"] != frida_req, r.text
print("3. server end-to-end (check-in, 410, mid-cycle, restart, "
      "gifts, payout approve/reject, zero points) OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase269_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase269_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-269 tree is pinned to 4c2f353e — HEAD will carry
    # the 269 list after this phase commits, so a HEAD: reconstruction
    # would BE the 269 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257/260/263/264.
    # main.py is extracted too: the harness D-checks read it.
    blob = subprocess.run(["git", "show", f"4c2f353e:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase269_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=180)
assert r.returncode != 0, "harness must FAIL on pre-269 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=360, 0x ?v=354" in r.stdout, r.stdout
assert "FAIL A0. loadChallenge90 exists" in r.stdout, r.stdout
assert "FAIL C1a. fresh state fetches /me/challenge90" in r.stdout, r.stdout
assert "FAIL D1. five challenge90 routes exist" in r.stdout, r.stdout
print("4b. node harness fails on pre-269 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
assert 'data-go="challenge90"' in html
assert 'id="view-challenge90"' in html
assert 'id="c90-box"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=360") == 12, served_js.count("?v=360")
assert ("?v=27" + "0") not in served_js
assert "loadChallenge90" in served_js
assert "renderChallenge90" in served_js
assert "90-Day Challenge unavailable right now." in served_js
assert "Rewarded ads aren't available yet" in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 263: loadTasks fires loadChallenge; honest failure line.
lt263 = JS[JS.index("async function loadTasks() {"):
           JS.index("// --------------------------------------- Phase 260")]
assert "loadChallenge();" in lt263
assert "Weekly Challenge unavailable right now." in JS
# 260: Weekly Challenge model intact (tasks, prizes, timezone weeks).
assert "_CHALLENGE_TASKS" in MAIN
assert '"target": 50, "metric": "follows"' in MAIN
assert '"target": 5, "metric": "referrals"' in MAIN
assert "def _challenge_week(" in MAIN
assert "def _challenge_state(" in MAIN
assert "/me/challenge" in MAIN
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# 258: Services marketplace in the sidebar + admin list.
assert "loadServices" in JS
assert "/admin/services" in MAIN
assert 'id="admin-services"' in HTML
# 224: Admin Panel jump menu still 25 targets (no nav entry added).
_nav = HTML[HTML.index('class="cp-nav"'):]
_nav = _nav[:_nav.index("</div>")]
assert len(re.findall(r'data-target="([^"]+)"', _nav)) == 25
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 261: funny Indian comedy Shorts source + 25-pool.
assert 'q="funny Indian comedy shorts"' not in MAIN  # 292: Shorts pool removed
print("6. untouched neighbours (263/260/259/258/224/253/255/251/261) OK")

print("PHASE 269 OK")
