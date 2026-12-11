"""Phase-257 tests: trending YouTube Shorts INTERLEAVED with the
member videos on the Videos page, with normal Reels-style muted
autoplay.

CONFIRMED MODEL (owner, Dec 7, ~05:43 proposal + ~05:47 "বানাও তবে
৪ টা ভিডিওর পর না, যেহেতু ইউজার ভিডিও কম তাই বেশি বেশি দেখাবে"):
1 Short after EVERY 1 member video (alternating member, Short,
member, Short...), because member videos are few. When the member
feed is exhausted, the Shorts not yet shown are appended in
sequence, so all 25 can appear. Both Explore and Following tabs
(loadVideos is the single path). Shorts autoplay MUTED as they snap
into view, exactly like member reels (same IntersectionObserver
root #view-videos, threshold 0.6); the YouTube iframe mounts
lazily, only while its card is on screen, and is removed when
scrolled away — at most one Short plays at a time. Embed: official
youtube-nocookie iframe, autoplay=1&mute=1, enablejsapi=1 (corner
sound toggle via postMessage). Every Short card carries a visible
"YouTube Shorts" badge so it is never mistaken for a member's
video. The separate bottom section is GONE. Fetch is the 261 source:
/videos/youtube-shorts, funny Indian comedy Shorts (IN), <=180 s,
first 25, 1 h server cache. No key / upstream error -> no Shorts interleaved,
member videos unaffected. Never scrapes YouTube, never fakes data.
1. Versions ?v=281, routes 231, backup 65, health 281, size
   ceiling, sprite 60.
2. Server + client markers (interleave present, section gone).
3. Server behaviour: the 256 fetch survives (no key -> available
   false; key + stubbed upstream -> filtered + mapped; second call
   cached; upstream error -> available false; no auth -> 401).
4. Node harness: positive (real loadVideos interleave + autoplay
   in a vm, stub DOM, recording IntersectionObserver).
5. Node harness fails on pre-257 files (pinned to 06ce2ae4).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 231, backup 65; the photo 202
path (255); the video 202 path (27); the 251 welcome DM; the 252
suggest auto-scroll; the 253 Verify By Name fix; the 254 Messages
redesign; user videos load exactly as before.
Plain script (run.sh runs it directly).
"""
import asyncio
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase257.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase257.db"):
    os.remove("test_phase257.db")

import app.bot as bot_mod  # noqa: E402


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app.config import settings  # noqa: E402
from app import models  # noqa: E402
import app.main as main_mod  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from app.main import app, _BACKUP_TABLES, _health_version  # noqa: E402

ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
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

# --- fakes: the YouTube upstream is stubbed, never called for real. ---
# Phase 261: the fetch calls search.list first (snippet only), then
# videos.list for the ids it returned; the fallback is a second
# videos.list (chart=mostPopular, IN comedy). The fake routes by URL
# and by YT_MODE: ok | few | search-error | error.
YT_CALLS = []
YT_MODE = {"mode": "ok"}

SEARCH_OK = ["AAA111AAA11", "BBB222BBB22", "CCC333CCC33",
             "DDD444DDD44", "EEE555EEE55", "FFF666FFF66",
             "GGG777GGG77", "HHH888HHH88", "III999III99",
             "JJJ000JJJ00", "KKK111KKK11", "LLL222LLL22"]
SEARCH_FEW = ["AAA111AAA11", "BBB222BBB22", "CCC333CCC33"]
VIDEOS_OK = {
    "AAA111AAA11": ("Short one", "Chan A", "PT45S"),
    "BBB222BBB22": ("Short two", "Chan B", "PT30S"),
    "CCC333CCC33": ("Short three", "Chan C", "PT1M"),
    "DDD444DDD44": ("Short four", "Chan D", "PT1M30S"),
    "EEE555EEE55": ("Short five", "Chan E", "PT2M"),
    "FFF666FFF66": ("Short six", "Chan F", "PT2M30S"),
    "GGG777GGG77": ("Short seven", "Chan G", "PT10S"),
    "HHH888HHH88": ("Short eight", "Chan H", "PT20S"),
    "III999III99": ("Short nine", "Chan I", "PT3M"),
    "JJJ000JJJ00": ("Short ten", "Chan J", "PT59S"),
    "KKK111KKK11": ("Too long", "Chan K", "PT3M1S"),
    "LLL222LLL22": ("No duration", "Chan L", None),
}
def _yt_item(vid, title, channel, dur):
    return {"id": vid,
            "snippet": {"title": title, "channelTitle": channel,
                        "thumbnails": {"medium": {"url":
                            "https://i.ytimg.com/vi/" + vid +
                            "/mqdefault.jpg"}}},
            "contentDetails": {"duration": dur},
            "statistics": {"viewCount": "1234567"}}


def _yt_search_item(vid, title, channel):
    return {"id": {"kind": "youtube#video", "videoId": vid},
            "snippet": {"title": title, "channelTitle": channel,
                        "thumbnails": {"medium": {"url":
                            "https://i.ytimg.com/vi/" + vid +
                            "/mqdefault.jpg"}}}}


TRENDING = [
    _yt_item("MMM333MMM33", "Trend one", "Chan M", "PT1M"),
    _yt_item("NNN444NNN44", "Trend two", "Chan N", "PT1M30S"),
    _yt_item("OOO555OOO55", "Trend long", "Chan O", "PT5M"),
    _yt_item("PPP666PPP66", "Trend three", "Chan P", "PT15S"),
    _yt_item("QQQ777QQQ77", "Trend four", "Chan Q", "PT2M"),
]


class FakeYTResp:
    def __init__(self, status, body):
        self.status_code = status
        self._body = body

    def json(self):
        return self._body


class FakeYTClient:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, **k):
        # The app also uses httpx for the Bot API (welcome DM push at
        # /auth); a fake success keeps those paths working.
        return FakeYTResp(200, {"ok": True})

    async def get(self, url, params=None):
        YT_CALLS.append((url, dict(params or {})))
        mode = YT_MODE["mode"]
        if mode == "error":
            return FakeYTResp(500, {})
        if "search" in url:
            if mode == "search-error":
                return FakeYTResp(500, {})
            ids = SEARCH_FEW if mode == "few" else SEARCH_OK
            return FakeYTResp(200, {"items": [
                _yt_search_item(v, "Search " + v[:3], "Chan " + v[:1])
                for v in ids]})
        # videos.list: trending chart vs id lookup.
        if (params or {}).get("chart") == "mostPopular":
            return FakeYTResp(200, {"items": TRENDING})
        want = ((params or {}).get("id") or "").split(",")
        items = []
        for vid in want:
            if vid not in VIDEOS_OK:
                continue
            title, channel, dur = VIDEOS_OK[vid]
            if dur is None:
                items.append({"id": vid,
                              "snippet": {"title": title,
                                          "channelTitle": channel,
                                          "thumbnails": {"medium": {"url":
                                              "https://i.ytimg.com/vi/" + vid +
                                              "/mqdefault.jpg"}}},
                              "contentDetails": {},
                              "statistics": {"viewCount": "1234567"}})
            else:
                items.append(_yt_item(vid, title, channel, dur))
        return FakeYTResp(200, {"items": items})

main_mod.httpx.AsyncClient = FakeYTClient


def reset_cache():
    main_mod._YT_SHORTS_CACHE["at"] = 0.0
    main_mod._YT_SHORTS_CACHE["data"] = None


# --- 1. Version pins: ?v=281, routes 231, backup 65, health 281. --------
assert HTML.count("?v=281") == 5, HTML.count("?v=281")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=281") == 4, JS.count("?v=281")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=281"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=281" in HTML
assert "style.css?v=281" in HTML
assert _health_version() == 281, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 231, len(paths)
assert "/videos/youtube-shorts" in paths, paths
assert len(_BACKUP_TABLES) == 65, len(_BACKUP_TABLES)
assert len(JS) < 650000, len(JS)
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=281, routes 231, backup 65, health 281, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
# The 261 fetch source (search + fallback).
for bit in ("YOUTUBE_API_KEY",
            "async def _fetch_youtube_shorts(",
            "def _yt_duration_seconds(",
            '@app.get("/videos/youtube-shorts")',
            "chart=mostPopular", "regionCode=IN",
            "funny Indian comedy shorts", "videoDuration",
            "videoCategoryId", "_YT_SHORTS_MAX = 25",
            "_YT_SHORTS_TTL = 3600"):
    assert bit in MAIN, bit
assert 'YOUTUBE_API_KEY: str = os.environ.get("YOUTUBE_API_KEY", "")' in open(
    os.path.join(ROOT, "code/app/config.py")).read()
# The 257 interleave is present in the client.
for bit in ("loadYouTubeShorts", "ytReelCard", "ytObserver",
            "ytMountPlayer", "ytUnmountPlayer", "nextYtShort",
            "appendRemainingYtShorts", "youtube-nocookie.com/embed/",
            "YouTube Shorts", "/videos/youtube-shorts",
            "autoplay=1&mute=", "enablejsapi=1",
            'loadVideos(true); maybeShowAd();'):
    assert bit in JS, bit
# The bottom section is gone: none of its ids/text/code survives.
for bit in ('id="yt-shorts"', 'id="yt-shorts-row"',
            'id="yt-shorts-player"', 'id="yt-shorts-empty"',
            "Shorts unavailable right now."):
    assert bit not in HTML, bit
    assert bit not in JS, bit
for bit in ("ytShortCard", "playYouTubeShort"):
    assert bit not in JS, bit
for bit in (".yt-shorts", ".yt-row", ".yt-card", ".yt-player"):
    assert bit not in CSS, bit
for bit in (".yt-reel", ".yt-badge", ".yt-reel-thumb",
            ".yt-reel iframe", ".yt-channel", ".yt-reel .yt-dur"):
    assert bit in CSS, bit
# The 257 styles obey the unslop rules (weights <= 600, no 999px pill radii):
# the 232/233/235/238/239/240 suites slice CSS to EOF and failed on the badge.
BLK257 = CSS[CSS.index("Phase 257"):]
assert not re.search(r"font-weight:\s*[789]00", BLK257), "weight > 600 in 257 block"
assert "999px" not in BLK257, "no pill radii in the 257 block"
print("2. markers (fetch kept + interleave present + section gone) OK")

# --- 3. Server behaviour (the 256 fetch survives). -------------------------
with TestClient(app) as tc:
    tc.post("/auth", json={"initData": MEMBER["X-Init-Data"]})

    # 3a. No key -> honest unavailable, no upstream call.
    settings.YOUTUBE_API_KEY = ""
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json() == {"available": False, "shorts": []}, r.json()
    assert YT_CALLS == [], YT_CALLS
    print("3a. no key -> available false, no upstream call OK")

    # 3b. Key + stubbed upstream: search -> videos.list, filtered
    # (<=180 s) + mapped, pool 10 (the boundary: no fallback at 10).
    settings.YOUTUBE_API_KEY = "test-key"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True, body
    assert [s["id"] for s in body["shorts"]] == [
        "AAA111AAA11", "BBB222BBB22", "CCC333CCC33", "DDD444DDD44",
        "EEE555EEE55", "FFF666FFF66", "GGG777GGG77", "HHH888HHH88",
        "III999III99", "JJJ000JJJ00"], body
    assert body["shorts"][0] == {
        "id": "AAA111AAA11", "title": "Short one", "channel": "Chan A",
        "thumb": "https://i.ytimg.com/vi/AAA111AAA11/mqdefault.jpg",
        "duration_s": 45, "views": "1234567"}, body["shorts"][0]
    assert body["shorts"][1]["duration_s"] == 30, body
    assert body["shorts"][9]["duration_s"] == 59, body
    assert len(YT_CALLS) == 2, YT_CALLS
    url, params = YT_CALLS[0]
    assert url == "https://www.googleapis.com/youtube/v3/search", url
    assert params["part"] == "snippet", params
    assert params["q"] == "funny Indian comedy shorts", params
    assert params["type"] == "video", params
    assert params["videoDuration"] == "short", params
    assert params["regionCode"] == "IN", params
    assert params["maxResults"] == 50, params
    assert params["order"] == "viewCount", params
    assert params["key"] == "test-key", params
    url, params = YT_CALLS[1]
    assert url == "https://www.googleapis.com/youtube/v3/videos", url
    assert "contentDetails" in params["part"], params
    assert params["id"] == ",".join(SEARCH_OK), params
    assert params["maxResults"] == 50, params
    assert params["key"] == "test-key", params
    print("3b. search + videos.list filters + maps + params OK")

    # 3c. Second call served from cache (no second upstream call).
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json() == body, r.json()
    assert len(YT_CALLS) == 2, YT_CALLS
    print("3c. cache serves the second call OK")

    # 3d. Upstream error on every call -> honest unavailable.
    YT_MODE["mode"] = "error"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    assert r.json() == {"available": False, "shorts": []}, r.json()
    YT_MODE["mode"] = "ok"
    print("3d. upstream error -> available false OK")

    # 3d2. Primary yields 3 usable (<10) -> trending-IN-comedy
    # fallback runs and tops the pool up to 7, primary first.
    YT_MODE["mode"] = "few"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True, body
    assert [s["id"] for s in body["shorts"]] == [
        "AAA111AAA11", "BBB222BBB22", "CCC333CCC33",
        "MMM333MMM33", "NNN444NNN44", "PPP666PPP66",
        "QQQ777QQQ77"], body
    assert len(YT_CALLS) == 3, YT_CALLS
    url, params = YT_CALLS[2]
    assert url == "https://www.googleapis.com/youtube/v3/videos", url
    assert params["chart"] == "mostPopular", params
    assert params["regionCode"] == "IN", params
    assert params["videoCategoryId"] == "23", params
    assert params["maxResults"] == 50, params
    YT_MODE["mode"] = "ok"
    print("3d2. few primary -> trending fallback tops up OK")

    # 3d3. Search itself errors -> fallback still serves trending.
    YT_MODE["mode"] = "search-error"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True, body
    assert [s["id"] for s in body["shorts"]] == [
        "MMM333MMM33", "NNN444NNN44", "PPP666PPP66",
        "QQQ777QQQ77"], body
    assert len(YT_CALLS) == 2, YT_CALLS
    assert YT_CALLS[0][0].endswith("/search"), YT_CALLS
    assert YT_CALLS[1][1].get("chart") == "mostPopular", YT_CALLS
    YT_MODE["mode"] = "ok"
    print("3d3. search error -> fallback serves trending OK")

    # 3e. No auth -> 401.
    reset_cache()
    r = tc.get("/videos/youtube-shorts")
    assert r.status_code == 401, r.status_code
    print("3e. no auth -> 401 OK")

    settings.YOUTUBE_API_KEY = ""

# --- 3f. Duration parser units. --------------------------------------------
f = main_mod._yt_duration_seconds
assert f("PT45S") == 45
assert f("PT2M30S") == 150
assert f("PT1H2M3S") == 3723
assert f("PT10S") == 10
assert f("") is None
assert f("garbage") is None
assert f("PT") is None
assert f(None) is None
print("3f. duration parser units OK")

# --- 4. Node harness: positive + negative control. -------------------------
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase257_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase257_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-257 tree is pinned to 06ce2ae4 — HEAD will carry
    # the 257 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 257 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256.
    blob = subprocess.run(["git", "show", f"06ce2ae4:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase257_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-257 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL B1. 3 members + 3 Shorts interleave 1-for-1 in order" in r.stdout, r.stdout
assert "FAIL D1. setTab videos branch calls loadVideos, no separate loader" in r.stdout, r.stdout
assert "FAIL E1. interleave markers in JS" in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=281, 0x ?v=280" in r.stdout, r.stdout
print("4b. node harness fails on pre-257 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=281") == 5, html.count("?v=281")
assert ("?v=27" + "0") not in html
assert 'id="yt-shorts"' not in html
assert 'id="video-list"' in html
served_js = c.get("/webapp/app.js").text
assert served_js.count("?v=281") == 4, served_js.count("?v=281")
assert ("?v=27" + "0") not in served_js
assert "ytReelCard" in served_js
assert "YouTube Shorts" in served_js
assert "youtube-nocookie.com/embed/" in served_js
assert "autoplay=1&mute=" in served_js
print("5. served shell + app.js carry the markers OK")

# --- 6. Untouched neighbours still stand. -----------------------------------
# 255: photo uploads answer 202 at once, job posts them.
assert "async def _finish_photo_post(" in MAIN
assert '"status": "processing", "kind": "photo"' in MAIN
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
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
print("6. untouched neighbours (255/27/251/252/253/254 + reels) OK")

print("PHASE 257 OK")
