"""Shared user helpers used by both the bot and the API."""
from datetime import datetime, timedelta

from sqlalchemy import update as _sa_update

from . import models
from .config import OFFICIAL_ID, OFFICIAL_NAME, OFFICIAL_USERNAME, settings

WELCOME_POST = (
    "Welcome to Nexora Social! This is the official account — follow for updates, "
    "tips and announcements. Post your first photo or video, complete "
    "daily tasks, and grow with the community. #nexora"
)

# Phase 251 (owner, confirmed Dec 6): every genuinely new member
# gets one welcome DM from the official account at first
# registration. The text is verbatim as the owner approved it —
# do not change a word.
WELCOME_DM_TEXT = (
    "Welcome to Nexora Social! We're glad you're here. Share your first "
    "post, explore the feed, and follow people you like. If you need "
    "help, open Settings → Help & Support. Enjoy!"
)


def send_welcome_dm(db, user):
    """Create the one welcome DM from the official account to a new
    member, plus the in-app notification row (mirrors POST
    /messages/{uid} minus the Telegram push — the push is async
    and goes out at the /auth and /start call sites, where
    is_new is known). Exactly once by construction: only called
    from get_or_create_user's new-user branch, never for
    existing users, managed accounts (admin-created, never
    through here) or the official account itself. No backfill —
    members created before this phase never get it."""
    if user.telegram_id == OFFICIAL_ID:
        return
    official = ensure_official(db)
    db.add(models.Message(sender_id=official.telegram_id,
                          recipient_id=user.telegram_id,
                          text=WELCOME_DM_TEXT))
    db.commit()
    from . import notify
    notify.record(db, user.telegram_id, "message",
                  actor_id=official.telegram_id,
                  text="Nexora Social sent you a message")


# Phase 295 (owner, Dec 13): after the welcome DM, one
# section-guide DM per section from the official account,
# every 6 hours, in this order. Texts verbatim as approved —
# do not change a word. New registrants only, no backfill,
# never official/managed.
DRIP_INTERVAL = timedelta(hours=6)
DRIP_TEXTS = (
    "🏠 Feed — This is your home. See posts from everyone, like, "
    "comment, share, and save the ones you enjoy. Follow people you "
    "like, and tap + whenever you want to post a photo, video, or poll.",
    "🎬 Videos — Watch full-screen reels from members. Swipe up for "
    "the next one and tap to pause. Use Explore to discover new "
    "creators, or Following to see only people you follow.",
    "🎨 Design — Browse official designs made for the community. "
    "React to the ones you like and save your favourites to find "
    "them again later.",
    "🎮 Games — Take a break and play. Follow the quest path and "
    "try Archery, Forest Drive, Runner Rush, Island Plane Landing, "
    "and Highway Drive.",
    "✅ Tasks — Do your daily tasks, earn points, and check in "
    "every day to keep your streak. Finish the Weekly Challenge "
    "to win a blue tick.",
    "🏆 Ranks — See the top members of Nexora Social and find your "
    "own rank. Earn points to climb higher.",
    "💬 Messages — Chat privately with your friends. You can send "
    "photos and voice messages, and react to any message.",
    "👤 Profile — This is your space: your posts, followers, and "
    "portfolio. Share your QR card to invite friends to follow you.",
    "☰ Menu — Open the side menu for more: Blood donors, Skill "
    "Swap, Habit Tracker, Services, and the 90-Day Challenge.",
    "⚙️ Settings — Set your App PIN, check your monetization "
    "progress, and find Help & Support whenever you need us. "
    "That's the tour — enjoy Nexora Social!",
)


def schedule_onboarding_drip(db, user, now=None):
    """Create the drip state for a genuinely new member: first
    guide DM due 6 hours after registration. Only called from
    get_or_create_user's new-user branch (managed accounts
    never pass through there); official excluded."""
    if user.telegram_id == OFFICIAL_ID:
        return
    if db.get(models.OnboardingDrip, user.telegram_id) is not None:
        return
    now = now or datetime.utcnow()
    db.add(models.OnboardingDrip(
        user_id=user.telegram_id, next_index=0,
        next_due_at=now + DRIP_INTERVAL))
    db.commit()


def deliver_due_drips(db, now=None, limit=50):
    """Send every due section-guide DM, at most one per member
    per pass (a long outage therefore spaces catch-up messages
    by the caller's cadence instead of bursting). Exactly-once:
    the state row is claimed with a conditional UPDATE on
    (next_index, next_due_at, stopped) in the same transaction
    as the message insert, so concurrent callers and restarts
    cannot double-send. A member who blocked the official
    account (either direction) or whose account is gone stops
    silently. Returns the number sent."""
    now = now or datetime.utcnow()
    due = (db.query(models.OnboardingDrip)
           .filter(models.OnboardingDrip.stopped.is_(False),
                   models.OnboardingDrip.next_index < len(DRIP_TEXTS),
                   models.OnboardingDrip.next_due_at <= now)
           .order_by(models.OnboardingDrip.next_due_at)
           .limit(limit).all())
    sent = 0
    for row in due:
        uid, idx, due_at = row.user_id, row.next_index, row.next_due_at
        blocked = db.query(models.UserBlock).filter(
            ((models.UserBlock.blocker_id == uid)
             & (models.UserBlock.blocked_id == OFFICIAL_ID))
            | ((models.UserBlock.blocker_id == OFFICIAL_ID)
               & (models.UserBlock.blocked_id == uid))).first()
        if blocked is not None or db.get(models.User, uid) is None:
            db.execute(_sa_update(models.OnboardingDrip).where(
                models.OnboardingDrip.user_id == uid).values(
                stopped=True))
            db.commit()
            continue
        claimed = db.execute(_sa_update(models.OnboardingDrip).where(
            models.OnboardingDrip.user_id == uid,
            models.OnboardingDrip.next_index == idx,
            models.OnboardingDrip.next_due_at == due_at,
            models.OnboardingDrip.stopped.is_(False)).values(
            next_index=idx + 1,
            next_due_at=due_at + DRIP_INTERVAL))
        if claimed.rowcount != 1:
            db.rollback()
            continue
        db.add(models.Message(sender_id=OFFICIAL_ID,
                              recipient_id=uid,
                              text=DRIP_TEXTS[idx]))
        db.commit()
        from . import notify
        notify.record(db, uid, "message", actor_id=OFFICIAL_ID,
                      text="Nexora Social sent you a message")
        sent += 1
    return sent


def ensure_official(db):
    """The platform's official account (owner request, Oct 31): a system
    user with a verified mark that every member follows. Created once,
    with a welcome post so Following feeds are never empty."""
    official = db.get(models.User, OFFICIAL_ID)
    if official is None:
        official = models.User(
            telegram_id=OFFICIAL_ID, username=OFFICIAL_USERNAME,
            first_name=OFFICIAL_NAME, is_verified=True,
            bio="Official Nexora Social account — updates, tips and announcements.")
        db.add(official)
        db.commit()
        from .services import register_post
        register_post(db, official, "text", None, WELCOME_POST)
    return official


def _follow_official(db, user):
    """Every member follows the official account — new users at signup,
    existing users on their next visit (backfill)."""
    if user.telegram_id == OFFICIAL_ID:
        return
    official = ensure_official(db)
    exists = db.query(models.Follow).filter_by(
        follower_id=user.telegram_id,
        following_id=official.telegram_id).first()
    if exists is None:
        db.add(models.Follow(follower_id=user.telegram_id,
                             following_id=official.telegram_id))
        db.commit()


def get_or_create_user(db, tg_user: dict, referrer_id=None):
    """Upsert a user from a Telegram user object. Referral is recorded only
    for a genuinely new user, never for self-referral (PRD section 5)."""
    uid = int(tg_user["id"])
    user = db.get(models.User, uid)
    if user:
        # Phase 60: never let a stray "@" into the stored
        # username (renders add their own @).
        user.username = (tg_user.get("username") or "").lstrip("@") \
            or user.username
        # Phase 42: an in-app name edit (by the member or an
        # admin) wins over this Telegram sync — name_changed_at
        # marks the name as app-managed; without the guard, an
        # edited name snapped back to the Telegram name at the
        # next /auth and the 60-day rule could never hold.
        if user.name_changed_at is None:
            user.first_name = tg_user.get("first_name") or user.first_name
        if tg_user.get("language_code"):
            user.language_code = tg_user["language_code"]
        # Admins (the owner) always carry the verified mark.
        if uid in settings.ADMIN_IDS and not user.is_verified:
            user.is_verified = True
            # Phase 259: admins are permanently verified — a stale
            # timed grant must not mask the mark.
            user.verified_until = None
        db.commit()
        _follow_official(db, user)
        return user, False
    user = models.User(
        telegram_id=uid,
        username=(tg_user.get("username") or "").lstrip("@") or None,
        first_name=tg_user.get("first_name", ""),
        language_code=tg_user.get("language_code"),
        is_verified=uid in settings.ADMIN_IDS,
        referrer_id=referrer_id if referrer_id and referrer_id != uid else None,
    )
    db.add(user)
    db.commit()
    if user.referrer_id and db.get(models.User, user.referrer_id):
        db.add(models.Referral(referrer_id=user.referrer_id, new_user_id=uid))
        db.commit()
    _follow_official(db, user)
    send_welcome_dm(db, user)
    schedule_onboarding_drip(db, user)
    return user, True
