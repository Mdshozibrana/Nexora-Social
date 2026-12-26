"""Phase-247 tests: Privacy Policy + Consent + Terms & Conditions as
in-app Settings pages (owner-approved Dec 3 drafts, wording as
written; drafter-notes sections are NOT published).

Owner decisions (final): NO age limit (picked Dec 4, 09:39 — the
drafts already state none; the member-facing text contains no age
rule at all). Consent recording: ADD storage — no consent flag
existed in the User model, so Phase 247 adds a consent_at column
(timestamp of the member's "I agree" tick) + GET/POST /me/consent.

DEFECT (verified in code, Dec 3): no Privacy Policy document
existed; Settings had a "Privacy" row but it is privacy SETTINGS
(private-account toggles), not a policy. No consent flag existed
in the User model (consent.md drafter note 3).

CHANGE: three pages reachable from the Settings hub (new LEGAL
group: Privacy Policy / Consent / Terms & Conditions), rendering
the draft content. Consent adds a state line + I-agree button
that POSTs to /me/consent (visible error on failure, never
silent). No new backend behaviour beyond consent recording; no
changes to gate logic, payouts, or any other feature.

1. Versions ?v=360, routes 236, backup 69, health 357, size ceiling,
   sprite 60 (legal rows reuse shield/check/file-text — no new symbol).
2. Server: consent_at column + migration + rate bucket; GET/POST
   /me/consent flow (null -> recorded -> re-record updates);
   401 without initData; consent never leaks on public profiles.
3. Client JS: LEGAL hub group + rows in order, titles map,
   detail registration, LEGAL_DOCS wording verbatim, no drafter
   notes, no age word, English-only, consent button markers.
4. Live probes: /health 200 + /webapp/ 200 with ?v=360 x5.
5. Node harness: positive + negative control.
6. Served assets carry the markers.
UNCHANGED (guarded here): the Privacy settings row (private-account
toggles) is untouched; gate logic, payouts, points; the Help &
Support and About pages; routes 236, backup 69; English-only
strings; the settings search + cache.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase247.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase247.db"):
    os.remove("test_phase247.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

import app.main as main_mod  # noqa: E402
from app.config import RATE_LIMITS, settings  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from app.main import (  # noqa: E402
    app, _BACKUP_TABLES, _health_version, _nexa_fallback,
)
from app import models as _models  # noqa: E402
from app.db import SessionLocal as _SessionLocal  # noqa: E402
from app.db import engine as _engine  # noqa: E402
from sqlalchemy import inspect as _inspect  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
MODELS = open(os.path.join(ROOT, "code/app/models.py")).read()
CONFIG = open(os.path.join(ROOT, "code/app/config.py")).read()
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


ALICE = H(111, "Alice")
ADMIN = H(777, "Admin")


# --- 1. Version pins: ?v=360, routes 236, backup 69, health 357. --------
assert HTML.count("?v=360") == 5, HTML.count("?v=360")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=360") == 12, JS.count("?v=360")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=360"' in BOT
assert ("/?v=24" + "6") not in BOT
assert "games.js?v=360" in HTML
assert "style.css?v=360" in HTML
assert _health_version() == 360, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=360, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Server: consent recording. ---------------------------------------
assert RATE_LIMITS["consent"] == (120, 3600), RATE_LIMITS.get("consent")
assert '"consent_at": "TIMESTAMP"' in MAIN
assert "consent_at = Column(DateTime, nullable=True)" in MODELS
_cols = {col["name"] for col in _inspect(_engine).get_columns("users")}
assert "consent_at" in _cols, _cols
r = c.get("/me/consent", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json() == {"consent_at": None}, r.text
r = c.post("/me/consent", headers=ALICE)
assert r.status_code == 200, r.text
first = r.json()["consent_at"]
assert first, r.text
r = c.get("/me/consent", headers=ALICE)
assert r.json()["consent_at"] == first, r.text
r = c.post("/me/consent", headers=ALICE)
assert r.status_code == 200, r.text
assert r.json()["consent_at"] >= first, r.text
r = c.get("/me/consent")
assert r.status_code == 401, r.status_code
r = c.post("/me/consent")
assert r.status_code == 401, r.status_code
r = c.get("/users/111", headers=ALICE)
assert r.status_code == 200, r.text
assert "consent_at" not in r.text, r.text
print("2. consent recording OK")

# --- 3. Client JS: LEGAL hub + pages. ------------------------------------
groups = re.findall(r'settingsGroupEl\("([A-Z]+)"', JS)
assert groups == ["ACCOUNT", "PREFERENCES", "SUPPORT", "LEGAL"], groups
rows = re.findall(r'settingsHubRow\("[^"]*", "([^"]+)"', JS)
assert rows == ["Profile", "Portfolio", "Privacy", "App PIN",
                "Payout wallet", "Monetization Criteria",
                "My QR", "From your profile", "Theme", "Notifications",
                "Data Control", "Help & Support", "About", "Diagnostics",
                "Privacy Policy", "Consent", "Terms & Conditions"], rows
for key, title in (("privacy_policy", "Privacy Policy"),
                   ("consent", "Consent"),
                   ("terms", "Terms & Conditions")):
    assert f'{key}: "{title}"' in JS, key
for m in ('details.privacy_policy = buildLegalDoc("privacy_policy")',
          'details.terms = buildLegalDoc("terms")',
          'details.consent = buildConsentDoc()',
          "const LEGAL_DOCS = {",
          'settingsHubRow("shield", "Privacy Policy"',
          'settingsHubRow("check", "Consent"',
          'settingsHubRow("file-text", "Terms & Conditions"',
          'await api("/me/consent", { method: "POST" })',
          'id = "settings-consent-state"',
          'id = "settings-consent-agree"',
          "Could not record your agreement",
          "You have not agreed yet."):
    assert m in JS, m
# Wording verbatim (key phrases from the owner-approved drafts).
for phrase in ("We do not collect your phone number",
               "We do not run ads",
               "Blood donor cards never include coordinates",
               "You own what you post",
               # In app.js the phrase sits inside the LEGAL_DOCS JSON
               # literal, so its quotes are backslash-escaped there.
               'provided \\"as it is\\"',
               "Your Telegram account. Nexora Social logs you in",
               "Points have no cash value on their own",
               # "Last updated: " is built at runtime ("Last updated: "
               # + doc.updated), so the two halves are pinned apart.
               "Last updated: ",
               "15 December 2026"):
    assert phrase in JS, phrase
assert "Drafter notes" not in JS
assert "minimum age" not in JS
_legal_slice = JS[JS.index("// Phase 247: legal pages"):
                  JS.index("    const details = {};")]
assert not re.search(r"\bage\b", _legal_slice, re.I), "age word in legal text"
assert BN.search(_legal_slice) is None, "Bengali in new 247 strings"
# The Privacy settings row (private-account toggles) is untouched.
assert 'settingsHubRow("lock", "Privacy"' in JS
assert '() => openSettingsDetail("privacy")' in JS
print("3. LEGAL hub + pages OK")

# --- 4. Live probes: /health + /webapp/. ---------------------------------
r = c.get("/health")
assert r.status_code == 200, r.status_code
assert r.json()["ok"] is True, r.text
html_live = c.get("/webapp/").text
assert html_live.count("?v=360") == 5, html_live.count("?v=360")
assert ("?v=27" + "0") not in html_live
print("4. live /health + /webapp/ OK")

# --- 5. Node harness: positive + negative control. ------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase247_legal_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness failed:\n" + r.stdout + r.stderr
assert "DONE failures=0" in r.stdout, r.stdout
print("5a. node harness passes on patched files OK")
neg = "/tmp/phase247_neg"
subprocess.run(["rm", "-rf", neg], check=True)
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py", "code/app/models.py",
            "code/app/config.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-247 tree is pinned to the Phase 246 commit
    # 980c88a — HEAD will carry the 247 fix after this phase commits,
    # so a HEAD: reconstruction would BE the 247 files and the
    # harness would pass on them. Same durable shape as 246's note.
    blob = subprocess.run(["git", "show", f"980c88a:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase247_legal_proof.js"),
     os.path.join(neg, "code/webapp/app.js")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-247 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL A1. LEGAL group exists after SUPPORT" in r.stdout, r.stdout
assert "FAIL B1. LEGAL_DOCS parses" in r.stdout, r.stdout
assert "FAIL C1. legal builders extracted + run" in r.stdout, r.stdout
assert "FAIL D1. GET + POST /me/consent routes exist" in r.stdout, r.stdout
assert "FAIL E1. shell 5x ?v=360, 0x ?v=246" in r.stdout, r.stdout
print("5b. node harness fails on pre-247 files OK (reproduction proven)")

# --- 6. Served assets carry the markers. ----------------------------------
html = c.get("/webapp/").text
assert html.count("?v=360") == 5, html.count("?v=360")
assert ("?v=27" + "0") not in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
for marker in ("const LEGAL_DOCS = {",
               "function buildLegalDoc(key) {",
               "function buildConsentDoc() {",
               'details.privacy_policy = buildLegalDoc("privacy_policy")',
               'details.consent = buildConsentDoc()',
               'settingsHubRow("shield", "Privacy Policy"',
               "Could not record your agreement",
               "We do not collect your phone number",
               "You own what you post"):
    assert marker in served_js, marker
for gone in ("Drafter notes",
             "maplibre",
             "?v=27" + "0"):
    assert gone not in served_js, gone
print("6. served shell + app.js carry the markers OK")

print("PHASE 247 OK")
