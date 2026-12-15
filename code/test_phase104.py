"""Phase 104: six more Theme Colours from the owner's fourth batch
of screenshots (Nov 12) — Instagram colour posts by
illustrator.blog_artist, each a nature photo with its printed
hex labels below it: Pink Hibiscus, Blue Hibiscus, Ripe Mango,
Red Rose, Autumn Maple, Avocado. Labels used as printed and
cross-checked by sampling the pills' own fills (band order and
hues match within JPEG tolerance). The picker now offers
33 shades; none duplicates an earlier one.
"""
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.parse

os.environ["BOT_TOKEN"] = "123456:TESTTOKEN"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase104.db"
os.environ["ADMIN_IDS"] = "999"

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient

from app.main import app

JS = open("webapp/app.js", encoding="utf-8").read()
HTML = open("webapp/index.html", encoding="utf-8").read()

NEW = {
    "pink-hibiscus": ("Pink Hibiscus",
                      ["#9F3571", "#C95E96", "#DD98B9", "#EAC1D5",
                       "#F2D9E6", "#87A34C", "#567846"]),
    "blue-hibiscus": ("Blue Hibiscus",
                      ["#9F354F", "#C56278", "#85B4D0", "#A7CEE2",
                       "#D1E5F0", "#70A255", "#437957"]),
    "ripe-mango": ("Ripe Mango",
                   ["#C6555B", "#C89159", "#D9AE8D", "#CCBB66",
                    "#A6B770", "#6FA255", "#477747"]),
    "red-rose": ("Red Rose",
                 ["#8E2F40", "#B63D4D", "#C66572", "#558056",
                  "#70A160", "#ACBD82", "#D2DCBF"]),
    "autumn-maple": ("Autumn Maple",
                     ["#A63838", "#C45959", "#CD7C68", "#CDA06A",
                      "#D4C17E", "#9DB557", "#7F6E32"]),
    "avocado": ("Avocado",
                ["#385A3B", "#506B44", "#637E55", "#79956C",
                 "#98A98C", "#DDE3D7"]),
}
for pid, (name, stops) in NEW.items():
    assert f'id: "{pid}"' in JS, pid
    assert f'name: "{name}"' in JS, name
    for hx in stops:
        assert hx in JS, (pid, hx)
# exactly 33 palettes, all ids unique. Scoped to
# THEME_PALETTES: Phase 216's CARD_DESIGNS entries share the
# { id, name } shape and must not be counted as themes.
_tp = JS.index('const THEME_PALETTES = [')
_depth = 0
_end = None
for _i in range(_tp, len(JS)):
    if JS[_i] == '[':
        _depth += 1
    elif JS[_i] == ']':
        _depth -= 1
        if _depth == 0:
            _end = _i
            break
assert _end is not None
ids = re.findall(r'\{ id: "([a-z0-9-]+)", name: ', JS[_tp:_end])
assert len(ids) == 35, len(ids)
assert len(set(ids)) == 35
# the new ids are valid theme saves (Phase 96 id rule)
import re as _re2
for pid in NEW:
    assert _re2.match(r"^[a-z0-9][a-z0-9-]{0,39}$", pid)
assert "app.js?v=318" in HTML and "style.css?v=318" in HTML
print("static contract OK")

def make_init_data(user):
    params = {"auth_date": str(int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


client = TestClient(app)


def auth(uid, name):
    r = client.post("/auth", json={
        "initData": make_init_data({"id": uid, "first_name": name})})
    assert r.status_code == 200, r.text
    return r.json()


def H(uid, name):
    return {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}


# A member can really save one of the new shades on their account
# and gets it back at login (Phase 96 storage).
auth(112, "ShadeFan2")
r = client.post("/me/theme",
                json={"picks": {"bg": "pink-hibiscus", "card": None,
                                "accent": "avocado"}},
                headers=H(112, "ShadeFan2"))
assert r.status_code == 200, r.text
back = auth(112, "ShadeFan2")["theme"]
assert back == {"bg": "pink-hibiscus", "card": None,
                "accent": "avocado"}, back

print("new shades save OK")
print("PHASE 104 OK")
