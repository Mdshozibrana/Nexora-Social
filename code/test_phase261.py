"""Phase-261 tests: YouTube Shorts — funny Indian comedy source + a
25-Short pool, so the Videos page scrolls.

OWNER ORDER (Dec 7 ~22:44): Shorts show but only a few, then
scrolling stops; show funny Indian videos instead; Shorts-sized
YouTube Shorts.
DIAGNOSIS: the 256 fetch (chart=mostPopular, regionCode=BD,
maxResults=25, <=180 s, first 12) yielded FEW <=180 s videos from
Bangladesh trending, so the pool was small and the list ended after
a few full-screen reels. The interleave/continuation code (257)
is sound: 1 Short per member video, remainder appended when the
member feed is exhausted.
FIX (261, ships BEFORE 260 — Weekly Challenge is still being
clarified): primary search.list q="funny Indian comedy shorts",
type=video, videoDuration=short, regionCode=IN, maxResults=50,
order=viewCount, then videos.list for those ids (contentDetails
+ statistics); fallback when the primary yields <10 usable Shorts
(or errors): videos.list chart=mostPopular, regionCode=IN,
videoCategoryId=23 (Comedy), maxResults=50. Pool kept to 25 (from
12); <=180 s filter kept ("Shorts-sized"); cache TTL 3600 s.
No key / upstream error / empty pool -> available=false and the
client shows the honest "unavailable" line. Never scrapes YouTube,
never fakes data, never repeats a Short to fake length.
YIELD EVIDENCE (mocked upstream, realistic): a 25-id search with
22 usable Shorts fills a 22-pool (>= 20 target); a 30-id search
with 27 usable is capped at 25.
1. Versions ?v=273, routes 231, backup 65, health 273, size
   ceiling, sprite 60.
2. Server + client markers (261 source present, interleave
   unchanged, section gone, 25-pool comments).
3. Server behaviour: no key -> available false; 25-id search ->
   22-pool; 30-id search -> capped at 25; cache; upstream error
   -> available false; few -> fallback tops up; search error ->
   fallback serves trending; no auth -> 401.
4. Node harness: positive (25-pool interleave + autoplay in a vm,
   stub DOM, recording IntersectionObserver).
5. Node harness fails on pre-261 files (pinned to ec9604b9).
6. Served assets carry the markers.
UNCHANGED (guarded here): routes 231, backup 65; the photo 202
path (255); the video 202 path (27); the 251 welcome DM; the 252
suggest auto-scroll; the 253 Verify By Name fix; the 254 Messages
redesign; the 258 Services marketplace; the 259 time-limited
blue tick; user videos load exactly as before.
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
os.environ["DATABASE_URL"] = "sqlite:///./test_phase261.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["MODERATOR_IDS"] = "888"
os.environ["GEMINI_API_KEY"] = ""

# Phase 193 pattern: a kept sqlite accumulates rows across regressions —
# start from a clean file every run.
if os.path.exists("test_phase261.db"):
    os.remove("test_phase261.db")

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
    secret = hmac.new(b"WebAppData",
                      os.environ["BOT_TOKEN"].encode(),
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
# and by YT_MODE: ok | many | few | search-error | error.
YT_CALLS = []
YT_MODE = {"mode": "ok"}

# 25 ids, 11 chars each. 22 usable (<=180 s); S21/S22 too long,
# S23 has no duration. The 30-id "many" search adds S26-S30, all
# usable, so 27 usable -> capped at 25.
SEARCH_25 = ["S%02dAAAAAAAA" % i for i in range(1, 26)]
SEARCH_MANY = ["S%02dAAAAAAAA" % i for i in range(1, 31)]
SEARCH_FEW = ["S01AAAAAAAA", "S02AAAAAAAA", "S03AAAAAAAA"]
VIDEOS_261 = {
    "S01AAAAAAAA": ("Short 1", "Chan 1", "PT45S"),
    "S02AAAAAAAA": ("Short 2", "Chan 2", "PT30S"),
    "S03AAAAAAAA": ("Short 3", "Chan 3", "PT1M"),
    "S04AAAAAAAA": ("Short 4", "Chan 4", "PT1M30S"),
    "S05AAAAAAAA": ("Short 5", "Chan 5", "PT2M"),
    "S06AAAAAAAA": ("Short 6", "Chan 6", "PT2M30S"),
    "S07AAAAAAAA": ("Short 7", "Chan 7", "PT10S"),
    "S08AAAAAAAA": ("Short 8", "Chan 8", "PT20S"),
    "S09AAAAAAAA": ("Short 9", "Chan 9", "PT3M"),
    "S10AAAAAAAA": ("Short 10", "Chan 10", "PT59S"),
    "S11AAAAAAAA": ("Short 11", "Chan 11", "PT15S"),
    "S12AAAAAAAA": ("Short 12", "Chan 12", "PT25S"),
    "S13AAAAAAAA": ("Short 13", "Chan 13", "PT35S"),
    "S14AAAAAAAA": ("Short 14", "Chan 14", "PT40S"),
    "S15AAAAAAAA": ("Short 15", "Chan 15", "PT50S"),
    "S16AAAAAAAA": ("Short 16", "Chan 16", "PT55S"),
    "S17AAAAAAAA": ("Short 17", "Chan 17", "PT1M5S"),
    "S18AAAAAAAA": ("Short 18", "Chan 18", "PT1M10S"),
    "S19AAAAAAAA": ("Short 19", "Chan 19", "PT1M20S"),
    "S20AAAAAAAA": ("Short 20", "Chan 20", "PT1M40S"),
    "S21AAAAAAAA": ("Too long", "Chan 21", "PT3M1S"),
    "S22AAAAAAAA": ("Too long", "Chan 22", "PT5M"),
    "S23AAAAAAAA": ("No duration", "Chan 23", None),
    "S24AAAAAAAA": ("Short 24", "Chan 24", "PT12S"),
    "S25AAAAAAAA": ("Short 25", "Chan 25", "PT44S"),
    "S26AAAAAAAA": ("Short 26", "Chan 26", "PT18S"),
    "S27AAAAAAAA": ("Short 27", "Chan 27", "PT22S"),
    "S28AAAAAAAA": ("Short 28", "Chan 28", "PT28S"),
    "S29AAAAAAAA": ("Short 29", "Chan 29", "PT32S"),
    "S30AAAAAAAA": ("Short 30", "Chan 30", "PT38S"),
}
# Usable ids in order, for the ok (22) and many (27 -> capped 25) modes.
USABLE_25 = ["S%02dAAAAAAAA" % i for i in range(1, 21)] + [
    "S24AAAAAAAA", "S25AAAAAAAA"]
USABLE_MANY_25 = USABLE_25 + ["S26AAAAAAAA", "S27AAAAAAAA",
                              "S28AAAAAAAA"]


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
            if mode == "many":
                ids = SEARCH_MANY
            elif mode == "few":
                ids = SEARCH_FEW
            else:
                ids = SEARCH_25
            return FakeYTResp(200, {"items": [
                _yt_search_item(v, "Search " + v[:3], "Chan " + v[:1])
                for v in ids]})
        # videos.list: trending chart vs id lookup.
        if (params or {}).get("chart") == "mostPopular":
            return FakeYTResp(200, {"items": TRENDING})
        want = ((params or {}).get("id") or "").split(",")
        items = []
        for vid in want:
            if vid not in VIDEOS_261:
                continue
            title, channel, dur = VIDEOS_261[vid]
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


# --- 1. Version pins: ?v=273, routes 231, backup 65, health 273. --------
assert HTML.count("?v=273") == 5, HTML.count("?v=273")
assert ("?v=27" + "0") not in HTML
assert JS.count("?v=273") == 4, JS.count("?v=273")
assert ("?v=27" + "0") not in JS
assert 'menu_url.rstrip("/") + "/?v=273"' in BOT
assert ("/?v=27" + "0") not in BOT
assert "games.js?v=273" in HTML
assert "style.css?v=273" in HTML
assert _health_version() == 273, _health_version()
paths = {r.path for r in app.routes}
assert len(paths) == 231, len(paths)
assert "/videos/youtube-shorts" in paths, paths
assert len(_BACKUP_TABLES) == 65, len(_BACKUP_TABLES)
assert len(JS) < 640000, len(JS)
assert HTML.count('<symbol id="ic-') == 60, HTML.count('<symbol id="ic-')
print("1. version ?v=273, routes 231, backup 65, health 273, sprite 60 OK")

# --- 2. Server + client markers. ------------------------------------------
# The 261 fetch source (search + fallback) and pool.
for bit in ("YOUTUBE_API_KEY",
            "async def _fetch_youtube_shorts(",
            "def _yt_duration_seconds(",
            "def _yt_map_items(",
            "async def _yt_shorts_from_ids(",
            '@app.get("/videos/youtube-shorts")',
            "chart=mostPopular", "regionCode=IN",
            "funny Indian comedy shorts", "videoDuration",
            "videoCategoryId", "_YT_SHORTS_MAX = 25",
            "_YT_SHORTS_MIN_PRIMARY = 10",
            "_YT_SHORTS_TTL = 3600", "_YT_SEARCH_Q"):
    assert bit in MAIN, bit
# The 257 interleave is present in the client, unchanged.
for bit in ("loadYouTubeShorts", "ytReelCard", "ytObserver",
            "ytMountPlayer", "ytUnmountPlayer", "nextYtShort",
            "appendRemainingYtShorts", "youtube-nocookie.com/embed/",
            "YouTube Shorts", "/videos/youtube-shorts",
            "autoplay=1&mute=", "enablejsapi=1",
            'loadVideos(true); maybeShowAd();'):
    assert bit in JS, bit
# The 261 pool is named in the client comments.
assert "so all 25 can appear" in JS
assert "never all 25 at once" in JS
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
print("2. markers (261 source + pool, interleave unchanged, section gone) OK")

# --- 3. Server behaviour (the 261 fetch). ----------------------------------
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

    # 3b. Key + stubbed upstream: 25-id search, 22 usable -> a 22-pool
    # (>= the 20 target), no fallback (22 >= 10).
    settings.YOUTUBE_API_KEY = "test-key"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True, body
    assert len(body["shorts"]) == 22, len(body["shorts"])
    assert [s["id"] for s in body["shorts"]] == USABLE_25, body
    assert body["shorts"][0] == {
        "id": "S01AAAAAAAA", "title": "Short 1", "channel": "Chan 1",
        "thumb": "https://i.ytimg.com/vi/S01AAAAAAAA/mqdefault.jpg",
        "duration_s": 45, "views": "1234567"}, body["shorts"][0]
    assert body["shorts"][8]["duration_s"] == 180, body
    assert body["shorts"][21]["id"] == "S25AAAAAAAA", body
    assert "S21AAAAAAAA" not in [s["id"] for s in body["shorts"]]
    assert "S22AAAAAAAA" not in [s["id"] for s in body["shorts"]]
    assert "S23AAAAAAAA" not in [s["id"] for s in body["shorts"]]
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
    assert params["id"] == ",".join(SEARCH_25), params
    assert params["maxResults"] == 50, params
    assert params["key"] == "test-key", params
    print("3b. 25-id search -> 22-pool (>= 20 target), params OK")

    # 3b2. 30-id search, 27 usable -> the pool is capped at 25; the
    # 26th/27th usable Shorts (S29/S30) stay out.
    YT_MODE["mode"] = "many"
    reset_cache()
    YT_CALLS.clear()
    r = tc.get("/videos/youtube-shorts", headers=MEMBER)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True, body
    assert len(body["shorts"]) == 25, len(body["shorts"])
    assert [s["id"] for s in body["shorts"]] == USABLE_MANY_25, body
    assert "S29AAAAAAAA" not in [s["id"] for s in body["shorts"]]
    assert "S30AAAAAAAA" not in [s["id"] for s in body["shorts"]]
    assert len(YT_CALLS) == 2, YT_CALLS
    assert YT_CALLS[1][1]["id"] == ",".join(SEARCH_MANY), YT_CALLS
    YT_MODE["mode"] = "ok"
    print("3b2. 30-id search, 27 usable -> capped at 25 OK")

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
        "S01AAAAAAAA", "S02AAAAAAAA", "S03AAAAAAAA",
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
    ["node", os.path.join(DESIGNS, "phase261_proof.js"),
     os.path.join(ROOT, "code/webapp/app.js"),
     os.path.join(ROOT, "code/webapp/style.css"),
     os.path.join(ROOT, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode == 0, "harness must pass on current files:\n" + r.stdout
assert "DONE failures=0" in r.stdout, r.stdout
print("4a. node harness passes on current files OK")

neg = os.path.join(DESIGNS, "phase261_neg")
for rel in ("code/webapp/app.js", "code/webapp/style.css",
            "code/webapp/index.html", "code/app/bot.py",
            "code/app/main.py"):
    os.makedirs(os.path.join(neg, os.path.dirname(rel)), exist_ok=True)
    # NOTE: the pre-261 tree is pinned to ec9604b9 — HEAD will carry
    # the 261 fix after this phase commits, so a HEAD: reconstruction
    # would BE the 261 files and the harness would pass on them.
    # Same durable shape as 245/246/247/249/250/251/252/253/254/255/256/257.
    # main.py is extracted too: the harness G-checks read it.
    blob = subprocess.run(["git", "show", f"ec9604b9:{rel}"],
                          capture_output=True, check=True, cwd=ROOT)
    open(os.path.join(neg, rel), "wb").write(blob.stdout)
r = subprocess.run(
    ["node", os.path.join(DESIGNS, "phase261_proof.js"),
     os.path.join(neg, "code/webapp/app.js"),
     os.path.join(neg, "code/webapp/style.css"),
     os.path.join(neg, "code/webapp/index.html")],
    capture_output=True, text=True, cwd=ROOT, timeout=120)
assert r.returncode != 0, "harness must FAIL on pre-261 files:\n" + r.stdout
assert "DONE failures=0" not in r.stdout, r.stdout
assert "FAIL F1. shell 5x ?v=273, 0x ?v=271" in r.stdout, r.stdout
assert "FAIL G1. fetch source is funny Indian comedy Shorts (IN)" in r.stdout, r.stdout
print("4b. node harness fails on pre-261 files OK (reproduction proven)")

# --- 5. Served assets carry the markers. ------------------------------------
html = c.get("/webapp/").text
assert html.count("?v=273") == 5, html.count("?v=273")
assert ("?v=27" + "0") not in html
assert 'id="yt-shorts"' not in html
assert 'id="video-list"' in html
served_js = c.get("/webapp/app.js").text
assert served_js.count("?v=273") == 4, served_js.count("?v=273")
assert ("?v=27" + "0") not in served_js
assert "ytReelCard" in served_js
assert "YouTube Shorts" in served_js
assert "youtube-nocookie.com/embed/" in served_js
assert "autoplay=1&mute=" in served_js
assert "so all 25 can appear" in served_js
assert "never all 25 at once" in served_js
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
# 258: Services marketplace in the sidebar.
assert "loadServices" in JS
assert "svcBindPayButtons" in JS
# 259: time-limited blue tick (duration selector + expiry).
assert "verified_until" in MAIN
assert "applyVbu" in JS
# Member reels still render exactly as before.
assert "const card = reelCard(p);" in JS
assert "reelObserver" in JS and "threshold: 0.6" in JS
print("6. untouched neighbours (255/27/251/252/253/254/258/259 + reels) OK")

print("PHASE 261 OK")
