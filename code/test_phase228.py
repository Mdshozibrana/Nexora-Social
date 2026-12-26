"""Phase-228 tests: Island Plane Landing — all six improvements +
moving clouds (owner order Dec 1, 03:52 + 03:53 Dhaka).

Sound (synthesized Web Audio, mute toggle persisted per device),
landing rating Perfect/Good/Rough + confetti on Perfect, five
rings (two bob, one smaller), wind gusts (telegraphed, bounded),
livelier island (lighthouse + runway lights), server leaderboard
(game_plane_scores + POST score / GET leaderboard), drifting
clouds tied to plane speed. Controls, phases, scoring model
unchanged; games award no points; other games untouched."""

import hashlib, hmac, json, os, re, subprocess, tempfile, time, urllib.parse

os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["ADMIN_IDS"] = "777"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase228.db"

import app.bot as bot_mod


async def _no_poll(app):
    return None


bot_mod.start_bot = _no_poll

from app import notify


async def fake_send(chat_id, text):
    return True


notify.send_message = fake_send

import app.main as main_mod


async def fake_upload(user, file, caption=""):
    return ("photo", "designfile_" + (file.filename or "x"))


main_mod._telegram_upload_or_400 = fake_upload

from fastapi.testclient import TestClient
from app.main import app
from app import models
from app.db import SessionLocal

GAMES = open("webapp/games.js").read()
CSS = open("webapp/style.css").read()
HTML = open("webapp/index.html").read()
JS = open("webapp/app.js").read(); _APP358 = len(JS.encode()); JS += open("webapp/admin.js").read()
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")

# --- 1. games.js: the Phase 228 pieces. ------------------------------
_src = GAMES[GAMES.index("// --------------------------------------------- Phase 209: Island Plane Landing --"):]
_src = _src[:_src.index("// Built last: every game above must be registered first.")]
assert 'id: "plane-landing"' in _src
# Pure helpers.
assert "const PL_RINGS = [" in _src
assert _src.count("bob:") >= 5
assert "function plLandingRating(offX, vy)" in _src
for _m in ('"Perfect"', '"Good"', '"Rough"', "bonus: 500"):
    assert _m in _src, _m
assert "const PL_GUST = {" in _src
assert "minAlt: 6" in _src
# Five rings drive the world.
assert "PL_RINGS.map((r) => ({ ...r, y0: r.y, done: false }))" in _src
assert "TorusGeometry(r.r, 0.5, 8, 24)" in _src
assert "d < r.r + 1" in _src
assert "fly the 5 rings" in _src and "five golden rings" in _src
assert 'RINGS 0/" + RINGS.length' in _src
assert 'RINGS " + ringsGot + "/" + RINGS.length' in _src
assert "fly the 3 rings" not in _src
assert "thread three golden" not in _src
# Sound: synthesized, gesture-gated, mute persists.
for _m in ("AudioContext", "createOscillator", "createBufferSource",
           "plChime", "plThud", "plConfetti", "plSoundInit",
           'localStorage.getItem("pl_muted")',
           'localStorage.setItem("pl_muted"',
           "pl-mute", "pl-topbtn", "setMuted"):
    assert _m in _src, _m
assert "webkitAudioContext" in _src
# Gusts: bounded + telegraphed.
for _m in ("gust.next", "gust.active", "WIND ", "hold her steady",
           "drift = (1.5 + speed * 0.06)"):
    assert _m in _src, _m
# Island dressing + clouds.
for _m in ("lighthouse", "LH = { x: 105, z: 55 }",
           "runway edge lights", "mkCloud", "clouds.push", "cloudX"):
    assert _m in _src, _m
# Leaderboard client.
for _m in ('"/games/plane-landing/leaderboard"',
           '"/games/plane-landing/score"',
           "renderBoard", "loadBoard", "submitBest", "Top pilots",
           "pl-board", "bestStart"):
    assert _m in _src, _m
# Rating on the DONE screen.
assert '"Landed! · " + r' in _src
assert "Centreline " in _src
# No points, ever.
assert "points_balance" not in _src and "award_points" not in _src
print("1. games.js: Phase 228 pieces OK")


# --- 2. CSS: the Phase 228 block (bounded slice). --------------------
_b228 = CSS[CSS.index("Phase 228"):CSS.index("Phase 356 Portfolio")]
_b228 = _b228[:_b228.index("Phase 210: app PIN lock")]
for _m in (".pl-mute { right: 12px; }", ".pl-topbtn { right: 60px; }",
           ".pl-mute .pl-spk-slash { display: none; }",
           ".pl-mute.muted .pl-spk-slash { display: block; }",
           ".pl-board { margin-top: 10px;",
           ".pl-board-title { display: block; font-size: 13px; color: #FDE68A;",
           ".pl-board-me { font-weight: 800; color: #FDE68A; }",
           ".pl-confetti { position: absolute; top: -10px;",
           "@keyframes pl-confetti-fall"):
    assert _m in _b228, _m
assert "Phase 209 — Island Plane Landing" in CSS
print("2. CSS: Phase 228 block OK")


def make_init_data(user):
    params = {"auth_date": str(int(time.time())),
              "user": json.dumps(user)}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, data_check.encode(),
                              hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)


def H(uid, name, act_as=None):
    h = {"X-Init-Data": make_init_data({"id": uid, "first_name": name})}
    if act_as:
        h["X-Act-As"] = str(act_as)
    return h


# Wipe the leaderboard table (the sqlite file persists across runs).
# This DB file belongs to this suite only, so also reset the banned
# flags and mutes the suite itself sets (a previous run's Carol was
# banned and Mia had muted Bob — both would poison this run).
_db = SessionLocal()
_db.query(models.GamePlaneScore).delete()
_db.query(models.Mute).delete()
_db.query(models.User).update({models.User.is_banned: False})
_db.commit()
_db.close()

HARNESS_MAIN_228 = r'''
(async () => {
  // api must live on globalThis: the game code runs in the harness
  // file's top-level scope, outside this IIFE, so a let here would
  // be invisible to loadBoard/submitBest (typeof api === "undefined").
  const apiCalls = [];
  const boardData = { leaders: [
    { rank: 1, telegram_id: 9001, first_name: "Asha", score: 950 },
    { rank: 2, telegram_id: 9002, first_name: "Bikash", score: 800 },
  ], me: { rank: 3, telegram_id: 0, first_name: "Me", score: 100 } };
  globalThis.api = (path, opts) => {
    apiCalls.push({ path, opts });
    if (path === "/games/plane-landing/leaderboard") return Promise.resolve(boardData);
    if (path === "/games/plane-landing/score") return Promise.resolve({ best: 500, is_new_best: true });
    return Promise.reject(new Error("unknown " + path));
  };
  const def = GameRegistry[0];
  assert(def && def.id === "plane-landing", "plane-landing registered");
  // pure helpers
  assert(plLandingRating(0.8, 1.9).rating === "Perfect", "Perfect rating");
  assert(plLandingRating(0.8, 1.9).bonus === 500, "Perfect bonus 500");
  assert(plLandingRating(2.5, 3.5).rating === "Good", "Good rating");
  assert(plLandingRating(4.5, 4.5).rating === "Rough", "Rough rating");
  assert(plLandingRating(0, 0).bonus === 500, "Perfect at origin");
  assert(PL_RINGS.length === 5, "5 rings");
  assert(PL_RINGS.filter((r) => r.bob > 0).length === 2, "two bobbing rings");
  assert(PL_RINGS.some((r) => r.r < 6), "one smaller ring");
  assert(PL_GUST.minStr >= 1.0 && PL_GUST.maxStr <= 1.6, "gust strength bounded");
  assert(PL_GUST.maxDur * PL_GUST.maxStr <= 3.6, "gust displacement bounded");
  const stage = makeEl("div");
  let scoreText = "";
  const cleanup = def.start(stage, (s) => { scoreText = s; });
  assert(typeof cleanup === "function", "start returns cleanup");
  assert(cleanup._pl, "test hook present");
  // mute: present, toggles, persists per device
  assert(findByClass(stage, "pl-mute").length === 1, "mute button present");
  assert(findByClass(stage, "pl-topbtn").length === 1, "top pilots button present");
  assert(findByClass(stage, "pl-board").length === 1, "board present");
  assert(cleanup._pl.muted() === false, "sound on by default");
  cleanup._pl.toggleMute();
  assert(cleanup._pl.muted() === true, "mute toggles on");
  assert(localStorage.getItem("pl_muted") === "1", "mute persists");
  cleanup._pl.toggleMute();
  assert(cleanup._pl.muted() === false, "mute toggles off");
  assert(localStorage.getItem("pl_muted") === "0", "unmute persists");
  // rings: 5 placed, ring 2 bobs
  assert(cleanup._pl.rings().length === 5, "5 rings placed");
  const ry0 = cleanup._pl.rings()[1].y;
  stepFrames(120, 16);
  const ry1 = cleanup._pl.rings()[1].y;
  assert(ry0 !== ry1, "bobbing ring moves " + ry0 + " -> " + ry1);
  // clouds drift while flying
  const cx0 = cleanup._pl.cloudX();
  fireKey("keydown", "ArrowUp");
  stepFrames(400, 16);
  fireKey("keyup", "ArrowUp");
  let st = cleanup._pl.state();
  assert(st.airborne && st.phase === "FLY", "airborne FLY, " + st.phase);
  const cx1 = cleanup._pl.cloudX();
  assert(cx1 > cx0, "clouds drift " + cx0 + " -> " + cx1);
  assert(cleanup._pl.clouds() === 14, "14 clouds, got " + cleanup._pl.clouds());
  // lighthouse
  const lh = cleanup._pl.lighthouse();
  assert(lh.x === 105 && lh.z === 55, "lighthouse placed");
  // gusts fire within ~20 s of FLY
  stepFrames(1250, 16);
  st = cleanup._pl.state();
  assert(st.gusts >= 1, "a gust fired, got " + st.gusts);
  assert(st.phase === "FLY" || st.phase === "LAND", "still flying " + st.phase);
  // board on demand via the Top-pilots button
  assert(apiCalls.length === 0, "no api calls before the board is opened");
  findByClass(stage, "pl-topbtn")[0].onclick();
  await sleep(0);
  assert(apiCalls.some((c) => c.path === "/games/plane-landing/leaderboard"), "board fetched");
  assert(visibleText(stage).includes("Top pilots"), "board title shows");
  assert(visibleText(stage).includes("Asha"), "board shows leaders");
  assert(visibleText(stage).includes("You"), "board shows own rank");
  findBtn(stage, "Close").onclick();
  // perfect landing: fresh run, low gentle centreline approach
  findBtn(stage, "Retry").onclick();
  cleanup._pl.teleport(0, 10, -60, 0);
  cleanup._pl.setThrottle(0.37);
  stepFrames(500, 16);
  st = cleanup._pl.state();
  assert(st.phase === "ROLLOUT" || st.phase === "DONE", "perfect approach rolls out, " + st.phase + " y=" + st.y + " vy=" + st.vy);
  stepFrames(200, 16);
  st = cleanup._pl.state();
  assert(st.phase === "DONE", "run completes, " + st.phase);
  assert(cleanup._pl.rating() === "Perfect", "rating Perfect, got " + cleanup._pl.rating());
  assert(visibleText(stage).includes("Perfect"), "DONE screen names Perfect");
  assert(visibleText(stage).includes("Landed!"), "DONE screen celebrates");
  assert(findByClass(stage, "pl-confetti").length > 0, "Perfect confetti");
  const subs = apiCalls.filter((c) => c.path === "/games/plane-landing/score");
  assert(subs.length >= 1, "best submitted on game end");
  assert(JSON.parse(subs[0].opts.body).score === st.best, "submitted best matches");
  await sleep(0);
  assert(visibleText(stage).includes("Asha"), "board shows on DONE");
  cleanup();
  console.log("HARNESS OK (plane 228: rating, rings, bob, clouds, gusts, mute, board, submit, confetti)");
})().catch(e => { console.error(e.stack || e); process.exit(1); });
'''


with TestClient(app) as c:
    # --- 3. Leaderboard endpoints. ---
    ALICE = H(22801, "Alice")
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": 500})
    assert r.status_code == 200, r.text
    assert r.json() == {"best": 500, "is_new_best": True}, r.json()
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": 400})
    assert r.json() == {"best": 500, "is_new_best": False}, r.json()
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": 650})
    assert r.json() == {"best": 650, "is_new_best": True}, r.json()
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": -1})
    assert r.status_code == 400, r.text
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": 5001})
    assert r.status_code == 400, r.text
    r = c.post("/games/plane-landing/score", headers=ALICE, json={"score": "abc"})
    assert r.status_code == 422, r.text
    r = c.post("/games/plane-landing/score", json={"score": 100})
    assert r.status_code == 401, r.text
    # seed 12 pilots, then the top 10 + me
    scores = [(22802, "Bob", 900), (22803, "Carol", 850), (22804, "Dave", 800),
              (22805, "Eve", 750), (22806, "Fay", 700), (22807, "Gus", 650),
              (22808, "Hal", 600), (22809, "Ida", 550), (22810, "Jay", 500),
              (22811, "Kim", 450), (22812, "Leo", 400), (22813, "Mia", 350)]
    for uid, name, sc in scores:
        r = c.post("/games/plane-landing/score", headers=H(uid, name), json={"score": sc})
        assert r.status_code == 200, r.text
    r = c.get("/games/plane-landing/leaderboard", headers=H(22813, "Mia"))
    assert r.status_code == 200, r.text
    d = r.json()
    assert len(d["leaders"]) == 10, len(d["leaders"])
    assert [x["score"] for x in d["leaders"]] == sorted(
        [x["score"] for x in d["leaders"]], reverse=True)
    assert d["leaders"][0]["first_name"] == "Bob" and d["leaders"][0]["score"] == 900
    assert d["leaders"][0]["rank"] == 1
    assert d["me"]["rank"] == 13 and d["me"]["score"] == 350, d["me"]
    # muted + banned members never appear
    r = c.post("/users/22802/mute", headers=H(22813, "Mia"))
    assert r.status_code == 200, r.text
    r = c.get("/games/plane-landing/leaderboard", headers=H(22813, "Mia"))
    assert all(x["telegram_id"] != 22802 for x in r.json()["leaders"])
    _db = SessionLocal()
    _u = _db.query(models.User).filter_by(telegram_id=22803).first()
    assert _u is not None
    _u.is_banned = True
    _db.commit()
    _db.close()
    r = c.get("/games/plane-landing/leaderboard", headers=H(22813, "Mia"))
    assert all(x["telegram_id"] != 22803 for x in r.json()["leaders"])
    # rate limit: a fresh pilot may submit 60 times, the 61st 429s
    for _i in range(60):
        r = c.post("/games/plane-landing/score", headers=H(22899, "Zed"),
                   json={"score": 10})
        assert r.status_code == 200, r.text
    r = c.post("/games/plane-landing/score", headers=H(22899, "Zed"),
               json={"score": 10})
    assert r.status_code == 429, r.text
    print("3. leaderboard endpoints OK")

    # --- 4. version pins + routes + backup + health. ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5, html.count("?v=361")
    assert ("?v=27" + "0") not in html
    assert "app.js?v=361" in html and "games.js?v=361" in html
    assert "style.css?v=361" in html
    js = c.get("/webapp/app.js").text + c.get("/webapp/admin.js").text
    assert js.count("?v=361") == 12, js.count("?v=361")
    assert ("?v=27" + "0") not in js
    BOT = open("app/bot.py").read()
    assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
    assert ("/?v=22" + "9") not in BOT
    paths = {rt.path for rt in app.routes}
    assert len(paths) == 240, len(paths)
    assert "/games/plane-landing/score" in paths
    assert "/games/plane-landing/leaderboard" in paths
    assert len(main_mod._BACKUP_TABLES) == 69, len(main_mod._BACKUP_TABLES)
    assert main_mod._health_version() == 361, main_mod._health_version()
    print("4. version pins + routes + backup + health OK")

    # --- 5. Node harness: drive the plane game. ---
    _t209 = open(os.path.join(ROOT, "code/test_phase209.py")).read()
    _m = re.search(r"HARNESS_PRELUDE = r'''(.*?)'''\n", _t209, re.S)
    assert _m, "209 prelude not found"
    _pre = _m.group(1)
    _src209 = GAMES[GAMES.index("// --------------------------------------------- Phase 209: Island Plane Landing --"):]
    _src209 = _src209[:_src209.index("// Built last: every game above must be registered first.")]
    _harness = _pre + _src209 + HARNESS_MAIN_228
    _path = "/tmp/t228_harness.js"
    open(_path, "w").write(_harness)
    r = subprocess.run(["node", "--check", _path], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    r = subprocess.run(["node", _path], capture_output=True, text=True, timeout=60)
    assert "HARNESS OK" in r.stdout, (r.stdout, r.stderr)
    print("5. node harness OK:", r.stdout.strip())

    # --- 6. served assets. ---
    html = c.get("/webapp/").text
    assert html.count("?v=361") == 5
    assert ("?v=27" + "0") not in html
    served_games = c.get("/webapp/games.js").text
    for _m in ("plane-landing", "Island Plane Landing", "pl-mute",
               "pl-topbtn", "pl-board", "plLandingRating", "PL_RINGS",
               "plSoundInit", "plConfetti", "lighthouse", "Top pilots"):
        assert _m in served_games, _m
    css = c.get("/webapp/style.css").text
    for _m in ("Phase 228", ".pl-mute", ".pl-topbtn", ".pl-board",
               ".pl-confetti"):
        assert _m in css, _m
    print("6. served assets OK")

print("PHASE 228 OK (22801-22813, 22899; 5 rings; rating; gusts; mute; board)")
