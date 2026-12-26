"""Phase-351 tests: DM voice notes (owner Dec 24)."""
import hashlib, hmac, json, os, subprocess, time, urllib.parse
os.environ["BOT_TOKEN"] = "123456789:AAE" + "x" * 32
os.environ["BOT_USERNAME"] = "NexoraSocial_bot"
os.environ["DATABASE_URL"] = "sqlite:///./test_phase351.db"
os.environ["ADMIN_IDS"] = "777"
os.environ["GEMINI_API_KEY"] = ""
TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
os.environ["ADMIN_TOTP_SECRET"] = TOTP_SECRET
if os.path.exists("test_phase351.db"):
    os.remove("test_phase351.db")
import app.bot as bot_mod
async def _no_poll(app): return None
bot_mod.start_bot = _no_poll
import app.notify as notify_mod
async def fake_send(chat_id, text): return True
notify_mod.send_message = fake_send
from fastapi.testclient import TestClient
from app.main import app, _BACKUP_TABLES, _health_version
ROOT = os.path.expanduser("~/workspace/friendline_tg_project")
DESIGNS = os.path.expanduser("~/workspace/nexora_designs")
HTML = open(os.path.join(ROOT, "code/webapp/index.html")).read()
JS = open(os.path.join(ROOT, "code/webapp/app.js")).read(); _APP358 = len(JS.encode()); JS += open(os.path.join(ROOT, "code/webapp/admin.js")).read()
CSS = open(os.path.join(ROOT, "code/webapp/style.css")).read()
BOT = open(os.path.join(ROOT, "code/app/bot.py")).read()
c = TestClient(app)
def make_init_data(user, auth_date=None):
    params = {"auth_date": str(auth_date or int(time.time())), "user": json.dumps(user)}
    dc = "\n".join(f"{k}={v}" for k, v in sorted(params.items()))
    secret = hmac.new(b"WebAppData", os.environ["BOT_TOKEN"].encode(),
                      hashlib.sha256).digest()
    params["hash"] = hmac.new(secret, dc.encode(), hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(params)
def H(uid, name, username=None, auth_date=None):
    u = {"id": uid, "first_name": name}
    if username: u["username"] = username
    return {"X-Init-Data": make_init_data(u, auth_date)}

ADMIN = H(777, "Admin", "admin351")
r = c.post("/auth", headers=ADMIN, json={"initData": ADMIN["X-Init-Data"]})
assert r.status_code == 200, r.text


# Phase 351: DM voice notes — preview/cancel/send (lazy voice.js),
# transcode/sendVoice failure falls back to the original audio
# file (sendDocument) so the message still lands, audio/* media
# type, 44px targets. Nexa stays text-only. Neighbours: text +
# photo DM, visibility participants-only.
import io
import wave

import app.main as main_mod
from app import models, tgupload
from app.db import SessionLocal
from app.main import _media_allowlist_ct, _media_visible

# 1 version pins
assert HTML.count("?v=361") == 5
assert ("?v=34" + "9") not in HTML
assert JS.count("?v=361") == 12, JS.count("?v=361")
assert 'menu_url.rstrip("/") + "/?v=361"' in BOT
assert _health_version() == 361
assert len({r.path for r in app.routes}) == 240
assert len(_BACKUP_TABLES) == 69
assert _APP358 < 680000, _APP358
assert HTML.count('<symbol id="ic-') == 60
assert HTML.count('h3 class="admin-sec"') == 25
print("1. version/routes/backup/ceiling OK")

# 2 proof harness + negative control on 26b4bbe1 (Phase 350)
for root, want in ((ROOT, 0),
                   (os.path.join(DESIGNS, "phase351_neg"), 1)):
    if not os.path.isdir(root):
        continue
    env = dict(os.environ, TZ="Asia/Dhaka")
    p = subprocess.run(["node", os.path.join(DESIGNS, "phase351_proof.js"),
                        root], capture_output=True, text=True, env=env)
    if want == 0:
        assert p.returncode == 0, p.stdout + p.stderr
        assert "PROOF OK" in p.stdout
    else:
        assert p.returncode != 0, p.stdout
print("2. proof harness + negative control OK")

# 3 wiring markers
MAIN = open(os.path.join(ROOT, "code/app/main.py")).read()
VOICE = open(os.path.join(ROOT, "code/webapp/voice.js")).read()
assert 'loadVendor("voice.js?v=361")' in JS
assert "previewVoice351(chunks" in JS
assert "sendVoiceNote(chunks, rec.mimeType" not in JS  # no auto-send
assert "window.nxVoice351" in VOICE
assert "Send voice message" in VOICE and '"Cancel"' in VOICE
assert "Play preview" in VOICE and "createObjectURL" in VOICE
assert "async def upload_document(" in open(
    os.path.join(ROOT, "code/app/tgupload.py")).read()
assert "_send_original_voice" in MAIN
assert ".voice-play{width:44px;height:44px}" in CSS
assert "button.nxv-cancel" in CSS and "min-height:52px" in CSS
# Nexa text-only unchanged; no Nexa voice route exists.
assert "Nexa answers in text only" in JS
assert not any("nexa" in r.path and "voice" in r.path
               for r in app.routes)
print("3. wiring OK")

# 4 behaviour: send/receive, duration, visibility, fallback.
A, B, C3 = 351001, 351002, 351003
headers = {}
for uid, name in ((A, "Alice351"), (B, "Bob351"), (C3, "Carol351")):
    h = H(uid, name, "u%d" % uid)
    r = c.post("/auth", headers=h, json={"initData": h["X-Init-Data"]})
    assert r.status_code == 200, r.text
    headers[uid] = h


def wav_bytes(seconds=2):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000 * seconds)
    return buf.getvalue()


CAP = {}


async def fake_voice(chat_id, filename, data):
    CAP["voice"] = (chat_id, filename, data)
    return ("voice", "voice351_ok", None)


async def fake_doc(chat_id, filename, data, content_type=""):
    CAP["doc"] = (chat_id, filename, data, content_type)
    return "voice351_doc"


tgupload.upload_voice = fake_voice
tgupload.upload_document = fake_doc

# 4a normal path: WAV transcoded to OGG, duration server-probed.
r = c.post("/messages/%d/upload-voice" % B,
           files={"file": ("voice.wav", wav_bytes(2), "audio/wav")},
           data={"duration": "99"}, headers=headers[A])
assert r.status_code == 200, r.text
body = r.json()
assert body["media_type"] == "voice" and body["media_duration"] == 2, body
assert body["media_file_id"] == "voice351_ok", body
assert CAP["voice"][2][:4] == b"OggS"
# recipient receives it in the thread
r = c.get("/messages/%d" % A, headers=headers[B])
assert r.status_code == 200, r.text
msgs = [m for m in r.json()["messages"] if m["media_type"] == "voice"]
assert msgs and msgs[-1]["media_duration"] == 2, msgs
print("4a. send/receive + duration OK")

# 4b visibility: participants only, third user denied.
db = SessionLocal()
try:
    assert _media_visible(db, A, "voice351_ok") is True
    assert _media_visible(db, B, "voice351_ok") is True
    assert _media_visible(db, C3, "voice351_ok") is False
finally:
    db.close()
print("4b. visibility OK")

# 4c sendVoice failure -> original audio lands via document.
async def failing_voice(chat_id, filename, data):
    raise tgupload.TelegramUploadError("failed")


tgupload.upload_voice = failing_voice
src = wav_bytes(1)
r = c.post("/messages/%d/upload-voice" % B,
           files={"file": ("voice.wav", src, "audio/wav")},
           data={"duration": "1"}, headers=headers[A])
assert r.status_code == 200, r.text
assert r.json()["media_file_id"] == "voice351_doc", r.json()
assert r.json()["media_type"] == "voice"
assert r.json()["media_duration"] == 1, r.json()
assert CAP["doc"][2] == src and CAP["doc"][1] == "voice.wav", CAP["doc"]
print("4c. sendVoice-failure fallback OK")

# 4d ffmpeg missing (transcode impossible) -> original lands.
tgupload.upload_voice = fake_voice
_real_ff = main_mod.videoutil.find_ffmpeg
_real_probe = main_mod._probe_audio_duration
main_mod.videoutil.find_ffmpeg = lambda: None
main_mod._probe_audio_duration = lambda data: 3.0
try:
    src2 = wav_bytes(3)
    r = c.post("/messages/%d/upload-voice" % B,
               files={"file": ("voice.webm", src2, "audio/webm")},
               data={"duration": "3"}, headers=headers[A])
    assert r.status_code == 200, r.text
    assert r.json()["media_file_id"] == "voice351_doc", r.json()
    assert r.json()["media_duration"] == 3, r.json()
    assert CAP["doc"][2] == src2, CAP["doc"]
finally:
    main_mod.videoutil.find_ffmpeg = _real_ff
    main_mod._probe_audio_duration = _real_probe
print("4d. no-ffmpeg fallback OK")

# 4e press-Start refusal stays honest (no fake landing).
async def not_started_voice(chat_id, filename, data):
    raise tgupload.TelegramUploadError("not_started")


async def not_started_doc(chat_id, filename, data, content_type=""):
    raise tgupload.TelegramUploadError("not_started")


tgupload.upload_voice = not_started_voice
tgupload.upload_document = not_started_doc
r = c.post("/messages/%d/upload-voice" % B,
           files={"file": ("voice.wav", wav_bytes(1), "audio/wav")},
           data={"duration": "1"}, headers=headers[A])
assert r.status_code == 400, r.text
assert "press Start" in r.text, r.text
tgupload.upload_voice = fake_voice
tgupload.upload_document = fake_doc
print("4e. press-Start honest OK")

# 4f audio media type passes the allowlist; scriptable still blocked.
assert _media_allowlist_ct("audio/ogg") == "audio/ogg"
assert _media_allowlist_ct("audio/webm; codecs=opus") == "audio/webm"
assert _media_allowlist_ct("audio/mp4") == "audio/mp4"
assert _media_allowlist_ct("text/html") == "application/octet-stream"
print("4f. audio allowlist OK")

# 5 neighbours: text DM and photo DM still work.
r = c.post("/messages/%d" % B, json={"text": "hello 351"},
           headers=headers[A])
assert r.status_code == 200 and r.json()["text"] == "hello 351", r.text
r = c.post("/messages/%d" % B,
           json={"media_file_id": "photo351", "media_type": "photo"},
           headers=headers[A])
assert r.status_code == 200, r.text
assert r.json()["media_type"] == "photo", r.json()
r = c.get("/messages/%d" % A, headers=headers[B])
kinds = [m["media_type"] for m in r.json()["messages"]]
assert kinds.count("voice") >= 3 and "photo" in kinds, kinds
print("5. neighbours text/photo OK")

print("PHASE 351 OK")
