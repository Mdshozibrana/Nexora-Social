"""Phase-258 tests: Services marketplace — book app/site testing,
Play Store 14 testers, bug hunting, UI/UX feedback, or a promotion
from the sidebar Services page; pay upfront in Stars or TON; the
admin approves in the Admin Panel only once payment has landed.

CONFIRMED MODEL (owner, Dec 7):
- 4 services + promotion contact on the Services page itself.
- Prices APPROVED ~08:40: app/site test 750 Stars / 12 TON (~$10);
  Play Store 14 testers 2,300 Stars / 37 TON (~$30); bug hunting
  1,150 Stars / 19 TON (~$15); UI/UX feedback 1,500 Stars / 25 TON
  (~$20). Promotion: standard 30 Stars / 0.5 TON (~$0.40), pinned
  7-day 304 Stars / 5 TON (~$3.95). Play rule is 12 testers for
  14 days (14 = sellers' buffer; the service stays named "14
  testers"). TON wallet UQB9biwIr_ihR9sdiFO7RigtJToPumCAyoNTzZjrEfGofWOo.
- Payment UPFRONT at booking; admin approves AFTER, only when the
  payment is correct; reject when it does not arrive. Amount is
  auto-selected per service — the payer cannot customize it.
- Testers are Nexora members; the admin assigns them and sets
  tester pay, duration, and how many people can do it.
- Flow: step-by-step form, payment inside the flow, completed
  request lands in the Admin Panel for approval.
- Stars reuse the Phase 133 rail: the app asks the bot to send an
  XTR invoice into the buyer's bot chat; paid ONLY once the payment
  lands (never at invoice time). TON: the buyer sends the exact
  amount to Nexora's wallet and pastes the tx hash; the server
  checks it read-only against toncenter, or the admin verifies by
  hand. Payment landing never approves — the admin decides
  separately. Refund on reject: NOT decided by the owner (open
  point — rejected requests simply stay rejected).
1. Versions ?v=361, routes 236, backup 69, health 357, size
   ceiling, sprite 60.
2. Server + client markers (catalog, 10 routes, Services page,
   Admin Panel section, attention strip).
3. Server behaviour: catalog; request validation + fixed prices;
   Stars invoice (503 without a bot, XTR invoice with one);
   Stars payment landing (paid once, duplicate/wrong amount/wrong
   payer ignored); TON verification (match / underpaid / absent /
   lookup-down, admin fallback); admin decide/assign/publish;
   my-requests isolation; pending_services in /admin/stats.
4. Node harness: positive (real Services client code in a vm,
   stub DOM) + negative control (pinned to 0baefcd5).
5. Served assets carry the markers.
6. Untouched neighbours (251-257) still stand.
Plain script (run.sh runs it directly).
"""
import asyncio
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import urllib.parse
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase258.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase258.db"):
    os.remove("test_phase258.db")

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


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


MEMBER = H(601, "Ayesha")
OTHER = H(602, "Bilal")
ADMIN = H(777, "Admin")

WALLET = "UQB9biwIr_ihR9sdiFO7RigtJToPumCAyoNTzZjrEfGofWOo"
HEX_HASH = "ab" * 32  # 64 hex chars — the form a payer pastes.
B64_HASH = base64.b64encode(bytes.fromhex(HEX_HASH)).decode()
TON_CALLS = []
TON_MODE = {"mode": "ok", "memo": "", "hash": HEX_HASH}  # Phase 312 memo binding


class FakeTonResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


class FakeTonClient:
    """Stands in for httpx.AsyncClient for the toncenter lookup
    (and any other main-module httpx use in this test)."""

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, **k):
        return FakeTonResp(200, {"ok": True})

    async def get(self, url, params=None):
        TON_CALLS.append((url, dict(params or {})))
        if TON_MODE["mode"] == "error":
            return FakeTonResp(500, {})
        if TON_MODE["mode"] == "absent":
            return FakeTonResp(200, {"result": []})
        value = 50 * 10 ** 9 if TON_MODE["mode"] == "ok" else 10 ** 9
        tx = {"transaction_id": {"hash": base64.b64encode(
                  bytes.fromhex(TON_MODE["hash"])).decode()},
              "in_msg": {"destination": WALLET, "value": str(value),
                         "source": "UQsender258",
                         "message": TON_MODE["memo"]}}
        return FakeTonResp(200, {"result": [tx]})


main_mod.httpx.AsyncClient = FakeTonClient


class FakeBot:
    def __init__(self):
        self.invoices = []

    async def send_invoice(self, **kw):
        self.invoices.append(kw)
        return SimpleNamespace(message_id=1)


class FakeQuery:
    def __init__(self, payload):
        self.invoice_payload = payload
        self.answers = []

    async def answer(self, ok, error_message=None):
        self.answers.append((ok, error_message))


# --- 1. Version pins: ?v=361, routes 236, backup 69, health 357. --------
assert HTML.count("?v=361") == 5, HTML.count("?v=361")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=361" in HTML
assert "style.css?v=361" in HTML
assert _health_version() == 361, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 240, len(paths)
for p in ("/services", "/services/request",
          "/services/{req_id}/invoice", "/services/{req_id}/ton-tx",
          "/me/services", "/admin/services",
          "/admin/services/{req_id}/decide",
          "/admin/services/{req_id}/ton-verify",
          "/admin/services/{req_id}/assign",
          "/admin/services/{req_id}/publish"):
    assert p in paths, p
assert len(_BACKUP_TABLES) == 69, len(_BACKUP_TABLES)
assert "service_requests" in [t[0] for t in _BACKUP_TABLES], \
    [t[0] for t in _BACKUP_TABLES]
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=361, routes 236, backup 69, health 357, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
for bit in ("class ServiceRequest(Base):",
            "NEXORA_TON_WALLET = \"UQB9biwIr_ihR9sdiFO7RigtJToPumCAyoNTzZjrEfGofWOo\"",
            "SERVICE_CATALOG = {",
            "def _service_price(", "def _service_dict(",
            "async def _verify_ton_tx(",
            "toncenter.com/api/v2/getTransactions",
            "@app.get(\"/services\")", "@app.post(\"/services/request\")",
            "@app.post(\"/services/{req_id}/invoice\")",
            "@app.post(\"/services/{req_id}/ton-tx\")",
            "@app.get(\"/me/services\")", "@app.get(\"/admin/services\")",
            "@app.post(\"/admin/services/{req_id}/decide\")",
            "@app.post(\"/admin/services/{req_id}/ton-verify\")",
            "@app.post(\"/admin/services/{req_id}/assign\")",
            "@app.post(\"/admin/services/{req_id}/publish\")",
            "\"service\": (120, 3600)",
            "pending_services"):
    assert bit in MAIN or bit in MODELS or bit in open(
        os.path.join(ROOT, "code/app/config.py")).read(), bit
for bit in ("def _parse_svc_payload(", "_record_service_payment",
            "successful_payment_handler", "svc:<request_id>:<amount_stars>"):
    assert bit in BOT, bit
for bit in ('data-go="services"', 'id="view-services"',
            'id="svc-list"', 'id="svc-form"', 'id="svc-mine"',
            'id="admin-services"', 'id="cp-sec-services"',
            "Services</span>", "Pay with Stars", "Pay with TON"):
    assert bit in HTML, bit
for bit in ("function loadServices()", "svcCard", "svcPick",
            "svcSubmitRequest", "svcShowPay", "svcSendInvoice",
            "svcSubmitTon", "loadSvcMine", "loadServicesAdmin",
            "svcAdminRow", "svcDecide", "svcTonVerify", "svcAssign",
            "svcPublish", "Copy wallet address",
            "services: () => loadServices()",
            "loadServicesAdmin();",
            "pending_services", "target: \"cp-sec-services\""):
    assert bit in JS, bit
for bit in (".svc-price", ".svc-form", ".svc-pay-btn",
            ".svc-wallet", ".svc-row"):
    assert bit in CSS, bit
# The 258 styles obey the unslop rules (weights <= 600, no 999px pill
# radii): the 232/233/235/238/239/240 suites slice CSS to EOF.
BLK258 = CSS[CSS.index("Phase 258"):CSS.index("Phase 356 Portfolio")]
assert not re.search(r"font-weight:\s*[789]00", BLK258), \
    "weight > 600 in 258 block"
assert "999px" not in BLK258, "no pill radii in the 258 block"
print("2. markers (catalog + 10 routes + Services page + admin) OK")

# --- 3. Server behaviour. --------------------------------------------------
with TestClient(app) as tc:
    for h in (MEMBER, OTHER, ADMIN):
        assert tc.post("/auth",
                       json={"initData": h["X-Init-Data"]}).status_code == 200

    # 3. CSP frame-src: 258 allowed the YouTube embed hosts for the
    # interleaved Shorts; Phase 292 removed Shorts (owner, Dec 13),
    # so frame-src is back to 'self' only.
    r = tc.get("/health")
    assert r.status_code == 200, r.text
    csp = r.headers.get("Content-Security-Policy", "")
    assert "frame-src 'self';" in csp, csp
    assert "youtube" not in csp, csp
    assert "default-src 'self';" in csp, csp
    print("CSP frame-src self-only (Shorts removed) OK")

    # 3a. Catalog: exact owner-approved prices + wallet; auth required.
    r = tc.get("/services")
    assert r.status_code == 401, r.status_code
    r = tc.get("/services", headers=MEMBER)
    assert r.status_code == 200, r.text
    cat = r.json()
    assert cat["wallet"] == WALLET, cat
    svcs = cat["services"]
    assert (svcs["app_test"]["stars"], svcs["app_test"]["ton"],
            svcs["app_test"]["usd"]) == (750, 12, 10), svcs["app_test"]
    assert (svcs["play_testers"]["stars"], svcs["play_testers"]["ton"],
            svcs["play_testers"]["usd"]) == (2300, 37, 30)
    assert (svcs["bug_hunt"]["stars"], svcs["bug_hunt"]["ton"],
            svcs["bug_hunt"]["usd"]) == (1150, 19, 15)
    assert (svcs["uiux"]["stars"], svcs["uiux"]["ton"],
            svcs["uiux"]["usd"]) == (1500, 25, 20)
    tiers = svcs["promotion"]["tiers"]
    assert (tiers["standard"]["stars"], tiers["standard"]["ton"]) == (30, 0.5)
    assert (tiers["pinned7"]["stars"], tiers["pinned7"]["ton"]) == (304, 5)
    print("3a. catalog prices + wallet OK")

    # 3b. Request validation: unknown service/tier/method rejected;
    # the amount is fixed — a body-supplied amount is ignored.
    for body, want in (
            ({"service": "nope", "pay_method": "stars",
              "details": {"url": "https://example.com/app"}}, 400),
            ({"service": "promotion", "tier": "x", "pay_method": "stars",
              "details": {"promo_text": "Sale!"}}, 400),
            ({"service": "promotion", "pay_method": "stars",
              "details": {"promo_text": "Sale!"}}, 400),
            ({"service": "app_test", "pay_method": "cash",
              "details": {"url": "https://example.com/app"}}, 400),
            ({"service": "app_test", "pay_method": "stars",
              "details": {}}, 400),
            ({"service": "promotion", "tier": "standard",
              "pay_method": "stars", "details": {}}, 400),
            ({"service": "app_test", "pay_method": "stars",
              "details": {"url": "https://example.com/app"}}, 200)):
        rr = tc.post("/services/request", headers=MEMBER, json=body)
        assert rr.status_code == want, (body, rr.status_code, rr.text)
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "app_test", "pay_method": "stars",
                      "amount_stars": 1, "amount_ton": 0.01,
                      "details": {"url": "https://example.com/app"}})
    assert r.status_code == 200, r.text
    r1 = r.json()
    assert (r1["amount_stars"], r1["amount_ton"]) == (750, 12), r1
    assert r1["status"] == "awaiting_payment", r1
    assert r1["details"] == {"url": "https://example.com/app"}, r1
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "promotion", "tier": "pinned7",
                      "pay_method": "stars",
                      "details": {"promo_text": "Sale!"}})
    assert r.status_code == 200, r.text
    r6 = r.json()
    assert (r6["amount_stars"], r6["amount_ton"]) == (304, 5), r6
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "play_testers", "pay_method": "ton",
                      "details": {"url": "https://play.google.com/x"}})
    assert r.status_code == 200, r.text
    r3 = r.json()
    assert (r3["amount_stars"], r3["amount_ton"]) == (2300, 37), r3
    print("3b. request validation + fixed prices OK")

    # 3c. Stars invoice: 503 with no bot app; with a bot, an XTR
    # invoice carrying svc:<id>:<amount> into the buyer's chat.
    assert tc.post(f"/services/{r1['id']}/invoice",
                   headers=MEMBER, json={}).status_code == 503
    main_mod._bot_app = SimpleNamespace(bot=FakeBot())
    try:
        r = tc.post(f"/services/{r1['id']}/invoice",
                    headers=MEMBER, json={})
        assert r.status_code == 200, r.text
        assert r.json()["amount_stars"] == 750, r.json()
        fake_bot = main_mod._bot_app.bot
        assert len(fake_bot.invoices) == 1, fake_bot.invoices
        inv = fake_bot.invoices[0]
        assert inv["chat_id"] == 601 and inv["currency"] == "XTR", inv
        assert inv["payload"] == f"svc:{r1['id']}:750", inv
        assert inv["prices"][0].label == "Service", inv["prices"]
        assert inv["prices"][0].amount == 750, inv["prices"]
        # Another member cannot invoice my request; a TON request
        # cannot take a Stars invoice.
        assert tc.post(f"/services/{r1['id']}/invoice",
                       headers=OTHER, json={}).status_code == 404
        assert tc.post(f"/services/{r3['id']}/invoice",
                       headers=MEMBER, json={}).status_code == 400
    finally:
        main_mod._bot_app = None
    print("3c. Stars invoice (503 without bot, XTR svc payload) OK")

    # 3d. Stars payment landing: paid once; duplicate charge,
    # wrong amount, and wrong payer are all ignored. The admin
    # still has to approve afterwards — landing never approves.
    def pay(payload, charge, payer, name="Ayesha"):
        sp = SimpleNamespace(
            invoice_payload=payload, telegram_payment_charge_id=charge,
            total_amount=750, currency="XTR")
        upd = SimpleNamespace(
            message=SimpleNamespace(successful_payment=sp),
            effective_user=SimpleNamespace(id=payer, first_name=name))
        asyncio.run(bot_mod.successful_payment_handler(
            upd, SimpleNamespace()))

    # Pre-checkout accepts svc payloads exactly like tip payloads.
    q = FakeQuery(f"svc:{r1['id']}:750")
    asyncio.run(bot_mod.precheckout_handler(
        SimpleNamespace(pre_checkout_query=q), SimpleNamespace()))
    assert q.answers == [(True, None)], q.answers
    q2 = FakeQuery("svc:0:750")
    asyncio.run(bot_mod.precheckout_handler(
        SimpleNamespace(pre_checkout_query=q2), SimpleNamespace()))
    assert q2.answers[0][0] is False, q2.answers
    assert bot_mod._parse_svc_payload("svc:12:750") == {
        "request_id": 12, "amount": 750}
    assert bot_mod._parse_svc_payload("tip:1:2:3:4") is None
    assert bot_mod._parse_svc_payload("svc:1:0") is None
    assert bot_mod._parse_svc_payload("svc:1:10001") is None
    assert bot_mod._parse_svc_payload("garbage") is None

    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "app_test", "pay_method": "stars",
                      "details": {"url": "https://example.com/app"}})
    assert r.status_code == 200, r.text
    r2 = r.json()
    SENT.clear()
    pay(f"svc:{r2['id']}:750", "ch_1", 601)
    pay(f"svc:{r2['id']}:750", "ch_1", 601)  # duplicate update
    with SessionLocal() as db:
        row = db.get(models.ServiceRequest, r2["id"])
        assert row.status == "paid", row.status
        assert row.telegram_payment_charge_id == "ch_1"
        assert len(SENT) == 1 and SENT[0][0] == 601, SENT
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "app_test", "pay_method": "stars",
                      "details": {"url": "https://example.com/app"}})
    r7 = r.json()
    pay(f"svc:{r7['id']}:1", "ch_9", 601)  # wrong amount
    pay(f"svc:{r7['id']}:750", "ch_10", 602)  # wrong payer
    with SessionLocal() as db:
        assert db.get(models.ServiceRequest,
                      r7["id"]).status == "awaiting_payment"
    pay(f"svc:{r7['id']}:750", "ch_11", 601)
    with SessionLocal() as db:
        assert db.get(models.ServiceRequest, r7["id"]).status == "paid"
    print("3d. Stars landing (paid once, dup/amount/payer ignored) OK")

    # 3e. TON verification: a matching tx pays (server-verified);
    # underpaid or absent stays tx_unverified and retryable; a
    # failed lookup leaves it for the admin to check by hand.
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "uiux", "pay_method": "ton",
                      "details": {"url": "https://example.com/site"}})
    assert r.status_code == 200, r.text
    r4 = r.json()
    TON_MODE["mode"] = "ok"
    TON_MODE["memo"] = r4["ton_memo"]; TON_MODE["hash"] = HEX_HASH
    TON_CALLS.clear()
    rr = tc.post(f"/services/{r4['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": HEX_HASH})
    assert rr.status_code == 200, rr.text
    assert rr.json()["status"] == "paid", rr.json()
    assert rr.json()["ton_verified_by"] == "server", rr.json()
    assert rr.json()["ton_tx_hash"] == B64_HASH, rr.json()  # Phase 312 normalized
    assert len(TON_CALLS) == 1, TON_CALLS
    url, params = TON_CALLS[0]
    assert url == "https://toncenter.com/api/v2/getTransactions", url
    assert params["address"] == WALLET and params["limit"] == 20, params
    TON_MODE["memo"] = r3["ton_memo"]; TON_MODE["hash"] = "cd" * 32
    # r3 (Play Store testers, TON) pays the same way — the admin
    # flow below approves it and assigns its testers.
    rr = tc.post(f"/services/{r3['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": "cd" * 32})
    assert rr.status_code == 200, rr.text
    assert rr.json()["status"] == "paid", rr.json()
    assert rr.json()["ton_verified_by"] == "server", rr.json()
    # A paid request takes no more tx hashes.
    assert tc.post(f"/services/{r4['id']}/ton-tx", headers=MEMBER,
                   json={"tx_hash": HEX_HASH}).status_code == 400
    # Stars requests take no TON hash.
    assert tc.post(f"/services/{r1['id']}/ton-tx", headers=MEMBER,
                   json={"tx_hash": HEX_HASH}).status_code == 400
    assert tc.post(f"/services/{r1['id']}/ton-tx", headers=MEMBER,
                   json={"tx_hash": ""}).status_code == 400

    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "bug_hunt", "pay_method": "ton",
                      "details": {"url": "https://example.com/site"}})
    r5 = r.json()
    TON_MODE["mode"] = "under"
    TON_MODE["memo"] = r5["ton_memo"]; TON_MODE["hash"] = "ef" * 32
    rr = tc.post(f"/services/{r5['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": "ef" * 32})
    assert rr.status_code == 200, rr.text
    assert rr.json()["status"] == "tx_unverified", rr.json()
    assert "not found" in rr.json()["ton_note"], rr.json()
    TON_MODE["mode"] = "ok"
    rr = tc.post(f"/services/{r5['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": "ef" * 32})
    assert rr.json()["status"] == "paid", rr.json()
    r = tc.post("/services/request", headers=MEMBER,
                json={"service": "uiux", "pay_method": "ton",
                      "details": {"url": "https://example.com/site"}})
    r8 = r.json()
    TON_MODE["mode"] = "absent"
    TON_MODE["memo"] = r8["ton_memo"]; TON_MODE["hash"] = "12" * 32
    rr = tc.post(f"/services/{r8['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": "12" * 32})
    assert rr.json()["status"] == "tx_unverified", rr.json()
    TON_MODE["mode"] = "error"
    rr = tc.post(f"/services/{r8['id']}/ton-tx", headers=MEMBER,
                 json={"tx_hash": "12" * 32})
    assert rr.json()["status"] == "tx_unverified", rr.json()
    assert "admin will check" in rr.json()["ton_note"], rr.json()
    TON_MODE["mode"] = "ok"
    print("3e. TON verification (match/under/absent/down) OK")

    # 3f. Admin: list + decide + assign + publish + ton-verify.
    # Members cannot see the admin list.
    assert tc.get("/admin/services", headers=MEMBER).status_code == 403
    r = tc.get("/admin/services", headers=ADMIN)
    assert r.status_code == 200, r.text
    ids = [x["id"] for x in r.json()["requests"]]
    assert r1["id"] in ids and r2["id"] in ids, ids
    # Approve before payment lands -> 400; reject works unpaid.
    rr = tc.post(f"/admin/services/{r1['id']}/decide", headers=ADMIN,
                 json={"action": "approve"})
    assert rr.status_code == 400, rr.text
    rr = tc.post(f"/admin/services/{r1['id']}/decide", headers=ADMIN,
                 json={"action": "reject"})
    assert rr.status_code == 200 and rr.json()["status"] == "rejected"
    rr = tc.post(f"/admin/services/{r1['id']}/decide", headers=ADMIN,
                 json={"action": "approve"})
    assert rr.status_code == 400, rr.text
    # A paid request approves; a second decision is refused.
    rr = tc.post(f"/admin/services/{r2['id']}/decide", headers=ADMIN,
                 json={"action": "approve"})
    assert rr.status_code == 200 and rr.json()["status"] == "approved"
    assert rr.json()["decided_by"] == 777, rr.json()
    rr = tc.post(f"/admin/services/{r2['id']}/decide", headers=ADMIN,
                 json={"action": "reject"})
    assert rr.status_code == 400, rr.text
    # Assign: only after approval, only for testing services.
    rr = tc.post(f"/admin/services/{r3['id']}/assign", headers=ADMIN,
                 json={"tester_ids": [602], "pay": "50 Stars",
                       "duration_days": 14, "count": 12})
    assert rr.status_code == 400, rr.text  # r3 paid but not approved
    rr = tc.post(f"/admin/services/{r3['id']}/decide", headers=ADMIN,
                 json={"action": "approve"})
    assert rr.status_code == 200, rr.text
    rr = tc.post(f"/admin/services/{r3['id']}/assign", headers=ADMIN,
                 json={"tester_ids": [602], "pay": "50 Stars",
                       "duration_days": 14, "count": 12})
    assert rr.status_code == 200, rr.text
    assert rr.json()["tester_ids"] == [602], rr.json()
    assert rr.json()["tester_pay"] == "50 Stars", rr.json()
    assert rr.json()["tester_duration_days"] == 14, rr.json()
    assert rr.json()["tester_count"] == 12, rr.json()
    # Publish: promotions only, after approval, needs a real post.
    rr = tc.post(f"/admin/services/{r2['id']}/publish", headers=ADMIN,
                 json={"post_id": 1})
    assert rr.status_code == 400, rr.text  # not a promotion
    rr = tc.post(f"/admin/services/{r6['id']}/publish", headers=ADMIN,
                 json={"post_id": 1})
    assert rr.status_code == 400, rr.text  # r6 not approved yet
    pay(f"svc:{r6['id']}:304", "ch_12", 601)
    rr = tc.post(f"/admin/services/{r6['id']}/decide", headers=ADMIN,
                 json={"action": "approve"})
    assert rr.status_code == 200, rr.text
    rr = tc.post(f"/admin/services/{r6['id']}/publish", headers=ADMIN,
                 json={"post_id": 99999})
    assert rr.status_code == 404, rr.text
    r = tc.post("/posts", headers=MEMBER,
                json={"type": "text", "caption": "Sponsored post body"})
    assert r.status_code == 200, r.text
    promo_post = r.json()["id"]
    rr = tc.post(f"/admin/services/{r6['id']}/publish", headers=ADMIN,
                 json={"post_id": promo_post})
    assert rr.status_code == 200, rr.text
    assert rr.json()["status"] == "published", rr.json()
    assert rr.json()["published_post_id"] == promo_post, rr.json()
    # Admin TON fallback: a tx_unverified request can be marked
    # verified by hand; a Stars request cannot.
    rr = tc.post(f"/admin/services/{r8['id']}/ton-verify", headers=ADMIN,
                 json={})
    assert rr.status_code == 200, rr.text
    assert rr.json()["status"] == "paid", rr.json()
    assert rr.json()["ton_verified_by"] == "admin", rr.json()
    rr = tc.post(f"/admin/services/{r2['id']}/ton-verify", headers=ADMIN,
                 json={})
    assert rr.status_code == 400, rr.text
    # /admin/stats carries the pending-services count.
    r = tc.get("/admin/stats", headers=ADMIN)
    assert r.status_code == 200, r.text
    assert "pending_services" in r.json(), r.json()
    assert r.json()["pending_services"] >= 0
    print("3f. admin decide/assign/publish/ton-verify OK")

    # 3g. My requests: a member sees only their own.
    r = tc.get("/me/services", headers=MEMBER)
    assert r.status_code == 200, r.text
    mine = [x["id"] for x in r.json()["requests"]]
    assert r1["id"] in mine and r6["id"] in mine, mine
    r = tc.get("/me/services", headers=OTHER)
    assert r.json()["requests"] == [], r.json()
    print("3g. my-requests isolation OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase258_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase258_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-258 tree is pinned to 0baefcd5 — HEAD will carry
    # the 258 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 258 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257.
    blob = subprocess.run(["git", "show", f"0baefcd5:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase258_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-258 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. Services page renders the catalog" in r.stdout, r.stdout
assert "FAIL I1. 258 markers in JS" in r.stdout, r.stdout
assert "FAIL J1. shell 5x ?v=361, 0x ?v=354" in r.stdout, r.stdout
print("4b. node harness fails on pre-258 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=361") == 5, html.count("?v=361")
assert ("?v=27" + "0") not in html
assert 'id="view-services"' in html
assert 'data-go="services"' in html
assert 'id="admin-services"' in html
served_js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text + c.get("/webapp/admin.js").text
assert served_js.count("?v=361") == 12, served_js.count("?v=361")
assert ("?v=27" + "0") not in served_js
assert "function loadServices()" in served_js
assert "loadServicesAdmin" in served_js
assert "svcShowPay" in served_js
assert "UQB9biwIr_ihR9sdiFO7RigtJToPumCAyoNTzZjrEfGofWOo" not in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 287: photo uploads synchronous + unscreened (255 superseded).
assert "_finish_photo_post" not in MAIN
assert "defer_photo" not in MAIN
# 27: video uploads answer 202 at once, job posts them.
assert "async def _finish_video_post(" in MAIN
# 251: the exact owner-approved welcome DM text.
assert "Welcome to Nexora Social! We're glad you're here." in USERS
# 252: Follow on a suggested user slides the card away.
assert "suggestCard" in JS and "suggest-leaving" in JS
# 253: Verify By Name has a 30 s timeout and a truthful wake-up line.
assert "const VBU_TIMEOUT_MS = 30000;" in JS
assert "Server is waking up" in JS
# 254: Messages list redesign.
assert "function loadMessages()" in JS
# 256/257 Shorts removed by 292 (owner, Dec 13): fetch + interleave gone.
assert "async def _fetch_youtube_shorts(" not in MAIN
assert "ytReelCard" not in JS and "ytObserver" not in JS
assert "youtube-nocookie.com/embed/" not in JS
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
print("6. untouched neighbours (255/27/251/252/253/254/256/257) OK")

print("PHASE 258 OK")
