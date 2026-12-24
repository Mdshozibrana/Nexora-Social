"""Upload a member's file to Telegram (as the bot) to obtain a file_id.

Telegram has no standalone file-hosting endpoint for bots: the only way to
get a file_id for new bytes is to SEND the file in a message. We send it to
the member's own chat with the bot (notifications silenced), read the
file_id from the result, then delete that message so the chat stays clean.
Only the file_id is kept in our database — the file itself lives on
Telegram's servers, exactly like media posted through the bot (PRD §7).

If the member has never opened the bot (or has blocked it), Telegram
refuses the send; the caller turns that into a friendly "open the bot
once and press Start" message.
"""
import httpx

from .config import settings

# getFile (used by the /media proxy) serves files up to 20 MB, so the
# FINAL file handed to Telegram is capped there. Photos are capped at
# the same size directly. Videos may arrive larger (phone clips are
# routinely 30-80 MB): they are accepted up to RAW_VIDEO_MAX_BYTES and
# sent DIRECTLY as the original file (Phase 349, owner:
# no conversion — sendVideo, sendDocument fallback).
MAX_MEDIA_BYTES = 20 * 1024 * 1024
RAW_VIDEO_MAX_BYTES = 60 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp",
               "image/heic", "image/heif", "image/avif"}
VIDEO_TYPES = {"video/mp4", "video/quicktime", "video/webm",
               "video/x-matroska", "video/3gpp", "video/x-msvideo"}
# Phase 26: phone pickers often report an empty or generic MIME
# type for gallery files, so the file-name extension is a fallback.
IMAGE_EXTS = {"jpg", "jpeg", "png", "webp", "heic", "heif", "avif"}
VIDEO_EXTS = {"mp4", "mov", "webm", "mkv", "3gp", "avi", "m4v"}


class TelegramUploadError(Exception):
    """kind: 'not_started' (member must open the bot once) or 'failed'.
    detail: Telegram's own description, truncated — diagnostics
    only (Admin Health), never shown to the member raw."""

    def __init__(self, kind, detail=""):
        super().__init__(kind)
        self.kind = kind
        self.detail = str(detail or "")[:200]


def classify(content_type: str, filename: str = ""):
    """'photo', 'video', or None when the type is not supported.
    MIME type first; when it is missing or generic (some phone
    pickers send '' or 'application/octet-stream'), the file-name
    extension decides (Phase 26)."""
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in IMAGE_TYPES:
        return "photo"
    if ct in VIDEO_TYPES:
        return "video"
    ext = (filename or "").rsplit(".", 1)[-1].strip().lower()
    if ext in IMAGE_EXTS:
        return "photo"
    if ext in VIDEO_EXTS:
        return "video"
    return None


async def upload_media(chat_id: int, filename: str, data: bytes,
                       content_type: str):
    """Send `data` to the member's bot chat; return
    (kind, file_id, thumb_file_id) — the thumbnail is Telegram's
    own preview frame for a video (Phase 51), None for photos
    and for videos Telegram made no thumbnail for."""
    kind = classify(content_type, filename)
    if kind is None:
        raise TelegramUploadError("failed")
    if not settings.BOT_TOKEN:
        raise TelegramUploadError("failed")
    api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}"
    attempts = [("sendPhoto", "photo", {})] if kind == "photo" \
        else [("sendVideo", "video", {"supports_streaming": "true"}),
              # Phase 349 (owner: post directly, no conversion):
              # a container/codec sendVideo refuses (mkv/webm/avi,
              # odd codecs) still publishes as a document with the
              # ORIGINAL bytes — never converted, never rejected
              # for format alone.
              ("sendDocument", "document", {})]
    last_detail = ""
    async with httpx.AsyncClient(timeout=300) as client:
        for method, field, extra in attempts:
            try:
                resp = await client.post(
                    f"{api}/{method}",
                    data={"chat_id": str(chat_id),
                          "disable_notification": "true",
                          **extra},
                    files={field: (filename or "upload", data,
                                   content_type)})
            except httpx.HTTPError as e:
                last_detail = type(e).__name__
                continue
            try:
                payload = resp.json()
            except ValueError:
                payload = {}
            if resp.status_code != 200 or not payload.get("ok"):
                desc = (payload.get("description") or "")
                last_detail = desc
                low = desc.lower()
                if resp.status_code == 403 or "blocked" in low \
                        or "chat not found" in low:
                    raise TelegramUploadError("not_started", desc)
                continue
            msg = payload["result"]
            thumb_id = None
            if kind == "photo":
                file_id = msg["photo"][-1]["file_id"]
            elif "video" in msg:
                file_id = msg["video"]["file_id"]
                thumb = msg["video"].get("thumbnail") or {}
                thumb_id = thumb.get("file_id")
            else:
                file_id = msg["document"]["file_id"]
                thumb = msg["document"].get("thumbnail") or {}
                thumb_id = thumb.get("file_id")
            # Best-effort cleanup: remove the bot-chat copy.
            try:
                await client.post(f"{api}/deleteMessage", data={
                    "chat_id": str(chat_id),
                    "message_id": str(msg["message_id"])})
            except Exception:
                pass
            return kind, file_id, thumb_id
    raise TelegramUploadError("failed", last_detail)



async def upload_voice(chat_id: int, filename: str, data: bytes):
    """Phase 173: send an OGG Opus voice note with sendVoice;
    returns ("voice", file_id, None). Mirrors upload_media,
    including the best-effort cleanup of the bot-chat copy."""
    if not settings.BOT_TOKEN:
        raise TelegramUploadError("failed")
    api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}"
    async with httpx.AsyncClient(timeout=120) as client:
        try:
            resp = await client.post(
                f"{api}/sendVoice",
                data={"chat_id": str(chat_id),
                      "disable_notification": "true"},
                files={"voice": (filename or "voice.ogg", data,
                                "audio/ogg")})
        except httpx.HTTPError:
            raise TelegramUploadError("failed")
        try:
            payload = resp.json()
        except ValueError:
            payload = {}
        if resp.status_code != 200 or not payload.get("ok"):
            desc = (payload.get("description") or "").lower()
            if resp.status_code == 403 or "blocked" in desc \
                    or "chat not found" in desc:
                raise TelegramUploadError("not_started")
            raise TelegramUploadError("failed")
        msg = payload["result"]
        file_id = msg["voice"]["file_id"]
        # Best-effort cleanup: remove the copy from the member's bot chat.
        try:
            await client.post(f"{api}/deleteMessage", data={
                "chat_id": str(chat_id),
                "message_id": str(msg["message_id"])})
        except Exception:
            pass
    return "voice", file_id, None


async def upload_document(chat_id: int, filename: str, data: bytes,
                          content_type: str = ""):
    """Phase 351: send the ORIGINAL audio file with sendDocument —
    the fallback when OGG Opus transcoding (or sendVoice itself)
    fails, so a DM voice note still lands instead of dying with
    a 502. Returns the document file_id; the message row keeps
    media_type='voice' and the bubble plays it via /media.
    Mirrors upload_voice, including bot-chat cleanup."""
    if not settings.BOT_TOKEN:
        raise TelegramUploadError("failed")
    api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}"
    async with httpx.AsyncClient(timeout=120) as client:
        try:
            resp = await client.post(
                f"{api}/sendDocument",
                data={"chat_id": str(chat_id),
                      "disable_notification": "true"},
                files={"document": (
                    filename or "voice.webm", data,
                    content_type or "application/octet-stream")})
        except httpx.HTTPError:
            raise TelegramUploadError("failed")
        try:
            payload = resp.json()
        except ValueError:
            payload = {}
        if resp.status_code != 200 or not payload.get("ok"):
            desc = (payload.get("description") or "").lower()
            if resp.status_code == 403 or "blocked" in desc \
                    or "chat not found" in desc:
                raise TelegramUploadError("not_started")
            raise TelegramUploadError("failed", desc)
        msg = payload["result"]
        file_id = msg["document"]["file_id"]
        try:
            await client.post(f"{api}/deleteMessage", data={
                "chat_id": str(chat_id),
                "message_id": str(msg["message_id"])})
        except Exception:
            pass
    return file_id
