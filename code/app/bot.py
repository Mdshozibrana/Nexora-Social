"""The bot: front door + notifications (PRD section 2).
/start handles referrals via the deep-link payload ref_<telegram_id> and
profile deep links via profile_<telegram_id> (Phase 114), and hands
the user a button that opens the Mini App."""

# Phase 114: the Mini App's t.me short name (verified live via
# https://t.me/NexoraSocial_bot/nexorasocial, Nov 13) — used for
# startapp deep links that open the app straight onto a profile.
MINI_APP_SHORT_NAME = "nexorasocial"
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, MenuButtonWebApp, Update, WebAppInfo
from telegram.ext import (
    Application, CommandHandler, ContextTypes, MessageHandler,
    PreCheckoutQueryHandler, filters,
)

import asyncio
import os
import tempfile

from . import moderation
from . import notify
from . import models
from .config import OFFICIAL_ID, settings
from .db import SessionLocal, clear_rls_context, set_rls_context_for
from .services import (BANNED_WORD_MESSAGE, banned_word_in,
                      register_post, sync_mentions)
from .users import get_or_create_user


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tg_user = update.effective_user
    referrer_id = None
    if context.args and context.args[0].startswith("ref_"):
        try:
            referrer_id = int(context.args[0][4:])
        except ValueError:
            referrer_id = None
    # Phase 114: a scanned profile QR arrives as /start profile_<id>.
    profile_id = None
    if context.args and context.args[0].startswith("profile_"):
        try:
            profile_id = int(context.args[0][8:])
        except ValueError:
            profile_id = None
    # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
    set_rls_context_for(tg_user.id)
    db = SessionLocal()
    try:
        user, is_new = get_or_create_user(
            db,
            {"id": tg_user.id, "username": tg_user.username,
             "first_name": tg_user.first_name},
            referrer_id=referrer_id,
        )
        banned = user.is_banned
        # Phase 114: the member whose QR was scanned — looked up here
        # so the welcome can name them and offer their profile.
        target = None
        if profile_id is not None:
            target = db.get(models.User, profile_id)
            if target is not None and target.is_banned:
                target = None
        target_name = target.first_name if target is not None else None
        if not banned and not user.photo_file_id:
            from . import photosync
            fid = await photosync.fetch_telegram_photo_file_id(tg_user.id)
            if fid:
                user.photo_file_id = fid
                db.commit()
        # Phase 251 (owner): the welcome DM row was created with
        # the account (see users.send_welcome_dm); the Telegram
        # push goes out here, once, at first registration — only
        # the first touch (this /start or /auth) sees is_new True.
        if is_new and user.telegram_id != OFFICIAL_ID:
            await notify.notify_user(db, user.telegram_id, "message",
                                     "💬 Nexora Social sent you a message")
    finally:
        db.close()
        clear_rls_context()
    if banned:
        await update.message.reply_text("This account is suspended.")
        return
    # Phase 114: a scanned QR names the member whose profile
    # the scanner asked for; the button below opens it in the app.
    head = (f"\U0001F464 {target_name} shared their Nexora profile "
            "with you.\n\n") if target_name else ""
    text = (
        head +
        f"Welcome to {settings.APP_NAME}! \U0001F44B\n"
        "Post photos and videos, follow people, earn points.\n"
        "Tip: send me a photo or video with a caption and I will post it "
        "for you. Send a photo with the caption #profile to set it as "
        "your profile picture. Or tap below to open the app."
    )
    buttons = []
    if settings.WEBAPP_URL:
        buttons.append([InlineKeyboardButton(
            "\U0001F680 Open App", web_app=WebAppInfo(url=settings.WEBAPP_URL))])
    if settings.BOT_USERNAME:
        link = f"https://t.me/{settings.BOT_USERNAME}?start=ref_{tg_user.id}"
        buttons.append([InlineKeyboardButton("\U0001F517 My referral link", url=
            f"https://t.me/share/url?url={link}&text=Join%20me!")])
    if target_name and settings.BOT_USERNAME:
        app_link = (f"https://t.me/{settings.BOT_USERNAME}/"
                    f"{MINI_APP_SHORT_NAME}?startapp=profile_{profile_id}")
        buttons.append([InlineKeyboardButton(
            f"\U0001F464 View {target_name}'s profile", url=app_link)])
    await update.message.reply_text(
        text, reply_markup=InlineKeyboardMarkup(buttons) if buttons else None)


async def _screen_via_bot(context, ptype, file_id):
    """Phase 81: download the media from Telegram and classify it
    (a video by three frames). Any failure to fetch or classify
    fails closed — unscreened media never becomes a post."""
    try:
        tg_file = await context.bot.get_file(file_id)
        data = bytes(await tg_file.download_as_bytearray())
    except Exception:
        return "error"
    if ptype == "photo":
        return await asyncio.to_thread(
            moderation.classify_image, data, "image/jpeg")
    with tempfile.NamedTemporaryFile(delete=False,
                                     suffix=".src") as f:
        f.write(data)
        path = f.name
    try:
        return await asyncio.to_thread(moderation.screen_video, path)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


async def _save_media_post(update: Update, ptype: str, file_id: str,
                           thumb_file_id: str = None, context=None):
    """A photo/video sent to the bot becomes a post (PRD section 7: the
    media already lives on Telegram's servers, we keep only the file_id).
    Same shared service as the Mini App, so first-post points and referral
    qualification work identically."""
    tg_user = update.effective_user
    # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
    set_rls_context_for(tg_user.id)
    db = SessionLocal()
    try:
        user, _ = get_or_create_user(
            db,
            {"id": tg_user.id, "username": tg_user.username,
             "first_name": tg_user.first_name})
        if user.is_banned:
            await update.message.reply_text("This account is suspended.")
            return
        # Phase 83 (owner): a live progress signal — one message
        # that opens as "⏳ Posting…" and is edited into the
        # outcome, so the member watches it happen instead of
        # waiting in silence (screening takes a few seconds).
        status_msg = None
        try:
            status_msg = await update.message.reply_text(
                f"⏳ Posting your {ptype}…")
        except Exception:
            status_msg = None

        async def _finish(text):
            if status_msg is not None:
                try:
                    await status_msg.edit_text(text)
                    return
                except Exception:
                    pass
            await update.message.reply_text(text)
        # Phase 81 (owner's rule): adult or graphic media is
        # screened BEFORE the post exists — it is never posted,
        # and the member is told exactly why.
        if context is not None and moderation.active():
            verdict = await _screen_via_bot(context, ptype, file_id)
            if verdict != "clean":
                await _finish(moderation.block_message(ptype, verdict))
                return
        # Phase 142: banned-word list — a captioned post
        # carrying one is refused with the same plain message
        # as the app (never echo the word itself).
        if banned_word_in(db, update.message.caption or ""):
            await _finish(BANNED_WORD_MESSAGE)
            return
        post, is_first, _ = register_post(
            db, user, ptype, file_id, update.message.caption or "",
            thumb_file_id=thumb_file_id)
        # Phase 170: @mentions in a bot-chat caption.
        for uid in sync_mentions(db, user.telegram_id, post.id, None,
                                 update.message.caption or "",
                                 user.telegram_id):
            await notify.notify_user(
                db, uid, "mention",
                f"📣 @{user.username or user.first_name} mentioned you "
                f"in a post: {(update.message.caption or '')[:80]}")
        note = " \U0001F389 First post bonus earned!" if is_first else ""
        await _finish(f"✅ Posted to {settings.APP_NAME}!{note}")
    finally:
        db.close()
        clear_rls_context()


# Phase 171: Telegram media groups — several photos sent together
# arrive as separate updates sharing one media_group_id. Collect
# them for ~2 s, then post ONCE as an album instead of one post
# per photo. A group with a video in it falls back to one post
# per item (albums hold photos only). Screening happens in the
# handler, per item, before collecting: a screened-out item is
# dropped with its reason and the rest still post as one album.
_media_groups = {}


async def _media_group_collect(group_id, user_id, item, caption, finish):
    """Add one screened item to a pending group; (re)schedule the
    flush ~2 s out so the whole group lands together. item is
    (ptype, file_id, thumb_file_id). finish(text) reports the
    outcome once, on the first item's status message."""
    entry = _media_groups.get(group_id)
    if entry is None:
        entry = {"user_id": user_id, "items": [], "caption": caption,
                 "finish": finish, "task": None}
        _media_groups[group_id] = entry
    if caption and not entry["caption"]:
        entry["caption"] = caption
    if all(fid != item[1] for _, fid, _ in entry["items"]):
        entry["items"].append(item)
    if entry["task"] is not None:
        entry["task"].cancel()
    entry["task"] = asyncio.create_task(_media_group_flush_later(group_id))


async def _media_group_flush_later(group_id):
    try:
        await asyncio.sleep(2.0)
    except asyncio.CancelledError:
        return
    await _media_group_flush(group_id)


async def _media_group_flush(group_id):
    """Post one pending group: >1 photos -> one album post; a
    single item, or any video in the group -> one post per item
    (the shared caption rides on the first post only)."""
    entry = _media_groups.pop(group_id, None)
    if entry is None or not entry["items"]:
        return
    user_id = entry["user_id"]
    caption = entry["caption"] or ""
    finish = entry["finish"]
    # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
    set_rls_context_for(user_id)
    db = SessionLocal()
    try:
        user = db.get(models.User, user_id)
        if user is None:
            return
        if user.is_banned:
            await finish("This account is suspended.")
            return
        if banned_word_in(db, caption):
            await finish(BANNED_WORD_MESSAGE)
            return
        items = entry["items"]
        if len(items) > 1 and all(t == "photo" for t, _, _ in items):
            post, is_first, _ = register_post(
                db, user, "photo", items[0][1], caption,
                extra_media=[(fid, "photo") for _, fid, _ in items])
            for uid in sync_mentions(db, user_id, post.id, None,
                                     caption, user_id):
                await notify.notify_user(
                    db, uid, "mention",
                    f"📣 @{user.username or user.first_name} mentioned you "
                    f"in a post: {caption[:80]}")
            note = " \U0001F389 First post bonus earned!" if is_first else ""
            await finish(f"✅ Posted an album of {len(items)} photos "
                         f"to {settings.APP_NAME}!{note}")
            return
        for i, (ptype, fid, thumb) in enumerate(items):
            post, is_first, _ = register_post(
                db, user, ptype, fid, caption if i == 0 else "",
                thumb_file_id=thumb)
            for uid in sync_mentions(db, user_id, post.id, None,
                                     caption if i == 0 else "", user_id):
                await notify.notify_user(
                    db, uid, "mention",
                    f"📣 @{user.username or user.first_name} mentioned you "
                    f"in a post: {caption[:80]}")
        note = " \U0001F389 First post bonus earned!" if is_first else ""
        if len(items) > 1:
            # a group holding any video posts as single posts,
            # so the count is items, not photos.
            await finish(f"✅ Posted {len(items)} items "
                         f"to {settings.APP_NAME}!{note}")
        else:
            await finish(f"✅ Posted to {settings.APP_NAME}!{note}")
    finally:
        db.close()
        clear_rls_context()


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    group_id = getattr(update.message, "media_group_id", None)
    if group_id:
        # Phase 171: a photo in a media group joins the album
        # collector instead of posting alone (groups never set
        # the profile picture, even with a #profile caption).
        if context is not None and moderation.active():
            verdict = await _screen_via_bot(
                context, "photo", update.message.photo[-1].file_id)
            if verdict != "clean":
                await update.message.reply_text(
                    moderation.block_message("photo", verdict))
                return
        status_msg = None
        if group_id not in _media_groups:
            try:
                status_msg = await update.message.reply_text(
                    "⏳ Posting…")
            except Exception:
                status_msg = None

        async def _gfinish(text):
            if status_msg is not None:
                try:
                    await status_msg.edit_text(text)
                    return
                except Exception:
                    pass
            await update.message.reply_text(text)
        await _media_group_collect(
            group_id, update.effective_user.id,
            ("photo", update.message.photo[-1].file_id, None),
            update.message.caption or "", _gfinish)
        return
    caption = (update.message.caption or "").lower()
    if "#profile" in caption:
        tg_user = update.effective_user
        # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
        set_rls_context_for(tg_user.id)
        db = SessionLocal()
        try:
            user, _ = get_or_create_user(
                db,
                {"id": tg_user.id, "username": tg_user.username,
                 "first_name": tg_user.first_name})
            banned = user.is_banned
        finally:
            db.close()
            clear_rls_context()
        # Phase 97 (audit): this branch skipped BOTH guards the
        # posting route has — a suspended account could still set a
        # profile picture, and the photo became an avatar everywhere
        # without the Phase 81 screening every other upload passes.
        if banned:
            await update.message.reply_text("This account is suspended.")
            return
        if context is not None and moderation.active():
            verdict = await _screen_via_bot(
                context, "photo", update.message.photo[-1].file_id)
            if verdict != "clean":
                await update.message.reply_text(
                    moderation.block_message("photo", verdict))
                return
        # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
        set_rls_context_for(tg_user.id)
        db = SessionLocal()
        try:
            user, _ = get_or_create_user(
                db,
                {"id": tg_user.id, "username": tg_user.username,
                 "first_name": tg_user.first_name})
            user.photo_file_id = update.message.photo[-1].file_id
            db.commit()
        finally:
            db.close()
            clear_rls_context()
        await update.message.reply_text(
            "\u2705 Profile picture updated!")
        return
    await _save_media_post(update, "photo",
                           update.message.photo[-1].file_id,
                           context=context)


async def video_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    group_id = getattr(update.message, "media_group_id", None)
    if group_id:
        # Phase 171: a video in a media group joins the collector
        # too; the flush posts a group holding any video as
        # single posts (albums hold photos only).
        video = update.message.video
        if context is not None and moderation.active():
            verdict = await _screen_via_bot(
                context, "video", video.file_id)
            if verdict != "clean":
                await update.message.reply_text(
                    moderation.block_message("video", verdict))
                return
        status_msg = None
        if group_id not in _media_groups:
            try:
                status_msg = await update.message.reply_text(
                    "⏳ Posting…")
            except Exception:
                status_msg = None

        async def _vfinish(text):
            if status_msg is not None:
                try:
                    await status_msg.edit_text(text)
                    return
                except Exception:
                    pass
            await update.message.reply_text(text)
        thumb = video.thumbnail.file_id if video.thumbnail else None
        await _media_group_collect(
            group_id, update.effective_user.id,
            ("video", video.file_id, thumb),
            update.message.caption or "", _vfinish)
        return
    video = update.message.video
    # Phase 51: keep Telegram's own thumbnail so the app can show
    # a preview frame before the video plays.
    thumb = video.thumbnail.file_id if video.thumbnail else None
    await _save_media_post(update, "video", video.file_id,
                           thumb_file_id=thumb, context=context)


def _parse_tip_payload(payload):
    """Phase 133: tip:<from>:<to>:<post>:<amount> — post 0 means
    the tip was on a profile, not a post. None when the payload
    is not one of ours (or the amount is out of range)."""
    try:
        kind, frm, to, post, amount = payload.split(":")
        if kind != "tip":
            return None
        frm, to, post, amount = (int(frm), int(to), int(post),
                                int(amount))
    except (ValueError, AttributeError):
        return None
    if frm <= 0 or to <= 0 or post < 0 or not 1 <= amount <= 10000:
        return None
    return {"from": frm, "to": to, "post": post or None,
            "amount": amount}


def _parse_svc_payload(payload):
    """Phase 258: svc:<request_id>:<amount_stars> — a Stars
    payment for a service booking. None when the payload is
    not one of ours (or the amount is out of range)."""
    try:
        kind, rid, amount = payload.split(":")
        if kind != "svc":
            return None
        rid, amount = int(rid), int(amount)
    except (ValueError, AttributeError):
        return None
    if rid <= 0 or not 1 <= amount <= 10000:
        return None
    return {"request_id": rid, "amount": amount}


async def precheckout_handler(update: Update,
                              context: ContextTypes.DEFAULT_TYPE):
    """Phase 133: accept only our own tip invoices — every other
    pre-checkout is refused, so a forged payload pays nothing.
    Phase 258: service invoices (svc:<request>:<amount>) are
    accepted the same way."""
    q = update.pre_checkout_query
    payload = q.invoice_payload or ""
    ok = (_parse_tip_payload(payload) is not None
          or _parse_svc_payload(payload) is not None)
    await q.answer(ok=ok, error_message=None if ok else
                   "This invoice is not a Nexora tip.")


async def _record_service_payment(update, svc, sp):
    """Phase 258: a Stars payment for a service booking landed —
    mark the request paid. Idempotent on
    telegram_payment_charge_id; the payer and amount must match
    the request, or it is ignored. The admin still approves
    separately — payment landing never approves a request."""
    payer = update.effective_user
    if payer is None:
        return
    # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
    set_rls_context_for(payer.id)
    db = SessionLocal()
    try:
        charge = sp.telegram_payment_charge_id
        if charge:
            existing = db.query(models.ServiceRequest).filter_by(
                telegram_payment_charge_id=charge).first()
            if existing is not None:
                return
        req = db.get(models.ServiceRequest, svc["request_id"])
        if req is None:
            return
        if req.user_id != payer.id:
            return
        if req.pay_method != "stars":
            return
        if req.amount_stars != svc["amount"]:
            return
        if req.status != "awaiting_payment":
            return
        req.status = "paid"
        req.telegram_payment_charge_id = charge
        db.commit()
        text = (f"⭐ Payment received for your service request "
                f"#{req.id} — the admin will review it.")
        await notify.notify_user(db, req.user_id, "service", text)
        notify.record(db, req.user_id, "service", text=text)
    finally:
        db.close()
        clear_rls_context()


async def successful_payment_handler(update: Update,
                                     context: ContextTypes.DEFAULT_TYPE):
    """Phase 133: a Stars payment landed — record the tip.
    Idempotent on telegram_payment_charge_id: a duplicate
    update (Telegram retries) records nothing twice. The
    payer must match the invoice payload, or it is ignored."""
    sp = update.message.successful_payment
    if sp is None:
        return
    # Phase 258: a Stars payment for a service booking — mark
    # the request paid (the admin still approves separately).
    svc = _parse_svc_payload(sp.invoice_payload or "")
    if svc is not None:
        await _record_service_payment(update, svc, sp)
        return
    parsed = _parse_tip_payload(sp.invoice_payload or "")
    if parsed is None:
        return
    payer = update.effective_user
    if payer is None or payer.id != parsed["from"]:
        return
    # Phase 186 (RLS H4): bind the session to the acting member before the first query — the after_begin listener applies it to every transaction this session opens.
    set_rls_context_for(payer.id)
    db = SessionLocal()
    try:
        charge = sp.telegram_payment_charge_id
        if charge:
            existing = db.query(models.Tip).filter_by(
                telegram_payment_charge_id=charge).first()
            if existing is not None:
                return
        tip = models.Tip(
            from_user_id=parsed["from"], to_user_id=parsed["to"],
            post_id=parsed["post"], amount_stars=parsed["amount"],
            telegram_payment_charge_id=charge, status="completed")
        db.add(tip)
        db.commit()
        name = payer.first_name or "Someone"
        text = (f"⭐ {name} tipped you {parsed['amount']} Stars!")
        await notify.notify_user(db, parsed["to"], "tip", text)
        # Phase 231: the in-app row renders "<actor> <text>", so the
        # record text is plain - the ⭐ + name + "!" live only in the
        # bot push above.
        notify.record(db, parsed["to"], "tip",
                      actor_id=parsed["from"],
                      post_id=parsed["post"],
                      text=f"tipped you {parsed['amount']} Stars")
    finally:
        db.close()
        clear_rls_context()


def build_bot_app() -> Application:
    app = Application.builder().token(settings.BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_handler))
    # Phase 133: Stars tip payments.
    app.add_handler(PreCheckoutQueryHandler(precheckout_handler))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT,
                                   successful_payment_handler))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))
    app.add_handler(MessageHandler(filters.VIDEO, video_handler))
    return app


async def start_bot(app: Application):
    """Start polling without blocking the API server (PTB async API)."""
    await app.initialize()
    # Phase 64 (owner): a persistent "Open App" button beside the
    # message input in every chat with the bot — Telegram's chat
    # menu button. Set once at startup; Telegram stores it
    # server-side. It takes over the menu slot next to the input
    # (typed commands like /start keep working). A failure here
    # must never stop the bot, so it is fully guarded.
    if settings.WEBAPP_URL:
        try:
            # Phase 148: version the menu-button URL so Telegram
            # opens a fresh page on every deploy instead of a
            # cached shell — the owner saw the pre-147 shell (no
            # 3D button at all) because the bare URL was cached.
            # Future version sweeps must bump this ?v=N with the
            # shell version.
            menu_url = settings.WEBAPP_URL
            if "?" not in menu_url:
                menu_url = menu_url.rstrip("/") + "/?v=278"
            await app.bot.set_chat_menu_button(
                menu_button=MenuButtonWebApp(
                    text="Open App",
                    web_app=WebAppInfo(url=menu_url)))
        except Exception:
            pass
    await app.updater.start_polling(drop_pending_updates=True)
    await app.start()
