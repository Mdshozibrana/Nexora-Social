"""Phase-114 tests: My QR page (owner, Nov 13).

- Sidebar "My QR" page: each member's own profile link as a QR.
- Server-generated Funny QR stamp PNG (Phase 368: perforated stamp,
  dotted modules over a per-member funny animal, "scan me"), fetched
  with a user-bound token; the QR encodes exactly
  the member's bot deep link ?start=profile_<id>.
- Bot /start profile_<id>: normal welcome + a View-profile button
  into the app (startapp link); unknown ids get no button.
- App reads start_param on launch and opens that profile
  (routeStartParam; openProfile itself handles a bad id).
"""
import asyncio
import hashlib
import hmac
import io
import json
import os
import time
import urllib.parse
from types import SimpleNamespace

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase114.db"

import app.bot as bot_mod  # noqa: E402

async def _no_poll(app):
    return None

bot_mod.start_bot = _no_poll

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app import models  # noqa: E402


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


CAROL, DAVE = H(333, "Carol"), H(444, "Dave")
PROFILE_LINK = "https://t.me/NexoraSocial_bot?start=profile_333"


def qr_matrix(link):
    # Phase 368: EC level H, no border (dotted funny QR).
    import qrcode
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H,
                       border=0)
    qr.add_data(link)
    qr.make(fit=True)
    return qr.modules


def sample_qr_grid(png_bytes, link):
    """Read the module grid back out of the Funny QR stamp: the square
    sits at (70, 66), 620 px, pad 4.5% — sample each module centre."""
    from PIL import Image
    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    assert img.size == (760, 980), img.size
    matrix = qr_matrix(link)
    n = len(matrix)
    size, pad = 620, 620 * 0.045
    cell = (size - 2 * pad) / n
    gray = img.convert("L")
    grid = []
    for r in range(n):
        row = []
        for c in range(n):
            px = gray.getpixel((int(70 + pad + (c + 0.5) * cell),
                                int(66 + pad + (r + 0.5) * cell)))
            row.append(px < 128)
        grid.append(row)
    return img, grid


class FakeMessage:
    def __init__(self):
        self.replies = []

    async def reply_text(self, text, reply_markup=None):
        self.replies.append((text, reply_markup))
        return None


def fake_update(uid, name):
    user = SimpleNamespace(id=uid, username=name.lower(),
                           first_name=name)
    return SimpleNamespace(effective_user=user, message=FakeMessage())


def profile_buttons(markup):
    out = []
    if markup is None:
        return out
    for row in markup.inline_keyboard:
        for b in row:
            out.append((b.text, b.url))
    return out


with TestClient(app) as c:
    for h in (CAROL, DAVE):
        r = c.post("/auth", json={"initData": h["X-Init-Data"]})
        assert r.status_code == 200

    # QR token + PNG for Carol.
    r = c.get("/me/qr-token", headers=CAROL)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    assert token
    r = c.get("/me/qr?qt=" + token)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/png", r.headers
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    assert "max-age=86400" in r.headers.get("cache-control", "")
    png = r.content

    # The QR in the image encodes exactly Carol's profile link.
    img, grid = sample_qr_grid(png, PROFILE_LINK)
    expected = qr_matrix(PROFILE_LINK)
    assert len(grid) == len(expected), (len(grid), len(expected))
    _n = len(expected)
    for _r in range(_n):
        for _c in range(_n):
            _corner = any(fr <= _r < fr + 7 and fc <= _c < fc + 7
                          and (_r - fr) in (0, 6) and (_c - fc) in (0, 6)
                          for fr, fc in ((0, 0), (0, _n - 7), (_n - 7, 0)))
            if not _corner:
                assert grid[_r][_c] == bool(expected[_r][_c]), (_r, _c)
    w, h = img.size
    # Stamp corners are transparent (perforated edge).
    for (x, y) in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)):
        assert img.getpixel((x, y))[3] == 0, (x, y, img.getpixel((x, y)))
    # "scan me" label: dark pixels bottom-left below the QR.
    gray = img.convert("L")
    dark = sum(
        1 for y in range(h - 130, h - 60)
        for x in range(60, 320)
        if gray.getpixel((x, y)) < 128)
    assert dark > 100, f"no scan me label drawn ({dark} dark px)"
    print("Funny QR stamp encodes the profile link, scan me OK")

    # A different member gets different bytes; bad tokens are refused.
    r2 = c.get("/me/qr-token", headers=DAVE)
    png2 = c.get("/me/qr?qt=" + r2.json()["token"]).content
    assert png2 != png, "Dave's QR must differ from Carol's"
    assert c.get("/me/qr").status_code == 401
    assert c.get("/me/qr?qt=" + token[:-2] + "xx").status_code == 401
    print("per-member QR + token gate OK")

    # Bot /start with a profile payload: welcome names Dave and
    # offers the View-profile button into the app.
    db = SessionLocal()
    carol = db.get(models.User, 333)
    carol.photo_file_id = "FAKEPHOTO"
    db.commit()
    db.close()
    upd = fake_update(333, "Carol")
    asyncio.run(bot_mod.start_handler(
        upd, SimpleNamespace(args=["profile_444"])))
    assert len(upd.message.replies) == 1
    text, markup = upd.message.replies[0]
    assert "Dave" in text, text
    btns = profile_buttons(markup)
    assert any("profile_444" in (u or "") and "nexorasocial" in (u or "")
               for (_, u) in btns), btns
    assert any("View Dave" in t for (t, _) in btns), btns
    print("bot /start profile_444: welcome + View-profile button OK")

    # Unknown profile id, and no payload: plain welcome, no button.
    upd2 = fake_update(333, "Carol")
    asyncio.run(bot_mod.start_handler(
        upd2, SimpleNamespace(args=["profile_999999"])))
    assert not any("profile_" in (u or "")
                   for (_, u) in profile_buttons(upd2.message.replies[0][1]))
    upd3 = fake_update(333, "Carol")
    asyncio.run(bot_mod.start_handler(upd3, SimpleNamespace(args=[])))
    assert not any("profile_" in (u or "")
                   for (_, u) in profile_buttons(upd3.message.replies[0][1]))
    print("bot /start without a valid profile: no profile button OK")

    # Client: sidebar item, view, loaders, routing, earlier phases.
    html = c.get("/webapp/").text
    assert 'data-go="qr"' in html and "My QR" in html, "sidebar item gone"
    assert 'id="view-qr"' in html and 'id="qr-box"' in html, "view gone"
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert "async function loadMyQr()" in js, "loadMyQr gone"
    assert "async function downloadQr(btn, qrUrl)" in js, "downloadQr gone"
    assert "function routeStartParam()" in js, "routeStartParam gone"
    assert "function bootOk()" in js, "bootOk gone"
    assert "showTaskAd" in js, "Phase 113 wiring gone"
    assert "openPhotoViewer" in js, "Phase 112 wiring gone"
    css = c.get("/webapp/style.css").text
    assert ".qr-card" in css and ".qr-img" in css, "QR CSS gone"
    for asset in ("style.css?v=394", "app.js?v=394", "games.js?v=394"):
        assert asset in html, asset
    print("client: sidebar, view, loaders, routing, ?v=394 OK")

print("PHASE 114 OK")
