"""FastAPI backend: auth, feed, posts, likes, comments, profiles, follow,
referrals, points, search, reports, media proxy, and the Mini App host.
Only the PRD section-8 admin endpoints remain for a later phase."""
import asyncio
import base64
import calendar
import contextvars
from decimal import Decimal, InvalidOperation
import heapq
import html
import json
import logging
import os
import random
import re
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

import httpx
from fastapi import (Body, Depends, FastAPI, File, Form, Header,
                     HTTPException, Query, Request, UploadFile)
from fastapi.responses import HTMLResponse, JSONResponse, \
    RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, inspect, or_, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session
from telegram import LabeledPrice

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from . import filesig, geoip, imgconv, models, moderation, notify, \
    ratelimit, \
    tgupload, videoutil
from .config import (ADS_PROVIDER_LIVE, DAILY_TASKS, MONETIZATION,
                     OFFICIAL_FOLLOWER_BASE,
                     OFFICIAL_ID, OFFICIAL_NAME, PAYOUT_NETWORKS,
                     RATE_LIMITS, VERIFICATION_MIN_FOLLOWERS,
                     VERIFICATION_MIN_REFERRALS, settings)
from .db import (Base, apply_rls_context, clear_rls_context,
                 engine, get_db, pool_status, rls_session,
                 set_rls_context_for, short_session, system_session)
from .security import init_data_auth_date, validate_init_data
from .services import (BANNED_WORD_MESSAGE, POST_CATEGORIES,
                      award_points, banned_word_in, clean_category,
                      extract_hashtags, register_post, sync_mentions)
from .users import get_or_create_user

# Phase 28 (security §13): security events go to the service log —
# rejected logins, admin denials, rate-limit hits, admin actions.
# NEVER log initData, tokens or message content.
sec_log = logging.getLogger("nexora.security")


def _is_permission_error(exc):
    """Phase 186: True when Postgres refused for lack of privilege
    (SQLSTATE 42501, permission denied). The app role has no DDL,
    so create_all() / _migrate() must survive exactly this
    refusal at boot; any other failure still aborts the boot,
    as before — a genuine migration bug must never boot silently
    into a half-migrated schema."""
    orig = getattr(exc, "orig", None)
    # psycopg2 names it pgcode, psycopg3 names it sqlstate — the
    # app runs psycopg3, so checking only pgcode missed the
    # refusal entirely (smoke-tested Phase 186: "must be owner
    # of table users" sailed straight past the guard).
    code = getattr(orig, "pgcode", None) or getattr(
        orig, "sqlstate", None)
    if code == "42501":
        return True
    msg = str(exc).lower()
    return ("permission denied" in msg
            or "insufficient_privilege" in msg
            or "must be owner of" in msg)

# Phase 130: process start time, for the System Health card.
_STARTED_AT = time.time()

# Phase 340: in-memory thumbnail cache (file_id, width) -> JPEG
# bytes, ~48 MB cap, oldest evicted. Visibility is still
# checked before any cache hit is served.
_THUMB_CACHE = {}
_THUMB_CACHE_BYTES = [0]

# Phase 186 (RLS H4): the app role has no DDL — create_all() must
# survive a permission refusal at boot (the owner connection
# still runs it normally; a fresh database is bootstrapped by
# the owner first, see the Phase 186 production pack). A missing
# table on an app-role boot is logged loudly, not hidden.
try:
    Base.metadata.create_all(bind=engine)
except DBAPIError as exc:
    if _is_permission_error(exc):
        sec_log.error(
            "create_all skipped: database role has no DDL "
            "privilege — run migrations as the database owner")
    else:
        raise


def _migrate():
    """create_all never alters existing tables, so columns added after
    the first deploy (Phase 19: country / language_code / last_seen_at
    on users) are added here, once, on whichever dialect is live."""
    existing = {c["name"] for c in inspect(engine).get_columns("users")}
    wanted = {"country": "VARCHAR(64)", "language_code": "VARCHAR(16)",
              "last_seen_at": "TIMESTAMP", "is_managed": "BOOLEAN",
              "auth_revoked_at": "TIMESTAMP",
              "cover_file_id": "VARCHAR(256)",
              "name_changed_at": "TIMESTAMP",
              "share_location": "BOOLEAN", "lat": "FLOAT",
              "theme": "VARCHAR(256)",
              "lon": "FLOAT", "loc_at": "TIMESTAMP",
              # Phase 144: notification prefs JSON (one TEXT
              # column, no new table — backup was 42 at Phase 144).
              "notif_prefs": "TEXT",
              # Phase 210: app PIN lock columns (hash, failed
              # count, lockout deadline) — no new table.
              "pin_hash": "VARCHAR(256)",
              "pin_failed_count": "INTEGER",
              "pin_locked_until": "TIMESTAMP",
              # Phase 247: consent tick-record (see the
              # User model) — one column, no new table.
              "consent_at": "TIMESTAMP",
              # Phase 259: time-limited blue tick expiry (NULL
              # = permanent — earned tick / lifetime grant).
              "verified_until": "TIMESTAMP",
              # Phase 260: member's own timezone for the
              # Weekly Challenge week (NULL = Dhaka fallback).
              "timezone": "VARCHAR(64)"}
    with engine.begin() as conn:
        for name, ddl in wanted.items():
            if name not in existing:
                conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {ddl}"))
    # Phase 51: video preview thumbnails on posts.
    post_cols = {c["name"] for c in inspect(engine).get_columns("posts")}
    with engine.begin() as conn:
        if "thumb_file_id" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN thumb_file_id VARCHAR(256)"))
    # Phase 348: post category (wizard step 3). Plain VARCHAR with
    # a 'General' default — legal on Postgres and SQLite alike, so
    # old posts read General (never a BOOLEAN-style 0 default).
    with engine.begin() as conn:
        if "category" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN "
                "category VARCHAR(32) DEFAULT 'General'"))
    # Phase 118: reposts on posts, replies on comments.
    with engine.begin() as conn:
        if "repost_of_id" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN repost_of_id INTEGER"))
        if "repost_count" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN "
                "repost_count INTEGER DEFAULT 0"))
    comment_cols = {c["name"]
                  for c in inspect(engine).get_columns("comments")}
    with engine.begin() as conn:
        if "parent_id" not in comment_cols:
            conn.execute(text(
                "ALTER TABLE comments ADD COLUMN parent_id INTEGER"))
    # Phase 118: reposts on posts, replies on comments.
    with engine.begin() as conn:
        if "repost_of_id" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN repost_of_id INTEGER"))
        if "repost_count" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN "
                "repost_count INTEGER DEFAULT 0"))
    comment_cols = {c["name"]
                  for c in inspect(engine).get_columns("comments")}
    with engine.begin() as conn:
        if "parent_id" not in comment_cols:
            conn.execute(text(
                "ALTER TABLE comments ADD COLUMN parent_id INTEGER"))
    # Phase 123: creator tools — one pinned post per author.
    with engine.begin() as conn:
        if "is_pinned" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN is_pinned BOOLEAN DEFAULT FALSE"))
    # Phase 167: inbox posts. Phase 169 removed the Nexora
    # Inbox page; the column is RETAINED (unused) so old posts
    # keep their flag — never drop it. (Postgres-legal DEFAULT
    # FALSE; the Phase 126 lesson: never a 0 default on a
    # boolean in raw SQL).
    with engine.begin() as conn:
        if "via_inbox" not in post_cols:
            conn.execute(text(
                "ALTER TABLE posts ADD COLUMN via_inbox BOOLEAN DEFAULT FALSE"))
    # Phase 127: crypto payout wallet columns on users (plain
    # VARCHAR, no default — the Phase 126 lesson: never a BOOLEAN
    # DEFAULT 0 in raw migration SQL; SQLite accepts it, Postgres
    # does not).
    with engine.begin() as conn:
        if "wallet_address" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN wallet_address VARCHAR(256)"))
        if "wallet_network" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN wallet_network VARCHAR(16)"))
        if "role" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN role VARCHAR(16) "
                "DEFAULT 'member'"))
    # Phase 269: challenge90 payout source + USD amount (milli) on
    # payout_requests. Plain types, nullable amount; source gets
    # DEFAULT 'points' so old rows read as points payouts.
    pr_cols = {c["name"]
               for c in inspect(engine).get_columns("payout_requests")}
    with engine.begin() as conn:
        if "source" not in pr_cols:
            conn.execute(text(
                "ALTER TABLE payout_requests ADD COLUMN "
                "source VARCHAR(16) DEFAULT 'points'"))
        if "amount_milli" not in pr_cols:
            conn.execute(text(
                "ALTER TABLE payout_requests ADD COLUMN "
                "amount_milli INTEGER"))
    # Phase 136: private accounts — posts visible only to
    # approved followers (Postgres-legal DEFAULT FALSE; the
    # Phase 126 lesson: never a 0 default on a boolean in raw SQL).
    with engine.begin() as conn:
        if "is_private" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN is_private BOOLEAN DEFAULT FALSE"))
    # Phase 151: blood donors — group + opt-in flag on users
    # (Postgres-legal DEFAULT FALSE; the Phase 126 lesson:
    # never a 0 default on a boolean in raw SQL).
    with engine.begin() as conn:
        if "blood_group" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN blood_group VARCHAR(3)"))
        if "blood_donor" not in existing:
            conn.execute(text(
                "ALTER TABLE users ADD COLUMN blood_donor BOOLEAN DEFAULT FALSE"))
    # Phase 138: DM photos — media columns on messages (plain
    # VARCHAR, nullable; create_all never alters existing tables).
    msg_cols = {c["name"] for c in inspect(engine).get_columns("messages")}
    with engine.begin() as conn:
        if "media_file_id" not in msg_cols:
            conn.execute(text(
                "ALTER TABLE messages ADD COLUMN media_file_id VARCHAR(256)"))
        if "media_type" not in msg_cols:
            conn.execute(text(
                "ALTER TABLE messages ADD COLUMN media_type VARCHAR(16)"))
        if "media_duration" not in msg_cols:
            conn.execute(text(
                "ALTER TABLE messages ADD COLUMN media_duration INTEGER"))
    # Phase 139: story replies — story_id on messages (plain
    # INTEGER, nullable, no FK: a reply outlives its story, and
    # deleting the story must never fail on the reference).
    with engine.begin() as conn:
        if "story_id" not in msg_cols:
            conn.execute(text(
                "ALTER TABLE messages ADD COLUMN story_id INTEGER"))
    # Phase 192: Phase 181 added delivered_targets to the
    # Broadcast model but never migrated existing databases.
    # create_all only creates missing TABLES, so the old DB
    # (created Oct 31, 2026) never got the column and
    # GET /admin/backup 500d on it (UndefinedColumn at
    # _backup_payload). TEXT with a '[]' default is legal on
    # Postgres and SQLite alike.
    broadcast_cols = {c["name"]
                      for c in inspect(engine).get_columns("broadcasts")}
    with engine.begin() as conn:
        if "delivered_targets" not in broadcast_cols:
            conn.execute(text(
                "ALTER TABLE broadcasts ADD COLUMN "
                "delivered_targets TEXT NOT NULL DEFAULT '[]'"))
    # Phase 60: a managed account created as "@name" stored the @
    # IN the username, so every "@" + username render showed
    # "@@name". Strip stray leading @s once (idempotent — later
    # runs match nothing). Write paths strip too, so it cannot
    # come back.
    with engine.begin() as conn:
        rows = conn.execute(text(
            "SELECT telegram_id, username FROM users "
            "WHERE username LIKE '@%'")).fetchall()
        for tid, uname in rows:
            conn.execute(text(
                "UPDATE users SET username = :u "
                "WHERE telegram_id = :t"),
                {"u": uname.lstrip("@"), "t": tid})
    # Phase 216: visiting-card template + optional contact
    # fields on portfolios (see the Portfolio model).
    pf_cols = {c["name"]
               for c in inspect(engine).get_columns("portfolios")}
    # Phase 312: TON sender binding column + one-payment-one-
    # request unique index on the (normalized) tx hash. The index
    # creation is best-effort: pre-312 duplicate hashes in an old
    # database must not stop the boot — the app-level uniqueness
    # check in the ton-tx endpoints is the primary guard.
    svc_cols = {c["name"]
                for c in inspect(engine).get_columns("service_requests")}
    with engine.begin() as conn:
        if "ton_sender" not in svc_cols:
            conn.execute(text(
                "ALTER TABLE service_requests ADD COLUMN "
                "ton_sender VARCHAR(128)"))
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "CREATE UNIQUE INDEX IF NOT EXISTS "
                "uq_service_requests_ton_tx_hash "
                "ON service_requests (ton_tx_hash) "
                "WHERE ton_tx_hash IS NOT NULL"))
    except Exception:
        sec_log.warning(
            "Phase 312: unique TON hash index not created "
            "(duplicate hashes already present?) — app-level "
            "uniqueness check still applies")
    pf_wanted = {"card_design": "VARCHAR(32)",
                 "card_phone": "VARCHAR(64)",
                 "card_email": "VARCHAR(128)",
                 "card_website": "VARCHAR(256)",
                 "card_address": "VARCHAR(256)"}
    with engine.begin() as conn:
        for name, ddl in pf_wanted.items():
            if name not in pf_cols:
                conn.execute(text(
                    f"ALTER TABLE portfolios ADD COLUMN {name} {ddl}"))
    # Phase 360: reaction kind on likes + comment_likes.
    # VARCHAR with a 'love' default — Postgres- and SQLite-legal;
    # every pre-360 heart reads as a love reaction.
    for _tbl in ("likes", "comment_likes"):
        _cols = {c["name"] for c in inspect(engine).get_columns(_tbl)}
        if "reaction" not in _cols:
            with engine.begin() as conn:
                conn.execute(text(
                    f"ALTER TABLE {_tbl} ADD COLUMN "
                    "reaction VARCHAR(16) DEFAULT 'love'"))
    # Phase 365: collaborative stories — collab_id + media_kind on
    # stories (plain types, Postgres-legal; new tables come from
    # create_all).
    story_cols = {c["name"] for c in inspect(engine).get_columns("stories")}
    with engine.begin() as conn:
        if "collab_id" not in story_cols:
            conn.execute(text(
                "ALTER TABLE stories ADD COLUMN collab_id INTEGER"))
        if "media_kind" not in story_cols:
            conn.execute(text(
                "ALTER TABLE stories ADD COLUMN "
                "media_kind VARCHAR(16) DEFAULT 'photo'"))
    # Phase 366: personal-information columns on users.
    # BOOLEAN DEFAULT FALSE is Postgres-legal (Phase 126
    # lesson); contact fields start private for everyone.
    _p366 = {"phone": "VARCHAR(32)", "email": "VARCHAR(128)",
             "show_phone": "BOOLEAN DEFAULT FALSE",
             "show_email": "BOOLEAN DEFAULT FALSE",
             "profession": "VARCHAR(100)",
             "location": "VARCHAR(128)",
             "show_location": "BOOLEAN DEFAULT FALSE",
             "website": "VARCHAR(256)", "social_links": "TEXT",
             "interests": "VARCHAR(256)",
             "date_of_birth": "VARCHAR(10)",
             "show_dob": "BOOLEAN DEFAULT FALSE"}
    with engine.begin() as conn:
        for _n, _ddl in _p366.items():
            if _n not in existing:
                conn.execute(text(
                    f"ALTER TABLE users ADD COLUMN {_n} {_ddl}"))
    # Phase 330: app_settings.value was VARCHAR(256); the
    # nb_banners JSON passes that at banner 2 (270 chars) and
    # Postgres raised StringDataRightTruncation -> generic
    # 500 on every slot upload past the first. SQLite ignores
    # VARCHAR length, so suites never saw it. Widen to TEXT
    # (Postgres-legal; no-op once TEXT / on SQLite).
    if engine.dialect.name == "postgresql":
        _as_cols = {c["name"]: c for c in
                    inspect(engine).get_columns("app_settings")}
        if getattr(_as_cols["value"]["type"], "length", None):
            with engine.begin() as conn:
                conn.execute(text(
                    "ALTER TABLE app_settings "
                    "ALTER COLUMN value TYPE TEXT"))


# Phase 186 (RLS H4): same rule as create_all above — under the
# app role _migrate() cannot ALTER, and that must not break the
# deploy. Migrations then become an owner-run step (the boot
# log says so loudly); any non-permission failure still aborts.
try:
    _migrate()
except DBAPIError as exc:
    if _is_permission_error(exc):
        sec_log.error(
            "_migrate skipped: database role has no DDL "
            "privilege — apply migrations as the database owner")
    else:
        raise

app = FastAPI(title=settings.APP_NAME)
_GZ_CACHE = {}  # Phase 315: static gzip memo
def _warm_gz_cache371():
    # Phase 371: brotli-11 is slow once; pre-compress the shell
    # assets in a background thread so no user pays for it.
    import hashlib as _hl
    try:
        import brotli as _br
        base = Path(__file__).resolve().parent.parent / "webapp"
        for name, path in (("index.html", "/webapp/"),
                           ("app.js", "/webapp/app.js"),
                           ("style.css", "/webapp/style.css"),
                           ("games.js", "/webapp/games.js")):
            body = (base / name).read_bytes()
            key = (path, len(body), "br", _hl.md5(body).hexdigest())
            _GZ_CACHE[key] = _br.compress(body, quality=11)
    except Exception:
        pass
# Phase 357: structured request logs, request-id tracing and
# p95 latency (in-memory ring of the last 500 API durations;
# resets on restart, shown in Admin Health).
from collections import deque as _deque
_HTTP_DURATIONS = _deque(maxlen=500)
_http_log = logging.getLogger("nexora.http")


def _p95_ms():
    if not _HTTP_DURATIONS:
        return None
    vals = sorted(_HTTP_DURATIONS)
    return round(vals[min(len(vals) - 1,
                          int(0.95 * len(vals)))] * 1000, 1)



@app.middleware("http")
async def webapp_no_cache(request, call_next):
    """Phase 23: the Mini App shell must never be served stale from a
    webview cache — the owner repeatedly missed new features because
    Telegram kept the old app.js. no-cache forces revalidation on
    every open while keeping etags, so loads stay fast.

    Phase 38 (owner: make the site smooth and fast): two upgrades.
    (a) Versioned assets: index.html loads the JS/CSS with ?v=N, so
    those URLs may cache hard for a week — a deploy bumps N in the
    no-cache shell, which makes a stale asset impossible.
    (b) gzip: JSON API responses and the webapp text assets are
    compressed when the client accepts it (~3x smaller on mobile
    data). Streaming responses outside /webapp (the /media proxy)
    are never touched, so video delivery keeps its range/streaming
    behaviour."""
    import secrets as _sec357
    _t357 = time.monotonic()
    _rid357 = request.headers.get("x-request-id") or _sec357.token_hex(8)
    response = await call_next(request)
    _dur357 = time.monotonic() - _t357
    response.headers["X-Request-Id"] = _rid357
    if request.url.path.startswith(("/api", "/admin", "/me")) or \
            request.url.path in ("/health",):
        _HTTP_DURATIONS.append(_dur357)
    _http_log.info(
        '{"rid":"%s","method":"%s","path":"%s","status":%d,'
        '"ms":%.1f}', _rid357, request.method,
        request.url.path, response.status_code, _dur357 * 1000)
    path = request.url.path
    if path.startswith("/webapp"):
        # Phase 280 (audit L3): the public Mini App shell is not
        # indexed — noindex on every /webapp/ response. Header-only;
        # the shell bytes and the Telegram WebView boot are unchanged.
        response.headers["X-Robots-Tag"] = "noindex"
        # Phase 315 (audit perf): only VERSIONED (?v=N) js/css may
        # cache hard — an unversioned URL must revalidate, or a
        # deploy could be masked for a week. Static images get a
        # day (Nexa WebPs/og-image were no-cache before).
        if path.endswith((".js", ".css")) and \
                "v=" in request.url.query:
            response.headers["Cache-Control"] = \
                "public, max-age=31536000, immutable"  # Phase 371: ?v=N immutable, 1y
        elif path.endswith((".webp", ".png", ".jpg", ".jpeg",
                            ".svg", ".ico")):
            response.headers["Cache-Control"] = \
                "public, max-age=86400"
        else:
            response.headers["Cache-Control"] = "no-cache"
    elif response.headers.get("content-type", "").startswith(
            "application/json") and \
            "cache-control" not in response.headers:
        # Phase 315: API JSON is per-member — never store it in a
        # shared cache; revalidate every time.
        response.headers["Cache-Control"] = "private, no-cache"
    _ae357 = request.headers.get("accept-encoding", "")
    if ("br" in _ae357 or "gzip" in _ae357) \
            and request.method in ("GET", "POST") \
            and response.status_code == 200 \
            and "content-encoding" not in response.headers \
            and not path.startswith("/media"):
        ctype = response.headers.get("content-type", "")
        if ctype.startswith(("application/json", "text/",
                             "application/javascript")):
            from starlette.responses import Response as _Resp
            if hasattr(response, "body"):
                body = response.body
                buffered = False
            else:
                # BaseHTTPMiddleware hands back a streaming wrapper
                # even for plain JSON; buffer it (payloads here are
                # small — the media proxy is excluded above). A
                # buffered body MUST be re-wrapped before returning:
                # the drained original would stream nothing.
                body = b"".join([chunk async for chunk
                                 in response.body_iterator])
                buffered = True
            headers = {k: v for k, v in response.headers.items()
                       if k.lower() not in
                       ("content-length", "content-encoding")}
            background = getattr(response, "background", None)
            if len(body) >= 1024:
                # Phase 315: memoise gzip of static webapp bodies
                # (keyed by path+length+hash) instead of recomputing
                # app.js/style.css compression on every request.
                packed = None
                if path.startswith("/webapp"):
                    import hashlib as _hl
                    _enc357 = "br" if "br" in _ae357 else "gzip"
                    key = (path, len(body), _enc357,
                           _hl.md5(body).hexdigest())
                    packed = _GZ_CACHE.get(key)
                    if packed is None:
                        if _enc357 == "br":
                            import brotli as _br
                            packed = _br.compress(body, quality=11)  # Phase 371: memoised once, max squeeze
                        else:
                            import gzip as _gz
                            packed = _gz.compress(body, compresslevel=9)
                        if len(_GZ_CACHE) > 64:
                            _GZ_CACHE.clear()
                        _GZ_CACHE[key] = packed
                else:
                    _enc357 = "br" if "br" in _ae357 else "gzip"
                    if _enc357 == "br":
                        import brotli as _br
                        packed = _br.compress(body, quality=5)
                    else:
                        import gzip as _gz
                        packed = _gz.compress(body, compresslevel=6)
                if len(packed) < len(body):
                    if "etag" in headers:
                        # Phase 315: keep the ETag a valid quoted
                        # string ("abc-gz", not "abc"-gz).
                        _et = headers["etag"]
                        headers["etag"] = (_et[:-1] + "-" + _enc357 + '"'
                                           if _et.endswith('"')
                                           else _et + "-" + _enc357)
                    headers["Content-Encoding"] = _enc357
                    headers["Content-Length"] = str(len(packed))
                    headers["Vary"] = "Accept-Encoding"
                    return _Resp(content=packed,
                                 status_code=response.status_code,
                                 headers=headers,
                                 background=background)
            if buffered:
                headers["Content-Length"] = str(len(body))
                return _Resp(content=body,
                             status_code=response.status_code,
                             headers=headers,
                             background=background)
    return response


# --- Phase 28: security middleware (requirements §3/§4/§14) --------------
# Content-Security-Policy notes: script sources stay strict ('self' +
# Telegram + the AdsGram SDK host). Image/media sources allow https:
# Phase 246: the 3D Nearby map is removed, so
# the OpenFreeMap tile host leaves connect-src. worker-src keeps
# 'self' blob: (no map engine uses a blob worker now; kept as
# a harmless allowance rather than risking a Street View
# regression from tightening it in this phase).
# Phase 149: Nearby Street View (Mapillary) fetches the
# nearest image from graph.mapillary.com and its pixels from
# images.mapillary.com (connect-src); thumbs also load as
# <img> (img-src already allows https:).
# because ad creatives are served from rotating ad-network CDNs —
# scripts, the dangerous vector, remain locked down. Framing is
# restricted to Telegram's own web clients (frame-ancestors): the Mini
# App MUST be framable by Telegram, so X-Frame-Options is deliberately
# NOT set (SAMEORIGIN/DENY would break the app inside Telegram).
_CSP = (
    "default-src 'self'; "
    # Phase 292: YouTube Shorts removed from the Videos page
    # (owner, Dec 13) — nothing frames external content any more,
    # so frame-src is back to 'self' only (the 258 youtube hosts
    # are gone).
    "frame-src 'self'; "
    # Phase 298: AdsGram SDK removed (Videos ad gone) — its hosts
    # leave script-src/connect-src too.
    "script-src 'self' https://telegram.org "
    "'sha256-gM5oIuKR4R5qSSS7romZb8+A83fAeJAKNCvT+TI0+xg='; "  # 320: boot watchdog
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob: https:; "
    "media-src 'self' blob: https:; "
    "connect-src 'self' https://routing.openstreetmap.de https://graph.mapillary.com https://images.mapillary.com https://tiles.openfreemap.org; "
    "worker-src 'self' blob:; "
    "font-src 'self' data:; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; "
    "frame-ancestors 'self' https://web.telegram.org "
    "https://web-a.telegram.org https://*.telegram.org"
)


# Phase 354 (Neon migration): the maintenance flag is cached for
# 20 s. Before, security_middleware ran a synchronous SQLAlchemy
# query on EVERY API request inside the async event loop — with
# Neon latency / a scale-to-zero wake that one query stalled every
# concurrent request (uploads and their status polls included:
# the Dec 24 "Connection Cut"). The POST /admin/maintenance toggle
# updates the cache itself, so the owner's flip still takes effect
# immediately; the env flag still wins and is never cached.
_MAINT_CACHE_TTL = 20.0
_maint_cache = {"value": False, "at": float("-inf")}
# Single-flight claim for the refresh (a threading lock, not an
# asyncio one: the claim must stay valid whichever loop/thread
# asks, and waiters poll the cache instead of blocking a loop).
_maint_claim_lock = threading.Lock()
_maint_refreshing = False


def _maintenance_cache_set(value):
    _maint_cache["value"] = bool(value)
    _maint_cache["at"] = time.monotonic()


def _maintenance_on_db() -> bool:
    """Phase 119: runtime maintenance flag (Control Panel toggle),
    stored in app_settings as key "maintenance" = "1". A DB failure
    falls back to the env flag only — the panel toggle never breaks
    the API by itself. Phase 354: served from the 20 s cache when
    fresh (see above); the sync callers are threadpool endpoints,
    the middleware refreshes via _maintenance_on() instead."""
    if time.monotonic() - _maint_cache["at"] < _MAINT_CACHE_TTL:
        return _maint_cache["value"]
    try:
        # Phase 186 (RLS H4): the middleware runs on every request
        # with no member identity — the system session reads the
        # flag as the platform, not as a member.
        with system_session() as db:
            row = db.get(models.AppSetting, "maintenance")
            value = bool(row is not None and row.value == "1")
    except Exception:
        value = False
    _maintenance_cache_set(value)
    return value


async def _maintenance_on() -> bool:
    """Phase 354: middleware read of the flag — cache hit is free;
    a stale cache refreshes in a worker thread (single-flight:
    one claimer refreshes, concurrent requests poll the cache
    briefly instead of each querying), so the sync query never
    blocks the event loop."""
    global _maint_refreshing
    if time.monotonic() - _maint_cache["at"] < _MAINT_CACHE_TTL:
        return _maint_cache["value"]
    with _maint_claim_lock:
        claim = not _maint_refreshing
        if claim:
            _maint_refreshing = True
    if not claim:
        for _ in range(200):
            await asyncio.sleep(0.01)
            if time.monotonic() - _maint_cache["at"] \
                    < _MAINT_CACHE_TTL:
                return _maint_cache["value"]
        return _maint_cache["value"]
    try:
        return await asyncio.to_thread(_maintenance_on_db)
    finally:
        with _maint_claim_lock:
            _maint_refreshing = False


@app.middleware("http")
async def security_middleware(request, call_next):
    # Emergency maintenance mode (§14): the API pauses with 503 while
    # the shell and /health stay up, so the platform can be frozen
    # during an incident without stopping the service.
    # Phase 119: the env flag still wins, but the owner can also flip
    # maintenance from the Control Panel (the app_settings row
    # "maintenance"). /admin/maintenance itself stays reachable so
    # the panel can always switch the site back on.
    # Phase 354: exempt paths skip the flag entirely (zero DB work
    # for /health and the shell); everyone else reads the cache.
    if request.url.path != "/health" \
            and request.url.path != "/admin/maintenance" \
            and not request.url.path.startswith("/webapp") \
            and (settings.MAINTENANCE_MODE == "1"
                 or await _maintenance_on()):
        return JSONResponse(
            status_code=503,
            content={"detail": "Nexora Social is briefly down for "
                               "maintenance — please try again soon"})
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = _CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = \
        "camera=(), microphone=(self), geolocation=(self)"
    response.headers["Strict-Transport-Security"] = \
        "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(Exception)
async def unhandled_error(request, exc):
    """§3 secure error handling: clients get a generic message, the
    detail stays in the server log. (HTTPException keeps its own,
    more specific handler and never lands here.)"""
    sec_log.exception("unhandled error on %s %s",
                      request.method, request.url.path)
    # Phase 354: sync DB write off the event loop (awaited, so the
    # row still lands before the response).
    await asyncio.to_thread(
        log_security_event, None, "server_error", None, None,
        f"{request.method} {request.url.path} "
        f"({type(exc).__name__})")
    # Phase 330: admin paths name the exception type so the
    # owner sees a specific reason, not only the generic line.
    _what = (" (" + type(exc).__name__ + ")"
             if request.url.path.startswith("/admin/") else "")
    return JSONResponse(status_code=500,
                        content={"detail": "Something went wrong"
                                           + _what
                                           + " — please try again"})


def _client_ip(request) -> str:
    # Phase 164 (H2): Render appends the real client IP as the LAST
    # X-Forwarded-For entry — the first entry is client-chosen and
    # spoofable, so trusting it let anyone dodge the per-IP /auth
    # budget by rotating fake values.
    # Phase 181 (audit M11): the audit proposed the FIRST public
    # IP (standard XFF semantics), but the in-repo rule is
    # last-hop (SECURITY.md, test_phase164) and the first entry
    # is attacker-controlled whenever the edge does not strip
    # client-sent XFF — Render sits behind Cloudflare, which
    # appends without stripping — so flipping to first-public
    # would reopen the exact /auth-budget bypass H2 closed. The
    # rule stays last-hop and geoip.py is aligned to it instead.
    # Residual: members behind one Cloudflare edge share one
    # auth_ip bucket key; the correct fix needs trusted-proxy
    # ranges, not a naive flip.
    fwd = request.headers.get("x-forwarded-for") or ""
    if fwd:
        return fwd.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def _enforce_rate(bucket: str, key: str):
    """Raise 429 when the (owner-adjustable) budget for an action is
    exhausted — security §3/§6 rate limiting."""
    limit, window = RATE_LIMITS[bucket]
    if not ratelimit.hit(bucket, key, limit, window):
        sec_log.warning("rate limit hit: %s key=%s", bucket, key)
        actor = None
        if key.startswith("u") and key[1:].isdigit():
            actor = int(key[1:])
        log_security_event(None, "rate_limit", actor_id=actor,
                           detail=f"bucket {bucket} key {key}")
        raise HTTPException(
            429, "Too many requests — please slow down a little",
            headers={"Retry-After": str(min(window, 300))})


def _audit(db, admin, action, target_id=None, detail=""):
    """Append one admin-action record (§10/§13). The row rides the
    caller's transaction, so it commits or rolls back with the action
    itself — an action that failed leaves no false record."""
    db.add(models.AdminAuditLog(
        admin_id=admin.telegram_id, action=action,
        target_id=target_id, detail=(detail or "")[:512]))
    sec_log.info("admin action: %s by %s target=%s",
                 action, admin.telegram_id, target_id)


_SECURITY_KINDS = ("screen_reject", "rate_limit", "auth_reject",
                   "admin_denied", "server_error", "account_delete",
                   "upload_fail")
_SECURITY_EVENT_MAX = 1000


def _log_security_event_write(s, kind, actor_id, target_id, detail):
    """One security-event row + the 1000-row prune, on an already
    open session. Split out of log_security_event so the own-session
    path can run under the system RLS identity (Phase 186)."""
    s.add(models.SecurityEvent(
        kind=kind, actor_id=actor_id, target_id=target_id,
        detail=(detail or "")[:512]))
    s.flush()
    n = s.query(models.SecurityEvent).count()
    if n > _SECURITY_EVENT_MAX:
        old = s.query(models.SecurityEvent) \
            .order_by(models.SecurityEvent.id.asc()) \
            .limit(n - _SECURITY_EVENT_MAX).all()
        for row in old:
            s.delete(row)
    s.commit()


def log_security_event(db, kind, actor_id=None, target_id=None,
                       detail=""):
    """Phase 128: persist one security event. The write rides its
    OWN session when no db is passed — and commits at once even
    when one is: most call sites raise right after logging, which
    would roll a caller-bound row back, and the middleware has no
    db at all. A failure to log must never break the request, so
    every error is swallowed. Details are one-line summaries only
    — never a traceback."""
    try:
        if db is None:
            # Phase 186 (RLS H4): the own session runs as the
            # system identity — it must never fail closed on a
            # table the policies later cover, and it must never
            # impersonate a member.
            with system_session() as s:
                _log_security_event_write(s, kind, actor_id,
                                          target_id, detail)
        else:
            _log_security_event_write(db, kind, actor_id,
                                      target_id, detail)
    except Exception:
        pass


def _check_revoked(user, init_data: str):
    """Phase 28 (H5): reject initData issued before the member's
    revocation moment. Reopening the app issues fresh initData, so
    the member recovers instantly while leaked strings stay dead."""
    if user.auth_revoked_at is None:
        return
    auth_date = init_data_auth_date(init_data)
    # auth_revoked_at is stored naive-UTC (datetime.utcnow); read it
    # back as UTC for the epoch comparison.
    from datetime import timezone as _tz
    revoked_ts = int(user.auth_revoked_at.replace(
        tzinfo=_tz.utc).timestamp())
    if auth_date is not None and auth_date < revoked_ts:
        raise HTTPException(
            401, "This login was revoked — please reopen the app")


def _media_token(user_id: int) -> str:
    """Phase 164 (P1): user-bound signed capability for /media URLs
    (HMAC over user id + issue time + expiry, 1 hour), so the token
    alone never opens another member's media. <img> and <video> tags
    cannot send the X-Init-Data header, so the capability rides in
    the URL; the app fetches a fresh one at every open via /auth and
    refreshes it while open (see refreshMediaToken). The issue time
    lets the handler honour session revocation."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    iat = int(time.time())
    exp = iat + 3600
    sig = _hm.new(settings.BOT_TOKEN.encode(),
                  f"nexora-media:{user_id}:{iat}:{exp}".encode(),
                  _hl.sha256).hexdigest()
    raw = f"{user_id}.{iat}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def _profile_link(telegram_id: int) -> str:
    """Phase 114: the deep link a member's QR code carries — the bot
    deep link, mirroring the referral link (?start=ref_<id>)."""
    return (f"https://t.me/{settings.BOT_USERNAME}"
            f"?start=profile_{telegram_id}")


def _qr_token(user_id: int) -> str:
    """Phase 114: user-bound signed capability for /me/qr — same
    shape as _media_token (HMAC over user id + expiry, 7 days), so
    the QR image URL carries its own auth and <img> tags work."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    exp = int(time.time()) + 7 * 86400
    sig = _hm.new(settings.BOT_TOKEN.encode(),
                  f"nexora-qr:{user_id}:{exp}".encode(),
                  _hl.sha256).hexdigest()
    raw = f"{user_id}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def _qr_token_ok(token: str):
    """Phase 114: verify a QR token; returns the user id, or None."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    if not token or not settings.BOT_TOKEN:
        return None
    try:
        decoded = base64.urlsafe_b64decode(
            token.encode()).decode()
        user_s, exp_s, sig = decoded.split(".", 2)
        user_id, exp = int(user_s), int(exp_s)
    except Exception:
        return None
    if exp < int(time.time()):
        return None
    expected = _hm.new(settings.BOT_TOKEN.encode(),
                       f"nexora-qr:{user_id}:{exp}".encode(),
                       _hl.sha256).hexdigest()
    if not _hm.compare_digest(expected, sig):
        return None
    return user_id


# Phase 368 (FQR368): Funny QR — owner reference stamp style: postage
# stamp frame with perforated edge, rounded finder squares, dotted
# modules over a funny animal face, "scan me" at the bottom. Each
# member deterministically gets a different animal from their id.
# Dots are sized (0.42 cell radius, EC level H) to scan reliably —
# the reference's tiny dots do not decode (tested Dec 29).
_FQR368_ANIMALS = ("cat", "frog", "panda", "dog",
                   "rabbit", "bear", "owl", "penguin")


def _fqr368_animal(link: str) -> str:
    import re as _re
    m = _re.search(r"profile_(\d+)", link or "")
    uid = int(m.group(1)) if m else sum((link or "").encode())
    return _FQR368_ANIMALS[uid % len(_FQR368_ANIMALS)]


def _fqr368_face(draw, kind, box):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0

    def ell(a, b, c, d, fill):
        draw.ellipse((x0 + a * w, y0 + b * h, x0 + c * w, y0 + d * h),
                     fill=fill)

    def poly(pts, fill):
        draw.polygon([(x0 + a * w, y0 + b * h) for a, b in pts], fill=fill)

    def sunglasses():
        ell(0.16, 0.40, 0.47, 0.58, (150, 150, 155))
        ell(0.53, 0.40, 0.84, 0.58, (150, 150, 155))
        draw.rectangle((x0 + 0.45 * w, y0 + 0.46 * h,
                        x0 + 0.55 * w, y0 + 0.50 * h), fill=(150, 150, 155))

    def nose_mouth():
        poly([(0.465, 0.63), (0.535, 0.63), (0.5, 0.675)],
             (245, 160, 175))
        lw = max(3, int(w * 0.008))
        draw.arc((x0 + 0.42 * w, y0 + 0.63 * h, x0 + 0.50 * w,
                  y0 + 0.73 * h), 20, 140, fill=(190, 150, 150), width=lw)
        draw.arc((x0 + 0.50 * w, y0 + 0.63 * h, x0 + 0.58 * w,
                  y0 + 0.73 * h), 40, 160, fill=(190, 150, 150), width=lw)

    if kind == "cat":
        poly([(0.18, 0.30), (0.22, 0.08), (0.40, 0.20)], (244, 178, 128))
        poly([(0.82, 0.30), (0.78, 0.08), (0.60, 0.20)], (244, 178, 128))
        ell(0.14, 0.16, 0.86, 0.88, (250, 226, 196))
        ell(0.14, 0.16, 0.86, 0.42, (244, 178, 128))
        sunglasses(); nose_mouth()
    elif kind == "frog":
        ell(0.20, 0.10, 0.42, 0.34, (165, 220, 175))
        ell(0.58, 0.10, 0.80, 0.34, (165, 220, 175))
        ell(0.24, 0.14, 0.38, 0.30, (255, 255, 255))
        ell(0.62, 0.14, 0.76, 0.30, (255, 255, 255))
        ell(0.285, 0.185, 0.335, 0.255, (150, 150, 150))
        ell(0.665, 0.185, 0.715, 0.255, (150, 150, 150))
        ell(0.12, 0.24, 0.88, 0.92, (165, 220, 175))
        draw.arc((x0 + 0.30 * w, y0 + 0.55 * h, x0 + 0.70 * w,
                  y0 + 0.85 * h), 25, 155, fill=(120, 175, 135),
                 width=max(4, int(w * 0.012)))
        ell(0.16, 0.58, 0.30, 0.68, (250, 195, 195))
        ell(0.70, 0.58, 0.84, 0.68, (250, 195, 195))
    elif kind == "panda":
        ell(0.10, 0.08, 0.36, 0.34, (175, 178, 190))
        ell(0.64, 0.08, 0.90, 0.34, (175, 178, 190))
        ell(0.14, 0.16, 0.86, 0.90, (248, 248, 248))
        sunglasses(); nose_mouth()
    elif kind == "dog":
        ell(0.08, 0.22, 0.30, 0.72, (205, 160, 115))
        ell(0.70, 0.22, 0.92, 0.72, (205, 160, 115))
        ell(0.16, 0.14, 0.84, 0.90, (246, 220, 185))
        ell(0.30, 0.58, 0.70, 0.86, (255, 246, 230))
        sunglasses()
        ell(0.44, 0.62, 0.56, 0.71, (150, 130, 130))
    elif kind == "rabbit":
        ell(0.24, 0.02, 0.40, 0.40, (240, 225, 235))
        ell(0.60, 0.02, 0.76, 0.40, (240, 225, 235))
        ell(0.285, 0.07, 0.355, 0.34, (250, 190, 205))
        ell(0.645, 0.07, 0.715, 0.34, (250, 190, 205))
        ell(0.16, 0.30, 0.84, 0.94, (250, 244, 246))
        sunglasses(); nose_mouth()
    elif kind == "bear":
        ell(0.12, 0.10, 0.36, 0.34, (215, 180, 140))
        ell(0.64, 0.10, 0.88, 0.34, (215, 180, 140))
        ell(0.15, 0.16, 0.85, 0.90, (232, 203, 165))
        ell(0.32, 0.58, 0.68, 0.86, (250, 235, 210))
        sunglasses()
        ell(0.44, 0.62, 0.56, 0.71, (160, 135, 115))
    elif kind == "owl":
        ell(0.16, 0.10, 0.84, 0.92, (205, 195, 235))
        ell(0.24, 0.28, 0.47, 0.52, (255, 255, 255))
        ell(0.53, 0.28, 0.76, 0.52, (255, 255, 255))
        ell(0.315, 0.36, 0.395, 0.45, (150, 145, 160))
        ell(0.605, 0.36, 0.685, 0.45, (150, 145, 160))
        poly([(0.45, 0.52), (0.55, 0.52), (0.5, 0.62)], (250, 195, 120))
        ell(0.28, 0.62, 0.72, 0.90, (228, 220, 248))
    else:  # penguin
        ell(0.18, 0.08, 0.82, 0.94, (175, 195, 220))
        ell(0.26, 0.30, 0.74, 0.92, (250, 250, 250))
        sunglasses()
        poly([(0.44, 0.58), (0.56, 0.58), (0.5, 0.66)], (250, 195, 120))


def _fqr368_square(link: str, size: int = 620):
    """Square funny QR: pastel face behind dotted modules, rounded
    finder squares, EC level H. Returns a PIL RGB image."""
    import qrcode
    from PIL import Image, ImageDraw
    qr = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_H, border=0)
    qr.add_data(link)
    qr.make(fit=True)
    m = qr.modules
    n = len(m)
    img = Image.new("RGB", (size, size), "white")
    draw = ImageDraw.Draw(img)
    pad = size * 0.045
    cell = (size - 2 * pad) / n
    _fqr368_face(draw, _fqr368_animal(link),
                 (pad + cell * 2, pad + cell, size - pad - cell * 2,
                  size - pad - cell))

    def _in_finder(r, c):
        return ((r < 8 and c < 8) or (r < 8 and c >= n - 8)
                or (r >= n - 8 and c < 8))

    for r in range(n):
        for c in range(n):
            if m[r][c] and not _in_finder(r, c):
                cx = pad + (c + 0.5) * cell
                cy = pad + (r + 0.5) * cell
                rad = cell * 0.42
                draw.ellipse((cx - rad, cy - rad, cx + rad, cy + rad),
                             fill=(15, 15, 15))
    for (fr, fc) in ((0, 0), (0, n - 7), (n - 7, 0)):
        x0 = pad + fc * cell
        y0 = pad + fr * cell
        s = 7 * cell
        draw.rounded_rectangle((x0, y0, x0 + s, y0 + s),
                               radius=cell * 1.6, fill=(15, 15, 15))
        draw.rounded_rectangle((x0 + cell, y0 + cell, x0 + s - cell,
                                y0 + s - cell), radius=cell * 1.1,
                               fill="white")
        draw.rounded_rectangle((x0 + 2 * cell, y0 + 2 * cell,
                                x0 + s - 2 * cell, y0 + s - 2 * cell),
                               radius=cell * 0.8, fill=(15, 15, 15))
    return img


def _build_profile_qr_png(link: str) -> bytes:
    """Phase 368: the Funny QR stamp — perforated postage-stamp frame,
    dotted QR over the member's funny animal, "scan me" bottom-left.
    Same link, same token auth; only the look changed."""
    import io as _io
    from PIL import Image, ImageDraw, ImageFont
    W, H = 760, 980
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((14, 14, W - 14, H - 14), radius=18,
                           fill=(255, 255, 255, 255))
    r, step = 13, 38
    for x in range(step, W, step):
        draw.ellipse((x - r, -r + 4, x + r, r + 4), fill=(0, 0, 0, 0))
        draw.ellipse((x - r, H - r - 4, x + r, H + r - 4),
                     fill=(0, 0, 0, 0))
    for y in range(step, H, step):
        draw.ellipse((-r + 4, y - r, r + 4, y + r), fill=(0, 0, 0, 0))
        draw.ellipse((W - r - 4, y - r, W + r - 4, y + r),
                     fill=(0, 0, 0, 0))
    draw.rounded_rectangle((44, 44, W - 44, H - 44), radius=14,
                           outline=(20, 20, 20, 255), width=3)
    img.paste(_fqr368_square(link, 620), (70, 66))
    font = None
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            font = ImageFont.truetype(path, 40)
            break
        except Exception:
            continue
    if font is None:
        font = ImageFont.load_default()
    draw = ImageDraw.Draw(img)
    draw.text((74, H - 118), "scan me", fill=(15, 15, 15, 255), font=font)
    buf = _io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _build_profile_card_png(user, link, followers, following, posts):
    """Phase 284: the full profile card as one shareable PNG — avatar +
    display name + verified tick + @username, three stat pills with
    the caller's REAL counts, the branded QR, "Scan to open my
    profile", NEXORA SOCIAL. Same fonts as _build_profile_qr_png
    (DejaVu Bold first). The avatar comes from Telegram via
    moderation.fetch_file_bytes; a missing photo falls back to an
    initials tile, never a broken image."""
    import io as _io
    import qrcode
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1080, 1500
    CREAM = (251, 243, 223)
    INK = (58, 46, 51)
    MUTED = (120, 105, 95)
    PILL = (169, 207, 245)
    TICK = (66, 135, 245)
    canvas = Image.new("RGB", (W, H), CREAM)
    draw = ImageDraw.Draw(canvas)

    def _font(size, bold=True):
        names = (("DejaVuSans-Bold.ttf", "DejaVuSans.ttf") if bold
                 else ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"))
        for name in names:
            try:
                return ImageFont.truetype(
                    "/usr/share/fonts/truetype/dejavu/" + name, size)
            except Exception:
                continue
        return ImageFont.load_default()

    def _fit(text, size, bold, max_w):
        f = _font(size, bold)
        while size > 20 and draw.textlength(text, font=f) > max_w:
            size -= 2
            f = _font(size, bold)
        return f

    # --- profile card. ---
    draw.rounded_rectangle((60, 50, 1020, 480), radius=48, fill="white")
    av = None
    if getattr(user, "photo_file_id", None):
        try:
            raw = moderation.fetch_file_bytes(user.photo_file_id)
            if raw:
                av = Image.open(_io.BytesIO(raw)).convert("RGB")
        except Exception:
            av = None
    if av is not None:
        side = min(av.size)
        av = av.crop(((av.size[0] - side) // 2, (av.size[1] - side) // 2,
                      (av.size[0] + side) // 2, (av.size[1] + side) // 2))
        av = av.resize((180, 180))
        mask = Image.new("L", (180, 180), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 180, 180), fill=255)
        canvas.paste(av, (110, 120), mask)
    else:
        draw.ellipse((110, 120, 290, 300), fill=PILL)
        parts = (user.first_name or "?").strip().split()
        initials = (parts[0][0] if parts else "?") + (
            parts[-1][0] if len(parts) > 1 else "")
        f = _font(72)
        draw.text((200, 210), initials, fill="white", font=f, anchor="mm")
    name = user.first_name or "Member"
    name_f = _fit(name, 64, True, 560)
    draw.text((330, 165), name, fill=INK, font=name_f)
    if _verified(user):
        nx = 330 + draw.textlength(name, font=name_f) + 44
        draw.ellipse((nx - 26, 165, nx + 26, 217), fill=TICK)
        draw.line((nx - 12, 191, nx - 2, 201, nx + 13, 179),
                  fill="white", width=6, joint="curve")
    handle = ("@" + user.username) if getattr(user, "username", None) else ""
    if handle:
        draw.text((330, 245), handle, fill=MUTED, font=_font(44, False))
    # --- stat pills. ---
    for i, (num, label) in enumerate(
            ((followers, "Followers"), (posts, "Posts"),
             (following, "Following"))):
        x0 = 60 + i * 330
        draw.rounded_rectangle((x0, 520, x0 + 300, 690), radius=40,
                               fill=PILL)
        nf = _fit(str(num), 58, True, 260)
        draw.text((x0 + 150, 575), str(num), fill=INK, font=nf,
                  anchor="mm")
        draw.text((x0 + 150, 640), label, fill=INK, font=_font(34, False),
                  anchor="mm")
    # --- QR card. ---
    draw.rounded_rectangle((60, 730, 1020, 1350), radius=48, fill="white")
    # Phase 368: the card carries the same Funny QR square.
    qimg = _fqr368_square(link, 460)
    qw = qimg.size[0]
    canvas.paste(qimg, ((W - qw) // 2, 750))
    draw.text((W // 2, 1265), "Scan to open my profile", fill=INK,
              font=_font(40, False), anchor="mm")
    draw.text((W // 2, 1425), "NEXORA SOCIAL", fill=INK,
              font=_font(44, True), anchor="mm")
    buf = _io.BytesIO()
    canvas.save(buf, format="PNG")
    return buf.getvalue()


def _media_token_ok(token: str):
    """Phase 164 (P1): verify a media token; returns (user_id,
    issued_at) or None. Mirrors _qr_token_ok (Phase 114)."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    if not token or not settings.BOT_TOKEN:
        return None
    try:
        decoded = base64.urlsafe_b64decode(
            token.encode()).decode()
        user_s, iat_s, exp_s, sig = decoded.split(".", 3)
        user_id, iat, exp = int(user_s), int(iat_s), int(exp_s)
    except Exception:
        return None
    if exp < int(time.time()):
        return None
    expected = _hm.new(settings.BOT_TOKEN.encode(),
                       f"nexora-media:{user_id}:{iat}:{exp}".encode(),
                       _hl.sha256).hexdigest()
    if not _hm.compare_digest(expected, sig):
        return None
    return user_id, iat


def _pin_hash(pin: str) -> str:
    """Phase 357: Argon2id hash of a 4-digit PIN (memory-hard,
    per-user random salt). Legacy pbkdf2 hashes still verify in
    _pin_check and are upgraded on next PIN change. The
    plaintext PIN is never stored, logged or returned."""
    from argon2 import PasswordHasher as _PH
    return _PH().hash(pin)


def _pin_check(pin: str, stored: str) -> bool:
    """Phase 210: verify a PIN against a _pin_hash value."""
    import hashlib as _hl
    import hmac as _hm
    if (stored or "").startswith("$argon2id$"):
        try:
            from argon2 import PasswordHasher as _PH
            return _PH().verify(stored, pin)
        except Exception:
            return False
    try:
        _alg, iters, salt, hexed = stored.split("$")
        dk = _hl.pbkdf2_hmac("sha256", pin.encode(), salt.encode(),
                             int(iters))
        return _hm.compare_digest(dk.hex(), hexed)
    except Exception:
        return False


def _pin_token(user_id: int, pin_hash: str) -> str:
    """Phase 210: session token proving the PIN was entered —
    same shape as _qr_token (HMAC over user id + expiry, 7 days).
    Phase 229 (audit #12a): the HMAC also covers the CURRENT
    pin_hash, so changing the PIN revokes every outstanding
    token at once. It rides in sessionStorage, so a fresh app
    open (a new WebView) starts without it and the PIN card
    shows again."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    exp = int(time.time()) + 7 * 86400
    sig = _hm.new(settings.BOT_TOKEN.encode(),
                  f"nexora-pin:{user_id}:{exp}:{pin_hash}".encode(),
                  _hl.sha256).hexdigest()
    raw = f"{user_id}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode()


def _pin_token_ok(token: str, pin_hash: str):
    """Phase 210: verify a PIN token; returns the user id, or None.
    Phase 229 (audit #12a): verified against the CURRENT
    pin_hash — a token minted under an old PIN fails."""
    import base64
    import hashlib as _hl
    import hmac as _hm
    if not token or not settings.BOT_TOKEN:
        return None
    try:
        decoded = base64.urlsafe_b64decode(
            token.encode()).decode()
        user_s, exp_s, sig = decoded.split(".", 2)
        user_id, exp = int(user_s), int(exp_s)
    except Exception:
        return None
    if exp < int(time.time()):
        return None
    expected = _hm.new(settings.BOT_TOKEN.encode(),
                       f"nexora-pin:{user_id}:{exp}:{pin_hash}".encode(),
                       _hl.sha256).hexdigest()
    if not _hm.compare_digest(expected, sig):
        return None
    return user_id


def _require_user_fresh(x_init_data: str):
    """Phase 210: forgot-PIN needs a fresh Telegram identity —
    same 5-minute step-up as the admin endpoints, but with a
    member-facing message (the admin wording would confuse)."""
    auth_date = init_data_auth_date(x_init_data)
    if auth_date is None or int(time.time()) - auth_date > ADMIN_STEP_UP_SECONDS:
        raise HTTPException(
            401, "Your Telegram session is older than 5 minutes — "
                 "please close and reopen the app, then try again")


def _story_in_visible_highlight(db, viewer_id, story_id):
    """Phase 172: True when the story sits in a highlight whose
    owner the viewer may see (private-account + block rules apply;
    the story author IS the highlight owner, and the block check
    already ran in the caller). Phase 179 (audit M2): a muted
    highlight owner stays hidden too — muted members' stories
    disappear from the muter's views (PRD Phase 174)."""
    rows = db.query(models.HighlightStory).filter_by(
        story_id=story_id).all()
    for row in rows:
        h = db.get(models.StoryHighlight, row.highlight_id)
        if (h is not None
                and not _muted_by(db, viewer_id, h.user_id)
                and _can_see_posts(db, viewer_id, h.user_id)):
            return True
    return False


def _media_visible(db, viewer_id: int, file_id: str) -> bool:
    """Phase 164 (P1): may viewer_id see this Telegram file_id?
    The file's owner is resolved from the tables that hold it, and
    the same visibility rules the feed uses apply — private-account
    + block rules for posts/profiles, participants-only for DM
    photos, live-only for stories. Phase 179 (audit M1): mute
    joins them — a muted author's media never loads for the
    muter (the muted author's own view of their own media still
    passes: mute is one-directional). Unknown file_ids fail
    closed (404): a token alone never opens a file."""
    if not file_id:
        return False
    # Phase 199 (fixup): a portfolio cover or work-sample
    # image is visible exactly when the portfolio itself is —
    # enabled, and the viewer may see the owner's profile
    # (block either way, muted, private non-followed all hide
    # it). An explicit publication wins over the private-source
    # rules below: a DM photo, draft, scheduled post or expired
    # story the owner chose to display is public while the
    # portfolio is on. A disabled portfolio falls through, so
    # the same file still loads where it otherwise lives
    # (e.g. its post).
    pf = db.query(models.Portfolio).filter_by(
        cover_file_id=file_id).first()
    if pf is None:
        it = db.query(models.PortfolioItem).filter_by(
            image_file_id=file_id).first()
        if it is not None:
            pf = db.get(models.Portfolio, it.portfolio_id)
    if pf is not None and pf.enabled:
        # Grant only — never deny here. A viewer who may see the
        # portfolio may load the cover / sample image; anyone
        # else falls through to the file's own source below (a DM
        # participant still loads a DM photo in the thread, and a
        # blocked/muted viewer still hits the post branch's own
        # block/mute check there).
        if not (_blocked_by(db, pf.user_id, viewer_id) or _blocked_by(
                db, viewer_id, pf.user_id)) \
                and (pf.user_id == viewer_id
                     or not _muted_by(db, viewer_id, pf.user_id)) \
                and _can_see_posts(db, viewer_id, pf.user_id):
            return True
    post = db.query(models.Post).filter(
        (models.Post.media_file_id == file_id)
        | (models.Post.thumb_file_id == file_id),
        models.Post.is_deleted == False).first()  # noqa: E712
    if post is not None:
        if _blocked_by(db, post.user_id, viewer_id) or _blocked_by(
                db, viewer_id, post.user_id):
            return False
        # Phase 179 (audit M1): muted author's media is hidden.
        if (post.user_id != viewer_id
                and _muted_by(db, viewer_id, post.user_id)):
            return False
        return _can_see_posts(db, viewer_id, post.user_id)
    pm = db.query(models.PostMedia).filter_by(file_id=file_id).first()
    if pm is not None:
        post = db.get(models.Post, pm.post_id)
        if post is not None and not post.is_deleted:
            if _blocked_by(db, post.user_id, viewer_id) or _blocked_by(
                    db, viewer_id, post.user_id):
                return False
            # Phase 179 (audit M1): muted author's album media
            # is hidden too (own media still passes).
            if (post.user_id != viewer_id
                    and _muted_by(db, viewer_id, post.user_id)):
                return False
            return _can_see_posts(db, viewer_id, post.user_id)
    story = db.query(models.Story).filter_by(
        media_file_id=file_id).first()
    if story is not None and getattr(story, "collab_id", None):
        # Phase 365: collab item media — visible exactly when the
        # collab is (member/invited, or owner's audience), never
        # across a block/mute with owner or contributor, and only
        # while the collab is live (highlight rule after expiry).
        collab = db.get(models.CollabStory, story.collab_id)
        if collab is None:
            return False
        for other in (collab.owner_id, story.user_id):
            if _blocked_by(db, other, viewer_id) or _blocked_by(
                    db, viewer_id, other):
                return False
            if other != viewer_id and _muted_by(db, viewer_id, other):
                return False
        if collab.created_at is not None and (
                datetime.utcnow() - collab.created_at
                ).total_seconds() > 86400:
            return _story_in_visible_highlight(db, viewer_id, story.id)
        member = db.query(models.CollabMember).filter_by(
            collab_id=collab.id, user_id=viewer_id).first()
        if member is not None and member.status in ("invited", "joined"):
            return True
        if not _can_see_posts(db, viewer_id, collab.owner_id):
            return False
        return _can_see_posts(db, viewer_id, story.user_id)
    if story is not None:
        if _blocked_by(db, story.user_id, viewer_id) or _blocked_by(
                db, viewer_id, story.user_id):
            return False
        # Phase 179 (audit M1): a muted author's story media is
        # hidden too (own stories still pass).
        if (story.user_id != viewer_id
                and _muted_by(db, viewer_id, story.user_id)):
            return False
        if story.created_at is not None and (
                datetime.utcnow() - story.created_at).total_seconds() > 86400:
            # Phase 172: an expired story stays viewable only inside
            # a highlight the viewer may see — nowhere else.
            return _story_in_visible_highlight(db, viewer_id, story.id)
        return _can_see_posts(db, viewer_id, story.user_id)
    msg = db.query(models.Message).filter_by(
        media_file_id=file_id).first()
    if msg is not None:
        return viewer_id in (msg.sender_id, msg.recipient_id)
    design = db.query(models.Design).filter_by(
        image_file_id=file_id).first()
    if design is not None:
        return True  # designs are the public official gallery
    # Phase 323/331: notice-banner images are public on Feed.
    # 323 granted only legacy nb_img (banner 1); banners 2-5
    # live only in nb_banners JSON, so /media 404d them and
    # carousel slides 2-5 were blank. Grant every banner.
    if any(b["image"] == file_id for b in _nb_banners(db)):
        return True
    owner = db.query(models.User).filter(
        (models.User.photo_file_id == file_id)
        | (models.User.cover_file_id == file_id)).first()
    if owner is not None:
        if _blocked_by(db, owner.telegram_id, viewer_id) or _blocked_by(
                db, viewer_id, owner.telegram_id):
            return False
        # Phase 179 (audit M1): a muted member's profile photo /
        # cover is hidden too (own photo still passes).
        if (owner.telegram_id != viewer_id
                and _muted_by(db, viewer_id, owner.telegram_id)):
            return False
        return _can_see_posts(db, viewer_id, owner.telegram_id)
    draft = db.query(models.Draft).filter_by(
        media_file_id=file_id).first()
    if draft is not None:
        return draft.user_id == viewer_id
    sched = db.query(models.ScheduledPost).filter_by(
        media_file_id=file_id).first()
    if sched is not None:
        return sched.user_id == viewer_id
    return False


def _like_pattern(q: str) -> str:
    """Escape LIKE wildcards in user search text (M3) — pair with
    .ilike(pattern, escape="\\\\") at the call site."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%") \
        .replace("_", "\\_") + "%"
WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"

_bot_app = None


@app.on_event("startup")
async def _startup():
    global _bot_app, _sweeper_task, _auto_backup_task
    if settings.BOT_TOKEN:
        from .bot import build_bot_app, start_bot
        _bot_app = build_bot_app()
        await start_bot(_bot_app)

    import threading as _th371
    _th371.Thread(target=_warm_gz_cache371, daemon=True).start()
    _sweeper_task = asyncio.create_task(_scheduled_posts_loop())
    _auto_backup_task = asyncio.create_task(_auto_backup_loop())
    asyncio.create_task(_queue_loop397())
    # Phase 183 (audit M18): screening must never be silently
    # off — with no Gemini key, classify_image returns "clean"
    # for everything and both DM paths pass media unscreened.
    if not moderation.active():
        sec_log.warning(
            "GEMINI_API_KEY is NOT set — media screening is OFF "
            "and Nexa runs on the fallback brain; set the key "
            "to turn screening on")


@app.on_event("shutdown")
async def _shutdown():
    global _sweeper_task, _auto_backup_task
    if _sweeper_task is not None:
        _sweeper_task.cancel()
        try:
            await _sweeper_task
        except asyncio.CancelledError:
            pass
        _sweeper_task = None
    if _auto_backup_task is not None:
        _auto_backup_task.cancel()
        try:
            await _auto_backup_task
        except asyncio.CancelledError:
            pass
        _auto_backup_task = None
    if _bot_app:
        try:
            await _bot_app.updater.stop()
            await _bot_app.stop()
            await _bot_app.shutdown()
        except RuntimeError:
            pass  # updater was not running (e.g. startup had failed)


class AuthIn(BaseModel):
    initData: str = Field(max_length=16384)
    # Phase 210: the session PIN token from POST /me/pin/unlock
    # (empty on a fresh open — the PIN card then shows).
    pinToken: str = ""



_THEME_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")


def _theme_picks(user):
    """Phase 96: the member's own Theme Colours picks, or all-null.
    Stored per account (users.theme JSON) so one member's theme can
    never change another member's app."""
    picks = {"bg": None, "card": None, "accent": None}
    raw = getattr(user, "theme", None)
    if raw:
        try:
            saved = json.loads(raw)
            if isinstance(saved, dict):
                for zone in picks:
                    v = saved.get(zone)
                    if isinstance(v, str) and _THEME_ID_RE.match(v):
                        picks[zone] = v
        except Exception:
            pass
    return picks


class ThemeIn(BaseModel):
    picks: dict = Field(default_factory=dict)


def _actas373_token(admin_id, target_id):
    """Phase 373: short-lived signed act-as session for a REAL
    member, minted only by the TOTP-gated admin start route."""
    import base64, hashlib as _hl, hmac as _hm
    exp = int(time.time()) + 1800
    sig = _hm.new(settings.BOT_TOKEN.encode(),
                  f"nexora-actas373:{admin_id}:{target_id}:{exp}".encode(),
                  _hl.sha256).hexdigest()
    raw = f"{admin_id}.{target_id}.{exp}.{sig}".encode()
    return base64.urlsafe_b64encode(raw).decode(), exp


def _actas373_ok(token, admin_id, target_id):
    import base64, hashlib as _hl, hmac as _hm
    if not token:
        return False
    try:
        a_s, t_s, exp_s, sig = base64.urlsafe_b64decode(
            token.encode()).decode().split(".", 3)
        a, t, exp = int(a_s), int(t_s), int(exp_s)
    except Exception:
        return False
    if a != admin_id or t != target_id or exp < int(time.time()):
        return False
    expected = _hm.new(settings.BOT_TOKEN.encode(),
                       f"nexora-actas373:{a}:{t}:{exp}".encode(),
                       _hl.sha256).hexdigest()
    return _hm.compare_digest(expected, sig)


def _resolve_act_as(db, real_user, x_act_as, mutating=False,
                    x_act_as_token=""):
    """Phase 20/373: managed/official as before; a REAL member only
    with a server-minted, expiring act-as session token from the
    TOTP-gated Admin Dashboard start route (audit-logged there and
    on every mutating call). No silent impersonation: the client
    banner labels the session and offers one-tap exit."""
    if not x_act_as:
        return real_user
    if real_user.telegram_id not in settings.ADMIN_IDS:
        raise HTTPException(403, "Only the admin can act as another user")
    # Phase 312 (audit #4): acting as Official/managed is an admin
    # power — mutating requests under act-as need the same TOTP
    # verification as the Admin Panel. Reads stay open so a
    # persisted act-as session can never lock the owner out of
    # the app; he verifies in the Admin Panel, then posts.
    if mutating:
        _require_totp(real_user.telegram_id)
    try:
        target_id = int(x_act_as)
    except (TypeError, ValueError):
        raise HTTPException(400, "Bad act-as id")
    target = db.get(models.User, target_id)
    # Legal targets: admin-created managed accounts — and the official
    # system account, which is not a real member either; the owner
    # must be able to post and manage the platform's own page. A real
    # member's account can NEVER be resolved here.
    if target is None:
        raise HTTPException(403, "Act-as target not found")
    if not target.is_managed and target_id != OFFICIAL_ID:
        # Phase 373: real member — needs the signed session token
        # AND verified TOTP, reads included.
        _require_totp(real_user.telegram_id)
        if not _actas373_ok(x_act_as_token, real_user.telegram_id,
                            target_id):
            raise HTTPException(
                403, "Act-as session expired — start it again from "
                     "the Admin Dashboard")
    if target.is_banned:
        raise HTTPException(403, "Account suspended")
    return target


def current_user(request: Request = None,
                 x_init_data: str = Header(default=""),
                 x_act_as: str = Header(default=""),
                 x_act_as_token: str = Header(default=""),
                 x_pin_token: str = Header(default=""),
                 db: Session = Depends(get_db)):
    tg_user = validate_init_data(x_init_data, settings.BOT_TOKEN)
    if not tg_user:
        sec_log.warning("rejected initData on API request")
        log_security_event(db, "auth_reject", detail=
                           "Invalid initData on API request")
        raise HTTPException(401, "Invalid Telegram login")
    # Phase 186 (RLS H4): bind this request's session to the caller
    # BEFORE the first RLS-filtered query. The id comes from the
    # validated initData, so the binding cannot be spoofed; the
    # after_begin listener in app.db keeps it applied across the
    # commits this request makes, and apply_rls_context covers the
    # transaction get_or_create_user already opened.
    set_rls_context_for(int(tg_user["id"]))
    apply_rls_context(db)
    user, _ = get_or_create_user(db, tg_user)
    if user.is_banned:
        raise HTTPException(403, "Account suspended")
    _check_revoked(user, x_init_data)
    # Phase 19: "last seen" powers the admin dashboard's activity
    # figures. Written at most once a minute per member, so the extra
    # UPDATE stays negligible.
    now = datetime.utcnow()
    if user.last_seen_at is None or (now - user.last_seen_at).total_seconds() >= 60:
        user.last_seen_at = now
        db.commit()
    # Phase 312 (audit #3): the app PIN is enforced on the server
    # for every authenticated request, not only at /auth — a
    # direct API call with initData alone no longer bypasses it.
    # The PIN endpoints themselves stay reachable (unlock/status/
    # forgot self-guard with the PIN or fresh Telegram identity).
    _path = request.url.path if request is not None else ""
    if getattr(user, "pin_hash", None) \
            and not _path.startswith("/me/pin/"):
        if _pin_token_ok(x_pin_token, user.pin_hash) \
                != user.telegram_id:
            raise HTTPException(
                403, "PIN required — unlock the app first")
    real_id = user.telegram_id
    _mutating = request is not None and request.method in (
        "POST", "PUT", "PATCH", "DELETE")
    user = _resolve_act_as(db, user, x_act_as, mutating=_mutating,
                           x_act_as_token=x_act_as_token)
    if _mutating and user.telegram_id != real_id \
            and not user.is_managed and user.telegram_id != OFFICIAL_ID \
            and _path in ("/me/pin/set", "/me/pin/remove"):
        raise HTTPException(
            403, "PIN cannot be changed while acting as a member")
    if _mutating and user.telegram_id != real_id \
            and not user.is_managed and user.telegram_id != OFFICIAL_ID:
        # Phase 373: every write while acting as a real member is
        # audit-logged with the route (never the body).
        _audit(db, type("A", (), {"telegram_id": real_id})(),
               "act_as_write373", target_id=user.telegram_id,
               detail=f"{request.method} {_path}")
        db.commit()
    # Phase 186: act-as changes the effective identity — the RLS
    # context follows the RESOLVED user (an admin behind an act-as
    # session keeps no admin bypass while acting as a member;
    # admin endpoints re-check the resolved user too).
    set_rls_context_for(user.telegram_id)
    apply_rls_context(db)
    # Phase 32: remember the REAL caller on the resolved identity.
    # Managed accounts and the official account have no Telegram
    # chat of their own (chat 1 can never press Start), so uploads
    # and bot DMs must travel via the real caller's chat — see
    # _send_chat_id. Without act-as this is simply the member's id.
    user._real_id = real_id
    if user.last_seen_at is None or (now - user.last_seen_at).total_seconds() >= 60:
        user.last_seen_at = now
        db.commit()
    return user


def _page395(limit, offset, default, cap):
    """Pack A pagination: clamp limit/offset (peek has_more)."""
    try: limit = int(limit or default)
    except Exception: limit = default
    try: offset = int(offset or 0)
    except Exception: offset = 0
    return max(1, min(limit, cap)), max(0, offset)


@app.get("/")
def root():
    return RedirectResponse(url="/webapp/", status_code=302)


# Phase 352: /health drip-check throttle state (in-memory;
# a restart resets it, so the first /health after boot checks).
_DRIP_CHECK_INTERVAL = 3600.0
# -interval, not 0: monotonic() origin is boot, so 0 would
# throttle the first check on a freshly booted host.
_DRIP_LAST_CHECK = -_DRIP_CHECK_INTERVAL


@app.get("/health")
def health():
    # Phase 295: onboarding drip delivery piggybacks on the
    # keepalive health check — no external cron. Phase 352:
    # the DB-touching drip check runs at most once an hour
    # (Neon migration prep: keepalive pings must not wake the
    # DB every ~10 min); throttled pings do zero DB work.
    # Exactly-once is unchanged (conditional-UPDATE claim in
    # deliver_due_drips); the welcome DM path is immediate and
    # untouched. A drip failure must never take /health down.
    global _DRIP_LAST_CHECK
    _now = time.monotonic()
    if _now - _DRIP_LAST_CHECK >= _DRIP_CHECK_INTERVAL:
        _DRIP_LAST_CHECK = _now
        try:
            from .users import deliver_due_drips
            with system_session() as _db:
                deliver_due_drips(_db)
        except Exception:
            pass
    return {"ok": True, "app": settings.APP_NAME}


@app.post("/auth")
async def auth(body: AuthIn, request: Request,
               response: Response,
               x_act_as: str = Header(default=""),
               x_act_as_token: str = Header(default=""),
               db: Session = Depends(get_db)):
    _enforce_rate("auth_ip", f"ip:{_client_ip(request)}")
    tg_user = validate_init_data(body.initData, settings.BOT_TOKEN)
    if not tg_user:
        sec_log.warning("rejected initData at /auth from %s",
                        _client_ip(request))
        log_security_event(db, "auth_reject", detail=
                           "Invalid initData at /auth")
        raise HTTPException(401, "Invalid Telegram login")
    # Phase 186 (RLS H4): same binding as current_user — /auth
    # resolves its member itself, and the counts below read posts
    # (RLS-filtered), so the identity must be bound first.
    set_rls_context_for(int(tg_user["id"]))
    apply_rls_context(db)
    user, is_new = get_or_create_user(db, tg_user)
    _check_revoked(user, body.initData)
    user.last_seen_at = datetime.utcnow()
    db.commit()
    # Phase 210: app PIN lock — a set PIN gates the whole app at
    # the auth boundary: without a valid PIN token the response
    # carries no user data at all (no media token, no theme, no
    # counts), so the client can only show the PIN card. The
    # token is issued by POST /me/pin/unlock and lives in
    # sessionStorage, so a fresh app open always asks again. The
    # check runs on the real Telegram account, before act-as.
    if getattr(user, "pin_hash", None):
        if not body.pinToken or _pin_token_ok(body.pinToken, user.pin_hash) != user.telegram_id:
            return {"pin_required": True}
    # Phase 20: an admin acting as a managed user sees the app as that
    # member (the response below is then the managed member's).
    if x_act_as:
        user = _resolve_act_as(db, user, x_act_as,
                               x_act_as_token=x_act_as_token)
        is_new = False
        # Phase 186: act-as changes the effective identity (see
        # current_user) — re-bind to the resolved member.
        set_rls_context_for(user.telegram_id)
        apply_rls_context(db)
    # Phase 251 (owner): the welcome DM row was created with the
    # account (see users.send_welcome_dm); the Telegram push goes
    # out here, once, at first registration. act-as forced
    # is_new False above, so an admin acting as a managed user
    # never triggers it.
    if is_new and user.telegram_id != OFFICIAL_ID:
        await notify.notify_user(db, user.telegram_id, "message",
                                 "💬 Nexora Social sent you a message")
    # Phase 19: Telegram never reveals a member's country, so it is
    # approximated ONCE from the sign-in IP (only the name is stored).
    if not user.country:
        # Phase 164 (H2): the country lookup uses the same
        # proxy-appended IP as the rate limiter — never a
        # client-supplied first hop.
        country = await geoip.lookup_country(_client_ip(request))
        if country:
            user.country = country
            db.commit()
    followers = db.query(models.Follow).filter_by(following_id=user.telegram_id).count()
    following = db.query(models.Follow).filter_by(follower_id=user.telegram_id).count()
    posts = db.query(models.Post).filter_by(user_id=user.telegram_id, is_deleted=False).filter(models.Post.type != "repost").count()
    level_badges = _level_and_badges(db, user)
    # Phase 229 (audit #19): the media token no longer rides in
    # the URL — /auth sets it as the nx_mt cookie (Path=/media,
    # Secure, HttpOnly, SameSite=Lax, Max-Age=3600 to match the
    # token). A cross-site page's <img> cannot send a Lax cookie,
    # so the no-cookie CSRF posture stands; <img>/<video> tags
    # cannot send headers, so the cookie is their carrier.
    # Fetch callers send X-Media-Token instead. Minted once so
    # the cookie and the JSON field carry the same token.
    mtok = _media_token(user.telegram_id)
    response.set_cookie("nx_mt", mtok, max_age=3600, path="/media",
                        secure=True, httponly=True, samesite="lax")
    return {
        "telegram_id": user.telegram_id,
        "first_name": user.first_name,
        "username": user.username,
        "bio": user.bio,
        "points": user.points_balance,
        "is_verified": _verified(user),
        "is_new": is_new,
        "photo_file_id": user.photo_file_id,
        "followers": followers,
        "following": following,
        "posts": posts,
        "bot_username": settings.BOT_USERNAME,
        "is_admin": user.telegram_id in settings.ADMIN_IDS,
        "is_moderator": user.telegram_id in settings.MODERATOR_IDS,
        "theme": _theme_picks(user),
        "media_token": mtok,
        # Phase 210: Settings shows the PIN state on its hub row.
        "pin_set": bool(getattr(user, "pin_hash", None)),
        "adsgram_block_id": settings.ADSGRAM_BLOCK_ID,
        "mapillary_client_token": settings.MAPILLARY_CLIENT_TOKEN,
        # Phase 151: the caller's own blood-donor status.
        "blood_group": user.blood_group,
        "blood_donor": bool(getattr(user, "blood_donor", False)),
        # Phase 137: level (from lifetime points) + badges.
        "level": level_badges["level"],
        "badges": level_badges["badges"],
    }


# ---------------------------------------------------------------------------
# Phase 350 — Personalized Feed (owner Dec 24: item 3 of
# Groups/Reactions/Personalized/Voice Notes; this phase is #3 only).
#
# Explore (main feed, not Videos) ranks the most recent 200 eligible
# posts by signals the VIEWER already gives — no ML, no "AI" claim:
#   score = 40 * 0.5^(age_hours/48)                      recency
#         + 25 if the author is followed                  (official
#           mandatory follow excluded — behaviour unchanged)
#         + min(20, 3*likes_given + 6*comments_given)    author affinity
#         + min(15, 2*likes + 4*comments in category)    Phase 348
#           category affinity (General excluded)
#         + min(20, 10*followed-tag + 3*engaged-tag)     hashtags
#         + min(10, 0.5*like_count + comment_count)      popularity
# Tie-break is deterministic: (-score, -id). Reposts score on the
# original's author/category/hashtags/counts, recency from the repost
# row. Own posts get no personal boost. Block/mute/private filtering
# runs BEFORE ranking (incl. repost-original checks), so ranking can
# never resurrect a hidden post. Following stays chronological, the
# Hashtags tab and Videos Explore are unchanged.
#
# Cold start (no follows beyond official, no likes/comments given, no
# hashtag follows) returns None here and the caller serves the exact
# pre-350 chronological feed. Pagination: the ranked cursor
# "r:<anchor>:<offset>" freezes the snapshot at anchor (max post id
# seen on page 1), so new posts cannot cause duplicates/skips between
# pages; after the 200-post pool, "t:<anchor>:<id>" continues
# chronologically through the older tail, so Load more still reaches
# every post. A plain-int cursor (pre-350 clients/cache) keeps its
# old meaning: chronological, id < cursor.
_FEED_POOL = 200


def _feed_keep(p, orig, type_, hidden, muted, blocked_private):
    """Phase 118/136/174/177 repost visibility + type rule, shared
    by the chronological page and the Phase 350 ranked pool."""
    if not getattr(p, "repost_of_id", None):
        return True
    if orig is None or orig.is_deleted:
        return False
    if orig.user_id in blocked_private:  # Phase 136 private leak
        return False
    if orig.user_id in muted:            # Phase 174 muted leak
        return False
    if orig.user_id in hidden:           # Phase 177 blocked leak
        return False
    if type_ in ("photo", "video", "text"):
        return orig.type == type_
    return orig.type != "video"          # Phase 35 feed rule


def _feed_chrono_page(db, q, start_id, type_, hidden, muted,
                      blocked_private):
    """Phase 179 (audit M5) fetch-then-filter page: 20 kept posts,
    next id only when a 21st kept post exists (never an empty page
    with a non-null cursor). Returns (rows, next_id_or_None)."""
    keep = []
    last_examined = start_id
    exhausted = False
    while len(keep) < 21 and not exhausted:
        page_q = q
        if last_examined:
            page_q = page_q.filter(models.Post.id < last_examined)
        batch = page_q.order_by(models.Post.id.desc()).limit(20).all()
        if not batch:
            break
        if len(batch) < 20:
            exhausted = True
        for p in batch:
            last_examined = p.id
            orig = (db.get(models.Post, p.repost_of_id)
                    if getattr(p, "repost_of_id", None) else None)
            if _feed_keep(p, orig, type_, hidden, muted,
                          blocked_private):
                keep.append(p)
            if len(keep) >= 21:
                break
    if len(keep) > 20:
        return keep[:20], keep[19].id
    return keep, None


def _feed_signals(db, uid):
    """The viewer's own ranking signals, grouped aggregates only —
    two bounded GROUP BY queries plus follow/tag sets. Interactions
    with the viewer's own posts never count."""
    followed = {r[0] for r in db.query(models.Follow.following_id)
                .filter_by(follower_id=uid)} - {OFFICIAL_ID, uid}
    tag_follows = {r[0] for r in db.query(models.HashtagFollow.tag)
                   .filter_by(user_id=uid)}
    author_aff, cat_aff, tag_aff = {}, {}, {}
    for model, weight in ((models.Like, 1), (models.Comment, 2)):
        rows = (db.query(models.Post.user_id, models.Post.category,
                         models.Post.hashtags, func.count())
                .join(model, model.post_id == models.Post.id)
                .filter(model.user_id == uid,
                        models.Post.user_id != uid)
                .group_by(models.Post.user_id, models.Post.category,
                          models.Post.hashtags)
                .order_by(func.count().desc())
                .limit(500).all())
        for author_id, category, hashtags, n in rows:
            pts = weight * n
            author_aff[author_id] = author_aff.get(author_id, 0) + pts
            if category and category != "General":
                cat_aff[category] = cat_aff.get(category, 0) + pts
            for tag in (hashtags or "").split():
                tag_aff[tag] = tag_aff.get(tag, 0) + pts
    return {"followed": followed, "tag_follows": tag_follows,
            "author": author_aff, "category": cat_aff, "tag": tag_aff,
            "has": bool(followed or tag_follows or author_aff)}


def _personalized_feed(db, q, user, cursor, type_, hidden, muted,
                       blocked_private):
    """Ranked Explore page, or None for cold start / legacy cursor
    (caller then serves the chronological feed unchanged)."""
    cur = str(cursor or "0")
    if cur.isdigit():
        if int(cur) > 0:
            return None  # pre-350 cursor: chronological id < cursor
        anchor, offset, tail_id = None, 0, None
    elif cur.startswith("r:") or cur.startswith("t:"):
        parts = cur.split(":")
        if len(parts) != 3 or not parts[1].isdigit() \
                or not parts[2].isdigit():
            return None
        anchor = int(parts[1])
        offset = int(parts[2]) if parts[0] == "r" else 0
        tail_id = int(parts[2]) if parts[0] == "t" else None
    else:
        return None
    sig = _feed_signals(db, user.telegram_id)
    if not sig["has"]:
        return None  # cold start: today's order, never empty/broken
    if tail_id is not None:
        rows, nxt = _feed_chrono_page(
            db, q.filter(models.Post.id <= anchor), tail_id, type_,
            hidden, muted, blocked_private)
        return rows, (f"t:{anchor}:{nxt}" if nxt else None)
    # Candidate pool: most recent _FEED_POOL kept posts (+1 peek to
    # prove an older tail exists). Originals for reposts are fetched
    # in one query per 100-row batch — no N+1.
    pool_q = q.filter(models.Post.id <= anchor) if anchor else q
    keep, originals, last, exhausted = [], {}, None, False
    while len(keep) < _FEED_POOL + 1 and not exhausted:
        page_q = pool_q
        if last:
            page_q = page_q.filter(models.Post.id < last)
        batch = page_q.order_by(models.Post.id.desc()).limit(100).all()
        if not batch:
            break
        if anchor is None:
            anchor = batch[0].id
        if len(batch) < 100:
            exhausted = True
        orig_ids = [p.repost_of_id for p in batch
                    if getattr(p, "repost_of_id", None)]
        if orig_ids:
            for o in db.query(models.Post).filter(
                    models.Post.id.in_(orig_ids)):
                originals[o.id] = o
        for p in batch:
            last = p.id
            orig = originals.get(p.repost_of_id) \
                if getattr(p, "repost_of_id", None) else None
            if _feed_keep(p, orig, type_, hidden, muted,
                          blocked_private):
                keep.append(p)
            if len(keep) >= _FEED_POOL + 1:
                break
    if not keep:
        return [], None
    has_tail = len(keep) > _FEED_POOL
    pool = keep[:_FEED_POOL]
    now = datetime.utcnow()
    uid = user.telegram_id

    def score(p):
        src = originals.get(p.repost_of_id, p) \
            if getattr(p, "repost_of_id", None) else p
        age_h = max(0.0, (now - p.created_at).total_seconds() / 3600) \
            if p.created_at else 0.0
        s = 40.0 * (0.5 ** (age_h / 48.0))
        s += min(10.0, 0.5 * (src.like_count or 0)
                 + 1.0 * (src.comment_count or 0))
        if src.user_id != uid:
            if src.user_id in sig["followed"]:
                s += 25.0
                # Phase 361 first-comment window: a followed
                # author's fresh post with no comments yet gets a
                # temporary boost so the first real comment can
                # land fast. No fake engagement is created.
                if age_h <= 2.0 and not (src.comment_count or 0):
                    s += 15.0
            s += min(20.0, 3.0 * sig["author"].get(src.user_id, 0))
            if src.category and src.category != "General":
                s += min(15.0, 2.0 * sig["category"].get(
                    src.category, 0))
            tag_pts = 0.0
            for tag in (src.hashtags or "").split():
                if tag in sig["tag_follows"]:
                    tag_pts += 10.0
                elif tag in sig["tag"]:
                    tag_pts += 3.0
            s += min(20.0, tag_pts)
        return s

    ranked = sorted(pool, key=lambda p: (-score(p), -p.id))
    page = ranked[offset:offset + 20]
    if offset + 20 < len(ranked):
        nxt = f"r:{anchor}:{offset + 20}"
    elif has_tail:
        nxt = f"t:{anchor}:{pool[-1].id}"
    else:
        nxt = None
    return page, nxt


@app.get("/feed")
def feed(tab: str = "explore", type: str = "", cursor: str = "0",
         user: models.User = Depends(current_user), db: Session = Depends(get_db)):
    # Phase 179 (audit M4): the feed is the hottest read path —
    # tabs, pull-to-refresh, "Load more" paging and the Videos
    # tab all call it. 600/h per member is far above a normal
    # session; it exists to stop scripts, not people.
    _enforce_rate("feed", f"u{user.telegram_id}")
    q = db.query(models.Post).filter_by(is_deleted=False)
    hidden = _block_related_ids(db, user.telegram_id)
    if hidden:
        q = q.filter(~models.Post.user_id.in_(hidden))
    # Phase 174: a muted member's posts never reach the muter's
    # feed — Explore, Following and (via the same filter) the
    # hashtag feed below.
    muted = _muted_ids(db, user.telegram_id)
    if muted:
        q = q.filter(~models.Post.user_id.in_(muted))
    # Phase 136: a private account's posts reach only its
    # followers (and itself) — everyone else never sees them.
    blocked_private = set()
    private_ids = _private_author_ids(db)
    if private_ids:
        followed = {f.following_id for f in
                    db.query(models.Follow).filter_by(
                        follower_id=user.telegram_id)}
        blocked_private = private_ids - followed - {user.telegram_id}
        if blocked_private:
            q = q.filter(~models.Post.user_id.in_(blocked_private))
    if type in ("photo", "video", "text"):
        # Phase 118: repost rows carry type "repost" — they ride
        # along and are matched against the ORIGINAL's type below.
        q = q.filter(or_(models.Post.type == type,
                         models.Post.type == "repost"))
    else:
        # Phase 35 (owner directive): the Feed page shows statuses
        # and photos only — videos live on the Videos page, whose
        # loader always asks with type=video explicitly.
        q = q.filter(models.Post.type != "video")
    if tab == "following":
        ids = [f.following_id for f in
               db.query(models.Follow).filter_by(follower_id=user.telegram_id)]
        q = q.filter(models.Post.user_id.in_(ids or [-1]))
    # Phase 350: Explore (main feed only — Videos Explore keeps
    # its order) ranks by the viewer's own signals when they have
    # any; cold start, Following and pre-350 int cursors fall
    # through to the chronological page below, unchanged.
    if tab != "following" and type != "video":
        ranked = _personalized_feed(db, q, user, cursor, type,
                                    hidden, muted, blocked_private)
        if ranked is not None:
            rows, next_cursor = ranked
            counts = _post_view_counts(db, rows)
            _warm_authors(db, rows)
            out = _post_list(db, rows, user.telegram_id,
                             counts=counts)
            return {"posts": out, "next_cursor": next_cursor}
    # Phase 179 (audit M5): fetch-then-filter chronological page
    # (see _feed_chrono_page); cursor is a post id here.
    start_id = int(cursor) if str(cursor).isdigit() else 0
    rows, next_cursor = _feed_chrono_page(
        db, q, start_id, type, hidden, muted, blocked_private)
    counts = _post_view_counts(db, rows)
    _warm_authors(db, rows)
    out = _post_list(db, rows, user.telegram_id, counts=counts)
    return {"posts": out, "next_cursor": next_cursor}


@app.get("/feed/hashtags")
def hashtag_feed(cursor: int = 0,
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Phase 140: posts carrying ANY hashtag the caller follows —
    newest first, cursor-paged like /feed. Only originals match:
    repost rows carry no hashtags of their own (Phase 118), so a
    repost of a #tech post does not appear here — exactly like
    the #tag search. Private authors' posts reach only their
    followers (Phase 136); blocked authors stay hidden; videos
    are excluded, as on the main feed (Phase 35)."""
    # Phase 179 (audit M4): same "feed" budget as /feed —
    # the hashtag tab is the same loader, same call pattern.
    _enforce_rate("feed", f"u{user.telegram_id}")
    tags = {f.tag for f in db.query(models.HashtagFollow).filter_by(
        user_id=user.telegram_id)}
    if not tags:
        return {"posts": [], "next_cursor": None}
    hidden = _block_related_ids(db, user.telegram_id)
    private_ids = _private_author_ids(db)
    followed = {f.following_id for f in
                db.query(models.Follow).filter_by(
                    follower_id=user.telegram_id)} if private_ids else set()
    blocked_private = private_ids - followed - {user.telegram_id}

    def _tag_filter(col, tag):
        # A tag sits at the start, in the middle, at the end, or
        # alone in the space-joined hashtags column.
        return or_(col == tag,
                   col.like(tag + " %"),
                   col.like("% " + tag + " %"),
                   col.like("% " + tag))

    q = db.query(models.Post).filter_by(is_deleted=False).filter(
        models.Post.type != "repost",
        models.Post.type != "video",
        or_(*[_tag_filter(models.Post.hashtags, t)
              for t in sorted(tags)]))
    if hidden:
        q = q.filter(~models.Post.user_id.in_(hidden))
    # Phase 174: muted authors stay out of the hashtag feed too.
    muted = _muted_ids(db, user.telegram_id)
    if muted:
        q = q.filter(~models.Post.user_id.in_(muted))
    if blocked_private:
        q = q.filter(~models.Post.user_id.in_(blocked_private))
    # Phase 179 (audit M5): same fetch-then-filter loop as
    # /feed, so the cursor reflects the post-filter page (with
    # the same 21st-row peek: non-null only when another kept
    # post exists). (No Python filter runs here — block/mute/
    # private are all query-level — so the loop normally ends
    # after one batch; the shape is kept uniform with /feed.)
    rows = []
    next_cursor = None
    last_examined = cursor
    exhausted = False
    while len(rows) < 21 and not exhausted:
        page_q = q
        if last_examined:
            page_q = page_q.filter(models.Post.id < last_examined)
        batch = page_q.order_by(models.Post.id.desc()).limit(20).all()
        if not batch:
            break
        if len(batch) < 20:
            exhausted = True
        for p in batch:
            last_examined = p.id
            rows.append(p)
            if len(rows) >= 21:
                break
    if len(rows) > 20:
        next_cursor = rows[19].id
        rows = rows[:20]
    counts = _post_view_counts(db, rows)
    _warm_authors(db, rows)
    out = _post_list(db, rows, user.telegram_id, counts=counts)
    return {"posts": out, "next_cursor": next_cursor}


# ---------------------------------------------------------------------------
# Phase 122 — Trending: what is hot right now.
#
# VELOCITY FORMULA (PRD Phase 122 addendum, test_phase122):
#   score = (3 * likes_7d + 5 * comments_7d + 1 * views_7d)
#           / (1 + age_days)
# likes_7d / comments_7d / views_7d count only engagement from
# the last 7 days (Like/Comment/PostView.created_at); age_days
# is (now - post.created_at) in days, so a fresh post with the
# same engagement outranks an old one. Only score > 0 trends;
# ties break by newer post id; top 20. Repost rows are never
# entries — engagement keys off the original id, so a reposted
# post trends once, as its original. Blocked authors hidden,
# deleted posts excluded, all types share one list. No points
# are paid for trending views; opening a post counts its unique
# view exactly as the feed does (POST /posts/{id}/view).
# ---------------------------------------------------------------------------


def _engagement_counts(db, model, ids, since):
    """{post_id: n} rows of `model` (Like/Comment/PostView)
    created since `since`, grouped by post."""
    if not ids:
        return {}
    rows = db.query(model.post_id, func.count()).filter(
        model.post_id.in_(ids),
        model.created_at >= since).group_by(model.post_id).all()
    return {pid: n for pid, n in rows}


def _trending_ranked(db, user, limit=20):
    """(posts, extra) — non-deleted originals ranked by the
    velocity formula, plus per-post trend_24h / trend_7d
    counts for the rank line. `extra` maps post id to
    {"trend_score": float, "trend_24h": int, "trend_7d": int}."""
    now = datetime.utcnow()
    week_ago = now - timedelta(days=7)
    day_ago = now - timedelta(days=1)
    hidden = _block_related_ids(db, user.telegram_id)
    q = db.query(models.Post).filter_by(is_deleted=False).filter(
        models.Post.type != "repost")
    if hidden:
        q = q.filter(~models.Post.user_id.in_(hidden))
    # Phase 174: muted authors never trend for the muter.
    muted = _muted_ids(db, user.telegram_id)
    if muted:
        q = q.filter(~models.Post.user_id.in_(muted))
    # Phase 136: private accounts' posts never trend — Trending
    # is a public surface.
    private_ids = _private_author_ids(db)
    if private_ids:
        q = q.filter(~models.Post.user_id.in_(private_ids))
    rows = q.all()
    ids = [p.id for p in rows]
    likes7 = _engagement_counts(db, models.Like, ids, week_ago)
    comments7 = _engagement_counts(db, models.Comment, ids, week_ago)
    views7 = _engagement_counts(db, models.PostView, ids, week_ago)
    likes24 = _engagement_counts(db, models.Like, ids, day_ago)
    comments24 = _engagement_counts(db, models.Comment, ids, day_ago)
    views24 = _engagement_counts(db, models.PostView, ids, day_ago)
    scored = []
    for p in rows:
        l7 = likes7.get(p.id, 0)
        c7 = comments7.get(p.id, 0)
        v7 = views7.get(p.id, 0)
        if not (l7 or c7 or v7):
            continue
        age_days = max(0.0, (now - (p.created_at or now))
                       .total_seconds() / 86400.0)
        score = (3 * l7 + 5 * c7 + 1 * v7) / (1.0 + age_days)
        if score <= 0:
            continue
        scored.append((score, p.id, p,
                       likes24.get(p.id, 0)
                       + comments24.get(p.id, 0)
                       + views24.get(p.id, 0),
                       l7 + c7 + v7))
    scored.sort(key=lambda t: (-t[0], -t[1]))
    top = scored[:limit]
    extra = {p.id: {"trend_score": round(score, 2),
                    "trend_24h": n24, "trend_7d": n7}
             for score, _pid, p, n24, n7 in top}
    return [p for _s, _i, p, _a, _b in top], extra


@app.get("/trending/posts")
def trending_posts(limit: int = 20,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 122: posts ranked by recent engagement velocity."""
    _enforce_rate("trending", f"u{user.telegram_id}")
    limit = max(1, min(int(limit or 20), 20))
    rows, extra = _trending_ranked(db, user, limit=limit)
    counts = _post_view_counts(db, rows)
    _warm_authors(db, rows)
    out = _post_list(db, rows, user.telegram_id, counts=counts)
    for d in out:
        d.update(extra.get(d["id"], {}))
    return {"posts": out}


@app.get("/trending/hashtags")
def trending_hashtags(limit: int = 10,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 122: most-used hashtags on posts from the last
    7 days, most-used first (ties: alphabetical, so the order
    is deterministic). Blocked, muted and private authors are
    excluded, as are deleted posts; repost rows carry no
    hashtags of their own."""
    _enforce_rate("trending", f"u{user.telegram_id}")
    limit = max(1, min(int(limit or 10), 20))
    hidden = _block_related_ids(db, user.telegram_id)
    q = db.query(models.Post).filter_by(is_deleted=False).filter(
        models.Post.type != "repost",
        models.Post.created_at >= datetime.utcnow() - timedelta(days=7))
    if hidden:
        q = q.filter(~models.Post.user_id.in_(hidden))
    # Phase 179 (audit H8): the same exclusions _trending_ranked
    # applies to posts — muted authors never trend for the muter,
    # and private accounts' posts never trend (Trending is a
    # public surface), so neither inflates tag counts.
    muted = _muted_ids(db, user.telegram_id)
    if muted:
        q = q.filter(~models.Post.user_id.in_(muted))
    private_ids = _private_author_ids(db)
    if private_ids:
        q = q.filter(~models.Post.user_id.in_(private_ids))
    counts = {}
    for p in q.all():
        for tag in (p.hashtags or "").split():
            counts[tag] = counts.get(tag, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return {"hashtags": [{"tag": tag, "count": n}
                         for tag, n in ranked[:limit]]}


@app.get("/suggested-users")
def suggested_users(limit: int = 10, user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 95 (owner): the bot suggests people to follow,
    a little way down the Feed while scrolling. Candidates are
    members the viewer does NOT follow yet (never the viewer,
    never banned, never anyone in a block relation either way).
    Ranking: people followed by people YOU follow first
    (mutual connections), then most followers, then most
    posts, then most points — so the card feels personal,
    not just a popularity list. The reason string says WHY
    each person is suggested, in plain words."""
    _enforce_rate("suggested", f"u{user.telegram_id}")
    limit = max(1, min(int(limit or 10), 20))
    hidden = _block_related_ids(db, user.telegram_id)
    muted = _muted_ids(db, user.telegram_id)
    following_ids = {f.following_id for f in db.query(models.Follow)
                     .filter_by(follower_id=user.telegram_id).all()}
    rows = db.query(models.User).filter_by(is_banned=False).all()
    # Phase 315 (audit perf): was 3 queries PER candidate over the
    # whole user table — now follower/post counts and mutuals are
    # three batched queries total. Ranking/reasons unchanged.
    _fc = dict(db.query(models.Follow.following_id, func.count())
               .group_by(models.Follow.following_id).all())
    _pc = dict(db.query(models.Post.user_id, func.count())
               .filter(models.Post.is_deleted == False,
                       models.Post.type != "repost")
               .group_by(models.Post.user_id).all())
    _mutual = {}
    if following_ids:
        for fid, tid in db.query(
                models.Follow.follower_id,
                models.Follow.following_id).filter(
                models.Follow.follower_id.in_(following_ids)).all():
            _mutual.setdefault(tid, []).append(fid)
    _names = {u.telegram_id: u.first_name for u in rows}
    out = []
    for cand in rows:
        if cand.telegram_id == user.telegram_id:
            continue
        if cand.telegram_id in following_ids:
            continue
        if cand.telegram_id in hidden:
            continue
        if cand.telegram_id in muted:
            continue
        followers = _fc.get(cand.telegram_id, 0)
        if cand.telegram_id == OFFICIAL_ID:
            followers += OFFICIAL_FOLLOWER_BASE
        posts = _pc.get(cand.telegram_id, 0)
        mutual_ids = _mutual.get(cand.telegram_id, [])
        mutual_name = _names.get(mutual_ids[0], "") \
            if mutual_ids else ""
        if mutual_ids and mutual_name:
            reason = ("Followed by " + mutual_name
                      if len(mutual_ids) == 1 else
                      f"Followed by {mutual_name} +{len(mutual_ids) - 1}")
        elif _verified(cand):
            reason = "Verified member"
        elif followers >= 10:
            reason = "Popular on Nexora"
        elif posts > 0:
            reason = "Active on Nexora"
        else:
            reason = "New on Nexora"
        out.append({
            "telegram_id": cand.telegram_id,
            "first_name": cand.first_name,
            "username": cand.username,
            "bio": cand.bio or "",
            "is_verified": _verified(cand),
            "is_official": cand.telegram_id == OFFICIAL_ID,
            "is_private": bool(getattr(cand, "is_private", False)),
            "photo_file_id": cand.photo_file_id,
            "followers": followers,
            "posts": posts,
            "points": cand.points_balance or 0,
            "mutual_count": len(mutual_ids),
            "reason": reason,
        })
    out.sort(key=lambda u: (-u["mutual_count"], -u["followers"],
                            -u["posts"], -u["points"], u["telegram_id"]))
    return {"users": out[:limit]}


# ---------------------------------------------------------------------------
# Posts, likes, comments (PRD section 4, MVP items 3-5)
# ---------------------------------------------------------------------------

def _poll_dict(db, p, viewer_id=None):
    """Phase 123: a post's poll, if any — options with live vote
    counts, the total, and which option the viewer picked."""
    poll = db.query(models.Poll).filter_by(post_id=p.id).first()
    if poll is None:
        return None
    opts = db.query(models.PollOption).filter_by(
        poll_id=poll.id).order_by(models.PollOption.position).all()
    counts = {}
    if opts:
        rows = db.query(models.PollVote.option_id, func.count()).filter(
            models.PollVote.option_id.in_([o.id for o in opts])).group_by(
            models.PollVote.option_id).all()
        counts = {oid: n for oid, n in rows}
    voted = None
    if viewer_id is not None and opts:
        v = db.query(models.PollVote).filter(
            models.PollVote.option_id.in_([o.id for o in opts]),
            models.PollVote.user_id == viewer_id).first()
        voted = v.option_id if v else None
    return {"id": poll.id, "question": poll.question,
            "options": [{"id": o.id, "text": o.text,
                         "votes": counts.get(o.id, 0)} for o in opts],
            "total_votes": sum(counts.values()),
            "voted_option_id": voted}


def _post_media_list(db, p):
    """Phase 171: the album items of a post, in position order.
    Single-media posts have no rows — the client falls back to
    media_file_id."""
    return [{"file_id": m.file_id, "media_type": m.media_type,
             "position": m.position}
            for m in db.query(models.PostMedia).filter_by(
                post_id=p.id).order_by(models.PostMedia.position).all()]


def _mention_list(db, p):
    """Phase 170: the @mentions on a post — username + id, for
    the tappable links the client renders in the caption."""
    out = []
    _ms = db.query(models.Mention).filter_by(post_id=p.id).all()
    # Phase 315: one batched user lookup, not one per mention.
    _us = {u.telegram_id: u for u in db.query(models.User).filter(
        models.User.telegram_id.in_(
            [m.mentioned_id for m in _ms] or [-1])).all()}
    for m in _ms:
        u = _us.get(m.mentioned_id)
        if u is not None and u.username:
            out.append({"telegram_id": u.telegram_id,
                        "username": u.username})
    return out


def _comment_mention_list(db, cm):
    """Phase 170: same, for a comment."""
    out = []
    for m in db.query(models.Mention).filter_by(
            comment_id=cm.id).all():
        u = db.get(models.User, m.mentioned_id)
        if u is not None and u.username:
            out.append({"telegram_id": u.telegram_id,
                        "username": u.username})
    return out


# Phase 360: Reactions — one row per member per post/comment,
# kind stored on the like row. Tap = love toggle (as before);
# long-press picks another kind; picking the same kind removes.
REACTIONS = {"love": "\u2764\ufe0f", "like": "\U0001F44D",
             "haha": "\U0001F602", "wow": "\U0001F62E",
             "sad": "\U0001F622", "angry": "\U0001F621",
             # Phase 362: extended reactions (picker "+" categories)
             "fire": "\U0001F525", "clap": "\U0001F44F",
             "party": "\U0001F389", "hundred": "\U0001F4AF",
             "pray": "\U0001F64F", "heart_eyes": "\U0001F60D",
             "thinking": "\U0001F914", "eyes": "\U0001F440",
             "muscle": "\U0001F4AA", "sparkles": "\u2728",
             "rocket": "\U0001F680", "star": "\u2b50",
             "crown": "\U0001F451", "gem": "\U0001F48E",
             "cool": "\U0001F60E", "cry_laugh": "\U0001F923",
             "blush": "\U0001F60A", "wink": "\U0001F609",
             "salute": "\U0001FAE1", "ok_hand": "\U0001F44C",
             "victory": "\u270c\ufe0f", "wave": "\U0001F44B",
             "trophy": "\U0001F3C6", "medal": "\U0001F3C5",
             "bulb": "\U0001F4A1", "check": "\u2705",
             "rose": "\U0001F339", "sun": "\u2600\ufe0f",
             "moon": "\U0001F319", "rainbow": "\U0001F308"}


def _reaction_counts(db, model, fk, ids):
    out = {}
    if not ids:
        return out
    rows = db.query(getattr(model, fk), model.reaction,
                    func.count()).filter(
        getattr(model, fk).in_(ids)).group_by(
        getattr(model, fk), model.reaction).all()
    for oid, kind, n in rows:
        out.setdefault(oid, {})[kind or "love"] = n
    return out


def post_dict(db, p, liked=False, saved=False, views=None,
              reposted_by_me=False, viewer_id=None,
              my_reaction=None, reactions=None):
    # Phase 118: a repost row shows its ORIGINAL — the card's
    # id, likes, comments and views all belong to the original;
    # the repost itself only adds who shared it and when.
    if getattr(p, "repost_of_id", None):
        orig = db.get(models.Post, p.repost_of_id)
        if orig is None or orig.is_deleted:
            return None
        # Phase 178 (audit H3): a repost must not leak a
        # private or muted author's post either — the same
        # three rules the /feed keep-loop already applies to
        # repost originals (block either way, muted, private
        # non-followed), now in the one place every display
        # surface shares. The repost row is never deleted;
        # unblocking / unmuting / following restores it.
        if viewer_id is not None and not _post_visible_to(
                db, viewer_id, orig):
            return None
        d = post_dict(db, orig, liked=liked, saved=saved,
                      views=views, reposted_by_me=reposted_by_me,
                      viewer_id=viewer_id, my_reaction=my_reaction,
                      reactions=reactions)
        reposter = db.get(models.User, p.user_id)
        d["reposted"] = True
        d["repost_id"] = p.id
        d["reposted_by_id"] = p.user_id
        d["reposted_by_name"] = (reposter.first_name
                                 if reposter else "")
        d["reposted_by_photo"] = (reposter.photo_file_id
                                  if reposter else None)
        d["reposted_at"] = (p.created_at.isoformat()
                            if p.created_at else None)
        return d
    author = db.get(models.User, p.user_id)
    if views is None:
        # Phase 31: unique-view count (post_views), shown on reels.
        views = db.query(models.PostView).filter_by(
            post_id=p.id).count()
    return {
        "id": p.id, "type": p.type, "media_file_id": p.media_file_id,
        "category": clean_category(getattr(p, "category", None)),
        "thumb_file_id": getattr(p, "thumb_file_id", None),
        "caption": p.caption, "hashtags": p.hashtags,
        "mentions": _mention_list(db, p),
        "media": _post_media_list(db, p),
        "like_count": p.like_count, "comment_count": p.comment_count,
        "repost_count": p.repost_count or 0,
        "is_pinned": bool(getattr(p, "is_pinned", False)),
        "poll": _poll_dict(db, p, viewer_id),
        "views": views,
        "liked": liked,
        "my_reaction": my_reaction,
        "reactions": reactions or {},
        "saved": saved,
        "reposted": False,
        "repost_of_id": None,
        "repost_id": None,
        "reposted_by_id": None,
        "reposted_by_name": "",
        "reposted_by_photo": None,
        "reposted_at": None,
        "reposted_by_me": bool(reposted_by_me),
        "author_id": p.user_id,
        "author_name": author.first_name if author else "",
        "author_username": author.username if author else None,
        "author_verified": bool(author) and _verified(author),
        "author_photo": author.photo_file_id if author else None,
        "created_at": p.created_at.isoformat() if p.created_at else None,
    }


def _eff_id(p):
    """The post a card actually shows: a repost resolves to
    its original, so likes/saves/views/repost state all key
    off the original's id."""
    return getattr(p, "repost_of_id", None) or p.id


def reposted_ids(db, viewer_id, posts):
    """Which of these posts (by original id) the viewer
    reposted — the 🔁 button's active state."""
    ids = [_eff_id(p) for p in posts]
    if not ids:
        return set()
    rows = db.query(models.Post.repost_of_id).filter(
        models.Post.user_id == viewer_id,
        models.Post.repost_of_id.in_(ids),
        models.Post.is_deleted == False).all()
    return {r[0] for r in rows}


def _post_list(db, rows, viewer_id, counts=None):
    """post_dict for a page of rows: reposts resolve to their
    originals, and reposts whose original is gone are dropped."""
    liked = liked_ids(db, viewer_id, rows)
    _ids = [_eff_id(p) for p in rows]
    _mine = {}
    if _ids:
        _mine = {r[0]: (r[1] or "love") for r in db.query(
            models.Like.post_id, models.Like.reaction).filter(
            models.Like.user_id == viewer_id,
            models.Like.post_id.in_(_ids)).all()}
    _rcounts = _reaction_counts(db, models.Like, "post_id", _ids)
    saved = saved_ids(db, viewer_id, rows)
    reposted = reposted_ids(db, viewer_id, rows)
    out = []
    for p in rows:
        d = post_dict(db, p, liked=_eff_id(p) in liked,
                      saved=_eff_id(p) in saved,
                      views=(counts.get(_eff_id(p), 0)
                             if counts is not None else None),
                      reposted_by_me=_eff_id(p) in reposted,
                      viewer_id=viewer_id,
                      my_reaction=_mine.get(_eff_id(p)),
                      reactions=_rcounts.get(_eff_id(p), {}))
        if d is not None:
            out.append(d)
    return out


def _post_view_counts(db, posts):
    """Phase 38 (speed): ONE grouped query returns the unique-view
    counts for a whole page of posts, instead of one count query
    per post (the feed was making 20+ extra round trips)."""
    ids = [_eff_id(p) for p in posts]
    if not ids:
        return {}
    rows = db.query(models.PostView.post_id, func.count()).filter(
        models.PostView.post_id.in_(ids)).group_by(
        models.PostView.post_id).all()
    return {pid: n for pid, n in rows}


def _warm_authors(db, posts):
    """Phase 38: batch-load the page's authors into the session so
    post_dict's per-post author lookup never hits the database."""
    ids = {p.user_id for p in posts}
    if ids:
        db.query(models.User).filter(
            models.User.telegram_id.in_(ids)).all()


def liked_ids(db, viewer_id, posts):
    """Which of these posts has the viewer liked (for the heart state)."""
    ids = [_eff_id(p) for p in posts]
    if not ids:
        return set()
    rows = db.query(models.Like.post_id).filter(
        models.Like.user_id == viewer_id,
        models.Like.post_id.in_(ids)).all()
    return {r[0] for r in rows}


def saved_ids(db, viewer_id, posts):
    """Which of these posts has the viewer bookmarked."""
    ids = [_eff_id(p) for p in posts]
    if not ids:
        return set()
    rows = db.query(models.SavedPost.post_id).filter(
        models.SavedPost.user_id == viewer_id,
        models.SavedPost.post_id.in_(ids)).all()
    return {r[0] for r in rows}


def get_live_post(db, post_id):
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    return p


def _block_related_ids(db, user_id):
    """Everyone in a block relation with user_id, in either
    direction (second-pass audit R5, security §5/§6)."""
    rows = db.query(models.UserBlock).filter(or_(
        models.UserBlock.blocker_id == user_id,
        models.UserBlock.blocked_id == user_id)).all()
    out = set()
    for r in rows:
        out.add(r.blocker_id)
        out.add(r.blocked_id)
    out.discard(user_id)
    return out


def _muted_ids(db, user_id):
    """Phase 174: ids user_id has muted (one direction —
    unlike block, mute is not mutual)."""
    return {r[0] for r in db.query(models.Mute.muted_id).filter_by(
        muter_id=user_id).all()}


# ---------------------------------------------------------------------------
# Phase 136: private accounts — who may see whose posts.
# ---------------------------------------------------------------------------

def _private_author_ids(db):
    """Ids of members whose posts only followers may see."""
    return {r[0] for r in db.query(models.User.telegram_id).filter(
        models.User.is_private == True).all()}


def _can_see_posts(db, viewer_id, author_id):
    """A private account's posts are visible only to its
    followers and itself; everyone else's posts are public."""
    if viewer_id == author_id:
        return True
    author = db.get(models.User, author_id)
    if author is None or not getattr(author, "is_private", False):
        return True
    return db.query(models.Follow).filter_by(
        follower_id=viewer_id, following_id=author_id).first() is not None


def _blocked_by(db, blocker_id, user_id):
    """True when blocker_id has blocked user_id."""
    return db.query(models.UserBlock).filter_by(
        blocker_id=blocker_id, blocked_id=user_id).first() is not None


def _muted_by(db, muter_id, user_id):
    """Phase 174: True when muter_id has muted user_id."""
    return db.query(models.Mute).filter_by(
        muter_id=muter_id, muted_id=user_id).first() is not None


def _post_visible_to(db, viewer_id, p):
    """Phase 178: does viewer_id see this post card at all?
    The EFFECTIVE author (a repost resolves to its
    original) must not be block-related to the viewer in
    either direction, must not be muted by the viewer, and
    — for a private author — must be followed by the viewer.
    viewer_id None means no viewer context (bot/admin echo
    paths): visible. Own posts always pass: _can_see_posts
    is True for self, and nobody blocks or mutes themself."""
    if viewer_id is None:
        return True
    eff_id = getattr(p, "repost_of_id", None) or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if eff is None or eff.is_deleted:
        return False
    author_id = eff.user_id
    if author_id == viewer_id:
        return True
    if (_blocked_by(db, author_id, viewer_id)
            or _blocked_by(db, viewer_id, author_id)):
        return False
    if _muted_by(db, viewer_id, author_id):
        return False
    return _can_see_posts(db, viewer_id, author_id)


def _require_post_visible(db, viewer_id, p):
    """Phase 179 (audit H2): refuse an ACTION on a post the
    viewer may not see — the EFFECTIVE author (a repost resolves
    to its original) decides. Blocked either way -> 403 "This
    member is not available" (the write paths' existing
    convention); private-and-not-followed or muted -> 403 "This
    post is not available". Own posts always pass; a repost
    whose original is gone/deleted 404s, like the single-post
    view. The like/save/repost rows are never deleted, so
    unblocking / unmuting / following restores the toggle."""
    eff_id = getattr(p, "repost_of_id", None) or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if eff is None or eff.is_deleted:
        raise HTTPException(404, "Post not found")
    if eff.user_id != viewer_id and (
            _blocked_by(db, eff.user_id, viewer_id)
            or _blocked_by(db, viewer_id, eff.user_id)):
        raise HTTPException(403, "This member is not available")
    if not _post_visible_to(db, viewer_id, p):
        raise HTTPException(403, "This post is not available")


class PollIn(BaseModel):
    """Phase 123: an optional poll on a new post — a question
    plus 2 to 4 options."""
    question: str = Field(default="", max_length=200)
    options: list = Field(default_factory=list)


class PostIn(BaseModel):
    type: str = Field(default="text", max_length=16)
    media_file_id: Optional[str] = Field(default=None, max_length=256)
    # Phase 171: album — ordered staged photo file_ids, max 10.
    # Wins over media_file_id when both are given.
    media_file_ids: Optional[list] = None
    caption: str = Field(default="", max_length=2000)
    # Phase 348: wizard step 3 category (allowlist-validated).
    category: str = Field(default="General", max_length=32)
    poll: Optional[PollIn] = None


def _validate_poll(poll):
    """Phase 123: a poll is a question + 2-4 non-empty options.
    Returns the cleaned (question, [options]) or None."""
    if poll is None:
        return None
    q = (poll.question or "").strip()
    opts = [str(o).strip() for o in (poll.options or []) if str(o).strip()]
    if not q:
        raise HTTPException(400, "Poll needs a question")
    if len(opts) < 2 or len(opts) > 4:
        raise HTTPException(400, "A poll needs 2 to 4 options")
    return q, opts


@app.post("/posts")
async def create_post(body: PostIn,
                      x_upload_id: Optional[str] = Header(None),
                      user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    # Phase 348: publish idempotency — the wizard's Post tap (or
    # its retry) carries an upload id; a replay returns the same
    # landed post instead of creating a second one.
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    _enforce_rate("post", f"u{user.telegram_id}")
    poll = _validate_poll(body.poll)
    if body.type not in ("photo", "video", "text"):
        raise HTTPException(400, "type must be photo, video or text")
    # Phase 348: category allowlist (wizard step 3). Unknown
    # values are refused, never silently stored.
    if body.category not in POST_CATEGORIES:
        raise HTTPException(400, "Pick a category from the list")
    # Phase 171: albums — media_file_ids is the ordered list of
    # staged photo file_ids (1..10). Phase 287 (owner Dec 12):
    # Feed photos are unscreened, album photos included — the
    # per-photo screening step that used to run here is gone.
    album_ids = None
    if body.media_file_ids is not None:
        if not isinstance(body.media_file_ids, list) \
                or not 1 <= len(body.media_file_ids) <= 10:
            raise HTTPException(
                400, "An album holds 1 to 10 photos")
        if body.type != "photo":
            raise HTTPException(400, "Albums hold photos only")
        for fid in body.media_file_ids:
            if not isinstance(fid, str) or not fid or len(fid) > 256:
                raise HTTPException(400, "Bad photo in album")
        album_ids = body.media_file_ids
    # Phase 142: banned-word list — a post carrying a banned word
    # is refused before it exists (never echo the word itself).
    if banned_word_in(db, body.caption):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    # Phase 348: the author's own staged media (wizard background
    # upload) was already screened at staging for video, and
    # photos are unscreened per Phase 287 — publish consumes the
    # staging record and carries its video thumbnail. A staged
    # kind that disagrees with the post type is refused.
    staged = None
    if album_ids is None and body.type in ("photo", "video") \
            and body.media_file_id:
        staged = _staged_peek(user.telegram_id, body.media_file_id)
        if staged is not None and staged[0] != body.type:
            raise HTTPException(
                400, "That upload does not match the post type")
    # Phase 81: a media post carries a Telegram file_id the server
    # never saw uploaded — fetch and screen it, so this endpoint
    # cannot bypass the screening every upload goes through.
    # Phase 348: own staged media skips only this re-screen.
    if album_ids is None and staged is None and moderation.active() \
            and body.type in ("photo", "video") \
            and body.media_file_id:
        verdict = _screen_file_id(body.type, body.media_file_id)
        if verdict != "clean":
            log_security_event(db, "screen_reject",
                               actor_id=user.telegram_id, detail=
                               f"{body.type} screened out ({verdict})")
            raise HTTPException(
                400, moderation.block_message(body.type, verdict))
    if album_ids:
        post, _, _ = register_post(
            db, user, "photo", album_ids[0], body.caption,
            extra_media=[(fid, "photo") for fid in album_ids],
            category=body.category)
        for fid in album_ids:
            _staged_drop(user.telegram_id, fid)
    else:
        post, _, _ = register_post(
            db, user, body.type, body.media_file_id, body.caption,
            thumb_file_id=staged[1] if staged else None,
            category=body.category)
        if staged is not None:
            _staged_drop(user.telegram_id, body.media_file_id)
    if poll:
        q, opts = poll
        db.add(models.Poll(post_id=post.id, question=q))
        db.commit()
        prow = db.query(models.Poll).filter_by(
            post_id=post.id).first()
        for i, t in enumerate(opts):
            db.add(models.PollOption(poll_id=prow.id, text=t,
                                   position=i))
        db.commit()
        db.refresh(post)
    # Phase 170: @mentions in the caption — rows + in-app record
    # (sync_mentions) plus the bot push for each new mention.
    for uid in sync_mentions(db, user.telegram_id, post.id, None,
                             body.caption, post.user_id):
        await notify.notify_user(
            db, uid, "mention",
            f"📣 @{user.username or user.first_name} mentioned you "
            f"in a post: {(body.caption or '')[:80]}")
    # Phase 361 first-comment reach: in-app heads-up to recently
    # active followers (capped, pref-gated, no bot spam) so a
    # real first comment can arrive while the post is fresh.
    if user.telegram_id != OFFICIAL_ID:
        _notify_followers361(db, user, post)
    out = post_dict(db, post, viewer_id=user.telegram_id)
    _dedupe_put(user.telegram_id, x_upload_id, 200, out)
    return out


def _notify_followers361(db, author, post):
    since = datetime.utcnow() - timedelta(days=7)
    rows = db.query(models.User).join(
        models.Follow,
        models.Follow.follower_id == models.User.telegram_id).filter(
        models.Follow.following_id == author.telegram_id,
        models.User.last_seen_at >= since,
        models.User.telegram_id != author.telegram_id,
    ).order_by(models.User.last_seen_at.desc()).limit(50).all()
    hidden = _block_related_ids(db, author.telegram_id)
    n = 0
    for f in rows:
        if f.telegram_id in hidden:
            continue
        notify.record(db, f.telegram_id, "new_post",
                      actor_id=author.telegram_id, post_id=post.id,
                      text=f"{author.first_name} posted — be the "
                           f"first to comment.")
        n += 1
    return n


def _screen_file_id(kind, file_id):
    """Phase 81: fetch a Telegram file's bytes and screen them
    (photo: classify directly; video: three frames)."""
    data = moderation.fetch_file_bytes(file_id)
    if data is None:
        return "error"
    if kind == "photo":
        return moderation.classify_image(data)
    with tempfile.NamedTemporaryFile(delete=False,
                                     suffix=".src") as f:
        f.write(data)
        path = f.name
    try:
        return moderation.screen_video(path)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


# Phase 183 (audit H15/H16): voice verification + duration.
# Render has NO ffprobe — imageio-ffmpeg ships an ffmpeg
# binary only — so durations are probed with the bundled
# ffmpeg's `-i` output, via videoutil.probe_duration (the
# same helper video probing already uses). No separate
# ffprobe binary is assumed anywhere.
_VOICE_MAX_SECONDS = 120
_VOICE_MAX_BYTES = 5 * 1024 * 1024


def _probe_audio_duration(data):
    """Seconds (float) of audio bytes, or None when ffmpeg
    cannot read them (not audio, corrupt, or no ffmpeg).
    The caller decides the refusal — this never guesses."""
    ffmpeg = videoutil.find_ffmpeg()
    if not ffmpeg:
        return None
    with tempfile.NamedTemporaryFile(delete=False,
                                     suffix=".aud") as f:
        f.write(data)
        path = f.name
    try:
        return videoutil.probe_duration(path, ffmpeg)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _verify_voice_file_id(file_id):
    """Fetch a Telegram file_id claimed to be a voice note
    and verify it server-side (audit H15): it must exist,
    be within the 5 MB voice cap, start with the OggS magic
    of a real OGG voice note, and probe to 1-120 s (H16).
    Returns the SERVER-probed whole seconds. Raises a clean
    400 otherwise — the caller's media_duration is never
    trusted, and a non-existent / non-audio file_id never
    becomes a broken bubble."""
    data = moderation.fetch_file_bytes(file_id)
    if data is None:
        raise HTTPException(
            400, "That voice message could not be found — "
                 "please record it again")
    if len(data) > _VOICE_MAX_BYTES:
        raise HTTPException(
            400, "Voice message is too large (max 5 MB)")
    if not data.startswith(b"OggS"):
        raise HTTPException(
            400, "That file is not a voice message")
    dur = _probe_audio_duration(data)
    if dur is None or dur <= 0:
        raise HTTPException(
            400, "That voice message could not be checked — "
                 "please record it again")
    if dur > _VOICE_MAX_SECONDS:
        raise HTTPException(
            400, "Voice messages are 1–120 seconds")
    return max(1, int(round(dur)))


def _send_chat_id(user):
    """The Telegram chat an upload is sent through (Phase 32).
    Normally the member's own bot chat. While the owner acts as a
    managed or the official account, that identity has no bot chat
    (the official id 1 can never press Start — every upload died
    with the misleading 'press Start' message), so the file travels
    via the REAL caller's chat instead. Telegram file_ids are
    bot-scoped, not chat-scoped: the post still belongs entirely
    to the acting identity."""
    return getattr(user, "_real_id", None) or user.telegram_id


async def _send_to_telegram(user, filename, data, content_type):
    try:
        kind, file_id, _thumb = await tgupload.upload_media(
            _send_chat_id(user), filename, data, content_type)
        return kind, file_id
    except tgupload.TelegramUploadError as e:
        if e.kind == "not_started":
            raise HTTPException(
                400, "Open @NexoraSocial_bot once and press Start, "
                     "then try uploading again")
        raise HTTPException(502, "Upload failed — please try again")


async def _send_original_voice(user, data, content_type, filename):
    """Phase 351: fallback — send the ORIGINAL audio file with
    sendDocument so the voice note still lands when transcoding
    or sendVoice fails (owner rule: no conversion obstacle; the
    message must land). Only a genuine 'press Start' refusal or
    a failed document send stops it, with the honest error."""
    try:
        return await tgupload.upload_document(
            _send_chat_id(user), filename or "voice.webm", data,
            content_type or "")
    except tgupload.TelegramUploadError as e:
        if e.kind == "not_started":
            raise HTTPException(
                400, "Open @NexoraSocial_bot once and press Start, "
                     "then try uploading again")
        raise HTTPException(502, "Upload failed — please try again")


async def _send_voice_to_telegram(user, data, content_type, filename):
    """Phase 173: transcode a recorded voice note to OGG Opus and
    send it with Telegram sendVoice; returns the file_id. An OGG
    upload goes straight through; anything else needs ffmpeg
    (bundled via imageio-ffmpeg on Render — the same source as
    video transcoding). Audio is NOT Gemini-screened.
    Phase 351: any transcode/sendVoice failure falls back to
    sending the original audio file (_send_original_voice) so
    the message still lands; the endpoint has already probed
    the bytes as real audio within the 120 s / 5 MB caps."""
    ogg = data
    is_ogg = (content_type or "").lower() == "audio/ogg" or \
        (filename or "").lower().endswith(".ogg")
    if is_ogg and not data.startswith(b"OggS"):
        # Claimed OGG but not OGG bytes — the probe already
        # proved it is audio, so send the original as-is.
        return await _send_original_voice(
            user, data, content_type, filename)
    if not is_ogg:
        ffmpeg = videoutil.find_ffmpeg()
        if not ffmpeg:
            return await _send_original_voice(
                user, data, content_type, filename)

        def _transcode():
            with tempfile.NamedTemporaryFile(
                    delete=False, suffix=".src") as f:
                f.write(data)
                src = f.name
            dst = src + ".ogg"
            try:
                r = subprocess.run(
                    [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "libopus",
                     "-b:a", "32k", dst],
                    capture_output=True, timeout=60)
                if r.returncode != 0 or not os.path.exists(dst):
                    raise RuntimeError("transcode failed")
                with open(dst, "rb") as fh:
                    return fh.read()
            finally:
                for p in (src, dst):
                    try:
                        os.unlink(p)
                    except OSError:
                        pass

        try:
            ogg = await asyncio.to_thread(_transcode)
        except Exception:
            # Phase 351: transcode failed — original file lands.
            return await _send_original_voice(
                user, data, content_type, filename)
    try:
        kind, file_id, _thumb = await tgupload.upload_voice(
            _send_chat_id(user), "voice.ogg", ogg)
        return file_id
    except tgupload.TelegramUploadError as e:
        if e.kind == "not_started":
            raise HTTPException(
                400, "Open @NexoraSocial_bot once and press Start, "
                     "then try uploading again")
        # Phase 351: sendVoice refused — original file lands.
        return await _send_original_voice(
            user, data, content_type, filename)


# --- Phase 19.1: background video processing ------------------------------
# The first cut transcoded inside the upload request; a 105-second
# 1080p clip outlasted the connection on the free instance and the
# post died with it. Now the request only receives the file: the
# transcode + Telegram send run as a background job (one at a time —
# the free instance has ~512 MB), and the member hears the outcome
# from the bot. The post, with its +10 points, appears when it is ready.
_video_jobs = set()
_transcode_sem = asyncio.Semaphore(1)


def _schedule_video_job(coro):
    task = asyncio.get_running_loop().create_task(coro)
    _video_jobs.add(task)
    task.add_done_callback(_video_jobs.discard)
    return task


async def _finish_video_post(author_id, send_chat_id, src_path,
                             caption, category="General",
                             stage_only=False,
                             filename="video.mp4",
                             content_type="video/mp4"):
    """Phase 32: author and send-chat are separate ids. Normally
    they are the same member; while acting as Official/managed,
    the post belongs to the acting identity (author_id) but the
    Telegram send and the result DM use the real caller's chat
    (send_chat_id) — the acting identity has no chat of its own.
    Phase 347 (owner: direct upload, like a photo): returns the
    landed post body and raises HTTPException with the true
    reason on screening rejection / send failure, so the
    shielded upload job can answer the client itself (200, or
    failed via the status poll). The bot DM stays as an extra
    only — the client never waits on it. Phase 348: stage_only
    stops after screening + Telegram send and returns the staged
    file_id WITHOUT a post (the posting wizard uploads in the
    background from step 1; publish happens at Post tap).
    Phase 349 (owner Dec 23: "Video Convert কেনো হবে? সরাসরি
    পোস্ট হবে"): NO conversion — the original file is sent to
    Telegram exactly as picked (sendVideo, sendDocument fallback
    in tgupload). Screening extracts frames from the original
    only; an actual verdict (adult/gore/classifier error) still
    fails closed, but a format ffmpeg cannot read frames from
    ("unreadable") never blocks the direct post."""
    try:
        if moderation.active():
            verdict = await asyncio.to_thread(
                moderation.screen_video, src_path)
            if verdict == "unreadable":
                _upload_diag("screen-unreadable", author_id,
                             "video", err=(filename or "")[:60])
                verdict = "clean"
            if verdict != "clean":
                sec_log.warning(
                    "video screened out (%s) for user %s",
                    verdict, author_id)
                # Phase 354: sync DB write off the event loop.
                await asyncio.to_thread(
                    log_security_event, None, "screen_reject",
                    author_id, None,
                    f"video screened out ({verdict})")
                if not stage_only:
                    await notify.send_message(
                        send_chat_id,
                        moderation.block_message("video", verdict))
                raise HTTPException(
                    400, moderation.block_message("video", verdict))
        with open(src_path, "rb") as f:
            original = f.read()
        _, file_id, thumb_id = await tgupload.upload_media(
            send_chat_id, filename or "video.mp4", original,
            content_type or "video/mp4")
        if stage_only:
            return {"file_id": file_id, "kind": "video",
                    "thumb_file_id": thumb_id}
        # Phase 186 (RLS H4): the background job runs outside any
        # request, so it binds its own session to the acting member
        # — register_post inserts into posts (RLS-filtered).
        # Phase 354: the whole sync register + post_dict runs in a
        # worker thread — Neon latency here must not stall the
        # event loop (every other request waits behind it).
        def _register_video():
            with rls_session(author_id) as db:
                user = db.get(models.User, author_id)
                if user is None or user.is_banned:
                    raise HTTPException(
                        403, "Your video could not be posted")
                post, _, _ = register_post(
                    db, user, "video", file_id, caption,
                    thumb_file_id=thumb_id, category=category)
                notify.record(db, author_id, "post_live",
                              post_id=post.id,
                              text="Your video is now live on "
                                   "Nexora Social")
                return post_dict(db, post)

        body = await asyncio.to_thread(_register_video)
        await notify.send_message(
            send_chat_id, "✅ Your video is now live on Nexora Social!")
        return body
    except HTTPException:
        raise
    except tgupload.TelegramUploadError as e:
        _upload_diag("failed", author_id, "video-send",
                     err=e.kind + ":" +
                     str(getattr(e, "detail", ""))[:120])
        msg = ("Open @NexoraSocial_bot once and press Start, then try "
               "uploading your video again"
               if e.kind == "not_started" else
               "Your video could not be posted — please try again")
        if not stage_only:
            await notify.send_message(send_chat_id, "⚠️ " + msg)
        raise HTTPException(400, msg)
    except Exception:
        if not stage_only:
            await notify.send_message(
                send_chat_id, "⚠️ Your video could not be posted — please try again")
        raise HTTPException(
            400, "Your video could not be posted — please try again")
    finally:
        try:
            os.unlink(src_path)
        except OSError:
            pass


# Phase 81: design uploads (admin-only, owner-trusted) opt out of
# media screening through this context flag; the upload helper's
# signature stays exactly as it was so callers are untouched.
# Phase 287 (owner Dec 12): Feed photo uploads opt out the same
# way — photos post synchronously, unscreened, like designs.
_upload_screen = contextvars.ContextVar("nexora_upload_screen",
                                         default=True)


async def _telegram_upload_or_400(user, file: UploadFile, caption=""):
    """Validate an uploaded file and push it to Telegram; returns
    (kind, file_id) — or ("video", src_path) for a video: the
    bytes are validated and staged to a temp file, and the one
    caller that accepts video (/posts/upload, Phase 347) finishes
    it inside its shielded job via _finish_video_post. Every
    other caller refuses non-photos before this helper. Errors
    are user-facing HTTPExceptions.

    Phase 349 (owner): videos post DIRECTLY, original file as-is,
    no conversion ever — the validated bytes are staged to a temp
    file with their real name/type and _finish_video_post sends
    them unchanged."""
    kind = tgupload.classify(file.content_type or "",
                             file.filename or "")
    if kind is None:
        raise HTTPException(
            400, "Only photos (JPG, PNG, WebP, HEIC) and videos "
                 "(MP4, MOV, WebM) are supported")
    # Phase 28 (C3): read with a hard cap. The old code buffered the
    # whole body and only then checked its length, so a single huge
    # upload could exhaust the instance's memory — the read now
    # aborts the moment the cap for the kind is exceeded.
    cap = tgupload.MAX_MEDIA_BYTES if kind == "photo" \
        else tgupload.RAW_VIDEO_MAX_BYTES
    chunks, total = [], 0
    while True:
        chunk = await file.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > cap:
            raise HTTPException(
                400, "File is too large — maximum "
                     + ("20 MB" if kind == "photo" else "60 MB"))
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "Empty file")
    # Phase 28 (H3): the claimed type must agree with the file's
    # actual signature (magic bytes) before anything is sent on —
    # a renamed file no longer passes as a photo or video.
    if not filesig.matches(kind, data):
        raise HTTPException(
            400, "That file's content does not match its type — "
                 "please pick a real photo or video file")
    if kind == "photo":
        if len(data) > tgupload.MAX_MEDIA_BYTES:
            raise HTTPException(400, "File is too large — maximum 20 MB")
        filename = file.filename or "upload"
        content_type = file.content_type
        # Phase 26: phone HEIC/HEIF photos become JPEG before the
        # Telegram send (sendPhoto and browsers can't use HEIC).
        if imgconv.is_heif(content_type or "", filename):
            try:
                data = imgconv.to_jpeg(data)
            except Exception:
                raise HTTPException(
                    400, "That photo could not be read — please pick "
                         "a JPG or PNG version of it")
            filename = filename.rsplit(".", 1)[0] + ".jpg"
            content_type = "image/jpeg"
        # Phase 81: screen the exact bytes that would be posted
        # (designs and, since Phase 287, Feed photos skip this).
        if _upload_screen.get() and moderation.active():
            verdict = await asyncio.to_thread(
                moderation.classify_image, data, content_type)
            if verdict != "clean":
                sec_log.warning(
                    "media screened out (%s) for user %s",
                    verdict, user.telegram_id)
                # Phase 354: sync DB write off the event loop.
                await asyncio.to_thread(
                    log_security_event, None, "screen_reject",
                    user.telegram_id, None,
                    f"photo screened out ({verdict})")
                raise HTTPException(
                    400, moderation.block_message("photo", verdict))
        return await _send_to_telegram(
            user, filename, data, content_type)
    # --- video ---
    if len(data) > tgupload.RAW_VIDEO_MAX_BYTES:
        raise HTTPException(
            400, "Video is too large — the maximum upload is 60 MB. "
                 "Please trim it or record at a lower resolution")
    # Phase 347: no detached background job and no "bot will
    # message you" wait — the validated bytes are staged and the
    # caller's shielded job screens (frames only), sends the
    # ORIGINAL and posts, answering the client directly (Phase
    # 345 fast-ack + status poll only if that takes over
    # _UPLOAD_ACK_WAIT_S, so a WebView drop still cannot cancel
    # the post). Phase 349: name/type ride along so Telegram
    # receives the file exactly as picked.
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in (".mp4", ".mov", ".webm", ".mkv", ".3gp",
                   ".avi", ".m4v"):
        ext = ".mp4"
    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as f:
        f.write(data)
        src = f.name
    return "video", (src, file.filename or ("video" + ext),
                     file.content_type or "video/mp4")


# Phase 27: upload dedupe. When the WebView drops an upload at
# network level, the client retries once over fetch with the same
# X-Upload-Id; if the first attempt actually landed, the stored
# result is replayed instead of creating a duplicate post/design.
_upload_results = {}
_UPLOAD_TTL = 600


def _dedupe_get(user_id, upload_id):
    if not upload_id:
        return None
    hit = _upload_results.get((user_id, upload_id))
    if hit and time.time() - hit[0] < _UPLOAD_TTL:
        return hit[1], hit[2]
    _upload_results.pop((user_id, upload_id), None)
    return None


# Phase 343: pending uploads — a photo job that outlives a
# dropped WebView connection; the client polls the status
# endpoint and recovers the landed post instead of re-uploading.
# Phase 345: a failed job stores its true reason for the poll
# (before, failure looked exactly like "missing", so the client
# re-uploaded into the same failure and reported a generic
# network death), and every attempt leaves a durable
# upload_attempt event (received/done/failed + bytes + ms) in
# Admin Health — evidence, not guesses, next time.
_upload_pending = {}
_upload_tasks = set()
_upload_failed = {}
_UPLOAD_ACK_WAIT_S = 25


def _failed_put(user_id, upload_id, detail):
    if upload_id:
        _upload_failed[(user_id, upload_id)] = (
            time.time(), str(detail)[:200])
        _pending_clear(user_id, upload_id)


def _failed_hit(user_id, upload_id):
    if not upload_id:
        return None
    hit = _upload_failed.get((user_id, upload_id))
    if hit and time.time() - hit[0] < _UPLOAD_TTL:
        return hit[1]
    _upload_failed.pop((user_id, upload_id), None)
    return None


# Phase 354: upload diagnostics write on ONE dedicated daemon
# thread fed by a queue. Before, _upload_diag did a synchronous
# DB write from async contexts (_shielded_upload and its _done
# callback) — with Neon latency that blocked the event loop for
# every concurrent request, three times per upload. The queue
# keeps the received/done/failed order, the write can never break
# or stall an upload, and the thread outlives any single request
# loop. Rows still land in Admin Health as upload_attempt.
import queue as _queue
_diag_queue = _queue.Queue()
_diag_thread = None
_diag_lock = threading.Lock()


def _diag_worker():
    while True:
        item = _diag_queue.get()
        try:
            user_id, detail = item
            log_security_event(None, "upload_attempt",
                               actor_id=user_id, detail=detail)
        except Exception:
            pass
        finally:
            _diag_queue.task_done()


def _upload_diag(stage, user_id, path, nbytes=0, ms=0, err=""):
    detail = f"stage={stage} path={path} bytes={nbytes} ms={ms}"
    if err:
        detail += f" err={err}"
    global _diag_thread
    try:
        with _diag_lock:
            if _diag_thread is None or not _diag_thread.is_alive():
                _diag_thread = threading.Thread(
                    target=_diag_worker, daemon=True,
                    name="nexora-upload-diag")
                _diag_thread.start()
        _diag_queue.put_nowait((user_id, detail[:250]))
    except Exception:
        pass  # diagnostics must never break an upload


def _upload_diag_flush(timeout=5.0):
    """Phase 354: wait until queued diagnostics have landed
    (tests / shutdown evidence); True when the queue drained."""
    done = threading.Event()

    def _wait():
        _diag_queue.join()
        done.set()

    threading.Thread(target=_wait, daemon=True).start()
    return done.wait(timeout)


def _pending_mark(user_id, upload_id):
    if upload_id:
        _upload_pending[(user_id, upload_id)] = time.time()


def _pending_clear(user_id, upload_id):
    _upload_pending.pop((user_id, upload_id), None)


def _pending_hit(user_id, upload_id):
    if not upload_id:
        return False
    ts = _upload_pending.get((user_id, upload_id))
    if ts and time.time() - ts < _UPLOAD_TTL:
        return True
    _pending_clear(user_id, upload_id)
    return False


async def _shielded_upload(user_id, upload_id, coro,
                           path="", nbytes=0):
    """Run the Telegram send + post creation as a task the
    request handler merely awaits through a shield: if the
    phone drops the connection mid-send, the job still lands
    and the dedupe store holds the result for the poll.
    Phase 345: the handler waits at most _UPLOAD_ACK_WAIT_S —
    a slow Telegram send no longer holds the phone's request
    open until the WebView/proxy kills it (the Phase 27 lesson,
    proven again by the owner's Dec 21-22 photo failures);
    past the wait it answers 202 and the client polls the
    status endpoint with short requests until done/failed."""
    _upload_failed.pop((user_id, upload_id), None)
    _pending_mark(user_id, upload_id)
    _upload_diag("received", user_id, path, nbytes)
    started = time.time()
    task = asyncio.get_running_loop().create_task(coro)
    _upload_tasks.add(task)

    def _done(t):
        _upload_tasks.discard(t)
        ms = int((time.time() - started) * 1000)
        if t.cancelled():
            _failed_put(user_id, upload_id,
                        "Upload was interrupted — tap Post "
                        "to try again")
            _upload_diag("failed", user_id, path, nbytes, ms,
                         "cancelled")
            return
        exc = t.exception()
        if exc is not None:
            detail = (exc.detail if isinstance(exc, HTTPException)
                      else "Upload failed — please try again")
            _failed_put(user_id, upload_id, detail)
            _upload_diag("failed", user_id, path, nbytes, ms,
                         type(exc).__name__ + ":"
                         + str(detail)[:120])
        else:
            _pending_clear(user_id, upload_id)
            _upload_diag("done", user_id, path, nbytes, ms)

    task.add_done_callback(_done)
    try:
        return await asyncio.wait_for(
            asyncio.shield(task), _UPLOAD_ACK_WAIT_S)
    except (asyncio.TimeoutError, TimeoutError):
        return JSONResponse(status_code=202,
                            content={"status": "processing"})
    except asyncio.CancelledError:
        raise


class _MemUpload:
    """In-memory UploadFile stand-in: bytes are read in the
    handler, so the background job never touches the request
    spool after a disconnect."""
    def __init__(self, filename, content_type, data):
        self.filename = filename
        self.content_type = content_type
        self._data = data
        self._sent = False

    async def read(self, _n=-1):
        if self._sent:
            return b""
        self._sent = True
        return self._data


def _dedupe_put(user_id, upload_id, status_code, body):
    if upload_id:
        # Second-pass audit (R4): expired entries used to keep their
        # keys forever in this long-lived process — sweep them when
        # the store grows past a few hundred entries.
        if len(_upload_results) > 500:
            now = time.time()
            for k in [k for k, v in _upload_results.items()
                      if now - v[0] >= _UPLOAD_TTL]:
                _upload_results.pop(k, None)
        _upload_results[(user_id, upload_id)] = (
            time.time(), status_code, body)
        _pending_clear(user_id, upload_id)


# Phase 348: staged media — the posting wizard uploads in the
# background from step 1 (photo/video/album photo) and publishes
# only at the final Post tap. A staged file_id is registered to
# its author for one hour; POST /posts consumes it and skips the
# Phase 81 re-screen ONLY for the author's own staged media
# (video was already frame-screened during staging; photos are
# unscreened per Phase 287). Foreign/unknown file_ids keep the
# existing screening path. Staged media has no post row, so
# _media_visible fails closed for everyone until published.
# Abandoned staging expires here; the Telegram file stays
# unreferenced and invisible (no DB row, no visibility grant).
_staged_media = {}
_STAGED_TTL = 3600


def _staged_put(user_id, file_id, kind, thumb_file_id=None):
    if len(_staged_media) > 500:
        now = time.time()
        for k in [k for k, v in _staged_media.items()
                  if now - v[0] >= _STAGED_TTL]:
            _staged_media.pop(k, None)
    _staged_media[(user_id, file_id)] = (
        time.time(), kind, thumb_file_id)


def _staged_peek(user_id, file_id):
    hit = _staged_media.get((user_id, file_id))
    if hit and time.time() - hit[0] < _STAGED_TTL:
        return hit[1], hit[2]
    _staged_media.pop((user_id, file_id), None)
    return None


def _staged_drop(user_id, file_id):
    _staged_media.pop((user_id, file_id), None)


def _release_request_db(db, user):
    """Phase 354: hand the request session's pool connection back
    BEFORE the shielded Telegram-send wait. The handlers capture
    plain ids/caption/category first and the job opens its own
    rls_session — holding the request connection (plus its open
    transaction) across the up-to-25 s ack wait starved the small
    pool under Neon latency. Expunging the user first means no
    lazy attribute access can resurrect the closed session; the
    FastAPI dependency teardown closing it again is a no-op."""
    try:
        db.expunge(user)
    except Exception:
        pass
    try:
        db.close()
    except Exception:
        pass


@app.post("/posts/upload-media")
async def upload_media_staged(file: UploadFile = File(...),
                              x_upload_id: Optional[str] = Header(None),
                              user: models.User = Depends(current_user),
                              db: Session = Depends(get_db)):
    """Phase 171: stage ONE photo for an album — upload it to
    Telegram (Phase 287: unscreened, like a Feed photo post) and
    hand back its file_id WITHOUT creating a post. Phase 348
    (posting wizard): a single video stages here too — frame
    screening + original Telegram send, still NO post — so the
    wizard's background upload finishes while the member writes
    the caption and picks a category; POST /posts publishes.
    Albums still hold photos only (the wizard stages each album
    photo separately and never sends a video as an album item).
    Staged media is registered to its author (see _staged_put)
    and stays invisible to everyone until published."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if _pending_hit(user.telegram_id, x_upload_id):
        return JSONResponse(status_code=202,
                            content={"status": "processing"})
    kind = tgupload.classify(file.content_type or "",
                             file.filename or "")
    if kind is None:
        raise HTTPException(
            400, "Only photos (JPG, PNG, WebP, HEIC) and videos "
                 "(MP4, MOV, WebM) are supported")
    _enforce_rate("upload", f"u{user.telegram_id}")
    # Phase 354: capture plain ids, then release the request DB
    # session before the byte read + shielded send wait.
    author_id, send_chat = user.telegram_id, _send_chat_id(user)
    _release_request_db(db, user)
    # Phase 348: capped read in the handler (Phase 28), like
    # /posts/upload — a staged video can be 60 MB.
    cap_bytes = tgupload.MAX_MEDIA_BYTES if kind == "photo" \
        else tgupload.RAW_VIDEO_MAX_BYTES
    chunks, total = [], 0
    while True:
        chunk = await file.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > cap_bytes:
            raise HTTPException(
                400, "File is too large — maximum "
                     + ("20 MB" if kind == "photo" else "60 MB"))
        chunks.append(chunk)
    data = b"".join(chunks)
    mem = _MemUpload(file.filename, file.content_type, data)

    async def _job():
        import types as _types
        who = _types.SimpleNamespace(
            telegram_id=author_id,
            _real_id=send_chat if send_chat != author_id else None)
        # Phase 287: album photos are Feed photos — no screening.
        # The video finish
        # screens frames itself and never reads this flag, so a
        # staged video is screened exactly like a direct one.
        _tok = _upload_screen.set(False)
        try:
            kind2, file_id = await _telegram_upload_or_400(who, mem)
        finally:
            _upload_screen.reset(_tok)
        if kind2 == "video":
            # file_id is (temp path, name, type) — see the helper;
            # stage_only screens + sends the original, no post.
            _src, _name, _ctype = file_id
            body = await _finish_video_post(
                author_id, send_chat, _src, "", stage_only=True,
                filename=_name, content_type=_ctype)
        else:
            body = {"file_id": file_id, "kind": kind2,
                    "thumb_file_id": None}
        _staged_put(author_id, body["file_id"], body["kind"],
                    body.get("thumb_file_id"))
        _dedupe_put(author_id, x_upload_id, 200, body)
        return body

    return await _shielded_upload(author_id, x_upload_id,
                                  _job(), "/posts/upload-media",
                                  len(data))


@app.post("/posts/upload")
async def upload_post(caption: str = Form(""),
                      category: str = Form("General"),
                      file: UploadFile = File(...),
                      x_upload_id: str = Header(default=""),
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Post a photo/video picked inside the app. The file is sent to
    Telegram (as the bot) to obtain its file_id, then the post is created
    exactly like a bot-submitted media post. Phase 287 (owner Dec 12):
    photos are synchronous and unscreened, exactly like Design
    uploads — 200 with the post, live at once, no bot DM. Phase 347
    (owner Dec 23: direct upload): videos take the same shielded
    job — frame screening + original send + post, NO
    conversion (Phase 349) —
    and answer 200 with the landed post like a photo; only a job
    slower than the Phase 345 ack wait answers 202, and the client
    polls the status endpoint to Posted ✓ / the true failure
    reason. No processing-wait copy, no dependence on a bot DM."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if _pending_hit(user.telegram_id, x_upload_id):
        return JSONResponse(status_code=202,
                            content={"status": "processing"})
    if category not in POST_CATEGORIES:
        raise HTTPException(400, "Pick a category from the list")
    _enforce_rate("upload", f"u{user.telegram_id}")
    # Phase 354: capture plain ids/caption/category, then release
    # the request DB session before the byte read + shielded
    # send wait (the job opens its own rls_session).
    author_id, send_chat = user.telegram_id, _send_chat_id(user)
    cap = caption.strip()[:2000]
    _release_request_db(db, user)
    # Phase 343/347: read the bytes now (capped, Phase 28 — the
    # read aborts past the kind's cap instead of buffering an
    # unbounded body), then validate + send + register in a
    # shielded job for photo AND video alike — a WebView drop
    # during the Telegram send no longer cancels the post; the
    # client polls the status endpoint and recovers the result.
    kind0 = tgupload.classify(file.content_type or "",
                              file.filename or "")
    cap_bytes = tgupload.MAX_MEDIA_BYTES if kind0 == "photo" \
        else tgupload.RAW_VIDEO_MAX_BYTES
    chunks, total = [], 0
    while True:
        chunk = await file.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > cap_bytes:
            raise HTTPException(
                400, "File is too large — maximum "
                     + ("20 MB" if kind0 == "photo" else "60 MB"))
        chunks.append(chunk)
    data = b"".join(chunks)
    mem = _MemUpload(file.filename, file.content_type, data)

    async def _job():
        import types as _types
        who = _types.SimpleNamespace(
            telegram_id=author_id,
            _real_id=send_chat if send_chat != author_id else None)
        # Phase 287: Feed photos skip screening (the same opt-out
        # designs use). The video finish screens frames itself
        # and never reads this flag, so video screening is
        # untouched (Phase 347: same job, same screening).
        _tok = _upload_screen.set(False)
        try:
            kind, file_id = await _telegram_upload_or_400(
                who, mem, cap)
        finally:
            _upload_screen.reset(_tok)
        if kind == "video":
            # file_id is (temp path, name, type) — see the helper.
            _src, _name, _ctype = file_id
            body = await _finish_video_post(
                author_id, send_chat, _src, cap,
                category=category, filename=_name,
                content_type=_ctype)
        else:
            # Phase 354: sync register + post_dict in a worker
            # thread — Neon latency must not stall the loop.
            def _register_photo():
                with rls_session(author_id) as jdb:
                    author = jdb.get(models.User, author_id)
                    post, _, _ = register_post(
                        jdb, author, kind, file_id, cap,
                        category=category)
                    return post_dict(jdb, post)

            body = await asyncio.to_thread(_register_photo)
        _dedupe_put(author_id, x_upload_id, 200, body)
        return body

    return await _shielded_upload(author_id, x_upload_id,
                                  _job(), "/posts/upload",
                                  len(data))


@app.get("/posts/upload-status/{upload_id}")
def upload_status(upload_id: str,
                  user: models.User = Depends(current_user)):
    """Phase 343: recovery poll after a network-level drop —
    done (with the landed post body), pending, or missing."""
    hit = _dedupe_get(user.telegram_id, upload_id)
    if hit:
        return {"state": "done", "status_code": hit[0],
                "body": hit[1]}
    if _pending_hit(user.telegram_id, upload_id):
        return {"state": "pending"}
    failed = _failed_hit(user.telegram_id, upload_id)
    if failed:
        return {"state": "failed", "detail": failed}
    return JSONResponse(status_code=404,
                        content={"state": "missing"})


def _delete_post_cascade(db, p):
    """Phase 118: deleting a repost takes one off the
    original's count; deleting an original takes its live
    reposts with it, so no orphan card can surface."""
    if getattr(p, "repost_of_id", None):
        orig = db.get(models.Post, p.repost_of_id)
        if orig is not None:
            orig.repost_count = max(0, (orig.repost_count or 0) - 1)
    else:
        for rp in db.query(models.Post).filter_by(
                repost_of_id=p.id, is_deleted=False).all():
            rp.is_deleted = True
    # Phase 170: a deleted post takes its mention rows with it.
    db.query(models.Mention).filter_by(post_id=p.id).delete()
    # Phase 171: ... and its album rows.
    db.query(models.PostMedia).filter_by(post_id=p.id).delete()


@app.delete("/posts/{post_id}")
def delete_post(post_id: int, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted or p.user_id != user.telegram_id:
        raise HTTPException(404, "Post not found")
    p.is_deleted = True
    _delete_post_cascade(db, p)
    db.commit()
    return {"ok": True, "id": p.id}


class PostEditIn(BaseModel):
    caption: str = Field(default="", max_length=2000)


@app.post("/posts/{post_id}/edit")
async def edit_post(post_id: int, body: PostEditIn,
              user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Phase 59 (owner: the post ⋮ menu has no Edit). The
    author can fix the caption after posting; hashtags are
    re-extracted from the new text. Media, likes, comments,
    views and points stay untouched. Same ownership rule as
    delete: anyone else's post reads as not found."""
    _enforce_rate("post_edit", f"u{user.telegram_id}")
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted or p.user_id != user.telegram_id:
        raise HTTPException(404, "Post not found")
    # Phase 317: edits go through the banned-word list too.
    if banned_word_in(db, body.caption):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    p.caption = body.caption.strip()[:2000]
    p.hashtags = extract_hashtags(p.caption or "")
    db.commit()
    db.refresh(p)
    # Phase 170: re-editing re-syncs mentions — only NEW names
    # notify (dedupe), removed names lose their row.
    for uid in sync_mentions(db, user.telegram_id, p.id, None,
                             p.caption, p.user_id):
        await notify.notify_user(
            db, uid, "mention",
            f"📣 @{user.username or user.first_name} mentioned you "
            f"in a post: {(p.caption or '')[:80]}")
    return post_dict(db, p)


class ReactionIn(BaseModel):
    reaction: Optional[str] = None


@app.post("/posts/{post_id}/like")
async def toggle_like(post_id: int, body: ReactionIn = ReactionIn(),
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    _enforce_rate("like", f"u{user.telegram_id}")
    kind = body.reaction or "love"
    if kind not in REACTIONS:
        raise HTTPException(400, "Unknown reaction")
    p = get_live_post(db, post_id)
    _require_post_visible(db, user.telegram_id, p)
    existing = db.query(models.Like).filter_by(
        post_id=p.id, user_id=user.telegram_id).first()
    changed = False
    if existing and (existing.reaction or "love") == kind:
        db.delete(existing)
        p.like_count = max(0, (p.like_count or 0) - 1)
        liked, my = False, None
    elif existing:
        existing.reaction = kind
        liked, my, changed = True, kind, True
    else:
        db.add(models.Like(post_id=p.id, user_id=user.telegram_id,
                           reaction=kind))
        p.like_count = (p.like_count or 0) + 1
        liked, my, changed = True, kind, True
    db.commit()
    if changed and p.user_id != user.telegram_id:
        await notify.notify_user(
            db, p.user_id, "like",
            f"{REACTIONS[kind]} {user.first_name} reacted to your post.")
        notify.record(db, p.user_id, "like",
                      actor_id=user.telegram_id, post_id=p.id)
    return {"liked": liked, "like_count": p.like_count,
            "my_reaction": my,
            "reactions": _reaction_counts(
                db, models.Like, "post_id", [p.id]).get(p.id, {})}


@app.post("/posts/{post_id}/repost")
async def toggle_repost(post_id: int, user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 118: repost a post to your own feed (toggle).
    Reposting a repost resolves to the original; your own post
    cannot be reposted; reposts earn no points and never count
    toward the post totals."""
    _enforce_rate("repost", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    if getattr(p, "repost_of_id", None):
        p = get_live_post(db, p.repost_of_id)
    if p.user_id == user.telegram_id:
        raise HTTPException(400, "You cannot repost your own post")
    # Phase 179 (audit H2): reposting needs the same visibility
    # as reading — a private post cannot be reposted by a
    # non-follower, nor a muted author's post (p is already
    # resolved to the original above).
    _require_post_visible(db, user.telegram_id, p)
    existing = db.query(models.Post).filter_by(
        user_id=user.telegram_id, repost_of_id=p.id,
        is_deleted=False).first()
    if existing:
        existing.is_deleted = True
        p.repost_count = max(0, (p.repost_count or 0) - 1)
        reposted = False
    else:
        db.add(models.Post(user_id=user.telegram_id, type="repost",
                           repost_of_id=p.id, caption="", hashtags=""))
        p.repost_count = (p.repost_count or 0) + 1
        reposted = True
    db.commit()
    if reposted:
        await notify.notify_user(
            db, p.user_id, "repost",
            f"\U0001F501 {user.first_name} reposted your post.")
        notify.record(db, p.user_id, "repost",
                      actor_id=user.telegram_id, post_id=p.id)
    return {"reposted": reposted, "repost_count": p.repost_count}


# ---------------------------------------------------------------------------
# Phase 123 — Creator tools: pinned posts, drafts, polls.
# ---------------------------------------------------------------------------


@app.post("/posts/{post_id}/pin")
def toggle_pin(post_id: int, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Pin ONE of your own posts — it shows first on your profile
    (📌 badge). Pinning a second post unpins the first; a repost
    cannot be pinned (only your own originals)."""
    _enforce_rate("pin", f"u{user.telegram_id}")
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    if p.user_id != user.telegram_id:
        raise HTTPException(403, "Only the author can pin this post")
    if getattr(p, "repost_of_id", None):
        raise HTTPException(400, "A repost cannot be pinned")
    if getattr(p, "is_pinned", False):
        p.is_pinned = False
        pinned = False
    else:
        for other in db.query(models.Post).filter_by(
                user_id=user.telegram_id, is_pinned=True,
                is_deleted=False).all():
            other.is_pinned = False
        p.is_pinned = True
        pinned = True
    db.commit()
    return {"pinned": pinned, "post_id": p.id}


class DraftIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    media_file_id: Optional[str] = Field(default=None, max_length=256)
    media_type: Optional[str] = Field(default=None, max_length=16)


def draft_dict(d):
    return {"id": d.id, "text": d.text,
            "media_file_id": d.media_file_id,
            "media_type": d.media_type,
            "created_at": d.created_at.isoformat()
            if d.created_at else None,
            "updated_at": d.updated_at.isoformat()
            if d.updated_at else None}


@app.post("/drafts")
def save_draft(body: DraftIn, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Save an unfinished post as a draft — text plus an optional
    already-uploaded media reference — and finish it later from
    the drafts list."""
    _enforce_rate("draft", f"u{user.telegram_id}")
    if body.media_type is not None \
            and body.media_type not in ("photo", "video"):
        raise HTTPException(400, "media_type must be photo or video")
    if not (body.text or "").strip() and not body.media_file_id:
        raise HTTPException(400, "A draft needs text or media")
    d = models.Draft(user_id=user.telegram_id,
                     text=(body.text or "").strip(),
                     media_file_id=body.media_file_id,
                     media_type=body.media_type)
    db.add(d)
    db.commit()
    db.refresh(d)
    return draft_dict(d)


@app.get("/drafts")
def list_drafts(limit: int = 50, offset: int = 0,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    limit, offset = _page395(limit, offset, 50, 100)
    rows = db.query(models.Draft).filter_by(
        user_id=user.telegram_id).order_by(
        models.Draft.updated_at.desc(), models.Draft.id.desc()) \
        .offset(offset).limit(limit + 1).all()
    return {"drafts": [draft_dict(d) for d in rows[:limit]],
            "has_more": len(rows) > limit,
            "next_offset": offset + limit}


@app.delete("/drafts/{draft_id}")
def delete_draft(draft_id: int, user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    d = db.get(models.Draft, draft_id)
    if d is None or d.user_id != user.telegram_id:
        raise HTTPException(404, "Draft not found")
    db.delete(d)
    db.commit()
    return {"ok": True, "id": draft_id}


@app.post("/drafts/{draft_id}/publish")
def publish_draft(draft_id: int, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Publish a draft through the normal post path — it earns its
    10 points like any post — then the draft is gone."""
    _enforce_rate("draft", f"u{user.telegram_id}")
    d = db.get(models.Draft, draft_id)
    if d is None or d.user_id != user.telegram_id:
        raise HTTPException(404, "Draft not found")
    ptype = d.media_type or "text"
    if ptype not in ("photo", "video", "text"):
        ptype = "text"
    if moderation.active() and ptype in ("photo", "video") \
            and d.media_file_id:
        verdict = _screen_file_id(ptype, d.media_file_id)
        if verdict != "clean":
            log_security_event(db, "screen_reject",
                               actor_id=user.telegram_id, detail=
                               f"{ptype} screened out ({verdict})")
            raise HTTPException(
                400, moderation.block_message(ptype, verdict))
    # Phase 317: draft publish goes through the banned-word list.
    if banned_word_in(db, d.text or ""):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    post, _, _ = register_post(db, user, ptype, d.media_file_id,
                               d.text or "")
    db.delete(d)
    db.commit()
    return post_dict(db, post, viewer_id=user.telegram_id)


# Phase 135 — Scheduled posts: a member picks a date + time and
# the post goes out then, through the normal post path (points,
# hashtags, screening — exactly like posting now). The sweeper
# below wakes every 60 seconds; on the free Render plan the
# service sleeps when idle, so a scheduled post can land up to
# ~10 minutes late (the keepalive ping keeps it warm) — the PRD
# says so plainly, and the client never promises exact timing.
# Polls are NOT scheduled (they live on a live post); text +
# media only.
_SCHEDULER_INTERVAL_S = 60
_sweeper_task = None
_auto_backup_task = None


class ScheduledPostIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    media_file_id: Optional[str] = Field(default=None, max_length=256)
    media_type: Optional[str] = Field(default=None, max_length=16)
    scheduled_at: str = Field(max_length=64)


def _parse_scheduled_at(value):
    """Parse an ISO date-time (with or without a zone) into a
    naive UTC datetime, or 400."""
    v = (value or "").strip()
    if not v:
        raise HTTPException(400, "scheduled_at is required")
    try:
        dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "scheduled_at must be an ISO date-time")
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def scheduled_dict(r):
    return {"id": r.id, "text": r.text,
            "media_file_id": r.media_file_id,
            "media_type": r.media_type,
            "scheduled_at": r.scheduled_at.isoformat()
            if r.scheduled_at else None,
            "status": r.status,
            "created_at": r.created_at.isoformat()
            if r.created_at else None,
            "posted_post_id": r.posted_post_id,
            "error": r.error}


@app.post("/scheduled-posts")
def create_scheduled_post(body: ScheduledPostIn,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Queue a post for a future time — at least 5 minutes from
    now, at most 90 days out. No poll: polls belong to a live post."""
    _enforce_rate("scheduled", f"u{user.telegram_id}")
    if body.media_type is not None \
            and body.media_type not in ("photo", "video"):
        raise HTTPException(400, "media_type must be photo or video")
    if not (body.text or "").strip() and not body.media_file_id:
        raise HTTPException(400, "A scheduled post needs text or media")
    at = _parse_scheduled_at(body.scheduled_at)
    now = datetime.utcnow()
    if at < now + timedelta(minutes=5):
        raise HTTPException(400,
                            "Pick a time at least 5 minutes from now")
    if at > now + timedelta(days=90):
        raise HTTPException(400,
                            "You can schedule up to 90 days ahead")
    row = models.ScheduledPost(
        user_id=user.telegram_id,
        text=(body.text or "").strip(),
        media_file_id=body.media_file_id,
        media_type=body.media_type, scheduled_at=at)
    db.add(row)
    db.commit()
    db.refresh(row)
    return scheduled_dict(row)


@app.get("/scheduled-posts")
def list_scheduled_posts(user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)):
    rows = db.query(models.ScheduledPost).filter_by(
        user_id=user.telegram_id).order_by(
        models.ScheduledPost.created_at.desc()).limit(50).all()
    return {"scheduled_posts": [scheduled_dict(r) for r in rows]}


@app.delete("/scheduled-posts/{row_id}")
def cancel_scheduled_post(row_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Cancel a pending scheduled post. Posted, failed and already
    cancelled rows cannot be cancelled."""
    row = db.get(models.ScheduledPost, row_id)
    if row is None or row.user_id != user.telegram_id:
        raise HTTPException(404, "Scheduled post not found")
    if row.status != "pending":
        raise HTTPException(400,
                            "Only a pending post can be cancelled")
    row.status = "cancelled"
    db.commit()
    return {"ok": True, "id": row_id, "status": "cancelled"}


def _find_adoptable_post(db, row):
    """Phase 180 (audit H9): the post a crashed sweep already
    created for this row — same author, same text and media,
    created at/after the scheduled time, and not already claimed
    by another scheduled row. None when no such post exists."""
    claimed = {r[0] for r in db.query(
        models.ScheduledPost.posted_post_id).filter(
        models.ScheduledPost.posted_post_id.isnot(None)).all()}
    q = db.query(models.Post).filter(
        models.Post.user_id == row.user_id,
        models.Post.caption == (row.text or ""),
        models.Post.is_deleted == False,
        models.Post.created_at >= row.scheduled_at)
    if row.media_file_id:
        q = q.filter(models.Post.media_file_id == row.media_file_id)
    else:
        q = q.filter(models.Post.media_file_id.is_(None))
    for post in q.order_by(models.Post.created_at.desc(),
                           models.Post.id.desc()).all():
        if post.id not in claimed:
            return post
    return None


def _publish_scheduled_row(db, row):
    """Publish one due row through the normal post path. On
    success the row is posted with its post id; on a screening
    rejection or any other failure it is failed with a short
    human message — and never retried automatically.

    Phase 180 (audit H9): crash-safe. The row is CLAIMED first
    (status -> "publishing", committed BEFORE register_post()),
    so a crash between the post commit and the row commit leaves
    a "publishing" row the next sweep ADOPTS (its post already
    exists — no second post, no second +10) instead of
    publishing again. A row whose post was never created is
    published for real. sync_mentions() is best-effort: the post
    is live by then, so a mention failure logs and the row still
    posts instead of failing a live post."""
    if row.status == "posted":
        return
    if row.status not in ("pending", "publishing"):
        return
    if row.status == "publishing":
        # A previous sweep crashed after the post was created:
        # adopt it (no additional points — register_post already
        # paid them) instead of publishing again.
        adopted = _find_adoptable_post(db, row)
        if adopted is not None:
            row.status = "posted"
            row.posted_post_id = adopted.id
            row.error = None
            db.commit()
            return
        # No post exists: the crash happened before
        # register_post() committed — publish for real below.
    else:
        row.status = "publishing"
        db.commit()
    user = db.get(models.User, row.user_id)
    if user is None:
        row.status = "failed"
        row.error = "Account no longer exists."
        db.commit()
        return
    ptype = row.media_type or "text"
    if ptype not in ("photo", "video", "text"):
        ptype = "text"
    # Phase 142: banned-word list — a scheduled post carrying
    # one fails with the same plain message (never auto-retried).
    if banned_word_in(db, row.text or ""):
        row.status = "failed"
        row.error = BANNED_WORD_MESSAGE
        db.commit()
        return
    try:
        if moderation.active() and ptype in ("photo", "video") \
                and row.media_file_id:
            verdict = _screen_file_id(ptype, row.media_file_id)
            if verdict != "clean":
                log_security_event(db, "screen_reject",
                                   actor_id=row.user_id, detail=
                                   f"{ptype} screened out ({verdict})")
                row.status = "failed"
                row.error = moderation.block_message(ptype, verdict)[:256]
                db.commit()
                return
        post, _, _ = register_post(db, user, ptype,
                                   row.media_file_id, row.text or "")
    except Exception:
        # register_post() threw — but it commits the post row
        # first, so the post may already be live. Adopt it when
        # it is; only fail the row when no post was created.
        # A failed row is never retried: the member sees the
        # reason and can delete or re-schedule it.
        db.rollback()
        adopted = _find_adoptable_post(db, row)
        if adopted is not None:
            row.status = "posted"
            row.posted_post_id = adopted.id
            row.error = None
            db.commit()
            return
        row.status = "failed"
        row.error = "Could not publish this post."
        db.commit()
        return
    # Phase 170: @mentions in a scheduled post — rows +
    # in-app record only; the bot push needs an async caller,
    # so a scheduled post's mention lands in the 🔔 list,
    # not as a bot message. (See PRD Phase 170.)
    # Phase 180: best-effort — the post is live, so a mention
    # failure must not fail the row (the old code did, leaving
    # a live post + a failed row).
    try:
        sync_mentions(db, row.user_id, post.id, None,
                      row.text or "", row.user_id)
    except Exception:
        logging.exception("scheduled post mentions failed for row %s",
                          row.id)
    row.status = "posted"
    row.posted_post_id = post.id
    row.error = None
    db.commit()


def _run_scheduled_sweep():
    """One sweep: publish every pending row whose time has come.
    Sync — the loop runs it in a thread so screening network
    calls never block the event loop. Phase 180 (audit H9):
    "publishing" rows are swept too — a crashed sweep's claimed
    row is adopted (its post exists) or published (it does not)
    on the next sweep, never duplicated."""
    now = datetime.utcnow()
    # Phase 186 (RLS H4): the sweep runs as the system (admin
    # bypass) — see the note above about scheduled publishes.
    with system_session() as db:
        rows = db.query(models.ScheduledPost).filter(
            models.ScheduledPost.status.in_(["pending", "publishing"]),
            models.ScheduledPost.scheduled_at <= now).order_by(
            models.ScheduledPost.scheduled_at.asc()) \
            .limit(100).all()  # Phase 315 bound
        for row in rows:
            _publish_scheduled_row(db, row)


async def _scheduled_posts_loop():
    """Wake every 60 seconds and sweep due scheduled posts."""
    while True:
        try:
            await asyncio.sleep(_SCHEDULER_INTERVAL_S)
            await asyncio.to_thread(_run_scheduled_sweep)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logging.exception("scheduled-posts sweep failed")
            # Phase 180 (audit M13): a sweep that dies before any
            # row is processed left no trace the admin could see —
            # only the server log. Persist it in the security log
            # so the Admin Panel shows it (one line, no traceback).
            await asyncio.to_thread(
                log_security_event, None, "server_error", None, None,
                f"scheduled-posts sweep failed: {exc}"[:512])


# ---------------------------------------------------------------------------
# Phase 141 (Phase 249: daily now): daily auto-backup — the full-site
# backup (Phase 107) sends itself to the owner's Telegram chat once
# a day, so the site is never more than 1 day from a restorable copy
# even if nobody remembers to take one by hand. An asyncio task wakes
# every hour and sends only when >= 1 day passed since the last
# successful auto send. The toggle + last-run timestamp live in
# app_settings (keys auto_backup_enabled / auto_backup_last_run),
# so they ride the normal backup and survive restarts — no new
# table, backup stays at 60 tables. The auto send never touches
# the manual backup rate limit ("backup" 10/h): it is a separate
# path. A failed send is logged (server_error + audit
# auto_backup_failed) and retried on the next hourly check —
# never a tight loop, never a crash. On the free Render plan the
# service sleeps when idle, so a due backup can land up to
# ~10 minutes late (the keepalive ping keeps it warm).
# ---------------------------------------------------------------------------
_AUTO_BACKUP_INTERVAL_S = 3600
_AUTO_BACKUP_PERIOD = timedelta(days=1)


def _set_app_setting(db, key, value):
    row = db.get(models.AppSetting, key)
    if row is None:
        row = models.AppSetting(key=key, value=value)
        db.add(row)
    else:
        row.value = value


def _auto_backup_enabled(db):
    """Default ON — the owner ordered the feature; the backup
    goes only to his own Telegram chat."""
    row = db.get(models.AppSetting, "auto_backup_enabled")
    return row is None or row.value != "0"


def _auto_backup_last_run(db):
    """Datetime of the last successful auto send, or None."""
    row = db.get(models.AppSetting, "auto_backup_last_run")
    if row is None or not row.value:
        return None
    try:
        return datetime.fromisoformat(row.value)
    except ValueError:
        return None


def _last_manual_backup_at(db):
    """Newest manual backup (download or Telegram send) from
    the audit log, or None. Phase 180 (audit M12): a manual
    backup taken minutes before a deploy must not trigger an
    auto-backup ~1 h later — the manual copy already covers
    the day."""
    row = db.query(models.AdminAuditLog).filter(
        models.AdminAuditLog.action.in_(
            ("backup_download", "backup_send"))).order_by(
        models.AdminAuditLog.id.desc()).first()
    return row.created_at if row is not None else None


def _auto_backup_due(db):
    if not _auto_backup_enabled(db):
        return False
    now = datetime.utcnow()
    last = _auto_backup_last_run(db)
    if last is not None and now - last < _AUTO_BACKUP_PERIOD:
        return False
    manual = _last_manual_backup_at(db)
    if manual is not None and now - manual < _AUTO_BACKUP_PERIOD:
        return False
    return True


def _auto_backup_next_due(db):
    cands = [d for d in (_auto_backup_last_run(db),
                         _last_manual_backup_at(db)) if d is not None]
    if not cands:
        return datetime.utcnow()
    return max(cands) + _AUTO_BACKUP_PERIOD


def _build_auto_backup():
    """Sync (runs in a thread): build the full backup bytes.
    Phase 164: encrypted when BACKUP_ENCRYPTION_KEY is set."""
    with system_session() as db:
        payload = _backup_payload(db)
    data, fname, encrypted = _backup_pack(payload, prefix="nexora-auto-backup")
    if not encrypted:
        sec_log.warning("auto-backup built UNENCRYPTED — set "
                        "BACKUP_ENCRYPTION_KEY")
    total = sum(len(v) for v in payload["tables"].values())
    return fname, data, total


def _record_auto_backup(sent, size, total, detail=None):
    """Sync (runs in a thread): record an auto-backup attempt."""
    owner_tid = settings.ADMIN_IDS[0] if settings.ADMIN_IDS else None
    with system_session() as db:
        if sent:
            _set_app_setting(db, "auto_backup_last_run",
                             datetime.utcnow().isoformat())
            owner = db.get(models.User, owner_tid) if owner_tid else None
            if owner is not None:
                _audit(db, owner, "auto_backup_send",
                       detail=f"{size} bytes, {total} rows")
            else:
                db.add(models.AdminAuditLog(
                    admin_id=owner_tid or 0, action="auto_backup_send",
                    detail=f"{size} bytes, {total} rows"))
        else:
            log_security_event(db, "server_error",
                               detail=detail or "Auto-backup send failed")
            db.add(models.AdminAuditLog(
                admin_id=owner_tid or 0, action="auto_backup_failed",
                detail=detail or "Telegram send failed"))
        db.commit()


def _stamp_auto_backup_attempt():
    """Sync (runs in a thread): stamp the auto-backup run BEFORE
    building/sending and return the PREVIOUS stamp (or None).
    Phase 180 (audit M12): a crash between the send and the
    success record then cannot re-send the same backup on the
    next hourly check — the stamp already says it ran."""
    with system_session() as db:
        prev = _auto_backup_last_run(db)
        _set_app_setting(db, "auto_backup_last_run",
                         datetime.utcnow().isoformat())
        db.commit()
        return prev


def _restore_auto_backup_stamp(prev):
    """Sync (runs in a thread): put auto_backup_last_run back to
    its previous value (or delete the key when there was none)
    after a failed build or send, so the next hourly check
    retries instead of waiting 1 day."""
    with system_session() as db:
        row = db.get(models.AppSetting, "auto_backup_last_run")
        if prev is None:
            if row is not None:
                db.delete(row)
        elif row is None:
            db.add(models.AppSetting(
                key="auto_backup_last_run", value=prev.isoformat()))
        else:
            row.value = prev.isoformat()
        db.commit()


async def _maybe_auto_backup(send_fn=None):
    """One auto-backup check: if due, build the full backup and
    send it to the owner's Telegram chat. True only when a backup
    was actually sent. Never raises.

    Phase 180 (audit M12): the run is stamped BEFORE building /
    sending, so a crash between the send and the success record
    cannot re-send the same backup; a failed build or send
    restores the previous stamp, so the next hourly check
    retries. A build crash is admin-visible (M13): it records
    auto_backup_failed + a server_error security-log row."""
    with system_session() as db:
        due = _auto_backup_due(db)
    if not due:
        return False
    owner_tid = settings.ADMIN_IDS[0] if settings.ADMIN_IDS else None
    if owner_tid is None:
        return False
    prev = await asyncio.to_thread(_stamp_auto_backup_attempt)
    try:
        fname, data, total = await asyncio.to_thread(_build_auto_backup)
    except Exception:
        await asyncio.to_thread(_restore_auto_backup_stamp, prev)
        await asyncio.to_thread(_record_auto_backup, False, 0, 0,
                                "Auto-backup build failed")
        return False
    send = send_fn or notify.send_document
    try:
        sent = await send(
            owner_tid, fname, data,
            caption="\U0001f4be Nexora daily auto-backup — every user, "
                    "post, comment, like, follow, design and message. "
                    "Keep this file safe: anyone holding it holds the "
                    "whole database.")
    except Exception:
        sent = False
    if not sent:
        await asyncio.to_thread(_restore_auto_backup_stamp, prev)
    await asyncio.to_thread(_record_auto_backup, sent, len(data), total)
    return bool(sent)


async def _auto_backup_loop():
    """Wake every hour and send the daily backup when due."""
    while True:
        try:
            await asyncio.sleep(_AUTO_BACKUP_INTERVAL_S)
            await _maybe_auto_backup()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logging.exception("auto-backup sweep failed")
            # Phase 180 (audit M13): same rule as the scheduled
            # sweep — a loop-level failure belongs in the security
            # log the Admin Panel shows, not just the server log.
            await asyncio.to_thread(
                log_security_event, None, "server_error", None, None,
                f"auto-backup loop failed: {exc}"[:512])


class PollVoteIn(BaseModel):
    option_id: int


@app.post("/posts/{post_id}/poll/vote")
def vote_poll(post_id: int, body: PollVoteIn,
              user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Vote once in a post's poll. A vote is final — members
    cannot change it once cast (documented in the PRD)."""
    _enforce_rate("poll_vote", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    # Phase 179 (audit H2): voting needs the same visibility as
    # reading — blocked, muted, or private-and-not-followed.
    _require_post_visible(db, user.telegram_id, p)
    poll = db.query(models.Poll).filter_by(post_id=p.id).first()
    if poll is None:
        raise HTTPException(404, "This post has no poll")
    opt = db.get(models.PollOption, body.option_id)
    if opt is None or opt.poll_id != poll.id:
        raise HTTPException(400, "That poll option does not exist")
    existing = db.query(models.PollVote).filter_by(
        poll_id=poll.id, user_id=user.telegram_id).first()
    if existing is not None:
        raise HTTPException(400, "You have already voted in this poll")
    db.add(models.PollVote(poll_id=poll.id, option_id=opt.id,
                           user_id=user.telegram_id))
    db.commit()
    return _poll_dict(db, p, viewer_id=user.telegram_id)


@app.post("/posts/{post_id}/view")
def view_post(post_id: int, user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Phase 31 (owner request): record a UNIQUE view of a post —
    the client fires this when a video actually starts playing.
    One row per (post, viewer): rewatches never inflate the count."""
    _enforce_rate("view", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    # Phase 179 (audit H2): a view is only recorded when the
    # viewer may see the post — otherwise Trending velocity
    # could be inflated by viewers who cannot see it. Checked
    # before recording, so a refused view leaves no PostView row.
    _require_post_visible(db, user.telegram_id, p)
    counted = _record_view(db, models.PostView, p.id, user.telegram_id)
    return {"views": db.query(models.PostView).filter_by(
        post_id=p.id).count(), "counted": counted}


def _record_view(db, model, fk_value, user_id):
    """Insert a unique-view row unless this viewer already has one.
    The model names its FK column after the content kind
    (post_id / design_id — the only non-user column besides id
    and created_at), which keeps this helper two lines long.
    Returns True when this call added the view."""
    fk_name = "post_id" if model is models.PostView else "design_id"
    existing = db.query(model).filter_by(
        **{fk_name: fk_value, "user_id": user_id}).first()
    if existing:
        return False
    db.add(model(**{fk_name: fk_value, "user_id": user_id}))
    try:
        db.commit()
    except Exception:
        db.rollback()
        return False
    return True


@app.post("/posts/{post_id}/save")
def toggle_save(post_id: int, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Bookmark toggle behind the video/post options menu (Save)."""
    p = get_live_post(db, post_id)
    # Phase 179 (audit H2): saving needs the same visibility as
    # reading — blocked, muted, or private-and-not-followed
    # (effective author: a repost resolves to its original).
    _require_post_visible(db, user.telegram_id, p)
    existing = db.query(models.SavedPost).filter_by(
        post_id=p.id, user_id=user.telegram_id).first()
    if existing:
        db.delete(existing)
        # Phase 175: unsaving also drops the post from every
        # collection of the saver — it is no longer saved.
        my_colls = [r[0] for r in db.query(
            models.SavedCollection.id).filter_by(
            user_id=user.telegram_id).all()]
        if my_colls:
            db.query(models.SavedCollectionPost).filter(
                models.SavedCollectionPost.post_id == p.id,
                models.SavedCollectionPost.collection_id.in_(
                    my_colls)).delete(synchronize_session=False)
        saved = False
    else:
        db.add(models.SavedPost(post_id=p.id, user_id=user.telegram_id))
        saved = True
    db.commit()
    return {"saved": saved, "post_id": p.id}


def _visible_post_page(db, viewer_id, fetch_batch, cursor, page=50):
    """Phase 184 (audit L3): cursor paging over saved/shared rows.
    fetch_batch(last_id, limit) returns [(source_id, post, ...), ...]
    newest-first. Fetch-then-filter, like /feed (Phase 179): keep
    pulling source batches until page+1 kept rows or exhaustion, so
    a page is full unless the source is done. The (page+1)th kept
    row is only a peek — its source id is next_cursor and it leads
    the next page, so nothing is shown twice and no page is empty.
    No cursor returns the first page, exactly as before."""
    keep = []
    last = cursor
    exhausted = False
    while len(keep) < page + 1 and not exhausted:
        batch = fetch_batch(last, page)
        if not batch:
            break
        if len(batch) < page:
            exhausted = True
        for row in batch:
            last = row[0]
            p = row[1]
            if p is None or p.is_deleted:
                continue
            if not _post_visible_to(db, viewer_id, p):
                continue
            keep.append(row)
            if len(keep) >= page + 1:
                break
    # The cursor is the LAST SHOWN row's source id (like /feed):
    # the next page filters id < cursor, so the peek row leads it.
    # (The peek only proves a next page exists.)
    next_cursor = keep[page - 1][0] if len(keep) > page else None
    return keep[:page], next_cursor


@app.get("/me/saved")
def my_saved(user: models.User = Depends(current_user),
             cursor: int = 0,
             db: Session = Depends(get_db)):
    # Phase 179 (audit M4): 240/h per member — the Saved view
    # loads once per visit, far below this.
    _enforce_rate("saved", f"u{user.telegram_id}")

    def _batch(last, limit):
        q = db.query(models.SavedPost).filter_by(
            user_id=user.telegram_id)
        if last:
            q = q.filter(models.SavedPost.id < last)
        rows = q.order_by(models.SavedPost.id.desc()) \
            .limit(limit).all()
        return [(r.id, db.get(models.Post, r.post_id)) for r in rows]
    # Phase 178 (audit H5): saved ORIGINAL posts get the same
    # visibility rules as the feed — blocked (either way), muted,
    # or private-and-not-followed authors stay hidden. The check
    # lives in _visible_post_page now (via _post_visible_to);
    # repost rows are covered by post_dict's own check.
    kept, next_cursor = _visible_post_page(
        db, user.telegram_id, _batch, cursor)
    return {"posts": _post_list(
        db, [p for _, p in kept], user.telegram_id),
        "next_cursor": next_cursor}


class CollectionIn(BaseModel):
    name: str = Field(default="", max_length=50)


class CollectionPostIn(BaseModel):
    post_id: int = 0


def _get_my_collection(db, user_id, cid):
    """Phase 175: the caller's own collection, or 404 — a missing
    id and someone else's id look the same."""
    coll = db.get(models.SavedCollection, cid)
    if coll is None or coll.user_id != user_id:
        raise HTTPException(404, "Collection not found")
    return coll


def _clean_collection_name(db, user_id, name, exclude_id=None):
    """Phase 175: a trimmed 1-50 char name, unique per member
    (case-insensitive)."""
    name = (name or "").strip()
    if not name or len(name) > 50:
        raise HTTPException(
            400, "Collection name must be 1–50 characters")
    q = db.query(models.SavedCollection).filter_by(user_id=user_id)
    if exclude_id is not None:
        q = q.filter(models.SavedCollection.id != exclude_id)
    for c in q.all():
        if c.name.lower() == name.lower():
            raise HTTPException(
                400, "You already have a collection with that name")
    return name


def _saved_cover_file_id(db, viewer_id, post_ids):
    """Phase 285: the tile cover — the newest visible item's image
    (album first photo, photo file, or a video's thumbnail). Rows
    the viewer may no longer see (blocked/muted/private/deleted)
    never become a cover."""
    for pid in post_ids:
        p = db.get(models.Post, pid)
        if p is None or p.is_deleted:
            continue
        if not _post_visible_to(db, viewer_id, p):
            continue
        eff = db.get(models.Post, p.repost_of_id) \
            if getattr(p, "repost_of_id", None) else p
        if eff is None or eff.is_deleted:
            continue
        for m in _post_media_list(db, eff):
            if m["media_type"] == "photo":
                return m["file_id"]
        if eff.type == "photo" and eff.media_file_id:
            return eff.media_file_id
        if getattr(eff, "thumb_file_id", None):
            return eff.thumb_file_id
    return None


def _collection_dict(db, coll, has_post=None, viewer_id=None):
    # Phase 184 (audit L2): the count joins Post.is_deleted, so it
    # matches the list get_collection shows (deleted posts are
    # filtered there — the chip used to count them too).
    n = db.query(models.SavedCollectionPost).join(
        models.Post,
        models.SavedCollectionPost.post_id == models.Post.id).filter(
        models.SavedCollectionPost.collection_id == coll.id,
        models.Post.is_deleted == False).count()
    cover_ids = [r[0] for r in db.query(
        models.SavedCollectionPost.post_id).filter_by(
        collection_id=coll.id).order_by(
        models.SavedCollectionPost.id.desc()).limit(50).all()]
    d = {"id": coll.id, "name": coll.name, "post_count": n,
         "cover_file_id": _saved_cover_file_id(
             db, viewer_id, cover_ids),
         "created_at": coll.created_at.isoformat()
         if coll.created_at else None}
    if has_post is not None:
        d["has_post"] = coll.id in has_post
    return d


@app.post("/saved/collections")
def create_collection(body: CollectionIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 175: create a collection (max 20 per member)."""
    me = user.telegram_id
    if db.query(models.SavedCollection).filter_by(
            user_id=me).count() >= 20:
        raise HTTPException(
            400, "You can have up to 20 collections")
    name = _clean_collection_name(db, me, body.name)
    coll = models.SavedCollection(user_id=me, name=name)
    db.add(coll)
    db.commit()
    db.refresh(coll)
    return _collection_dict(db, coll, viewer_id=me)


@app.get("/saved/collections")
def list_collections(post_id: int = 0,
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Phase 175: my collections, newest first. With ?post_id=N
    each entry also says whether that post is in it (the
    save-to-collection picker)."""
    # Phase 179 (audit M4): "saved" budget, shared with /me/saved
    # and /me/shared — the picker loads it per post open.
    _enforce_rate("saved", f"u{user.telegram_id}")
    rows = db.query(models.SavedCollection).filter_by(
        user_id=user.telegram_id) \
        .order_by(models.SavedCollection.id.desc()) \
        .limit(200).all()  # Phase 315 bound
    has_post = None
    if post_id:
        has_post = {r[0] for r in db.query(
            models.SavedCollectionPost.collection_id).filter(
            models.SavedCollectionPost.post_id == post_id,
            models.SavedCollectionPost.collection_id.in_(
                [c.id for c in rows] or [-1])).all()}
    # Phase 285: the All saved tile needs its real count + cover.
    all_n = db.query(models.SavedPost).join(
        models.Post,
        models.SavedPost.post_id == models.Post.id).filter(
        models.SavedPost.user_id == user.telegram_id,
        models.Post.is_deleted == False).count()
    all_ids = [r[0] for r in db.query(models.SavedPost.post_id)
               .filter_by(user_id=user.telegram_id)
               .order_by(models.SavedPost.id.desc())
               .limit(50).all()]
    return {"collections": [
                _collection_dict(db, c, has_post,
                                 viewer_id=user.telegram_id)
                for c in rows],
            "all_saved": {
                "post_count": all_n,
                "cover_file_id": _saved_cover_file_id(
                    db, user.telegram_id, all_ids)}}


@app.get("/saved/collections/{cid}")
def get_collection(cid: int,
                   cursor: int = 0,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 175: one collection with its posts (most recently
    added first, deleted posts excluded)."""
    # Phase 179 (audit M4): "saved" budget (see list_collections).
    _enforce_rate("saved", f"u{user.telegram_id}")
    coll = _get_my_collection(db, user.telegram_id, cid)

    def _batch(last, limit):
        q = db.query(models.SavedCollectionPost).filter_by(
            collection_id=cid)
        if last:
            q = q.filter(models.SavedCollectionPost.id < last)
        rows = q.order_by(models.SavedCollectionPost.id.desc()) \
            .limit(limit).all()
        return [(r.id, db.get(models.Post, r.post_id)) for r in rows]
    # Phase 178 (audit H5): same visibility filter as Saved —
    # a collection must not resurrect a post the viewer may
    # no longer see (blocked / muted / private author) — now
    # inside _visible_post_page (Phase 184, audit L3).
    kept, next_cursor = _visible_post_page(
        db, user.telegram_id, _batch, cursor)
    out = _collection_dict(db, coll, viewer_id=user.telegram_id)
    out["posts"] = _post_list(
        db, [p for _, p in kept], user.telegram_id)
    out["next_cursor"] = next_cursor
    return out


@app.patch("/saved/collections/{cid}")
def rename_collection(cid: int, body: CollectionIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 175: rename my collection."""
    coll = _get_my_collection(db, user.telegram_id, cid)
    coll.name = _clean_collection_name(
        db, user.telegram_id, body.name, exclude_id=cid)
    db.commit()
    db.refresh(coll)
    return _collection_dict(db, coll, viewer_id=user.telegram_id)


@app.delete("/saved/collections/{cid}")
def delete_collection(cid: int,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 175: delete my collection — its posts stay bookmarked
    in All saved; only the membership rows go."""
    coll = _get_my_collection(db, user.telegram_id, cid)
    db.query(models.SavedCollectionPost).filter_by(
        collection_id=cid).delete(synchronize_session=False)
    db.delete(coll)
    db.commit()
    return {"deleted": True}


@app.post("/saved/collections/{cid}/posts")
def add_to_collection(cid: int, body: CollectionPostIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 175: save a post into my collection. Saving to a
    collection also bookmarks the post (a duplicate add is a
    no-op, not an error)."""
    coll = _get_my_collection(db, user.telegram_id, cid)
    p = get_live_post(db, body.post_id)
    # Phase 179 (audit H2): filing needs the same visibility as
    # reading — checked before the already-filed early return,
    # so an invisible post cannot be (re-)confirmed as saved.
    _require_post_visible(db, user.telegram_id, p)
    existing = db.query(models.SavedCollectionPost).filter_by(
        collection_id=cid, post_id=p.id).first()
    if existing:
        return {"added": False, "saved": True}
    if db.query(models.SavedPost).filter_by(
            post_id=p.id, user_id=user.telegram_id).first() is None:
        db.add(models.SavedPost(post_id=p.id,
                                user_id=user.telegram_id))
    db.add(models.SavedCollectionPost(collection_id=cid, post_id=p.id))
    db.commit()
    return {"added": True, "saved": True}


@app.delete("/saved/collections/{cid}/posts/{post_id}")
def remove_from_collection(cid: int, post_id: int,
                           user: models.User = Depends(current_user),
                           db: Session = Depends(get_db)):
    """Phase 175: remove a post from my collection. The post stays
    bookmarked in All saved. Removing a post that is not in the
    collection is a no-op."""
    coll = _get_my_collection(db, user.telegram_id, cid)
    n = db.query(models.SavedCollectionPost).filter_by(
        collection_id=cid, post_id=post_id) \
        .delete(synchronize_session=False)
    db.commit()
    return {"removed": n > 0}



# ---------------------------------------------------------------------------
# Phase 199: Portfolio — a member's showcase page (owner pick:
# sample #1 Organic Clay, Nov 27). One portfolio per member
# (about, role, cover photo, enabled flag) + work-sample items
# (post / design / project). Invisible everywhere until the
# owner turns it on in Settings; the profile then shows a
# Profile/Portfolio dropdown, defaulting to Profile. No points,
# no payments. Visibility reuses the Phase 136/174 rules.
# ---------------------------------------------------------------------------

# Phase 216: the 10 visiting-card template ids — the
# Portfolio editor dropdown lists these NAMES, in this order:
# Jalilian Gold, KAYSA, Maxwell Gold, Karnabhushanam,
# Royal Monogram, Laeeq Gold, Masum Rana, Larana, Beige Wave,
# Royal Crown. A QR area exists on designs 6 & 7 in the
# references; the card OMITS it (no real QR is feasible on a
# card viewed by another member — /me/qr-token only issues the
# caller's own token — and a fake QR must never be rendered).
CARD_DESIGN_IDS = ("jalilian-gold", "kaysa", "maxwell-gold",
                   "karnabhushanam", "royal-monogram", "laeeq-gold",
                   "masum-rana", "larana", "beige-wave", "royal-crown")


class PortfolioIn(BaseModel):
    about: str = Field(default="", max_length=1000)
    role: str = Field(default="", max_length=100)
    cover_file_id: Optional[str] = Field(default=None, max_length=256)
    enabled: bool = False
    card_design: str = Field(default="jalilian-gold", max_length=32)
    card_phone: str = Field(default="", max_length=64)
    card_email: str = Field(default="", max_length=128)
    card_website: str = Field(default="", max_length=256)
    card_address: str = Field(default="", max_length=256)


class PortfolioItemIn(BaseModel):
    kind: str = Field(default="post", max_length=16)
    ref_id: Optional[int] = None
    title: str = Field(default="", max_length=100)
    image_file_id: Optional[str] = Field(default=None, max_length=256)


class PortfolioReorderIn(BaseModel):
    item_ids: list = Field(default_factory=list)


def _portfolio_enabled(db, user_id):
    """True when user_id has a portfolio AND turned it on."""
    pf = db.query(models.Portfolio).filter_by(user_id=user_id).first()
    return bool(pf is not None and pf.enabled)


def _get_my_portfolio(db, user_id):
    """My portfolio row, creating the (disabled) row on first use
    so the editor always has something to save into."""
    pf = db.query(models.Portfolio).filter_by(user_id=user_id).first()
    if pf is None:
        pf = models.Portfolio(user_id=user_id)
        db.add(pf)
        db.commit()
        db.refresh(pf)
    return pf


def _own_media_file_ids(db, user_id):
    """Every Telegram file_id the member already owns — their
    posts (single + album media), photos they sent in DMs, and
    their profile/cover photo, plus photos they uploaded fresh
    to their own portfolio (cover + work samples, Phase 204).
    Portfolio covers and project thumbnails must come from
    this set."""
    ids = set()
    for (fid,) in db.query(models.Post.media_file_id).filter_by(
            user_id=user_id).all():
        if fid:
            ids.add(fid)
    for (fid,) in db.query(models.Post.thumb_file_id).filter_by(
            user_id=user_id).all():
        if fid:
            ids.add(fid)
    post_ids = [r[0] for r in db.query(models.Post.id).filter_by(
        user_id=user_id).all()]
    if post_ids:
        for (fid,) in db.query(models.PostMedia.file_id).filter(
                models.PostMedia.post_id.in_(post_ids)).all():
            if fid:
                ids.add(fid)
    for (fid,) in db.query(models.Message.media_file_id).filter_by(
            sender_id=user_id).all():
        if fid:
            ids.add(fid)
    u = db.get(models.User, user_id)
    if u is not None:
        if u.photo_file_id:
            ids.add(u.photo_file_id)
        if u.cover_file_id:
            ids.add(u.cover_file_id)
    # Phase 204: a photo the member uploaded fresh to their own
    # portfolio (cover or work sample) is one of their own photos
    # too — otherwise saving the portfolio after a fresh cover
    # upload would 400 on its own cover_file_id.
    pf = db.query(models.Portfolio).filter_by(user_id=user_id).first()
    if pf is not None:
        if pf.cover_file_id:
            ids.add(pf.cover_file_id)
        for (fid,) in db.query(
                models.PortfolioItem.image_file_id).filter_by(
                portfolio_id=pf.id).all():
            if fid:
                ids.add(fid)
    return ids


def _portfolio_visible_to(db, viewer_id, owner_id):
    """May viewer_id see owner_id's portfolio at all? Same three
    rules as post visibility: no block either way, not muted by
    the viewer, and a private owner must be followed (own
    portfolio always passes)."""
    if viewer_id == owner_id:
        return True
    if (_blocked_by(db, owner_id, viewer_id)
            or _blocked_by(db, viewer_id, owner_id)):
        return False
    if _muted_by(db, viewer_id, owner_id):
        return False
    return _can_see_posts(db, viewer_id, owner_id)


def _portfolio_item_dict(db, viewer_id, it):
    """One work sample, resolved for the viewer: a post item
    whose post was deleted (or is no longer visible) drops
    out; a design item whose design is gone drops out too.
    Returns None for a dropped item."""
    if it.kind == "post":
        p = db.get(models.Post, it.ref_id) if it.ref_id else None
        if p is None or p.is_deleted:
            return None
        if not _post_visible_to(db, viewer_id, p):
            return None
    elif it.kind == "design":
        if db.get(models.Design, it.ref_id) is None:
            return None
    return {"id": it.id, "kind": it.kind, "ref_id": it.ref_id,
            "title": it.title or "",
            "image_file_id": it.image_file_id}


def _portfolio_out(db, viewer_id, pf):
    """The public shape of a portfolio (owner fields + resolved
    items in position order)."""
    owner = db.get(models.User, pf.user_id)
    items = db.query(models.PortfolioItem).filter_by(
        portfolio_id=pf.id).order_by(
        models.PortfolioItem.position,
        models.PortfolioItem.id).all()
    out_items = []
    for it in items:
        d = _portfolio_item_dict(db, viewer_id, it)
        if d is not None:
            out_items.append(d)
    return {
        "user_id": pf.user_id,
        "first_name": owner.first_name if owner else "",
        "username": owner.username if owner else None,
        "photo_file_id": owner.photo_file_id if owner else None,
        "is_verified": bool(owner) and _verified(owner),
        "about": pf.about or "",
        "role": (pf.role or "").replace("Markerter", "Marketer"),
        "cover_file_id": pf.cover_file_id,
        "enabled": bool(pf.enabled),
        "card_design": pf.card_design or "jalilian-gold",
        "card_phone": pf.card_phone or "",
        "card_email": pf.card_email or "",
        "card_website": pf.card_website or "",
        "card_address": pf.card_address or "",
        "items": out_items,
        # Phase 356: real stats for the mockup stat cards.
        "followers": db.query(models.Follow).filter_by(
            following_id=pf.user_id).count() + (
            OFFICIAL_FOLLOWER_BASE if pf.user_id == OFFICIAL_ID else 0),
        "following_count": db.query(models.Follow).filter_by(
            follower_id=pf.user_id).count(),
        "posts": db.query(models.Post).filter_by(
            user_id=pf.user_id, is_deleted=False).filter(
            models.Post.type != "repost").count(),
    }


@app.get("/users/{telegram_id}/portfolio")
def get_user_portfolio(telegram_id: int,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 199: one member's public portfolio. 404 when there
    is no portfolio, it is switched off, or the viewer may not
    see this member (block either way, muted, private and not
    followed) — the same hiding as the profile itself."""
    _enforce_rate("user_posts", f"u{user.telegram_id}")
    target = db.get(models.User, telegram_id)
    if target is None:
        raise HTTPException(404, "User not found")
    pf = db.query(models.Portfolio).filter_by(
        user_id=telegram_id).first()
    if pf is None or not pf.enabled:
        raise HTTPException(404, "Portfolio not available")
    if not _portfolio_visible_to(db, user.telegram_id, telegram_id):
        raise HTTPException(404, "Portfolio not available")
    return _portfolio_out(db, user.telegram_id, pf)


@app.get("/me/portfolio")
def get_my_portfolio(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Phase 199: my own portfolio for the editor — even while
    disabled, so the owner can fill it in before turning it on."""
    _enforce_rate("user_posts", f"u{user.telegram_id}")
    pf = db.query(models.Portfolio).filter_by(
        user_id=user.telegram_id).first()
    if pf is None:
        return {"user_id": user.telegram_id,
                "first_name": user.first_name,
                "username": user.username,
                "photo_file_id": user.photo_file_id,
                "is_verified": _verified(user),
                "about": "", "role": "", "cover_file_id": None,
                "enabled": False, "card_design": "jalilian-gold",
                "card_phone": "", "card_email": "", "card_website": "",
                "card_address": "", "items": []}
    return _portfolio_out(db, user.telegram_id, pf)


@app.post("/me/portfolio")
def save_my_portfolio(body: PortfolioIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 199: save my portfolio (about, role, cover, on/off).
    About/role go through the banned-word list; the cover must
    be one of my own photos (pick-from-own-content)."""
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    if banned_word_in(db, body.about) or banned_word_in(db, body.role):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    if body.cover_file_id:
        if body.cover_file_id not in _own_media_file_ids(
                db, user.telegram_id):
            raise HTTPException(
                400, "Cover photo must be one of your own photos")
    if body.card_design not in CARD_DESIGN_IDS:
        raise HTTPException(400, "Unknown visiting-card design")
    pf = _get_my_portfolio(db, user.telegram_id)
    pf.about = (body.about or "").strip()
    pf.role = (body.role or "").strip()
    pf.cover_file_id = body.cover_file_id or None
    pf.enabled = bool(body.enabled)
    pf.card_design = body.card_design
    pf.card_phone = (body.card_phone or "").strip()
    pf.card_email = (body.card_email or "").strip()
    pf.card_website = (body.card_website or "").strip()
    pf.card_address = (body.card_address or "").strip()
    db.commit()
    db.refresh(pf)
    return _portfolio_out(db, user.telegram_id, pf)


@app.post("/me/portfolio/cover/upload")
async def upload_portfolio_cover(file: UploadFile = File(...),
                                 x_upload_id: Optional[str] = Header(None),
                                 user: models.User = Depends(current_user),
                                 db: Session = Depends(get_db)):
    """Phase 204 (owner): the portfolio cover comes FRESH from
    the phone gallery — not from previous posts/designs. The
    photo is screened exactly like a post, then set as the
    cover at once. It cannot go through save_my_portfolio: a
    freshly staged file_id is never in _own_media_file_ids,
    so that path would 400 on its own cover. Videos are
    refused before any upload."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(
            400, "Please choose a photo (JPG, PNG, WebP or HEIC)")
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    _, file_id = await _telegram_upload_or_400(user, file)
    pf = _get_my_portfolio(db, user.telegram_id)
    pf.cover_file_id = file_id
    db.commit()
    db.refresh(pf)
    body = _portfolio_out(db, user.telegram_id, pf)
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/me/portfolio/items/upload")
async def upload_portfolio_item(file: UploadFile = File(...),
                                title: str = Form(""),
                                x_upload_id: Optional[str] = Header(None),
                                user: models.User = Depends(current_user),
                                db: Session = Depends(get_db)):
    """Phase 204 (owner): a work sample comes FRESH from the
    phone gallery — not from previous posts/designs. The photo
    is screened exactly like a post, then saved as a project
    sample (max 20, same cap as the picker path)."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(
            400, "Please choose a photo (JPG, PNG, WebP or HEIC)")
    title = (title or "").strip()
    if not title:
        raise HTTPException(400, "A work sample needs a title")
    if banned_word_in(db, title):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    pf = _get_my_portfolio(db, user.telegram_id)
    if db.query(models.PortfolioItem).filter_by(
            portfolio_id=pf.id).count() >= 20:
        raise HTTPException(400, "You can have up to 20 work samples")
    _, file_id = await _telegram_upload_or_400(user, file)
    last = db.query(models.PortfolioItem).filter_by(
        portfolio_id=pf.id).order_by(
        models.PortfolioItem.position.desc()).first()
    pos = (last.position + 1) if last is not None else 0
    it = models.PortfolioItem(portfolio_id=pf.id, kind="project",
                              ref_id=None, title=title[:100],
                              image_file_id=file_id, position=pos)
    db.add(it)
    db.commit()
    db.refresh(it)
    body = {"id": it.id, "kind": it.kind, "ref_id": it.ref_id,
            "title": it.title, "image_file_id": it.image_file_id}
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/me/portfolio/items")
def add_portfolio_item(body: PortfolioItemIn,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 199: add one work sample (max 20). A post item
    must be one of my own live posts (image from the post —
    the thumb for a video post); a design item must be a real
    design (image from it); a project item needs a title and
    a photo of my own."""
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    if body.kind not in ("post", "design", "project"):
        raise HTTPException(400, "kind must be post, design or project")
    pf = _get_my_portfolio(db, user.telegram_id)
    if db.query(models.PortfolioItem).filter_by(
            portfolio_id=pf.id).count() >= 20:
        raise HTTPException(400, "You can have up to 20 work samples")
    title = (body.title or "").strip()
    image_file_id = None
    if body.kind == "post":
        if not body.ref_id:
            raise HTTPException(400, "A post sample needs a post")
        p = db.get(models.Post, body.ref_id)
        if p is None or p.is_deleted or p.user_id != user.telegram_id:
            raise HTTPException(404, "Post not found")
        if p.type == "video":
            image_file_id = p.thumb_file_id
        else:
            image_file_id = p.media_file_id
        if not image_file_id:
            raise HTTPException(
                400, "That post has no photo to show")
        if not title:
            title = (p.caption or "").strip()[:60] or "Post"
    elif body.kind == "design":
        if not body.ref_id:
            raise HTTPException(400, "A design sample needs a design")
        d = db.get(models.Design, body.ref_id)
        if d is None:
            raise HTTPException(404, "Design not found")
        image_file_id = d.image_file_id
        if not title:
            title = (d.prompt or "").strip()[:60] or "Design"
    else:  # project
        if not title:
            raise HTTPException(400, "A project sample needs a title")
        if not body.image_file_id:
            raise HTTPException(400, "A project sample needs a photo")
        if body.image_file_id not in _own_media_file_ids(
                db, user.telegram_id):
            raise HTTPException(
                400, "Project photo must be one of your own photos")
        image_file_id = body.image_file_id
    if banned_word_in(db, title):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    last = db.query(models.PortfolioItem).filter_by(
        portfolio_id=pf.id).order_by(
        models.PortfolioItem.position.desc()).first()
    pos = (last.position + 1) if last is not None else 0
    it = models.PortfolioItem(portfolio_id=pf.id, kind=body.kind,
                              ref_id=body.ref_id, title=title[:100],
                              image_file_id=image_file_id,
                              position=pos)
    db.add(it)
    db.commit()
    db.refresh(it)
    return {"id": it.id, "kind": it.kind, "ref_id": it.ref_id,
            "title": it.title, "image_file_id": it.image_file_id}


@app.delete("/me/portfolio/items/{item_id}")
def remove_portfolio_item(item_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Phase 199: remove one work sample from my portfolio."""
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    pf = db.query(models.Portfolio).filter_by(
        user_id=user.telegram_id).first()
    if pf is None:
        raise HTTPException(404, "Work sample not found")
    it = db.query(models.PortfolioItem).filter_by(
        id=item_id, portfolio_id=pf.id).first()
    if it is None:
        raise HTTPException(404, "Work sample not found")
    db.delete(it)
    db.commit()
    return {"removed": True}


@app.post("/me/portfolio/items/reorder")
def reorder_portfolio_items(body: PortfolioReorderIn,
                            user: models.User = Depends(current_user),
                            db: Session = Depends(get_db)):
    """Phase 199: reorder my work samples — item_ids is the full
    new order; anything missing or foreign is a 400."""
    _enforce_rate("portfolio", f"u{user.telegram_id}")
    pf = db.query(models.Portfolio).filter_by(
        user_id=user.telegram_id).first()
    mine = {it.id for it in db.query(models.PortfolioItem).filter_by(
        portfolio_id=pf.id).all()} if pf is not None else set()
    ids = [int(i) for i in (body.item_ids or [])]
    if set(ids) != mine or len(ids) != len(set(ids)):
        raise HTTPException(
            400, "item_ids must list all of your work samples once")
    for pos, item_id in enumerate(ids):
        db.query(models.PortfolioItem).filter_by(id=item_id).update(
            {"position": pos}, synchronize_session=False)
    db.commit()
    return {"reordered": True, "count": len(ids)}


def _presence361(u):
    """Phase 361: coarse, privacy-safe presence bucket from the
    real last_seen_at — never an exact time. Only shown to
    members who follow this person (see callers)."""
    seen = getattr(u, "last_seen_at", None)
    if not seen:
        return None
    age = (datetime.utcnow() - seen).total_seconds()
    if age <= 600:
        return "active_now"
    if age <= 86400:
        return "active_today"
    return None


@app.get("/me/following")
def my_following(limit: int = 100, offset: int = 0,
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """People the viewer follows — the share picker's default list."""
    limit, offset = _page395(limit, offset, 100, 200)
    rows = db.query(models.User).join(
        models.Follow, models.Follow.following_id == models.User.telegram_id) \
        .filter(models.Follow.follower_id == user.telegram_id,
                models.User.telegram_id != OFFICIAL_ID) \
        .order_by(models.User.first_name, models.User.telegram_id) \
        .offset(offset).limit(limit + 1).all()
    _has = len(rows) > limit; rows = rows[:limit]
    return {"has_more": _has, "next_offset": offset + limit,
            "users": [{
        "telegram_id": u.telegram_id, "first_name": u.first_name,
        "username": u.username, "is_verified": _verified(u),
        "photo_file_id": u.photo_file_id,
        "presence": _presence361(u),
    } for u in rows]}


def _follow_list_visible(db, viewer_id, target_id):
    """Phase 184 (audit L9): who may see target's follow lists —
    blocked either way -> 404 (same hiding as public_profile);
    a private account's lists are followers-only; your own lists
    are always visible. Returns the target user, or raises 404."""
    target = db.get(models.User, target_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if (_blocked_by(db, target_id, viewer_id)
            or _blocked_by(db, viewer_id, target_id)):
        raise HTTPException(404, "User not found")
    if (getattr(target, "is_private", False)
            and target_id != viewer_id
            and db.query(models.Follow).filter_by(
                follower_id=viewer_id,
                following_id=target_id).first() is None):
        raise HTTPException(404, "User not found")
    return target


def _follow_list_user(db, viewer_id, u):
    """One list member: avatar + name + follow state (whether the
    viewer follows them)."""
    return {"telegram_id": u.telegram_id, "first_name": u.first_name,
            "username": u.username, "is_verified": _verified(u),
            "verified": _verified(u),
            "photo_file_id": u.photo_file_id,
            "following": (foll := db.query(models.Follow).filter_by(
                follower_id=viewer_id,
                following_id=u.telegram_id).first() is not None),
            # Phase 361: presence only for people the viewer
            # follows (or themself) — never for strangers.
            "presence": _presence361(u) if (
                foll or u.telegram_id == viewer_id) else None,
            "is_self": u.telegram_id == viewer_id}


@app.get("/users/{telegram_id}/followers")
def user_followers(telegram_id: int, limit: int = 100, offset: int = 0,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 184 (audit L9): who follows this member — avatar +
    name + follow state, name-sorted, capped at 100 like the
    existing following endpoint. Private -> followers only;
    blocked either way -> 404 (see _follow_list_visible)."""
    _follow_list_visible(db, user.telegram_id, telegram_id)
    rows = db.query(models.User).join(
        models.Follow,
        models.Follow.follower_id == models.User.telegram_id) \
        .filter(models.Follow.following_id == telegram_id) \
        .order_by(models.User.first_name, models.User.telegram_id) \
        .offset(max(0, offset)).limit(max(1, min(limit, 200)) + 1).all()
    _has = len(rows) > max(1, min(limit, 200))
    rows = rows[:max(1, min(limit, 200))]
    return {"has_more": _has, "next_offset": max(0, offset) + len(rows),
            "users": [_follow_list_user(db, user.telegram_id, u)
                      for u in rows]}


@app.get("/users/{telegram_id}/following")
def user_following(telegram_id: int, limit: int = 100, offset: int = 0,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 184 (audit L9): who this member follows — same
    shape and visibility rules as /followers."""
    _follow_list_visible(db, user.telegram_id, telegram_id)
    rows = db.query(models.User).join(
        models.Follow,
        models.Follow.following_id == models.User.telegram_id) \
        .filter(models.Follow.follower_id == telegram_id) \
        .order_by(models.User.first_name, models.User.telegram_id) \
        .offset(max(0, offset)).limit(max(1, min(limit, 200)) + 1).all()
    _has = len(rows) > max(1, min(limit, 200))
    rows = rows[:max(1, min(limit, 200))]
    return {"has_more": _has, "next_offset": max(0, offset) + len(rows),
            "users": [_follow_list_user(db, user.telegram_id, u)
                      for u in rows]}


class ShareIn(BaseModel):
    to_user_id: int


@app.post("/posts/{post_id}/share")
async def share_post(post_id: int, body: ShareIn,
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("share", f"u{user.telegram_id}")
    """Send a post to another member inside the app (owner request,
    Oct 31): it lands in their 'Shared with me' inbox and they get a
    bot notification."""
    p = get_live_post(db, post_id)
    # Phase 179 (audit H4): the SHARER must see the post too —
    # sharing by ID was a complete bypass (only the sharer/
    # recipient block was checked). A sharer who cannot see the
    # post cannot share it, whatever the recipient may see.
    _require_post_visible(db, user.telegram_id, p)
    if body.to_user_id == user.telegram_id:
        raise HTTPException(400, "You cannot share to yourself")
    target = db.get(models.User, body.to_user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if _blocked_by(db, body.to_user_id, user.telegram_id) \
            or _blocked_by(db, user.telegram_id, body.to_user_id):
        raise HTTPException(403, "This member is not available")
    db.add(models.PostShare(post_id=p.id, from_user_id=user.telegram_id,
                            to_user_id=body.to_user_id))
    db.commit()
    snippet = (p.caption or "")[:80]
    await notify.notify_user(
        db, body.to_user_id, "share",
        f"\U0001F4E4 {user.first_name} shared a "
        f"{'video' if p.type == 'video' else 'post'} with you in "
        f"Nexora Social{f': {snippet}' if snippet else ''}")
    notify.record(db, body.to_user_id, "share",
                  actor_id=user.telegram_id, post_id=p.id)
    return {"ok": True, "post_id": p.id, "to_user_id": body.to_user_id}


@app.get("/me/shared")
def my_shared(user: models.User = Depends(current_user),
              cursor: int = 0,
              db: Session = Depends(get_db)):
    # Phase 179 (audit M4): "saved" budget (see list_collections).
    # Phase 179 (audit H4): post_dict hides a shared repost of an
    # invisible original, but a shared ORIGINAL renders
    # unconditionally — hence the _post_visible_to filter below.
    # The test proves it end to end.
    _enforce_rate("saved", f"u{user.telegram_id}")

    def _batch(last, limit):
        q = db.query(models.PostShare).filter_by(
            to_user_id=user.telegram_id)
        if last:
            q = q.filter(models.PostShare.id < last)
        rows = q.order_by(models.PostShare.id.desc()) \
            .limit(limit).all()
        return [(r.id, db.get(models.Post, r.post_id), r)
                for r in rows]
    # Phase 179 (audit H4): post_dict hides only reposts of
    # invisible originals — a shared ORIGINAL needs the same
    # visibility check here (as /me/saved does), or a private
    # post shared by a follower to a non-follower displays.
    # The check now lives in _visible_post_page (Phase 184,
    # audit L3); post_dict's own repost check still applies
    # per row below.
    kept, next_cursor = _visible_post_page(
        db, user.telegram_id, _batch, cursor)
    out = []
    for _sid, p, s in kept:
        sender = db.get(models.User, s.from_user_id)
        # Phase 177: resolve reposts with the viewer, so a
        # shared repost of a blocked author stays hidden.
        d = post_dict(db, p,
                      liked=_eff_id(p) in liked_ids(db, user.telegram_id, [p]),
                      saved=_eff_id(p) in saved_ids(db, user.telegram_id, [p]),
                      reposted_by_me=_eff_id(p) in reposted_ids(db, user.telegram_id, [p]),
                      viewer_id=user.telegram_id)
        if d is None:
            continue
        d["shared_by_id"] = s.from_user_id
        d["shared_by_name"] = sender.first_name if sender else ""
        d["shared_at"] = s.created_at.isoformat() if s.created_at else None
        out.append(d)
    return {"posts": out, "next_cursor": next_cursor}


class CommentIn(BaseModel):
    text: str = Field(max_length=1000)
    parent_id: Optional[int] = None  # Phase 118: reply target


def comment_dict(db, cm, reply_count=0, replies=None,
                 like_count=0, liked_by_me=False,
                 my_reaction=None, reactions=None):
    author = db.get(models.User, cm.user_id)
    return {
        "id": cm.id, "post_id": cm.post_id, "user_id": cm.user_id,
        "like_count": like_count, "liked_by_me": liked_by_me,
        "my_reaction": my_reaction, "reactions": reactions or {},
        "parent_id": getattr(cm, "parent_id", None),
        "author_name": author.first_name if author else "",
        "author_username": author.username if author else None,
        "author_verified": bool(author) and _verified(author),
        "author_photo": author.photo_file_id if author else None,
        "text": cm.text,
        "mentions": _comment_mention_list(db, cm),
        "reply_count": reply_count,
        "replies": replies or [],
        "created_at": cm.created_at.isoformat() if cm.created_at else None,
    }


@app.get("/posts/{post_id}/comments")
def list_comments(post_id: int, before_id: int = 0, limit: int = 0,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    # Phase 179 (audit M4): "post_read" budget, shared with
    # GET /posts/{id} — comments load once per post open.
    _enforce_rate("post_read", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    # Phase 178 (audit H5): comments are readable only when
    # the post itself is visible to the viewer — a blocked
    # author (either direction) or a private author the
    # viewer does not follow 404s, exactly like the
    # single-post view (effective author for repost rows).
    eff_id = p.repost_of_id or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if (eff is None or eff.is_deleted
            or _blocked_by(db, eff.user_id, user.telegram_id)
            or _blocked_by(db, user.telegram_id, eff.user_id)
            or not _can_see_posts(db, user.telegram_id,
                                  eff.user_id)):
        raise HTTPException(404, "Post not found")
    # Second-pass audit (R1): this was the one unbounded list in the
    # API — a post with tens of thousands of comments returned all
    # of them at once. Now the LATEST 500, in reading order.
    _lim = max(1, min(limit, 500)) if limit else 500
    _q = db.query(models.Comment).filter_by(
        post_id=p.id, parent_id=None)
    if before_id:
        _q = _q.filter(models.Comment.id < before_id)
    tops = _q.order_by(models.Comment.id.desc()).limit(_lim + 1).all()
    _has_more395 = len(tops) > _lim
    tops = tops[:_lim]
    _next_before395 = tops[-1].id if (_has_more395 and tops) else 0
    tops.reverse()
    # Phase 118: replies — one level deep, oldest first, in one
    # extra query for the whole post.
    replies = db.query(models.Comment).filter_by(post_id=p.id) \
        .filter(models.Comment.parent_id.isnot(None)) \
        .order_by(models.Comment.id.asc()).limit(2000).all()
    # Phase 174: a muted member's comments (and their replies)
    # do not show for the muter. A muted parent takes its
    # replies with it — they are attached to that comment.
    muted = _muted_ids(db, user.telegram_id)
    if muted:
        tops = [cm for cm in tops if cm.user_id not in muted]
        replies = [r for r in replies if r.user_id not in muted]
    # Phase 178: comments by a member block-related to the
    # viewer (either direction) are hidden too — a blocked
    # parent takes its replies with it, as muted parents do.
    hidden = _block_related_ids(db, user.telegram_id)
    if hidden:
        tops = [cm for cm in tops if cm.user_id not in hidden]
        replies = [r for r in replies if r.user_id not in hidden]
    by_parent = {}
    for r in replies:
        by_parent.setdefault(r.parent_id, []).append(r)
    # Phase 123: comment likes — one grouped count query for
    # the whole post, plus which comments the viewer liked.
    all_ids = [cm.id for cm in tops] + [r.id for r in replies]
    like_counts = {}
    liked_cm = set()
    if all_ids:
        rows = db.query(models.CommentLike.comment_id,
                      func.count()).filter(
            models.CommentLike.comment_id.in_(all_ids)).group_by(
            models.CommentLike.comment_id).all()
        like_counts = {cid: n for cid, n in rows}
        liked_cm = {r[0] for r in db.query(
            models.CommentLike.comment_id).filter(
            models.CommentLike.comment_id.in_(all_ids),
            models.CommentLike.user_id == user.telegram_id).all()}
    _cmine = {}
    _crcounts = {}
    if all_ids:
        _cmine = {r[0]: (r[1] or "love") for r in db.query(
            models.CommentLike.comment_id,
            models.CommentLike.reaction).filter(
            models.CommentLike.comment_id.in_(all_ids),
            models.CommentLike.user_id == user.telegram_id).all()}
        _crcounts = _reaction_counts(
            db, models.CommentLike, "comment_id", all_ids)
    out = []
    for cm in tops:
        rs = by_parent.get(cm.id, [])
        out.append(comment_dict(
            db, cm, reply_count=len(rs),
            replies=[comment_dict(
                db, r, like_count=like_counts.get(r.id, 0),
                liked_by_me=r.id in liked_cm,
                my_reaction=_cmine.get(r.id),
                reactions=_crcounts.get(r.id, {})) for r in rs[:50]],
            like_count=like_counts.get(cm.id, 0),
            liked_by_me=cm.id in liked_cm,
            my_reaction=_cmine.get(cm.id),
            reactions=_crcounts.get(cm.id, {})))
    return {"comments": out, "has_more": _has_more395,
            "next_before": _next_before395}


@app.post("/posts/{post_id}/comments")
async def add_comment(post_id: int, body: CommentIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    _enforce_rate("comment", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    # Phase 179 (audit H2): commenting needs the same visibility
    # as reading — blocked, muted, or private-and-not-followed
    # (effective author: a repost resolves to its original).
    # Self-comments still pass: own posts are visible.
    _require_post_visible(db, user.telegram_id, p)
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Comment text is empty")
    # Phase 142: banned-word list (posts + comments only — DMs are
    # private conversations and are not checked).
    if banned_word_in(db, text):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    # Phase 118: a reply targets a comment on this post; a
    # reply to a reply answers its top comment instead.
    parent = None
    if body.parent_id is not None:
        parent = db.get(models.Comment, body.parent_id)
        if parent is None or parent.post_id != p.id:
            raise HTTPException(400, "That comment does not exist here")
        if parent.parent_id is not None:
            parent = db.get(models.Comment, parent.parent_id)
    cm = models.Comment(post_id=p.id, user_id=user.telegram_id, text=text,
                      parent_id=parent.id if parent else None)
    db.add(cm)
    p.comment_count = (p.comment_count or 0) + 1
    db.commit()
    db.refresh(cm)
    # Phase 170: @mentions in the comment.
    for uid in sync_mentions(db, user.telegram_id, None, cm.id,
                             text, p.user_id):
        await notify.notify_user(
            db, uid, "mention",
            f"📣 @{user.username or user.first_name} mentioned you "
            f"in a comment: {text[:80]}")
    if p.user_id != user.telegram_id:
        await notify.notify_user(
            db, p.user_id, "comment",
            f"\U0001F4AC {user.first_name} commented on your post: {text[:80]}")
        notify.record(db, p.user_id, "comment",
                      actor_id=user.telegram_id, post_id=p.id)
    # Phase 118: the parent comment's author hears about the
    # reply — unless they are the post author (already told)
    # or the replier themself.
    if parent is not None and parent.user_id != user.telegram_id \
            and parent.user_id != p.user_id:
        await notify.notify_user(
            db, parent.user_id, "reply",
            f"\U0001F4AC {user.first_name} replied to your comment: {text[:80]}")
        notify.record(db, parent.user_id, "reply",
                      actor_id=user.telegram_id, post_id=p.id)
    return comment_dict(db, cm)


@app.post("/posts/{post_id}/comments/{comment_id}/like")
def toggle_comment_like(post_id: int, comment_id: int,
                        body: ReactionIn = ReactionIn(),
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Phase 123: like/unlike one comment (toggle). Same blocked-
    author guard as commenting: a comment on a blocked member's
    post cannot be liked."""
    _enforce_rate("comment_like", f"u{user.telegram_id}")
    p = get_live_post(db, post_id)
    cm = db.get(models.Comment, comment_id)
    if cm is None or cm.post_id != p.id:
        raise HTTPException(404, "Comment not found")
    if p.user_id != user.telegram_id and (
            _blocked_by(db, p.user_id, user.telegram_id)
            or _blocked_by(db, user.telegram_id, p.user_id)):
        raise HTTPException(403, "This member is not available")
    kind = body.reaction or "love"
    if kind not in REACTIONS:
        raise HTTPException(400, "Unknown reaction")
    existing = db.query(models.CommentLike).filter_by(
        comment_id=cm.id, user_id=user.telegram_id).first()
    if existing and (existing.reaction or "love") == kind:
        db.delete(existing)
        liked, my = False, None
    elif existing:
        existing.reaction = kind
        liked, my = True, kind
    else:
        db.add(models.CommentLike(comment_id=cm.id,
                                  user_id=user.telegram_id,
                                  reaction=kind))
        liked, my = True, kind
    db.commit()
    count = db.query(models.CommentLike).filter_by(
        comment_id=cm.id).count()
    return {"liked": liked, "like_count": count,
            "comment_id": cm.id, "my_reaction": my,
            "reactions": _reaction_counts(
                db, models.CommentLike, "comment_id",
                [cm.id]).get(cm.id, {})}


# ---------------------------------------------------------------------------
# Profiles and follows (PRD section 4, MVP items 2 and 6)
# ---------------------------------------------------------------------------

# Phase 308 (owner): profile views — who viewed your profile.
_PROFILE_VIEW_DEDUPE_S = 3600       # count a repeat at most hourly
_PROFILE_VIEW_RETENTION_D = 90      # rows older than this are pruned


def _record_profile_view(db, viewer, profile_id):
    """Record one profile view, collapsing repeats. Never counts
    self-views, the official account, or managed/test accounts;
    over-budget viewers are silently not recorded. Best-effort:
    a recording failure must never break the profile page."""
    try:
        if viewer.telegram_id == profile_id:
            return
        if viewer.telegram_id == OFFICIAL_ID or viewer.is_managed:
            return
        limit, window = RATE_LIMITS["profile_view"]
        if not ratelimit.hit("profile_view",
                             f"u{viewer.telegram_id}", limit, window):
            return
        now = datetime.utcnow()
        row = db.query(models.ProfileView).filter_by(
            profile_id=profile_id,
            viewer_id=viewer.telegram_id).first()
        if row is None:
            db.add(models.ProfileView(
                profile_id=profile_id, viewer_id=viewer.telegram_id,
                view_count=1, created_at=now, viewed_at=now))
        else:
            if (now - row.viewed_at).total_seconds() \
                    >= _PROFILE_VIEW_DEDUPE_S:
                row.view_count = (row.view_count or 1) + 1
            row.viewed_at = now
        # Bounded retention: prune this profile's stale rows.
        cutoff = now - timedelta(days=_PROFILE_VIEW_RETENTION_D)
        db.query(models.ProfileView).filter(
            models.ProfileView.profile_id == profile_id,
            models.ProfileView.viewed_at < cutoff).delete(
                synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()


@app.get("/me/profile-views")
def my_profile_views(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Phase 308: the owner's own profile-view stats — unique
    viewers, total views, and the latest viewers (name,
    @username, avatar, time). Blocked members (either way)
    never appear or count. Owner-only by construction: the
    profile is always the caller's."""
    cutoff = datetime.utcnow() - timedelta(
        days=_PROFILE_VIEW_RETENTION_D)
    rows = (db.query(models.ProfileView)
            .filter(models.ProfileView.profile_id == user.telegram_id,
                    models.ProfileView.viewed_at >= cutoff)
            .order_by(models.ProfileView.viewed_at.desc())
            .all())
    viewers = []
    total = 0
    for row in rows:
        if (_blocked_by(db, user.telegram_id, row.viewer_id)
                or _blocked_by(db, row.viewer_id, user.telegram_id)):
            continue
        total += row.view_count or 1
        if len(viewers) < 50:
            v = db.get(models.User, row.viewer_id)
            if v is None:
                continue
            viewers.append({
                "telegram_id": v.telegram_id,
                "first_name": v.first_name,
                "username": v.username,
                "photo_file_id": v.photo_file_id,
                "verified": _verified(v),
                "view_count": row.view_count or 1,
                "viewed_at": row.viewed_at.isoformat() + "Z",
            })
    return {"unique_viewers": len([r for r in rows
                                   if not _blocked_by(
                                       db, user.telegram_id, r.viewer_id)
                                   and not _blocked_by(
                                       db, r.viewer_id,
                                       user.telegram_id)]),
            "total_views": total, "viewers": viewers}


@app.get("/users/{telegram_id}")
def public_profile(telegram_id: int, user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    target = db.get(models.User, telegram_id)
    if target is None:
        raise HTTPException(404, "User not found")
    # R5: a member who blocked you cannot be viewed by you — the
    # profile simply does not exist from your side.
    # Phase 178 (audit H1): same the other way — a viewer who
    # blocked the target gets a plain 404, not the full
    # profile (bio, points, blood group, skills, photo/cover
    # all stay hidden). A minimal flag-only 200 was
    # considered and rejected: openProfile reads first_name /
    # followers / following_count unconditionally, so it
    # would render a blank name and "undefined followers"
    # before the Unblock button; Unblock stays available via
    # Settings -> blocked list (GET /me/blocked).
    if (_blocked_by(db, telegram_id, user.telegram_id)
            or _blocked_by(db, user.telegram_id, telegram_id)):
        raise HTTPException(404, "User not found")
    # Phase 308: count this profile view (collapses repeats,
    # skips self/official/managed; blocked already 404'd above).
    _record_profile_view(db, user, telegram_id)
    followers = db.query(models.Follow).filter_by(following_id=telegram_id).count()
    if telegram_id == OFFICIAL_ID:
        followers += OFFICIAL_FOLLOWER_BASE  # official account starts at 10k
    following_count = db.query(models.Follow).filter_by(follower_id=telegram_id).count()
    posts = db.query(models.Post).filter_by(
        user_id=telegram_id, is_deleted=False).filter(models.Post.type != "repost").count()
    is_following = db.query(models.Follow).filter_by(
        follower_id=user.telegram_id, following_id=telegram_id).first() is not None
    # Phase 42: for your own profile, the days left on the
    # 60-day name-change lock (0 = the name can change now).
    name_locked_days = 0
    if telegram_id == user.telegram_id and target.name_changed_at:
        left = 60 * 86400 - (datetime.utcnow()
                             - target.name_changed_at).total_seconds()
        if left > 0:
            name_locked_days = int(left // 86400) + 1
    level_badges = _level_and_badges(db, target)
    return {
        "telegram_id": target.telegram_id,
        "first_name": target.first_name,
        "username": target.username,
        "bio": target.bio,
        "photo_file_id": target.photo_file_id,
        "cover_file_id": target.cover_file_id,
        "points": target.points_balance,
        "is_verified": _verified(target),
        "is_official": telegram_id == OFFICIAL_ID,
        "posts": posts,
        "followers": followers,
        "following_count": following_count,
        # "following" is the flag: does the current user follow this profile.
        "following": is_following,
        # Phase 136: private-account state for the profile view
        # (lock notice + Follow/Requested button).
        "is_private": bool(getattr(target, "is_private", False)),
        # Phase 151: blood group is health-adjacent — shown
        # only when the member opted in as a donor.
        "blood_group": (target.blood_group
                      if bool(getattr(target, "blood_donor", False))
                      else None),
        # Phase 158: skills the member teaches / wants to
        # learn — shown only when the viewer may see this
        # profile (the Phase 136 rule); strangers of a
        # private account get empty lists.
        "skills": _skills_for_user(db, target.telegram_id)
        if _can_see_posts(db, user.telegram_id, telegram_id)
        else {"teach": [], "learn": []},
        # Phase 230: habits the member chose to show — name +
        # streak only, never the tick history; strangers of a
        # private account get an empty list (same rule as skills).
        "habits": _habits_for_profile(db, user.telegram_id,
                                      telegram_id),
        "has_pending_request": db.query(models.FollowRequest).filter_by(
            requester_id=user.telegram_id, target_id=telegram_id,
            status="pending").first() is not None,
        # R5: whether the viewer has blocked this member (the
        # profile offers Block/Unblock from this flag).
        "blocked_by_me": _blocked_by(db, user.telegram_id, telegram_id),
        # Phase 174: whether the viewer has muted this member.
        "muted_by_me": _muted_by(db, user.telegram_id, telegram_id),
        # Phase 199: whether this member's portfolio is enabled
        # (the Profile/Portfolio dropdown shows only then).
        "portfolio_enabled": _portfolio_enabled(db, telegram_id),
        "name_locked_days": name_locked_days,
        # Phase 137: level (from lifetime points) + badges.
        "level": level_badges["level"],
        "badges": level_badges["badges"],
        # Phase 366: personal information. Profession/website/
        # social/interests/language are public profile fields;
        # phone/Gmail/DOB/location ride ONLY when the member
        # turned that field's show toggle on AND the viewer
        # may see this profile (private strangers get None).
        "profession": getattr(target, "profession", None),
        "website": getattr(target, "website", None),
        "social_links": getattr(target, "social_links", None),
        "interests": getattr(target, "interests", None),
        "language_code": target.language_code,
        "phone": (getattr(target, "phone", None)
                  if bool(getattr(target, "show_phone", False))
                  and _can_see_posts(db, user.telegram_id,
                                     telegram_id) else None),
        "email": (getattr(target, "email", None)
                  if bool(getattr(target, "show_email", False))
                  and _can_see_posts(db, user.telegram_id,
                                     telegram_id) else None),
        "location": (getattr(target, "location", None)
                     if bool(getattr(target, "show_location", False))
                     and _can_see_posts(db, user.telegram_id,
                                        telegram_id) else None),
        "date_of_birth": (getattr(target, "date_of_birth", None)
                          if bool(getattr(target, "show_dob", False))
                          and _can_see_posts(db, user.telegram_id,
                                             telegram_id)
                          else None),
    }


@app.post("/users/{telegram_id}/follow")
async def toggle_follow(telegram_id: int, user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("follow", f"u{user.telegram_id}")
    if telegram_id == user.telegram_id:
        raise HTTPException(400, "You cannot follow yourself")
    target = db.get(models.User, telegram_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if _blocked_by(db, telegram_id, user.telegram_id) \
            or _blocked_by(db, user.telegram_id, telegram_id):
        raise HTTPException(403, "This member is not available")
    existing = db.query(models.Follow).filter_by(
        follower_id=user.telegram_id, following_id=telegram_id).first()
    if telegram_id == OFFICIAL_ID and existing:
        raise HTTPException(
            400, "The official Nexora Social account cannot be unfollowed")
    if existing:
        db.delete(existing)
        now_following = False
        requested = False
    else:
        # Phase 136: following a private account asks first — a
        # pending request instead of an instant follow. Asking
        # again while one is pending is a 400; cancelling it is
        # DELETE /users/{id}/follow-request.
        pending = db.query(models.FollowRequest).filter_by(
            requester_id=user.telegram_id, target_id=telegram_id,
            status="pending").first()
        if pending:
            raise HTTPException(
                400, "Follow request already pending")
        elif getattr(target, "is_private", False):
            db.add(models.FollowRequest(
                requester_id=user.telegram_id, target_id=telegram_id))
            now_following = False
            requested = True
        else:
            db.add(models.Follow(follower_id=user.telegram_id,
                                 following_id=telegram_id))
            _record_follow_task_event(db, user.telegram_id, telegram_id)
            now_following = True
            requested = False
    db.commit()
    followers = db.query(models.Follow).filter_by(following_id=telegram_id).count()
    if telegram_id == OFFICIAL_ID:
        followers += OFFICIAL_FOLLOWER_BASE
    if requested:
        await notify.notify_user(
            db, telegram_id, "follow_request",
            f"\U0001F465 {user.first_name} wants to follow you.")
        notify.record(db, telegram_id, "follow_request",
                      actor_id=user.telegram_id,
                      text="wants to follow you")
    elif now_following:
        await notify.notify_user(
            db, telegram_id, "follow",
            f"\U0001F465 {user.first_name} started following you.")
        notify.record(db, telegram_id, "follow",
                      actor_id=user.telegram_id)
    return {"following": now_following, "requested": requested,
            "followers": followers}


# ---------------------------------------------------------------------------
# Phase 136: private accounts — a follow request the owner
# approves, instead of an instant follow. Visibility is enforced
# in feed / profile posts / GET /posts/{id} / Trending (above);
# the toggle itself lives on /me/privacy and the official
# account can never be private.
# ---------------------------------------------------------------------------

class PrivacyIn(BaseModel):
    is_private: bool = False


@app.post("/me/privacy")
def set_privacy(body: PrivacyIn, user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Flip your own account private or public. The official
    account stays public — it is the platform's front door."""
    _enforce_rate("privacy", f"u{user.telegram_id}")
    if user.telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official Nexora Social account cannot be private")
    user.is_private = bool(body.is_private)
    db.commit()
    return {"is_private": bool(user.is_private)}


def _notif_prefs_dict(user):
    """Phase 144: the member's effective notification prefs —
    every key present, missing keys ON. A member who never opened
    Settings gets today's behaviour (all on)."""
    prefs = {k: True for k in notify.NOTIF_PREF_KEYS}
    raw = getattr(user, "notif_prefs", None)
    if raw:
        try:
            saved = json.loads(raw)
            if isinstance(saved, dict):
                for k in prefs:
                    if isinstance(saved.get(k), bool):
                        prefs[k] = saved[k]
        except Exception:
            pass
    return prefs


@app.get("/me/notification-prefs")
def my_notification_prefs(user: models.User = Depends(current_user)):
    """Your own notification toggles. There is deliberately no
    /users/{id}/notification-prefs route — nobody, not even an
    admin, can read or change another member's prefs here."""
    return {"prefs": _notif_prefs_dict(user)}


@app.post("/me/notification-prefs")
def save_notification_prefs(body: dict,
                            user: models.User = Depends(current_user),
                            db: Session = Depends(get_db)):
    """Save your own notification toggles. Unknown keys and
    non-boolean values are 400; the body merges over the stored
    prefs, so sending one toggle never resets the others. Only
    the caller's own row is ever written."""
    if not isinstance(body, dict):
        raise HTTPException(400, "Expected an object of toggles")
    prefs = _notif_prefs_dict(user)
    for key, val in body.items():
        if key not in notify.NOTIF_PREF_KEYS:
            raise HTTPException(400, f"Unknown notification type: {key}")
        if not isinstance(val, bool):
            raise HTTPException(
                400, f'"{key}" must be true or false')
        prefs[key] = val
    _enforce_rate("notif_prefs", f"u{user.telegram_id}")
    user.notif_prefs = json.dumps(prefs)
    db.commit()
    return {"prefs": prefs}

class PinIn(BaseModel):
    pin: str = ""
    current_pin: str = ""


def _pin_valid_format(pin: str) -> bool:
    """Phase 210: a PIN is exactly 4 digits — nothing else."""
    return bool(pin) and len(pin) == 4 and pin.isdigit()


def _pin_check_lock(user):
    """Phase 210: raise 429 while the 5-try lockout runs."""
    if getattr(user, "pin_locked_until", None):
        left = (user.pin_locked_until - datetime.utcnow()).total_seconds()
        if left > 0:
            raise HTTPException(
                429, f"Too many wrong tries — try again in "
                     f"{int(left) + 1} seconds")
        user.pin_locked_until = None


@app.get("/me/pin/status")
def pin_status(user: models.User = Depends(current_user)):
    """Phase 210: whether this member has an app PIN set. Own
    row only — the PIN state is never exposed on public profiles."""
    return {"pin_set": bool(getattr(user, "pin_hash", None))}


@app.get("/me/consent")
def my_consent(user: models.User = Depends(current_user)):
    """Phase 247: whether this member has agreed to the
    Privacy Policy and Terms & Conditions, and when. Own
    row only — the tick is never exposed on profiles."""
    at = getattr(user, "consent_at", None)
    return {"consent_at": at.isoformat() if at else None}


@app.post("/me/consent")
def record_consent(user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 247: record the member's "I agree" tick
    with a timestamp. Re-tapping updates the timestamp
    to now (the latest agreement is the record)."""
    _enforce_rate("consent", f"u{user.telegram_id}")
    user.consent_at = datetime.utcnow()
    db.commit()
    return {"consent_at": user.consent_at.isoformat()}


@app.post("/me/pin/set")
def pin_set(body: PinIn, user: models.User = Depends(current_user),
            db: Session = Depends(get_db)):
    """Phase 210: set a first PIN, or change it (the current PIN
    is required to change — a stolen session alone cannot swap
    the lock). Resets any failed count / lockout."""
    _enforce_rate("app_pin", f"u{user.telegram_id}")
    if not _pin_valid_format(body.pin):
        raise HTTPException(400, "PIN must be exactly 4 digits")
    if getattr(user, "pin_hash", None):
        if not _pin_check(body.current_pin or "", user.pin_hash):
            raise HTTPException(400, "Current PIN is wrong")
    user.pin_hash = _pin_hash(body.pin)
    user.pin_failed_count = 0
    user.pin_locked_until = None
    db.commit()
    return {"pin_set": True}


@app.post("/me/pin/remove")
def pin_remove(body: PinIn, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Phase 210: remove the app PIN — the current PIN is
    required, so a stolen session alone cannot drop the lock."""
    _enforce_rate("app_pin", f"u{user.telegram_id}")
    if not getattr(user, "pin_hash", None):
        return {"pin_set": False}
    if not _pin_check(body.current_pin or "", user.pin_hash):
        raise HTTPException(400, "Current PIN is wrong")
    user.pin_hash = None
    user.pin_failed_count = 0
    user.pin_locked_until = None
    db.commit()
    return {"pin_set": False}


@app.post("/me/pin/unlock")
def pin_unlock(body: PinIn, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Phase 210: verify the PIN and issue the session token.
    5 wrong tries lock the PIN for 5 minutes (never permanent);
    a correct PIN resets the count and returns the token."""
    _enforce_rate("app_pin", f"u{user.telegram_id}")
    if not getattr(user, "pin_hash", None):
        raise HTTPException(400, "No PIN is set")
    _pin_check_lock(user)
    if not _pin_valid_format(body.pin) or not _pin_check(body.pin, user.pin_hash):
        user.pin_failed_count = int(getattr(user, "pin_failed_count", 0) or 0) + 1
        if user.pin_failed_count >= 5:
            user.pin_failed_count = 0
            user.pin_locked_until = datetime.utcnow() + timedelta(seconds=300)
            db.commit()
            raise HTTPException(
                429, "Too many wrong tries — PIN locked for 5 minutes")
        db.commit()
        raise HTTPException(
            400, f"Wrong PIN — {5 - user.pin_failed_count} tries left")
    user.pin_failed_count = 0
    user.pin_locked_until = None
    db.commit()
    return {"pin_token": _pin_token(user.telegram_id, user.pin_hash)}


@app.post("/me/pin/forgot")
def pin_forgot(request: Request,
               x_init_data: str = Header(default=""),
               user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Phase 210: forgot-PIN recovery — the fresh Telegram
    initData IS the re-verification (only the account owner
    holds it), so clearing the PIN here can never lock anyone
    out permanently. Needs a session under 5 minutes old."""
    _enforce_rate("app_pin", f"u{user.telegram_id}")
    _require_user_fresh(x_init_data)
    user.pin_hash = None
    user.pin_failed_count = 0
    user.pin_locked_until = None
    db.commit()
    return {"pin_set": False}


def follow_request_dict(db, r):
    ru = db.get(models.User, r.requester_id)
    return {
        "id": r.id,
        "requester_id": r.requester_id,
        "first_name": ru.first_name if ru else "",
        "username": ru.username if ru else None,
        "photo_file_id": ru.photo_file_id if ru else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


@app.get("/me/follow-requests")
def my_follow_requests(user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Incoming pending follow requests, newest first."""
    rows = db.query(models.FollowRequest).filter_by(
        target_id=user.telegram_id, status="pending") \
        .order_by(models.FollowRequest.id.desc()) \
        .limit(200).all()  # Phase 315 bound
    return {"follow_requests": [follow_request_dict(db, r) for r in rows]}


def _pending_request_for(db, request_id, target_id):
    req = db.get(models.FollowRequest, request_id)
    if req is None or req.target_id != target_id \
            or req.status != "pending":
        raise HTTPException(404, "Follow request not found")
    return req


@app.post("/follow-requests/{request_id}/accept")
async def accept_follow_request(request_id: int,
                                user: models.User = Depends(current_user),
                                db: Session = Depends(get_db)):
    """Approve a follow request: the requester becomes a
    follower and hears about it."""
    _enforce_rate("follow", f"u{user.telegram_id}")
    req = _pending_request_for(db, request_id, user.telegram_id)
    if db.query(models.Follow).filter_by(
            follower_id=req.requester_id,
            following_id=user.telegram_id).first() is None:
        db.add(models.Follow(follower_id=req.requester_id,
                             following_id=user.telegram_id))
        _record_follow_task_event(db, req.requester_id, user.telegram_id)
    # Phase 185: the follow_requests unique key covers
    # (requester_id, target_id, status) — an earlier "accepted"
    # row for this pair makes flipping a second request to
    # "accepted" an IntegrityError (500). A decision clears any
    # earlier decided row of the same outcome first, so at most
    # one row per (pair, outcome) ever exists. The pending row
    # itself is untouched (still "pending" at this point).
    db.query(models.FollowRequest).filter_by(
        requester_id=req.requester_id, target_id=user.telegram_id,
        status="accepted").delete(synchronize_session=False)
    req.status = "accepted"
    db.commit()
    # Phase 183 (audit M19): the acceptance notifies under
    # "follow_request", so the follow_requests toggle gates
    # it — the same type the request itself already uses.
    await notify.notify_user(
        db, req.requester_id, "follow_request",
        f"\u2705 {user.first_name} accepted your follow request.")
    notify.record(db, req.requester_id, "follow_request",
                  actor_id=user.telegram_id,
                  text="accepted your follow request")
    return {"accepted": True, "request_id": req.id}


@app.post("/follow-requests/{request_id}/reject")
def reject_follow_request(request_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Turn a follow request away: no follow row, no message."""
    _enforce_rate("follow", f"u{user.telegram_id}")
    req = _pending_request_for(db, request_id, user.telegram_id)
    # Phase 185: same stale-row hazard as accept — an earlier
    # "rejected" row for this pair would 500 the second reject
    # on the (requester, target, status) unique key.
    db.query(models.FollowRequest).filter_by(
        requester_id=req.requester_id, target_id=user.telegram_id,
        status="rejected").delete(synchronize_session=False)
    req.status = "rejected"
    db.commit()
    return {"rejected": True, "request_id": req.id}


@app.delete("/users/{telegram_id}/follow-request")
def cancel_follow_request(telegram_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Cancel your own pending follow request to this member —
    the profile button's "Requested — tap to cancel" action.
    A second POST /follow while one is pending is a 400, so the
    cancel has its own call."""
    _enforce_rate("follow", f"u{user.telegram_id}")
    req = db.query(models.FollowRequest).filter_by(
        requester_id=user.telegram_id, target_id=telegram_id,
        status="pending").first()
    if req is None:
        raise HTTPException(404, "No pending follow request")
    db.delete(req)
    db.commit()
    return {"cancelled": True}


# ---------------------------------------------------------------------------
# Phase 140: hashtag follows — follow a #tag and its posts show
# up in the Hashtags feed (GET /feed/hashtags, above). No
# notifications: a hashtag is not a person, and nobody needs a
# ping for every new #tech post.
# ---------------------------------------------------------------------------


def _clean_tag(raw: str):
    """'#Tech' -> 'tech'; None when the tag is not usable
    (1-50 word characters, after stripping the leading '#')."""
    tag = (raw or "").strip().lstrip("#").lower()
    if not tag or not re.fullmatch(r"\w{1,50}", tag):
        return None
    return tag


@app.post("/hashtags/{tag}/follow")
def follow_hashtag(tag: str, user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    _enforce_rate("hashtag_follow", f"u{user.telegram_id}")
    clean = _clean_tag(tag)
    if clean is None:
        raise HTTPException(400, "Not a valid hashtag")
    existing = db.query(models.HashtagFollow).filter_by(
        user_id=user.telegram_id, tag=clean).first()
    if existing:
        raise HTTPException(400, "Already following this hashtag")
    db.add(models.HashtagFollow(user_id=user.telegram_id, tag=clean))
    db.commit()
    return {"following": True, "tag": clean}


@app.delete("/hashtags/{tag}/follow")
def unfollow_hashtag(tag: str, user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("hashtag_follow", f"u{user.telegram_id}")
    clean = _clean_tag(tag)
    if clean is None:
        raise HTTPException(400, "Not a valid hashtag")
    existing = db.query(models.HashtagFollow).filter_by(
        user_id=user.telegram_id, tag=clean).first()
    if existing is None:
        raise HTTPException(404, "Not following this hashtag")
    db.delete(existing)
    db.commit()
    return {"following": False, "tag": clean}


@app.get("/me/hashtags")
def my_hashtags(user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Tags the caller follows, newest first, each with the
    number of live original posts carrying it."""
    rows = db.query(models.HashtagFollow).filter_by(
        user_id=user.telegram_id).order_by(
            models.HashtagFollow.id.desc()).limit(200).all()
    out = []
    for f in rows:
        n = db.query(models.Post).filter_by(is_deleted=False).filter(
            models.Post.type != "repost",
            or_(models.Post.hashtags == f.tag,
                models.Post.hashtags.like(f.tag + " %"),
                models.Post.hashtags.like("% " + f.tag + " %"),
                models.Post.hashtags.like("% " + f.tag))).count()
        out.append({"tag": f.tag, "count": n,
                    "created_at": (f.created_at.isoformat()
                                   if f.created_at else None)})
    return {"hashtags": out}


# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Phase 151: blood donors — a life-or-death community need in
# Bangladesh, built on profiles / Settings / DMs / notifications.
# Text-only, no media, no phone numbers anywhere: a donor opts in
# with a blood group (Settings), requests list open calls, a donor
# taps "আমি দেবো" and the requester is notified — contact is then
# an in-app DM. No points, no payments, no in-app upload.
# Privacy: a private donor appears only to followers/self (the
# Phase 136 rule, reused via _can_see_posts), and a private
# author's requests reach only followers too; blocked pairs never
# see each other (feed rule). The GEMINI media screening
# (moderation.py) is image-only and never touches this text flow;
# the banned-word check (Phase 142) still runs on request text.
# ---------------------------------------------------------------------------

BLOOD_GROUPS = ("A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-")


# Phase 182 (audit H13): a phone number must never reach a
# request card — the Blood page rule is "contact happens only
# by DM, never by phone" (Phase 151). A value is phone-like
# when one run of phone characters (digits, spaces, dashes,
# parentheses, dots, optional leading +) holds 7+ digits.
# Bengali digits ০-৯ are normalised first, so ০১৭১২৩৪৫৬৭৮
# counts the same as 01712345678. Date-like substrings
# (2026-11-25) are removed before the scan so a date in a
# note is not mistaken for a number. Short fragments pass:
# "DM me" (no digits), "ward 3", "bed 12" (under 7 digits).
_BN_DIGIT_TRANS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
_DATE_LIKE_RE = re.compile(
    r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4}")
_PHONE_RUN_RE = re.compile(r"\+?\d[\d\s\-().]*\d")


def _looks_phone_like(value):
    """True when a free-text value looks like a phone number
    (see the note above _BN_DIGIT_TRANS). Used on CREATE to
    reject, and on READ to mask values stored before the fix."
    """
    if not value:
        return False
    text = str(value).translate(_BN_DIGIT_TRANS)
    text = _DATE_LIKE_RE.sub(" ", text)
    for m in _PHONE_RUN_RE.finditer(text):
        if sum(ch.isdigit() for ch in m.group(0)) >= 7:
            return True
    return False


def _blood_donor_out(u, distance_km=None):
    """A directory row: name + group + country + profile photo —
    never a phone number, never a precise location. distance_km
    is included ONLY when both viewer and donor share location
    (Phase 152); it is a rounded distance, never coordinates.
    Phase 154: photo_file_id lets the donor card render the real
    photo (avatarEl falls back to initials when it is None).
    Phase 163: is_verified (same _verified(u) every
    other endpoint returns) lets the donor card show the
    blue tick."""
    row = {"telegram_id": u.telegram_id,
           "first_name": u.first_name,
           "username": u.username,
           "blood_group": u.blood_group,
           "country": u.country,
           "photo_file_id": u.photo_file_id,
           "is_verified": _verified(u)}
    if distance_km is not None:
        row["distance_km"] = distance_km
    return row


def _blood_visible_donors(db, viewer_id):
    """Opted-in donors the viewer may see, newest first: private
    donors only to their followers (Phase 136), never anyone in
    a block pair (feed rule)."""
    hidden = _block_related_ids(db, viewer_id)
    muted = _muted_ids(db, viewer_id)
    rows = db.query(models.User).filter(
        models.User.blood_donor == True,
        models.User.blood_group.isnot(None),
        models.User.is_banned == False).all()
    visible = [u for u in rows
               if u.telegram_id not in hidden
               and u.telegram_id not in muted
               and _can_see_posts(db, viewer_id, u.telegram_id)]
    visible.sort(key=lambda u: (u.created_at or datetime.min,
                                u.telegram_id), reverse=True)
    return visible


def _blood_request_out(db, r, viewer_id):
    author = db.get(models.User, r.author_id)
    return {"id": r.id,
            "author_id": r.author_id,
            "author_name": author.first_name if author else "?",
            "author_username": author.username if author else None,
            "blood_group": r.blood_group,
            "hospital": r.hospital,
            "city": r.city,
            "units": r.units,
            "note": r.note or "",
            # Phase 182 (audit H13): a phone-like contact
            # stored before the CREATE rejection landed is
            # masked to "" here, so it never renders on a
            # request card. The stored row is untouched.
            "contact": ("" if _looks_phone_like(r.contact)
                        else (r.contact or "")),
            "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "fulfilled_at": (r.fulfilled_at.isoformat()
                             if r.fulfilled_at else None),
            "mine": r.author_id == viewer_id}


class BloodGroupIn(BaseModel):
    blood_group: Optional[str] = None
    is_donor: bool = False


@app.post("/me/blood-group")
def set_blood_group(body: BloodGroupIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Set or clear your own donor status. The group must be one
    of the 8, or null to clear it. Opting in as a donor needs a
    group; clearing removes the member from the directory."""
    _enforce_rate("blood", f"u{user.telegram_id}")
    group = (body.blood_group or "").strip().upper() or None
    if group is not None and group not in BLOOD_GROUPS:
        raise HTTPException(400, "Not a valid blood group")
    if body.is_donor and group is None:
        raise HTTPException(
            400, "Choose a blood group to become a donor")
    user.blood_group = group
    user.blood_donor = bool(body.is_donor) and group is not None
    db.commit()
    return {"blood_group": user.blood_group,
            "blood_donor": bool(user.blood_donor)}


@app.get("/blood/donors")
def list_blood_donors(group: str = "",
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Opted-in donors only — nobody appears here until they opt
    in. Optional group filter; newest members first."""
    g = (group or "").strip().upper() or None
    if g is not None and g not in BLOOD_GROUPS:
        raise HTTPException(400, "Not a valid blood group")
    donors = _blood_visible_donors(db, user.telegram_id)
    if g is not None:
        donors = [u for u in donors if u.blood_group == g]
    # Phase 152: distance (haversine, same math as Nearby) — only
    # when BOTH viewer and donor share location; otherwise the
    # key is absent and the card shows just the country. Never
    # any donor lat/lon in the response.
    me_shares = bool(user.share_location) and user.lat is not None \
        and user.lon is not None
    out = []
    for u in donors:
        dist = None
        if me_shares and u.share_location and u.lat is not None \
                and u.lon is not None:
            dist = round(_haversine_m(user.lat, user.lon,
                                      u.lat, u.lon) / 1000.0, 2)
        out.append(_blood_donor_out(u, distance_km=dist))
    return {"donors": out}


class BloodRequestIn(BaseModel):
    blood_group: str = Field(default="", max_length=3)
    hospital: str = Field(default="", max_length=200)
    city: str = Field(default="", max_length=100)
    units: int = 1
    note: str = Field(default="", max_length=500)
    contact: Optional[str] = Field(default=None, max_length=200)


@app.post("/blood/requests")
async def create_blood_request(body: BloodRequestIn,
                               user: models.User = Depends(current_user),
                               db: Session = Depends(get_db)):
    """An open call for blood — text only. The banned-word check
    runs on the typed text (Phase 142); "blood" / "রক্ত" itself
    is not a banned word, so an ordinary request always passes.
    Matching donors are notified — ONLY the opted-in donors of
    this exact group who can see the requester, never every
    donor and never other groups."""
    _enforce_rate("blood", f"u{user.telegram_id}")
    group = (body.blood_group or "").strip().upper()
    if group not in BLOOD_GROUPS:
        raise HTTPException(400, "Not a valid blood group")
    hospital = (body.hospital or "").strip()
    city = (body.city or "").strip()
    if not hospital or not city:
        raise HTTPException(400, "Hospital and city are required")
    units = body.units
    if not isinstance(units, int) or units < 1 or units > 10:
        raise HTTPException(400, "Units must be 1-10")
    note = (body.note or "").strip()
    contact = (body.contact or "").strip() or None
    if contact is not None and _looks_phone_like(contact):
        raise HTTPException(
            400, "phone numbers aren't allowed — contact happens by DM")
    bad = banned_word_in(db, " ".join(
        [hospital, city, note, contact or ""]))
    if bad:
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    req = models.BloodRequest(author_id=user.telegram_id,
                              blood_group=group, hospital=hospital,
                              city=city, units=units, note=note,
                              contact=contact)
    db.add(req)
    db.commit()
    db.refresh(req)
    hidden = _block_related_ids(db, user.telegram_id)
    donors = db.query(models.User).filter(
        models.User.blood_donor == True,
        models.User.blood_group == group).all()
    for donor in donors:
        if donor.telegram_id == user.telegram_id:
            continue
        if donor.telegram_id in hidden:
            continue
        if not _can_see_posts(db, donor.telegram_id,
                              user.telegram_id):
            continue
        await notify.notify_user(
            db, donor.telegram_id, "blood_request",
            f"🩸 Blood needed: {group} at {hospital}, {city} — "
            f"{units} unit(s). Open the Blood page to respond.")
        notify.record(db, donor.telegram_id, "blood_request",
                      actor_id=user.telegram_id,
                      text=f"blood needed: {group} at {hospital}, {city}")
    return _blood_request_out(db, req, user.telegram_id)


@app.get("/blood/requests")
def list_blood_requests(group: str = "", status: str = "open",
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Open requests, newest first; optional group filter and
    status filter (open | fulfilled | cancelled). A private
    author's requests reach only followers (Phase 136)."""
    g = (group or "").strip().upper() or None
    if g is not None and g not in BLOOD_GROUPS:
        raise HTTPException(400, "Not a valid blood group")
    st = (status or "open").strip().lower()
    if st not in ("open", "fulfilled", "cancelled"):
        raise HTTPException(400, "Not a valid status")
    q = db.query(models.BloodRequest).filter(
        models.BloodRequest.status == st)
    if g is not None:
        q = q.filter(models.BloodRequest.blood_group == g)
    rows = q.order_by(models.BloodRequest.id.desc()) \
        .limit(200).all()  # Phase 315 bound
    hidden = _block_related_ids(db, user.telegram_id)
    muted = _muted_ids(db, user.telegram_id)
    out = []
    for r in rows:
        if r.author_id in hidden:
            continue
        if r.author_id in muted:
            continue
        if not _can_see_posts(db, user.telegram_id, r.author_id):
            continue
        out.append(_blood_request_out(db, r, user.telegram_id))
    return {"requests": out}


@app.post("/blood/requests/{req_id}/respond")
async def respond_blood_request(req_id: int,
                                user: models.User = Depends(current_user),
                                db: Session = Depends(get_db)):
    """'আমি দেবো' — the requester is notified; the client then
    opens a DM with the requester. No responses table: the
    notification + the DM IS the response."""
    _enforce_rate("blood", f"u{user.telegram_id}")
    req = db.get(models.BloodRequest, req_id)
    if req is None:
        raise HTTPException(404, "Blood request not found")
    if req.author_id == user.telegram_id:
        raise HTTPException(400, "You cannot respond to your own request")
    if req.status != "open":
        raise HTTPException(400, "This request is no longer open")
    # Phase 182 (audit H12): the same checks Skill Connect
    # uses — a person the author blocked (or who blocked the
    # author), or a non-follower of a private author, is
    # refused BEFORE any notification is sent. Donor status
    # is NOT required to respond (matches Skill Connect).
    if (_blocked_by(db, req.author_id, user.telegram_id)
            or _blocked_by(db, user.telegram_id, req.author_id)):
        raise HTTPException(403, "This member is not available")
    if not _can_see_posts(db, user.telegram_id, req.author_id):
        raise HTTPException(403, "This member is not available")
    await notify.notify_user(
        db, req.author_id, "blood_respond",
        f"🩸 {user.first_name} wants to donate {req.blood_group} "
        f"blood for your request at {req.hospital}.")
    notify.record(db, req.author_id, "blood_respond",
                  actor_id=user.telegram_id,
                  text="wants to donate blood for your request")
    return {"ok": True, "author_id": req.author_id}


def _blood_request_for_author(req_id, user, db):
    req = db.get(models.BloodRequest, req_id)
    if req is None:
        raise HTTPException(404, "Blood request not found")
    if req.author_id != user.telegram_id:
        raise HTTPException(403, "Only the requester can do this")
    return req


@app.post("/blood/requests/{req_id}/fulfill")
def fulfill_blood_request(req_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """The author marks their request fulfilled (blood found)."""
    _enforce_rate("blood", f"u{user.telegram_id}")
    req = _blood_request_for_author(req_id, user, db)
    if req.status != "open":
        raise HTTPException(400, "This request is no longer open")
    req.status = "fulfilled"
    req.fulfilled_at = datetime.utcnow()
    db.commit()
    return _blood_request_out(db, req, user.telegram_id)


@app.post("/blood/requests/{req_id}/cancel")
def cancel_blood_request(req_id: int,
                         user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """The author withdraws their request."""
    _enforce_rate("blood", f"u{user.telegram_id}")
    req = _blood_request_for_author(req_id, user, db)
    if req.status != "open":
        raise HTTPException(400, "This request is no longer open")
    req.status = "cancelled"
    db.commit()
    return _blood_request_out(db, req, user.telegram_id)

# ---------------------------------------------------------------------------
# Phase 158: Skill Swap (দক্ষতা বিনিময়) — owner pick #7 from the Nov 20
# global-problems proposal. Teach what you know, learn what you don't —
# language, coding, cooking, music. No money, no scheduling inside the
# app, no ratings in v1: the swap itself is arranged in a DM. A member
# lists skills (teach and/or learn, free text); matching is computed,
# not stored — teach X matches learn X. A "connect" notifies the other
# member (new 9th notification toggle "skills") and the client opens
# a DM, mirroring Blood's "আমি দেবো" pattern. Privacy reuses the
# Phase 136 rule via _can_see_posts + block-pair exclusion, same as
# Blood. The Phase 142 banned-word check runs on skill names/notes.
# ---------------------------------------------------------------------------

SKILL_KINDS = ("teach", "learn")
SKILL_MAX_LEN = 80
SKILL_NOTE_MAX_LEN = 200
SKILL_MAX_PER_USER = 20

# Phase 230: personal habit tracker — own habits, daily ticks,
# streaks (7/30-day milestones), calendar view, private by default.
HABIT_MAX_LEN = 80
HABIT_MAX_PER_USER = 20
HABIT_SUGGESTIONS = ("Prayer", "Quran Recitation", "Reading",
                     "Exercise/Walking", "Drinking Water",
                     "Sleep Schedule", "Studying")


def _norm_skill(name):
    return " ".join((name or "").split())


def _skill_entry_out(e):
    return {"id": e.id,
            "skill": e.skill,
            "kind": e.kind,
            "note": e.note or "",
            "created_at": e.created_at.isoformat() if e.created_at else None}


def _skills_for_user(db, user_id):
    """{"teach": [names], "learn": [names]} — alphabetical, for
    profile display. An empty list means the member lists nothing."""
    rows = db.query(models.SkillEntry).filter_by(user_id=user_id).all()
    out = {"teach": [], "learn": []}
    for e in rows:
        if e.kind in out:
            out[e.kind].append(e.skill)
    out["teach"].sort(key=str.lower)
    out["learn"].sort(key=str.lower)
    return out


def _skill_members(db, viewer_id, q=None, kind=None, skill=None):
    """Members with listed skills the viewer may see, newest
    skill first: private members only to their followers
    (Phase 136), never anyone in a block pair (feed rule). q is a
    case-insensitive substring on the skill name; skill is an
    exact (case-insensitive) skill name; kind restricts to teach
    or learn entries. Returns [(user, [entries])]."""
    hidden = _block_related_ids(db, viewer_id)
    muted = _muted_ids(db, viewer_id)
    rows = db.query(models.SkillEntry).order_by(
        models.SkillEntry.id.desc()).limit(500).all()
    qlow = (q or "").strip().lower() or None
    slow = (skill or "").strip().lower() or None
    by_user = {}
    for e in rows:
        if kind is not None and e.kind != kind:
            continue
        if qlow is not None and qlow not in e.skill.lower():
            continue
        if slow is not None and e.skill.lower() != slow:
            continue
        by_user.setdefault(e.user_id, []).append(e)
    out = []
    for user_id, entries in by_user.items():
        if user_id in hidden:
            continue
        if user_id in muted:
            continue
        if not _can_see_posts(db, viewer_id, user_id):
            continue
        u = db.get(models.User, user_id)
        if u is None:
            continue
        if u.is_banned:
            continue
        out.append((u, entries))
    out.sort(key=lambda t: max(e.id for e in t[1]), reverse=True)
    return out


def _skill_member_out(u, entries):
    return {"telegram_id": u.telegram_id,
            "first_name": u.first_name,
            "username": u.username,
            "photo_file_id": u.photo_file_id,
            "country": u.country,
            "teach": [e.skill for e in entries if e.kind == "teach"],
            "learn": [e.skill for e in entries if e.kind == "learn"]}


def _skill_match(db, viewer_id, user_id):
    """Overlap between two members' lists: skills the viewer
    wants to learn that the other teaches, and skills the viewer
    teaches that the other wants to learn. Case-insensitive."""
    mine = _skills_for_user(db, viewer_id)
    theirs = _skills_for_user(db, user_id)
    my_learn = {s.lower(): s for s in mine["learn"]}
    their_teach = {s.lower(): s for s in theirs["teach"]}
    teach_for_me = sorted({their_teach[k] for k in my_learn
                           if k in their_teach}, key=str.lower)
    my_teach = {s.lower(): s for s in mine["teach"]}
    their_learn = {s.lower(): s for s in theirs["learn"]}
    learn_from_me = sorted({their_learn[k] for k in my_teach
                            if k in their_learn}, key=str.lower)
    return {"teach_for_me": teach_for_me,
            "learn_from_me": learn_from_me}


class SkillIn(BaseModel):
    skill: str = ""
    kind: str = ""
    note: str = ""


@app.post("/me/skills")
def add_my_skill(body: SkillIn,
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """List one skill you teach or want to learn. Free text, no
    money, no scheduling — the swap is arranged in a DM."""
    _enforce_rate("skills", f"u{user.telegram_id}")
    skill = _norm_skill(body.skill)
    kind = (body.kind or "").strip().lower()
    note = (body.note or "").strip()
    if kind not in SKILL_KINDS:
        raise HTTPException(400, "kind must be teach or learn")
    if not skill or len(skill) > SKILL_MAX_LEN:
        raise HTTPException(400, "Skill name must be 1-80 characters")
    if len(note) > SKILL_NOTE_MAX_LEN:
        raise HTTPException(400, "Note must be at most 200 characters")
    bad = banned_word_in(db, skill + " " + note)
    if bad:
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    mine = db.query(models.SkillEntry).filter_by(
        user_id=user.telegram_id).all()
    if len(mine) >= SKILL_MAX_PER_USER:
        raise HTTPException(400, "You can list up to 20 skills")
    for e in mine:
        if e.kind == kind and e.skill.lower() == skill.lower():
            raise HTTPException(400, "You already listed this skill")
    e = models.SkillEntry(user_id=user.telegram_id, skill=skill,
                          kind=kind, note=note)
    db.add(e)
    db.commit()
    db.refresh(e)
    return _skill_entry_out(e)


@app.get("/me/skills")
def my_skills(user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    rows = db.query(models.SkillEntry).filter_by(
        user_id=user.telegram_id).order_by(
        models.SkillEntry.id.desc()).all()
    return {"skills": [_skill_entry_out(e) for e in rows]}


@app.delete("/me/skills/{entry_id}")
def remove_my_skill(entry_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _enforce_rate("skills", f"u{user.telegram_id}")
    e = db.get(models.SkillEntry, entry_id)
    if e is None:
        raise HTTPException(404, "Skill not found")
    if e.user_id != user.telegram_id:
        raise HTTPException(403, "Only the owner can remove this skill")
    db.delete(e)
    db.commit()
    return {"ok": True}


@app.get("/skills/directory")
def list_skill_directory(q: str = "", kind: str = "", skill: str = "",
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Members with listed skills — search by skill name (q),
    filter teach/learn, or match one exact skill. Removing all
    of your skills removes you from this directory."""
    k = (kind or "").strip().lower() or None
    if k is not None and k not in SKILL_KINDS:
        raise HTTPException(400, "kind must be teach or learn")
    members = _skill_members(db, user.telegram_id, q=q, kind=k,
                             skill=skill)
    return {"members": [_skill_member_out(u, entries)
                        for u, entries in members]}


@app.get("/skills/matches")
def my_skill_matches(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Computed matches: members who teach what I want to learn,
    or want to learn what I teach. Nothing is stored — the
    overlap is computed from the two lists on every call."""
    mine = _skills_for_user(db, user.telegram_id)
    if not mine["teach"] and not mine["learn"]:
        return {"matches": []}
    members = _skill_members(db, user.telegram_id)
    out = []
    for u, entries in members:
        if u.telegram_id == user.telegram_id:
            continue
        match = _skill_match(db, user.telegram_id, u.telegram_id)
        if not match["teach_for_me"] and not match["learn_from_me"]:
            continue
        row = _skill_member_out(u, entries)
        row["match"] = match
        out.append(row)
    return {"matches": out}


@app.post("/skills/{user_id}/connect")
async def connect_skill_member(user_id: int,
                              user: models.User = Depends(current_user),
                              db: Session = Depends(get_db)):
    """Connect — the other member is notified and the client
    opens a DM with them. No connect-requests table: the
    notification + the DM IS the connection (Blood's respond
    pattern). The swap itself (time, place, how) is arranged
    in that DM, never in the app."""
    _enforce_rate("skills", f"u{user.telegram_id}")
    if user_id == user.telegram_id:
        raise HTTPException(400, "You cannot connect with yourself")
    target = db.get(models.User, user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    # Phase 182 (audit M20): no connect notification is ever
    # sent to a suspended account.
    if target.is_banned:
        raise HTTPException(403, "This member is not available")
    if _blocked_by(db, user_id, user.telegram_id) or _blocked_by(
            db, user.telegram_id, user_id):
        raise HTTPException(403, "This member is not available")
    if not _can_see_posts(db, user.telegram_id, user_id):
        raise HTTPException(403, "This member is not available")
    if not db.query(models.SkillEntry).filter_by(
            user_id=user_id).first():
        raise HTTPException(400, "This member has no skills listed")
    match = _skill_match(db, user.telegram_id, user_id)
    parts = []
    if match["teach_for_me"]:
        parts.append("they teach " + ", ".join(match["teach_for_me"])
                     + " — you want to learn it")
    if match["learn_from_me"]:
        parts.append("they want to learn " + ", ".join(match["learn_from_me"])
                     + " — you teach it")
    detail = (" (" + "; ".join(parts) + ")") if parts else ""
    await notify.notify_user(
        db, user_id, "skill_connect",
        f"🤝 {user.first_name} wants to swap skills with you{detail}. "
        f"Open your chat with them to arrange it.")
    notify.record(db, user_id, "skill_connect",
                  actor_id=user.telegram_id,
                  text="wants to swap skills with you" + detail)
    return {"ok": True, "user_id": user_id, "match": match}


# ---------------------------------------------------------------------------
# Phase 230: personal habit tracker (owner picked model 1, Dec 1,
# 05:32 Dhaka) — add your own habits, tick daily, streaks (7/30
# days), calendar view. Private by default (show_on_profile opts
# one habit into the profile). NO POINTS — the streak is the
# reward, so nothing here touches the points ledger, the gate or
# levels. Day boundary is Asia/Dhaka (Phase 180 rule).
# ---------------------------------------------------------------------------

def _habit_streak_days(db, habit_id):
    """Set of Dhaka ISO dates this habit was ticked."""
    return {r[0] for r in db.query(models.HabitTick.day).filter_by(
        habit_id=habit_id).all()}


def _habit_streak(days, today=None):
    """Current consecutive-day streak ending today (or yesterday
    if today is not ticked yet — the streak is still alive until
    the day ends). One missed day breaks it. Same walk as the
    check-in streak (_checkin_streak)."""
    cur = today or _dhaka_now().date()
    if cur.isoformat() not in days:
        cur -= timedelta(days=1)
    streak = 0
    while cur.isoformat() in days:
        streak += 1
        cur -= timedelta(days=1)
    return streak


def _habit_best_streak(days):
    """Longest consecutive run anywhere in the tick history."""
    best = run = 0
    prev = None
    for d in sorted(days):
        cur = datetime.fromisoformat(d).date()
        if prev is not None and (cur - prev).days == 1:
            run += 1
        else:
            run = 1
        best = max(best, run)
        prev = cur
    return best


def _habit_out(db, h):
    days = _habit_streak_days(db, h.id)
    today = _dhaka_now().date().isoformat()
    streak = _habit_streak(days)
    return {"id": h.id,
            "name": h.name,
            "show_on_profile": bool(h.show_on_profile),
            "streak": streak,
            "best_streak": _habit_best_streak(days),
            "ticked_today": today in days,
            "created_at": h.created_at.isoformat() if h.created_at else None}


def _habits_for_profile(db, viewer_id, target_id):
    """Habits the target chose to show on their profile — name +
    streak only, never the tick history. The viewer sees them only
    when they may see this profile (the Phase 136 rule, same as
    skills)."""
    if not _can_see_posts(db, viewer_id, target_id):
        return []
    rows = db.query(models.Habit).filter_by(
        user_id=target_id, show_on_profile=True).order_by(
        models.Habit.id).all()
    out = []
    for h in rows:
        days = _habit_streak_days(db, h.id)
        out.append({"name": h.name,
                    "streak": _habit_streak(days),
                    "ticked_today":
                        _dhaka_now().date().isoformat() in days})
    return out


def _get_own_habit(db, user_id, habit_id):
    h = db.get(models.Habit, habit_id)
    if h is None:
        raise HTTPException(404, "Habit not found")
    if h.user_id != user_id:
        raise HTTPException(403, "Only the owner can change this habit")
    return h


class HabitIn(BaseModel):
    name: str = ""


class HabitShowIn(BaseModel):
    show: bool = False


@app.post("/me/habits")
def add_my_habit(body: HabitIn,
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Add one of your own habits. Private by default — it shows
    on your profile only if you flip show_on_profile."""
    _enforce_rate("habits", f"u{user.telegram_id}")
    name = (body.name or "").strip()
    if not name or len(name) > HABIT_MAX_LEN:
        raise HTTPException(400, "Habit name must be 1-80 characters")
    bad = banned_word_in(db, name)
    if bad:
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    mine = db.query(models.Habit).filter_by(
        user_id=user.telegram_id).all()
    if len(mine) >= HABIT_MAX_PER_USER:
        raise HTTPException(400, "You can track up to 20 habits")
    for h in mine:
        if h.name.lower() == name.lower():
            raise HTTPException(400, "You already track this habit")
    h = models.Habit(user_id=user.telegram_id, name=name)
    db.add(h)
    db.commit()
    db.refresh(h)
    return _habit_out(db, h)


@app.get("/me/habits")
def my_habits(user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    rows = db.query(models.Habit).filter_by(
        user_id=user.telegram_id).order_by(models.Habit.id).all()
    return {"habits": [_habit_out(db, h) for h in rows],
            "suggestions": list(HABIT_SUGGESTIONS)}


@app.delete("/me/habits/{habit_id}")
def remove_my_habit(habit_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _enforce_rate("habits", f"u{user.telegram_id}")
    h = _get_own_habit(db, user.telegram_id, habit_id)
    db.query(models.HabitTick).filter_by(habit_id=h.id).delete()
    db.delete(h)
    db.commit()
    return {"ok": True}


@app.post("/me/habits/{habit_id}/tick")
def tick_my_habit(habit_id: int,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Tick today's Dhaka day. Idempotent — ticking twice keeps
    one row and one streak."""
    _enforce_rate("habits", f"u{user.telegram_id}")
    h = _get_own_habit(db, user.telegram_id, habit_id)
    today = _dhaka_now().date().isoformat()
    row = db.query(models.HabitTick).filter_by(
        habit_id=h.id, day=today).first()
    if row is None:
        db.add(models.HabitTick(habit_id=h.id,
                                user_id=user.telegram_id, day=today))
        db.commit()
    return {"ticked": True, "habit": _habit_out(db, h)}


@app.post("/me/habits/{habit_id}/untick")
def untick_my_habit(habit_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Remove today's tick (tapped by mistake)."""
    _enforce_rate("habits", f"u{user.telegram_id}")
    h = _get_own_habit(db, user.telegram_id, habit_id)
    today = _dhaka_now().date().isoformat()
    db.query(models.HabitTick).filter_by(
        habit_id=h.id, day=today).delete()
    db.commit()
    return {"ticked": False, "habit": _habit_out(db, h)}


@app.get("/me/habits/calendar")
def habit_calendar(habit_id: int, year: int, month: int,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Ticked days of one month, for the calendar view."""
    h = _get_own_habit(db, user.telegram_id, habit_id)
    if not (2000 <= year <= 2100 and 1 <= month <= 12):
        raise HTTPException(400, "Bad year or month")
    prefix = f"{year:04d}-{month:02d}-"
    days = sorted({r[0] for r in db.query(models.HabitTick.day).filter(
        models.HabitTick.habit_id == h.id,
        models.HabitTick.day.like(prefix + "%")).all()})
    return {"habit_id": h.id, "year": year, "month": month, "days": days}


@app.post("/me/habits/{habit_id}/show")
def show_my_habit(habit_id: int, body: HabitShowIn,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Show this habit on your profile, or hide it again.
    Default is hidden — nothing is public unless you flip this."""
    _enforce_rate("habits", f"u{user.telegram_id}")
    h = _get_own_habit(db, user.telegram_id, habit_id)
    h.show_on_profile = bool(body.show)
    db.commit()
    db.refresh(h)
    return _habit_out(db, h)


# Blocking (second-pass audit R5, security §5/§6): a member's
# self-help control against harassment. Blocking hides both sides'
# content from each other, removes follows in both directions, and
# refuses new follows/comments/likes/shares between the two.
# ---------------------------------------------------------------------------

@app.post("/users/{telegram_id}/block")
def toggle_block(telegram_id: int,
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    if telegram_id == user.telegram_id:
        raise HTTPException(400, "You cannot block yourself")
    if telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official Nexora Social account cannot be blocked")
    if db.get(models.User, telegram_id) is None:
        raise HTTPException(404, "User not found")
    existing = db.query(models.UserBlock).filter_by(
        blocker_id=user.telegram_id, blocked_id=telegram_id).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"blocked": False}
    db.add(models.UserBlock(blocker_id=user.telegram_id,
                            blocked_id=telegram_id))
    # A block ends the follow relationship in both directions.
    db.query(models.Follow).filter(or_(
        (models.Follow.follower_id == user.telegram_id)
        & (models.Follow.following_id == telegram_id),
        (models.Follow.follower_id == telegram_id)
        & (models.Follow.following_id == user.telegram_id),
    )).delete(synchronize_session=False)
    db.commit()
    return {"blocked": True}


@app.get("/me/blocked")
def my_blocked(user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    rows = db.query(models.UserBlock).filter_by(
        blocker_id=user.telegram_id) \
        .order_by(models.UserBlock.id.desc()).limit(200).all()
    out = []
    for r in rows:
        bu = db.get(models.User, r.blocked_id)
        out.append({
            "telegram_id": r.blocked_id,
            "first_name": bu.first_name if bu else "",
            "username": bu.username if bu else None,
            "photo_file_id": bu.photo_file_id if bu else None,
        })
    return {"blocked": out}


@app.post("/users/{telegram_id}/mute")
def toggle_mute(telegram_id: int,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Phase 174: mute is a one-way, silent hide. No notification
    is sent, follows stay as they are, DMs are untouched, and a
    blocked member stays hidden even if unmuted (block is checked
    separately everywhere mute is). The official account cannot
    be muted, mirroring the block rule."""
    if telegram_id == user.telegram_id:
        raise HTTPException(400, "You cannot mute yourself")
    if telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official Nexora Social account cannot be muted")
    if db.get(models.User, telegram_id) is None:
        raise HTTPException(404, "User not found")
    existing = db.query(models.Mute).filter_by(
        muter_id=user.telegram_id, muted_id=telegram_id).first()
    if existing:
        db.delete(existing)
        db.commit()
        return {"muted": False}
    db.add(models.Mute(muter_id=user.telegram_id, muted_id=telegram_id))
    db.commit()
    return {"muted": True}


@app.get("/me/muted")
def my_muted(user: models.User = Depends(current_user),
             db: Session = Depends(get_db)):
    rows = db.query(models.Mute).filter_by(
        muter_id=user.telegram_id) \
        .order_by(models.Mute.id.desc()).limit(200).all()
    out = []
    for r in rows:
        mu = db.get(models.User, r.muted_id)
        out.append({
            "telegram_id": r.muted_id,
            "first_name": mu.first_name if mu else "",
            "username": mu.username if mu else None,
            "photo_file_id": mu.photo_file_id if mu else None,
        })
    return {"muted": out}


# ---------------------------------------------------------------------------
# Referrals, points, search, reports (PRD sections 4-5, MVP items 8-10)
# ---------------------------------------------------------------------------

@app.post("/me/photo/sync")
async def sync_photo(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Pull the member's Telegram profile picture (file_id) so profiles
    show the real photo. Runs when the app opens and no photo is stored
    yet; the actual Bot API fetch needs the live token."""
    from . import photosync
    if not user.photo_file_id:
        fid = await photosync.fetch_telegram_photo_file_id(user.telegram_id)
        if fid:
            user.photo_file_id = fid
            db.commit()
    return {"photo_file_id": user.photo_file_id}


@app.post("/me/photo/upload")
async def upload_my_photo(file: UploadFile = File(...),
                          x_upload_id: Optional[str] = Header(None),
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Set the member's profile picture from a photo picked in the app.
    The upload goes to Telegram (as the bot) for its file_id; the new
    photo then appears everywhere avatars render."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(400, "Please choose a photo (JPG, PNG, WebP or HEIC)")
    _enforce_rate("upload", f"u{user.telegram_id}")
    _, file_id = await _telegram_upload_or_400(user, file)
    user.photo_file_id = file_id
    db.commit()
    body = {"photo_file_id": file_id}
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/me/cover/upload")
async def upload_my_cover(file: UploadFile = File(...),
                          x_upload_id: Optional[str] = Header(None),
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Phase 40 (owner: a cover photo option on the profile).
    Mirrors the profile-photo upload: the image goes to Telegram
    for its file_id and shows as the banner atop the profile."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(400, "Please choose a photo (JPG, PNG, WebP or HEIC)")
    _enforce_rate("upload", f"u{user.telegram_id}")
    _, file_id = await _telegram_upload_or_400(user, file)
    user.cover_file_id = file_id
    db.commit()
    body = {"cover_file_id": file_id}
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


class MyProfileIn(BaseModel):
    first_name: Optional[str] = Field(default=None, max_length=128)
    bio: Optional[str] = Field(default=None, max_length=500)


@app.post("/me/profile")
def edit_my_profile(body: MyProfileIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 40 (owner: the bio must be writable by the member).
    Self-service name + bio editing — until now only an admin
    could change a bio (Phase 24).

    Phase 42 (owner): the name may change only ONCE every 60
    days. An unchanged name never trips (or consumes) the rule,
    so bio-only edits stay free at all times; the admin panel
    keeps its unrestricted override."""
    # Phase 317: profile name/bio go through the banned-word list.
    if banned_word_in(db, body.first_name or "") or \
            banned_word_in(db, body.bio or ""):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    if body.first_name is not None:
        name = body.first_name.strip()
        if not name:
            raise HTTPException(400, "Name can't be empty")
        if name != (user.first_name or ""):
            if user.name_changed_at is not None:
                elapsed = (datetime.utcnow()
                           - user.name_changed_at).total_seconds()
                wait = 60 * 86400 - elapsed
                if wait > 0:
                    days = int(wait // 86400) + 1
                    raise HTTPException(
                        400, "Name can be changed once every 60 days"
                             f" — try again in {days} day"
                             f"{'s' if days != 1 else ''}")
            user.first_name = name
            user.name_changed_at = datetime.utcnow()
    if body.bio is not None:
        user.bio = body.bio.strip()
    db.commit()
    return {"first_name": user.first_name, "bio": user.bio or ""}


# --------------------------------------------------------- Phase 366 --
# Profile Completion / personal information (owner Dec 28:
# photo, cover, name, bio, profession/role, location, website,
# social links, interests/skills, date of birth, language,
# phone, Gmail). Phone/Gmail/DOB/location are PRIVATE by
# default — each has its own show toggle and the public
# profile endpoint only sends a field when its toggle is on.
class PersonalInfoIn(BaseModel):
    phone: Optional[str] = Field(default=None, max_length=32)
    email: Optional[str] = Field(default=None, max_length=128)
    show_phone: Optional[bool] = None
    show_email: Optional[bool] = None
    profession: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=128)
    show_location: Optional[bool] = None
    website: Optional[str] = Field(default=None, max_length=256)
    social_links: Optional[str] = Field(default=None, max_length=1000)
    interests: Optional[str] = Field(default=None, max_length=256)
    date_of_birth: Optional[str] = Field(default=None, max_length=10)
    show_dob: Optional[bool] = None
    language: Optional[str] = Field(default=None, max_length=64)


def _personal_info_payload(db, user):
    pf = db.query(models.Portfolio).filter_by(
        user_id=user.telegram_id).first()
    skills = db.query(models.SkillEntry).filter_by(
        user_id=user.telegram_id).count()
    items = [
        ("photo", "Profile photo", bool(user.photo_file_id)),
        ("cover", "Cover photo", bool(user.cover_file_id)),
        ("name", "Name", bool((user.first_name or "").strip())),
        ("bio", "Bio", bool((user.bio or "").strip())),
        ("profession", "Profession / role",
         bool((getattr(user, "profession", None) or "").strip()
              or (pf and (pf.role or "").strip()))),
        ("location", "Location",
         bool((getattr(user, "location", None) or "").strip())),
        ("website", "Website",
         bool((getattr(user, "website", None) or "").strip()
              or (pf and (pf.card_website or "").strip()))),
        ("social_links", "Social links",
         bool((getattr(user, "social_links", None) or "").strip())),
        ("interests", "Interests / skills",
         bool((getattr(user, "interests", None) or "").strip()
              or skills)),
        ("date_of_birth", "Date of birth",
         bool(getattr(user, "date_of_birth", None))),
        ("language", "Language", bool(user.language_code)),
        ("phone", "Phone number", bool(getattr(user, "phone", None))),
        ("email", "Gmail (email)",
         bool(getattr(user, "email", None))),
    ]
    done = sum(1 for _k, _l, d in items if d)
    return {
        "phone": getattr(user, "phone", None),
        "email": getattr(user, "email", None),
        "show_phone": bool(getattr(user, "show_phone", False)),
        "show_email": bool(getattr(user, "show_email", False)),
        "profession": getattr(user, "profession", None) or "",
        "location": getattr(user, "location", None) or "",
        "show_location": bool(getattr(user, "show_location", False)),
        "website": getattr(user, "website", None) or "",
        "social_links": getattr(user, "social_links", None) or "",
        "interests": getattr(user, "interests", None) or "",
        "date_of_birth": getattr(user, "date_of_birth", None) or "",
        "show_dob": bool(getattr(user, "show_dob", False)),
        "language": user.language_code or "",
        "completion": {
            "percent": round(100 * done / len(items)),
            "done": done, "total": len(items),
            "items": [{"key": k, "label": l, "done": d}
                      for k, l, d in items],
        },
    }


@app.get("/me/personal-info")
def my_personal_info(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Phase 366: the caller's own personal information +
    profile-completion score. Own row only — contact fields
    never ride any other member's payload by default."""
    me = db.get(models.User, user.telegram_id)
    return _personal_info_payload(db, me)


@app.post("/me/personal-info")
def save_personal_info(body: PersonalInfoIn,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    me = db.get(models.User, user.telegram_id)
    if body.phone is not None:
        phone = re.sub(r"[\s\-()]", "", body.phone.strip())
        if phone and not re.fullmatch(r"\+?[0-9]{7,15}", phone):
            raise HTTPException(
                400, "Enter a valid phone number "
                     "(7-15 digits, +country code optional)")
        me.phone = phone or None
    if body.email is not None:
        email = body.email.strip().lower()
        if email and not re.fullmatch(
                r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(400, "Enter a valid email address")
        me.email = email or None
    if body.website is not None:
        site = body.website.strip()
        if site and not site.lower().startswith(
                ("http://", "https://")):
            raise HTTPException(
                400, "Website must start with http:// or https://")
        me.website = site or None
    if body.social_links is not None:
        lines = [ln.strip() for ln in
                 body.social_links.splitlines() if ln.strip()]
        if len(lines) > 5:
            raise HTTPException(
                400, "At most 5 social links, one per line")
        for ln in lines:
            if not ln.lower().startswith(("http://", "https://")):
                raise HTTPException(
                    400, "Each social link must start with "
                         "http:// or https://")
        me.social_links = "\n".join(lines) or None
    if body.date_of_birth is not None:
        dob = body.date_of_birth.strip()
        if dob:
            try:
                born = datetime.strptime(dob, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(
                    400, "Date of birth must be a real date")
            if born.year < 1900 or born > datetime.utcnow().date():
                raise HTTPException(
                    400, "Date of birth must be a real date")
        me.date_of_birth = dob or None
    for field in ("profession", "location", "interests"):
        val = getattr(body, field)
        if val is not None:
            if banned_word_in(db, val):
                raise HTTPException(400, BANNED_WORD_MESSAGE)
            setattr(me, field, val.strip() or None)
    if body.language is not None:
        lang = body.language.strip()
        if lang and not re.fullmatch(r"[A-Za-z][A-Za-z \-]{0,63}",
                                     lang):
            raise HTTPException(400, "Enter a valid language")
        me.language_code = lang or None
    for field in ("show_phone", "show_email", "show_location",
                  "show_dob"):
        val = getattr(body, field)
        if val is not None:
            setattr(me, field, bool(val))
    db.commit()
    return _personal_info_payload(db, me)


class PhoneContactIn(BaseModel):
    response: str = Field(max_length=4096)


@app.post("/me/phone-from-telegram")
def phone_from_telegram(body: PhoneContactIn,
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    """Phase 373: one-tap phone from Telegram requestContact.
    The signed contact response is validated server-side with
    the same WebApp HMAC + freshness as initData; the contact
    must belong to the caller. Saved private by default (the
    show switch is left exactly as the member set it; a first
    save starts hidden). Gmail stays manual — Telegram has
    no email to share."""
    import json as _json
    import urllib.parse as _up
    if validate_init_data(body.response, settings.BOT_TOKEN,
                          max_age=300) is None:
        raise HTTPException(400, "Telegram contact could not be "
                                 "verified — tap again")
    parsed = dict(_up.parse_qsl(body.response,
                                 keep_blank_values=True))
    try:
        contact = _json.loads(parsed.get("contact", "{}"))
    except Exception:
        contact = {}
    if int(contact.get("user_id") or 0) != user.telegram_id:
        raise HTTPException(400, "That contact is not your own "
                                 "Telegram number")
    phone = re.sub(r"[\s\-()]", "",
                   str(contact.get("phone_number") or ""))
    if phone and not phone.startswith("+"):
        phone = "+" + phone
    if not re.fullmatch(r"\+[0-9]{7,15}", phone):
        raise HTTPException(400, "Telegram sent an invalid number")
    me = db.get(models.User, user.telegram_id)
    if not me.phone:
        me.show_phone = False
    me.phone = phone
    db.commit()
    return _personal_info_payload(db, me)


@app.get("/me/referrals")
def my_referrals(user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    # Second-pass audit (R2): cap the page at the newest 200 and
    # report the true total from a count, not from the page length.
    total = db.query(models.Referral).filter_by(
        referrer_id=user.telegram_id).count()
    rows = db.query(models.Referral).filter_by(
        referrer_id=user.telegram_id) \
        .order_by(models.Referral.id.desc()).limit(200).all()
    rows.reverse()
    out = []
    for r in rows:
        nu = db.get(models.User, r.new_user_id)
        out.append({
            "new_user_id": r.new_user_id,
            "first_name": nu.first_name if nu else "",
            "username": nu.username if nu else None,
            "qualified": bool(r.qualified),
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return {"referrals": out, "total": total}


@app.get("/me/points")
def my_points(user: models.User = Depends(current_user),
              db: Session = Depends(get_db), before: int = 0):
    # Phase 124: keyset paging for the points-history "Show more"
    # button — before=<oldest id seen> returns the next 20 older
    # rows; before=0 (default) is the latest 20, as before.
    me = db.get(models.User, user.telegram_id)
    q = db.query(models.PointsLedger).filter_by(user_id=user.telegram_id)
    if before > 0:
        q = q.filter(models.PointsLedger.id < before)
    rows = q.order_by(models.PointsLedger.id.desc()).limit(20).all()
    return {
        "balance": me.points_balance if me else 0,
        "entries": [{
            "id": e.id, "amount": e.amount, "reason": e.reason,
            "ref_id": e.ref_id,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        } for e in rows],
    }


@app.get("/me/qr-token")
def my_qr_token(user: models.User = Depends(current_user)):
    """Phase 114: mint the caller's QR capability token."""
    return {"token": _qr_token(user.telegram_id)}


@app.get("/me/qr")
def my_qr(qt: str = ""):
    """Phase 114: the caller's branded profile QR as a PNG. The
    user-bound token in ?qt= is the auth (no header on <img>)."""
    user_id = _qr_token_ok(qt)
    if user_id is None:
        raise HTTPException(401, "Invalid QR token")
    if not settings.BOT_USERNAME:
        raise HTTPException(503, "Bot username is not configured")
    png = _build_profile_qr_png(_profile_link(user_id))
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "private, max-age=86400"})


@app.get("/me/qr-card")
def my_qr_card(qt: str = "", db: Session = Depends(get_db)):
    """Phase 284: the full profile card as one PNG (avatar + name +
    QR + NEXORA SOCIAL) for Download — a shared image must carry its
    context. Same user-bound ?qt= token auth as /me/qr, same 7-day
    expiry; counts are the caller's real ones."""
    user_id = _qr_token_ok(qt)
    if user_id is None:
        raise HTTPException(401, "Invalid QR token")
    if not settings.BOT_USERNAME:
        raise HTTPException(503, "Bot username is not configured")
    user = db.get(models.User, user_id)
    if user is None:
        raise HTTPException(404, "User not found")
    followers = db.query(models.Follow).filter_by(
        following_id=user_id).count()
    if user_id == OFFICIAL_ID:
        followers += OFFICIAL_FOLLOWER_BASE
    following = db.query(models.Follow).filter_by(
        follower_id=user_id).count()
    posts = db.query(models.Post).filter_by(
        user_id=user_id, is_deleted=False).filter(
            models.Post.type != "repost").count()
    png = _build_profile_card_png(
        user, _profile_link(user_id), followers, following, posts)
    return Response(content=png, media_type="image/png",
                    headers={"Cache-Control": "private, max-age=86400"})


@app.get("/search")
def search(q: str = "", limit: int = 20, offset: int = 0,
           user: models.User = Depends(current_user),
           db: Session = Depends(get_db)):
    _enforce_rate("search", f"u{user.telegram_id}")
    q = q.strip()[:100]
    hidden = _block_related_ids(db, user.telegram_id)
    if q.startswith("#"):
        tag = q[1:].lower()
        if not tag:
            return {"users": [], "posts": []}
        # Phase 179 (audit H7): the tag match is a DB-level
        # predicate now, not a fetch-newest-100-then-filter in
        # Python — a post with the tag older than the 100 newest
        # was silently unfindable. hashtags is a space-joined,
        # lowercased, deduped column (extract_hashtags), so the
        # tag must match a whole token: start, middle, end, or
        # alone — #art never matches #artist. LIKE wildcards in
        # the tag are escaped with "!" so "_" cannot match any
        # character. Muted authors are excluded too (the feed
        # and hashtag feed already were); private stays
        # follower-only (Phase 136).
        private_ids = _private_author_ids(db)
        followed = set()
        if private_ids:
            followed = {f.following_id for f in
                        db.query(models.Follow).filter_by(
                            follower_id=user.telegram_id)}
        muted = _muted_ids(db, user.telegram_id)
        esc = tag.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        col = models.Post.hashtags
        pred = or_(col == tag,
                   col.like(esc + " %", escape="!"),
                   col.like("% " + esc + " %", escape="!"),
                   col.like("% " + esc, escape="!"))
        rows = (db.query(models.Post).filter_by(is_deleted=False)
                .filter(pred)
                .order_by(models.Post.id.desc()).limit(100).all())
        matched = [p for p in rows
                   if p.user_id not in hidden
                   and p.user_id not in muted
                   and (p.user_id not in private_ids
                        or p.user_id in followed
                        or p.user_id == user.telegram_id)][:20]
        return {"users": [], "posts": _post_list(db, matched, user.telegram_id)}
    if not q:
        return {"users": [], "posts": []}
    like = _like_pattern(q)
    _sl, _so = _page395(limit, offset, 20, 50)
    users = db.query(models.User).filter(
        (models.User.first_name.ilike(like, escape="\\"))
        | (models.User.username.ilike(like, escape="\\"))) \
        .order_by(models.User.first_name, models.User.telegram_id) \
        .offset(_so).limit(_sl + 1).all()
    _shas = len(users) > _sl; users = users[:_sl]
    muted = _muted_ids(db, user.telegram_id)
    users = [u for u in users
             if u.telegram_id not in hidden
             and u.telegram_id not in muted
             and not u.is_banned]
    return {
        "users": [{
            "telegram_id": u.telegram_id, "first_name": u.first_name,
            "username": u.username, "bio": u.bio,
            "is_verified": _verified(u),
            "photo_file_id": u.photo_file_id,
        } for u in users],
        "posts": [], "has_more": _shas,
        "next_offset": _so + _sl,
    }


class ReportIn(BaseModel):
    post_id: int
    reason: str = Field(default="", max_length=256)


@app.post("/reports")
def create_report(body: ReportIn, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    _enforce_rate("report", f"u{user.telegram_id}")
    p = db.get(models.Post, body.post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    rep = models.Report(post_id=p.id, reporter_id=user.telegram_id,
                        reason=body.reason)
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return {
        "id": rep.id, "post_id": rep.post_id, "reporter_id": rep.reporter_id,
        "reason": rep.reason, "status": rep.status,
    }


@app.get("/users/{telegram_id}/posts")
def user_posts(telegram_id: int, cursor: int = 0,
               user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    # Phase 179 (audit M4): 240/h per member — profile browsing
    # opens one list per profile view, far below this.
    _enforce_rate("user_posts", f"u{user.telegram_id}")
    # Phase 178 (audit H1): the guard was one-direction —
    # a viewer who blocked the target still got the full
    # post list. Both directions 404 now.
    if db.get(models.User, telegram_id) is None \
            or _blocked_by(db, telegram_id, user.telegram_id) \
            or _blocked_by(db, user.telegram_id, telegram_id):
        raise HTTPException(404, "User not found")
    # Phase 136: a private account's posts are locked to
    # non-followers — the list comes back empty with a flag.
    if telegram_id != user.telegram_id and not _can_see_posts(
            db, user.telegram_id, telegram_id):
        return {"posts": [], "next_cursor": None, "locked": True}
    # Phase 179 (audit M5): fetch-then-filter loop, as in
    # /feed — the cursor used to come from the pre-filter page,
    # so a page could return 0 posts with a non-null cursor when
    # post_dict dropped reposts of invisible originals. One row
    # past the page is kept as a peek: the cursor is non-null
    # ONLY when a 21st kept post exists. Ids strictly decrease,
    # so the loop always terminates. Page one still leads with
    # the pinned post (Phase 123); later pages exclude it, as
    # before.
    rows = []
    next_cursor = None
    last_examined = cursor
    exhausted = False
    while len(rows) < 21 and not exhausted:
        qq = db.query(models.Post).filter_by(
            user_id=telegram_id, is_deleted=False)
        if cursor == 0 and last_examined == 0:
            # Phase 123: the author's pinned post leads page one.
            qq = qq.order_by(models.Post.is_pinned.desc(),
                             models.Post.id.desc())
        else:
            # Later pages are plain newest-first, and the pinned
            # post (already shown first on page one) is excluded
            # so it never appears twice.
            qq = qq.filter(models.Post.id < last_examined,
                           models.Post.is_pinned == False)
            qq = qq.order_by(models.Post.id.desc())
        batch = qq.limit(20).all()
        if not batch:
            break
        if len(batch) < 20:
            exhausted = True
        for p in batch:
            last_examined = p.id
            if getattr(p, "repost_of_id", None):
                orig = db.get(models.Post, p.repost_of_id)
                if orig is None or orig.is_deleted:
                    continue
                if not _post_visible_to(db, user.telegram_id, orig):
                    continue
            rows.append(p)
            if len(rows) >= 21:
                break
    if len(rows) > 20:
        next_cursor = rows[19].id
        rows = rows[:20]
    counts = _post_view_counts(db, rows)
    _warm_authors(db, rows)
    return {"posts": _post_list(db, rows, user.telegram_id, counts=counts),
            "next_cursor": next_cursor}


@app.get("/leaderboard")
def leaderboard(user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    # Phase 180 (audit M23): rank by LIFETIME points (positive
    # ledger sum) — the same figure the gate, levels and the
    # Members-browse sort use — not the spendable balance, so a
    # creator who cashes out a payout keeps their rank. Rank is
    # 1 + the count of members strictly above; ties share a rank
    # (in the top-50 list and in the outsider "me" rank alike).
    lifetime_sq = db.query(
        models.PointsLedger.user_id.label("uid"),
        func.coalesce(func.sum(models.PointsLedger.amount), 0).label(
            "pts")).filter(models.PointsLedger.amount > 0) \
        .group_by(models.PointsLedger.user_id).subquery()
    lp = func.coalesce(lifetime_sq.c.pts, 0)
    # Phase 182 (audit L15): muted members are hidden from the
    # viewer here too — the top-50 query and the outsider "me"
    # rank below both exclude them.
    muted = _muted_ids(db, user.telegram_id)
    q = db.query(models.User, lp.label("lifetime")) \
        .outerjoin(lifetime_sq,
                   lifetime_sq.c.uid == models.User.telegram_id) \
        .filter(models.User.is_banned == False)
    if muted:
        q = q.filter(~models.User.telegram_id.in_(muted))
    rows = q.order_by(lp.desc(),
                      models.User.telegram_id).limit(50).all()
    out = []
    for u, lifetime in rows:
        pts = int(lifetime or 0)
        rank = 1 + sum(1 for r in out if r["points"] > pts)
        out.append({"rank": rank, "telegram_id": u.telegram_id,
                    "first_name": u.first_name, "username": u.username,
                    "points": pts,
                    "is_verified": _verified(u),
                    "photo_file_id": u.photo_file_id})
    mine = next((r for r in out if r["telegram_id"] == user.telegram_id), None)
    if mine is None:
        my_points = _lifetime_points(db, user.telegram_id)
        hq = db.query(models.User).join(
            lifetime_sq,
            lifetime_sq.c.uid == models.User.telegram_id).filter(
            models.User.is_banned == False,
            lifetime_sq.c.pts > my_points)
        if muted:
            hq = hq.filter(~models.User.telegram_id.in_(muted))
        higher = hq.count()
        mine = {"rank": higher + 1, "telegram_id": user.telegram_id,
                "first_name": user.first_name, "username": user.username,
                "points": my_points,
                "is_verified": _verified(user),
                "photo_file_id": user.photo_file_id}
    return {"leaders": out, "me": mine}


class PlaneScoreIn(BaseModel):
    score: int


@app.post("/games/plane-landing/score")
def submit_plane_score(payload: PlaneScoreIn,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 228: record a member's Island Plane Landing best —
    only when the submitted score beats the stored best."""
    _enforce_rate("game_score", f"u{user.telegram_id}")
    if payload.score < 0 or payload.score > 5000:
        raise HTTPException(400, "score out of range")
    row = db.query(models.GamePlaneScore).filter(
        models.GamePlaneScore.user_id == user.telegram_id).first()
    if row is None:
        row = models.GamePlaneScore(user_id=user.telegram_id,
                                    score=payload.score)
        db.add(row)
        db.commit()
        return {"best": row.score, "is_new_best": True}
    if payload.score > row.score:
        row.score = payload.score
        db.commit()
        return {"best": row.score, "is_new_best": True}
    return {"best": row.score, "is_new_best": False}


@app.get("/games/plane-landing/leaderboard")
def plane_leaderboard(user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 228: top-10 Island Plane Landing best scores + the
    viewer's own rank. Banned members never appear; muted members
    are hidden from the viewer (Phase 182 precedent)."""
    muted = _muted_ids(db, user.telegram_id)
    q = db.query(models.GamePlaneScore, models.User).join(
        models.User,
        models.User.telegram_id == models.GamePlaneScore.user_id).filter(
        models.User.is_banned == False)
    if muted:
        q = q.filter(~models.GamePlaneScore.user_id.in_(muted))
    rows = q.order_by(models.GamePlaneScore.score.desc(),
                      models.GamePlaneScore.user_id).limit(10).all()
    out = []
    for r, u in rows:
        rank = 1 + sum(1 for x in out if x["score"] > r.score)
        out.append({"rank": rank, "telegram_id": u.telegram_id,
                    "first_name": u.first_name, "username": u.username,
                    "score": r.score,
                    "is_verified": _verified(u),
                    "photo_file_id": u.photo_file_id})
    mine_row = db.query(models.GamePlaneScore).filter(
        models.GamePlaneScore.user_id == user.telegram_id).first()
    my_score = mine_row.score if mine_row else 0
    hq = db.query(models.GamePlaneScore).join(
        models.User,
        models.User.telegram_id == models.GamePlaneScore.user_id).filter(
        models.User.is_banned == False,
        models.GamePlaneScore.score > my_score)
    if muted:
        hq = hq.filter(~models.GamePlaneScore.user_id.in_(muted))
    higher = hq.count()
    me = {"rank": higher + 1, "telegram_id": user.telegram_id,
          "first_name": user.first_name, "username": user.username,
          "score": my_score, "is_verified": _verified(user),
          "photo_file_id": user.photo_file_id}
    return {"leaders": out, "me": me}


# Phase 401 BOTIXA lobby/progression/economy — server is source of truth.
# Solo/Duo/Squad are BOT-team modes (honest: no fake human multiplayer;
# real-time PvP needs a game server, planned separately).
import secrets as _secrets401
BOTIXA_SKINS401={"classic":0,"sky":300,"gold":800,"royal":20}
BOTIXA_MISSIONS401=[("m_kills10","kills",10,150),("m_win1","wins",1,5),
 ("m_match5","matches",5,200),("m_kills50","kills",50,10)]
def _botixa_profile401(db,uid):
    r=db.query(models.BotixaProfile).filter_by(user_id=uid).first()
    if r is None:
        r=models.BotixaProfile(user_id=uid);db.add(r);db.commit();db.refresh(r)
    return r
def _botixa_out401(db,user,r):
    day,_=_today(); owned=[x for x in (r.owned or "classic").split(",") if x]
    claimed=[x for x in (r.claimed or "").split(",") if x]
    lvl=1+(r.xp or 0)//500
    return {"name":user.first_name,"username":user.username,"level":lvl,
     "xp":r.xp,"xp_next":lvl*500,"gold":r.gold,"gems":r.gems,
     "matches":r.matches,"wins":r.wins,"kills":r.kills,"best":r.best,
     "daily_ready":r.daily_day!=day,"daily_streak":r.daily_streak,
     "owned":owned,"equipped":r.equipped,
     "skins":[{"id":k,"price":v,"currency":"gems" if k=="royal" else "gold",
       "owned":k in owned} for k,v in BOTIXA_SKINS401.items()],
     "missions":[{"id":m,"metric":met,"goal":g,"reward":rw,
       "progress":min(g,getattr(r,met) or 0),"claimed":m in claimed}
       for m,met,g,rw in BOTIXA_MISSIONS401],
     "battle_pass":{"tier":min(10,1+(r.xp or 0)//1000),
       "xp":r.xp,"next":min(10,1+(r.xp or 0)//1000)*1000},
     "settings":r.settings or "{}","multiplayer":"bot-teams"}
@app.get("/games/botixa/profile")
def botixa_profile401(user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    return _botixa_out401(db,user,_botixa_profile401(db,user.telegram_id))
@app.post("/games/botixa/daily")
def botixa_daily401(user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    _enforce_rate("game_score",f"u{user.telegram_id}")
    r=_botixa_profile401(db,user.telegram_id);day,_=_today()
    if r.daily_day==day: raise HTTPException(409,"daily already claimed")
    r.daily_streak=(r.daily_streak or 0)+1;r.daily_day=day
    reward=50+min(150,(r.daily_streak-1)*10);r.gold+=reward
    if r.daily_streak%7==0: r.gems+=2
    db.commit();return {"reward_gold":reward,**_botixa_out401(db,user,r)}
class BotixaStart401(BaseModel): mode: str="solo"
@app.post("/games/botixa/match/start")
def botixa_start401(payload: BotixaStart401,user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    _enforce_rate("game_score",f"u{user.telegram_id}")
    if payload.mode not in ("solo","duo","squad"): raise HTTPException(400,"bad mode")
    _botixa_profile401(db,user.telegram_id)
    tok=_secrets401.token_hex(24)
    db.add(models.BotixaMatch(user_id=user.telegram_id,token=tok,mode=payload.mode));db.commit()
    return {"token":tok,"mode":payload.mode,"allies":{"solo":0,"duo":1,"squad":3}[payload.mode]}
class BotixaFinish401(BaseModel):
    token: str; kills: int; wave: int; won: bool=False; seconds: int=0
@app.post("/games/botixa/match/finish")
def botixa_finish401(payload: BotixaFinish401,user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    _enforce_rate("game_score",f"u{user.telegram_id}")
    m=db.query(models.BotixaMatch).filter_by(token=payload.token,user_id=user.telegram_id).first()
    if m is None or m.finished_at is not None: raise HTTPException(409,"match token invalid or used")
    age=(datetime.utcnow()-m.started_at).total_seconds()
    maxk=sum(2+w*2 for w in range(1,6))
    if not(1<=payload.wave<=5) or not(0<=payload.kills<=maxk): raise HTTPException(400,"result out of range")
    if payload.won and payload.wave<5: raise HTTPException(400,"win needs wave 5")
    if age<20 or payload.seconds>age+30: raise HTTPException(400,"match too short")
    if age>3600: raise HTTPException(409,"match expired")
    pts=payload.kills*25+max(0,payload.wave-1)*40+(200 if payload.won else 0)
    r=_botixa_profile401(db,user.telegram_id)
    m.finished_at=datetime.utcnow();m.kills=payload.kills;m.wave=payload.wave;m.won=payload.won
    r.matches+=1;r.kills+=payload.kills;r.wins+=1 if payload.won else 0
    r.best=max(r.best or 0,pts);r.xp+=pts//2+20;r.gold+=pts//5
    if payload.won: r.gems+=1
    db.commit();return {"points":pts,**_botixa_out401(db,user,r)}
class BotixaSkin401(BaseModel): skin: str
@app.post("/games/botixa/shop/buy")
def botixa_buy401(payload: BotixaSkin401,user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    _enforce_rate("game_score",f"u{user.telegram_id}")
    if payload.skin not in BOTIXA_SKINS401: raise HTTPException(400,"bad skin")
    r=_botixa_profile401(db,user.telegram_id);owned=[x for x in r.owned.split(",") if x]
    if payload.skin in owned: raise HTTPException(409,"already owned")
    price=BOTIXA_SKINS401[payload.skin]
    if payload.skin=="royal":
        if r.gems<price: raise HTTPException(400,"not enough gems")
        r.gems-=price
    else:
        if r.gold<price: raise HTTPException(400,"not enough gold")
        r.gold-=price
    owned.append(payload.skin);r.owned=",".join(owned);r.equipped=payload.skin;db.commit()
    return _botixa_out401(db,user,r)
@app.post("/games/botixa/equip")
def botixa_equip401(payload: BotixaSkin401,user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    r=_botixa_profile401(db,user.telegram_id)
    if payload.skin not in [x for x in r.owned.split(",") if x]: raise HTTPException(400,"not owned")
    r.equipped=payload.skin;db.commit();return _botixa_out401(db,user,r)
class BotixaClaim401(BaseModel): mission: str
@app.post("/games/botixa/mission/claim")
def botixa_claim401(payload: BotixaClaim401,user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    _enforce_rate("game_score",f"u{user.telegram_id}")
    r=_botixa_profile401(db,user.telegram_id)
    spec=next((x for x in BOTIXA_MISSIONS401 if x[0]==payload.mission),None)
    if spec is None: raise HTTPException(400,"bad mission")
    claimed=[x for x in (r.claimed or "").split(",") if x]
    if payload.mission in claimed: raise HTTPException(409,"already claimed")
    if (getattr(r,spec[1]) or 0)<spec[2]: raise HTTPException(400,"mission not complete")
    claimed.append(payload.mission);r.claimed=",".join(claimed)
    if spec[0] in ("m_win1","m_kills50"): r.gems+=spec[3]
    else: r.gold+=spec[3]
    db.commit();return _botixa_out401(db,user,r)
@app.get("/games/botixa/leaderboard")
def botixa_board401(user: models.User=Depends(current_user),db: Session=Depends(get_db)):
    muted=_muted_ids(db,user.telegram_id)
    q=db.query(models.BotixaProfile,models.User).join(models.User,
      models.User.telegram_id==models.BotixaProfile.user_id).filter(models.User.is_banned==False)
    if muted: q=q.filter(~models.BotixaProfile.user_id.in_(muted))
    rows=q.order_by(models.BotixaProfile.xp.desc(),models.BotixaProfile.user_id).limit(20).all()
    return {"leaders":[{"rank":i+1,"name":u.first_name,"username":u.username,
      "level":1+(r.xp or 0)//500,"xp":r.xp,"wins":r.wins,"kills":r.kills}
      for i,(r,u) in enumerate(rows)]}

# ---------------------------------------------------------------------------
# Daily tasks (owner request, Oct 31): small daily goals that pay points,
# each claimable ONCE per day. Progress is counted from today's real
# activity; the claim is guarded by the daily_claims unique row.
# ---------------------------------------------------------------------------

_DHAKA_TZ = ZoneInfo("Asia/Dhaka")


def _dhaka_now():
    """Now in Asia/Dhaka — the day the user experiences."""
    return datetime.now(_DHAKA_TZ)


def _today():
    """Phase 180 (audit M22): the daily boundary is Asia/Dhaka,
    not UTC. Returns (Dhaka ISO date, naive-UTC datetime of Dhaka
    midnight) — created_at rows are stored as naive UTC, so the
    cutoff is midnight-Dhaka expressed in UTC."""
    now = _dhaka_now()
    start_dhaka = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_utc = start_dhaka.astimezone(timezone.utc).replace(tzinfo=None)
    return now.date().isoformat(), start_utc


def _record_follow_task_event(db, follower_id, target_id):
    """Phase 180 (audit M24): a durable follow record for the
    daily follow3 task. Follow rows are hard-deleted on unfollow,
    so counting them lets unfollow + re-follow re-farm the task;
    this row survives unfollow and is unique per (follower,
    target, day), so each distinct target counts once a day."""
    day, _ = _today()
    exists = db.query(models.TaskFollowEvent).filter_by(
        user_id=follower_id, target_id=target_id, day=day).first()
    if exists is None:
        db.add(models.TaskFollowEvent(
            user_id=follower_id, target_id=target_id, day=day))


def _task_progress(db, user_id, task, day, day_start, claimed):
    metric = task["metric"]
    if metric == "checkin":
        return 1 if claimed else 0
    if metric == "follows":
        # Phase 180 (audit M24): distinct targets followed today,
        # from the durable event rows — unfollow + re-follow the
        # same person cannot count twice.
        return db.query(models.TaskFollowEvent).filter_by(
            user_id=user_id, day=day).count()
    if metric == "comments":
        # Phase 180 (audit M24): commenting your own post does
        # not count — only comments on other members' posts.
        return db.query(models.Comment).join(
            models.Post, models.Comment.post_id == models.Post.id
        ).filter(models.Comment.user_id == user_id,
                 models.Comment.created_at >= day_start,
                 models.Post.user_id != user_id).count()
    if metric == "reactions":
        # Phase 180 (audit M24): liking your own post does not
        # count — only likes on other members' posts.
        return db.query(models.Like).join(
            models.Post, models.Like.post_id == models.Post.id
        ).filter(models.Like.user_id == user_id,
                 models.Like.created_at >= day_start,
                 models.Post.user_id != user_id).count()
    if metric == "ads":
        # Phase 180 (audit H14): paused while no ad provider is
        # live — no AdEvent row can unlock the task.
        if not ADS_PROVIDER_LIVE:
            return 0
        return db.query(models.AdEvent).filter(
            models.AdEvent.user_id == user_id,
            models.AdEvent.created_at >= day_start).count()
    return 0


def _freeze361_used(db, user_id, today):
    """Phase 361: freeze rows in the last 30 Dhaka days."""
    from datetime import date as _d
    start = (_d.fromisoformat(today) - timedelta(days=29)).isoformat()
    return db.query(models.DailyClaim).filter(
        models.DailyClaim.user_id == user_id,
        models.DailyClaim.task_key == "checkin-freeze",
        models.DailyClaim.day >= start,
        models.DailyClaim.day <= today).count()


def _checkin_streak(db, user_id):
    """Consecutive days with a check-in claim, ending today (or yesterday
    if today is not claimed yet — the streak is still alive until the day
    ends). Phase 361: a freeze row bridges ONE missed day without
    counting as a check-in day (no points, max 1 per 30 days)."""
    days = {r[0] for r in db.query(models.DailyClaim.day).filter_by(
        user_id=user_id, task_key="checkin").all()}
    frozen = {r[0] for r in db.query(models.DailyClaim.day).filter_by(
        user_id=user_id, task_key="checkin-freeze").all()}
    # Phase 180 (audit M22): the streak walks Dhaka dates, so a
    # 05:00-Dhaka Monday + 07:00-Dhaka Tuesday check-in keeps the
    # streak (UTC saw Sun 23:00 + Tue 01:00 and reset it).
    cur = _dhaka_now().date()
    if cur.isoformat() not in days:
        cur -= timedelta(days=1)
    streak = 0
    while True:
        if cur.isoformat() in days:
            streak += 1
        elif cur.isoformat() in frozen and streak:
            pass  # bridged miss: streak survives, day not counted
        else:
            break
        cur -= timedelta(days=1)
    return streak


# Phase 137: Levels & badges — computed from data the app
# already has (lifetime points, post/follower counts,
# verification, join date, tips, check-in streak). Nothing is
# stored: a member's level and badges always reflect their
# current numbers.
LEVELS = (
    (0, "Newcomer"),
    (100, "Rising"),
    (500, "Active"),
    (1000, "Creator"),
    (2500, "Influencer"),
    (5000, "Star"),
    (10000, "Legend"),
    (20000, "Nexora Elite"),
)


def _lifetime_points(db, user_id):
    """Sum of positive ledger rows — the same figure the
    monetization gate and the Members sort use."""
    return int(db.query(func.coalesce(func.sum(
        models.PointsLedger.amount), 0)).filter(
        models.PointsLedger.user_id == user_id,
        models.PointsLedger.amount > 0).scalar() or 0)


def level_for(points):
    """Pure: lifetime points -> {level, name, points, next_level,
    progress}. L6 Star at 5000 deliberately matches the
    monetization gate's 5000 lifetime-points requirement."""
    points = max(0, int(points))
    idx = 0
    for i, (threshold, _name) in enumerate(LEVELS):
        if points >= threshold:
            idx = i
    threshold, name = LEVELS[idx]
    if idx + 1 < len(LEVELS):
        nxt_threshold, nxt_name = LEVELS[idx + 1]
        progress = (points - threshold) / (nxt_threshold - threshold)
        nxt = {"level": idx + 2, "name": nxt_name,
               "points_needed": nxt_threshold - points}
    else:
        progress = 1.0
        nxt = None
    return {"level": idx + 1, "name": name, "points": points,
            "next_level": nxt, "progress": round(progress, 4)}


# Badge catalogue: (id, icon, name, hint). Earned is computed per
# member in badges_for(); the list always shows locked badges too,
# greyed, with the requirement as the hint.
BADGE_DEFS = (
    ("first-post", "\U0001f4dd", "First Post", "Publish your first post"),
    ("25-posts", "\u270d\ufe0f", "25 Posts", "Publish 25 posts"),
    ("100-posts", "\U0001f525", "100 Posts", "Publish 100 posts"),
    ("500-followers", "\U0001f465", "500 Followers", "Reach 500 followers"),
    ("1000-followers", "\U0001f31f", "1000 Followers", "Reach 1000 followers"),
    ("verified", "\u2705", "Verified", "Earn the blue tick"),
    ("tips-10", "\u2b50", "10 Tips", "Receive 10 Stars tips"),
    ("streak-30", "\U0001f4c5", "30-Day Streak", "Check in 30 days in a row"),
    ("pioneer", "\U0001f680", "Pioneer", "Joined before Dec 2026"),
)


def badges_for(db, user):
    """Computed badges for one member. Counts use the same rules
    as the rest of the app: original posts only (no reposts), the
    displayed follower count (official account starts at 10,000),
    completed tips only, and the monetization gate's streak
    (computed from DailyClaim rows by _checkin_streak)."""
    posts = db.query(models.Post).filter_by(
        user_id=user.telegram_id, is_deleted=False).filter(
        models.Post.type != "repost").count()
    followers = db.query(models.Follow).filter_by(
        following_id=user.telegram_id).count()
    if user.telegram_id == OFFICIAL_ID:
        followers += OFFICIAL_FOLLOWER_BASE
    tips = db.query(models.Tip).filter_by(
        to_user_id=user.telegram_id, status="completed").count()
    streak = _checkin_streak(db, user.telegram_id)
    pioneer = bool(user.created_at) and \
        user.created_at < datetime(2026, 12, 1)
    earned = {
        "first-post": posts >= 1,
        "25-posts": posts >= 25,
        "100-posts": posts >= 100,
        "500-followers": followers >= 500,
        "1000-followers": followers >= 1000,
        "verified": _verified(user),
        "tips-10": tips >= 10,
        "streak-30": streak >= 30,
        "pioneer": pioneer,
    }
    return [{"id": bid, "icon": icon, "name": name, "hint": hint,
             "earned": earned[bid]}
            for bid, icon, name, hint in BADGE_DEFS]


def _level_and_badges(db, user):
    """One call for endpoints that show a member: level (from
    lifetime points) + computed badges."""
    return {"level": level_for(_lifetime_points(db, user.telegram_id)),
            "badges": badges_for(db, user)}


def _task_state(db, user, task):
    day, day_start = _today()
    claimed = db.query(models.DailyClaim).filter_by(
        user_id=user.telegram_id, task_key=task["key"], day=day).first()
    progress = _task_progress(db, user.telegram_id, task, day, day_start,
                              bool(claimed))
    # Phase 180 (audit H14): the ad task is unavailable while no
    # ad provider is live — it shows as unavailable in the client,
    # never claimable, whatever old AdEvent rows exist.
    available = not (task["metric"] == "ads" and not ADS_PROVIDER_LIVE)
    state = {
        "key": task["key"], "title": task["title"], "icon": task["icon"],
        "target": task["target"], "points": task["points"],
        "progress": min(progress, task["target"]),
        "claimed": bool(claimed),
        "claimable": available and (not claimed) and (
            task["metric"] == "checkin" or progress >= task["target"]),
        "available": available,
    }
    if task["metric"] == "checkin":
        state["streak"] = _checkin_streak(db, user.telegram_id)
        # Phase 361: one ethical freeze per 30 days.
        state["freeze_available"] = _freeze361_used(
            db, user.telegram_id, day) == 0
    return state


@app.get("/me/tasks")
def my_tasks(user: models.User = Depends(current_user),
             db: Session = Depends(get_db)):
    return {"tasks": [_task_state(db, user, t) for t in DAILY_TASKS]}


@app.post("/me/tasks/{key}/claim")
def claim_task(key: str, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    task = next((t for t in DAILY_TASKS if t["key"] == key), None)
    if task is None:
        raise HTTPException(404, "Unknown task")
    state = _task_state(db, user, task)
    if state["claimed"]:
        raise HTTPException(400, "Already claimed today")
    if not state["claimable"]:
        raise HTTPException(400, "Task not completed yet")
    day, _ = _today()
    froze = False
    if key == "checkin":
        # Phase 361 repair: exactly one missed day (yesterday),
        # a real streak before it, and no freeze in 30 days ->
        # bridge yesterday with a freeze row (no points for it).
        from datetime import date as _d
        yday = (_d.fromisoformat(day) - timedelta(days=1)).isoformat()
        before = (_d.fromisoformat(day) - timedelta(days=2)).isoformat()
        have = {r[0] for r in db.query(models.DailyClaim.day).filter_by(
            user_id=user.telegram_id, task_key="checkin").all()}
        if (yday not in have and before in have
                and _freeze361_used(db, user.telegram_id, day) == 0):
            db.add(models.DailyClaim(
                user_id=user.telegram_id, task_key="checkin-freeze",
                day=yday))
            froze = True
    try:
        db.add(models.DailyClaim(user_id=user.telegram_id, task_key=key,
                                 day=day))
        award_points(db, user.telegram_id, task["points"], f"task:{key}")
        db.commit()
    except IntegrityError:
        # Phase 180 (audit M26): two parallel claims race past the
        # check-then-insert above; the unique row saves the points,
        # and the loser gets the clean 400, not an unhandled 500.
        db.rollback()
        raise HTTPException(400, "Already claimed today")
    db.refresh(user)
    return {"ok": True, "points_awarded": task["points"],
            "balance": user.points_balance,
            "streak_frozen": froze,
            "streak": _checkin_streak(db, user.telegram_id)
            if key == "checkin" else None}


# Phase 346: Daily Challenge — ONE challenge per day, same for
# everyone, rotating post/comment/like/follow/game (research:
# one short daily task + streak + best streak retains best).
# Progress from real actions only; claim pays via points ledger,
# guarded by the DailyClaim unique row (task_key "daily346").
_DAILY346 = (
    {"key": "post", "title": "Publish 1 post", "icon": "\U0001f4dd",
     "target": 1, "points": 30, "go": "feed"},
    {"key": "comment", "title": "Write 3 comments", "icon": "\U0001f4ac",
     "target": 3, "points": 30, "go": "feed"},
    {"key": "like", "title": "React to 5 posts", "icon": "\u2764\ufe0f",
     "target": 5, "points": 30, "go": "feed"},
    {"key": "follow", "title": "Follow 2 people", "icon": "\U0001f465",
     "target": 2, "points": 30, "go": "feed"},
    {"key": "game", "title": "Play a game today", "icon": "\U0001f3ae",
     "target": 1, "points": 30, "go": "games"},
)


def _daily346_for(day):
    """Pure: Dhaka ISO day -> today's challenge (same for all)."""
    from datetime import date as _date
    return _DAILY346[_date.fromisoformat(day).toordinal()
                     % len(_DAILY346)]


def _daily346_progress(db, user_id, key, day, day_start):
    if key == "post":
        return db.query(models.Post).filter(
            models.Post.user_id == user_id,
            models.Post.created_at >= day_start,
            models.Post.is_deleted == False,
            models.Post.type != "repost").count()
    if key == "comment":
        return _task_progress(db, user_id, {"metric": "comments"},
                              day, day_start, False)
    if key == "like":
        return _task_progress(db, user_id, {"metric": "reactions"},
                              day, day_start, False)
    if key == "follow":
        return _task_progress(db, user_id, {"metric": "follows"},
                              day, day_start, False)
    if key == "game":
        row = db.query(models.GamePlaneScore).filter_by(
            user_id=user_id).first()
        return 1 if row is not None and row.updated_at is not None \
            and row.updated_at >= day_start else 0
    return 0


def _daily346_streaks(db, user_id):
    """Current + best consecutive claimed days (Dhaka dates)."""
    days = sorted({r[0] for r in db.query(models.DailyClaim.day)
                   .filter_by(user_id=user_id,
                              task_key="daily346").all()})
    from datetime import date as _date
    best = run = 0
    prev = None
    for d in days:
        cur = _date.fromisoformat(d)
        run = run + 1 if prev is not None and \
            (cur - prev).days == 1 else 1
        best = max(best, run)
        prev = cur
    cur_day = _dhaka_now().date()
    have = set(days)
    if cur_day.isoformat() not in have:
        cur_day -= timedelta(days=1)
    streak = 0
    while cur_day.isoformat() in have:
        streak += 1
        cur_day -= timedelta(days=1)
    return streak, best


def _daily346_state(db, user):
    day, day_start = _today()
    ch = _daily346_for(day)
    claimed = db.query(models.DailyClaim).filter_by(
        user_id=user.telegram_id, task_key="daily346",
        day=day).first()
    progress = _daily346_progress(db, user.telegram_id, ch["key"],
                                  day, day_start)
    streak, best = _daily346_streaks(db, user.telegram_id)
    return {"day": day, "key": ch["key"], "title": ch["title"],
            "icon": ch["icon"], "target": ch["target"],
            "points": ch["points"], "go": ch["go"],
            "progress": min(progress, ch["target"]),
            "claimed": bool(claimed),
            "claimable": (not claimed)
            and progress >= ch["target"],
            "streak": streak, "best_streak": best}


@app.get("/me/daily-challenge")
def my_daily_challenge(user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    return _daily346_state(db, user)


@app.post("/me/daily-challenge/claim")
def claim_daily_challenge(user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    state = _daily346_state(db, user)
    if state["claimed"]:
        raise HTTPException(400, "Already claimed today")
    if not state["claimable"]:
        raise HTTPException(400, "Challenge not completed yet")
    try:
        db.add(models.DailyClaim(user_id=user.telegram_id,
                                 task_key="daily346",
                                 day=state["day"]))
        award_points(db, user.telegram_id, state["points"],
                     "daily346:" + state["key"])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Already claimed today")
    db.refresh(user)
    out = _daily346_state(db, user)
    out.update({"ok": True, "points_awarded": state["points"],
                "balance": user.points_balance})
    return out

# ---------------------------------------------------------------------------
# Weekly Challenge (Phase 260, owner order Dec 7): a 7-day challenge at
# the bottom of the Tasks page — 7 daily tasks + 1 weekly task.
# Everyone who finishes ALL tasks wins a blue tick (1st: 3 months,
# 2nd: 2 months, everyone else: 1 month). Rank is completion order
# (server completion timestamp, UTC — fair across timezones). The week
# is Monday 00:00 -> Sunday 23:59 in EACH member's own timezone
# (device-reported, stored per account). All progress is counted
# server-side from real events — never client-claimed. The $10 cash
# prize was DROPPED by the owner (Dec 7 ~22:45) — tick only.
# ---------------------------------------------------------------------------

_CHALLENGE_TASKS = [
    {"key": "follow50", "title": "Follow people", "icon": "\U0001f465",
     "target": 50, "metric": "follows"},
    {"key": "followers5", "title": "Get new followers", "icon": "\U0001f4c8",
     "target": 5, "metric": "followers"},
    {"key": "comment20", "title": "Comment on posts", "icon": "\U0001f4ac",
     "target": 20, "metric": "comments"},
    {"key": "like100", "title": "Like posts", "icon": "\u2764\ufe0f",
     "target": 100, "metric": "likes"},
    {"key": "watch30", "title": "Watch videos for 20 seconds or more",
     "icon": "\u25b6\ufe0f", "target": 30, "metric": "watch",
     "note": "Member videos only"},
    {"key": "ads2", "title": "Watch rewarded ads", "icon": "\U0001f4fa",
     "target": 2, "metric": "ads",
     "note": "Auto-complete — no ads are live yet"},
    {"key": "openapp1", "title": "Open the app", "icon": "\U0001f4f1",
     "target": 1, "metric": "openapp"},
    {"key": "refer5", "title": "Refer 5 friends who sign up", "icon": "\u2709\ufe0f",
     "target": 5, "metric": "referrals"},
]


def _user_tz(user):
    """Phase 260: the member's own timezone — stored per account,
    Asia/Dhaka when never reported or invalid."""
    name = (getattr(user, "timezone", None) or "").strip()
    try:
        return ZoneInfo(name) if name else _DHAKA_TZ
    except Exception:
        return _DHAKA_TZ


def _challenge_week(user, now=None):
    """Phase 260: this member's challenge week — Monday 00:00 ->
    Sunday 23:59 in their own timezone. Returns (week_key,
    week_start_utc, week_end_utc, day_number, seconds_left,
    tz_name). created_at rows are naive UTC, so the bounds are
    naive UTC too; the end is exclusive (Monday 00:00 next week)."""
    tz = _user_tz(user)
    now_local = (now or datetime.now(timezone.utc)).astimezone(tz)
    monday = now_local.date() - timedelta(days=now_local.weekday())
    start_local = datetime(monday.year, monday.month, monday.day, tzinfo=tz)
    end_local = start_local + timedelta(days=7)
    start_utc = start_local.astimezone(timezone.utc).replace(tzinfo=None)
    end_utc = end_local.astimezone(timezone.utc).replace(tzinfo=None)
    day_number = (now_local.date() - monday).days + 1
    seconds_left = max(0, int((end_local - now_local).total_seconds()))
    return (monday.isoformat(), start_utc, end_utc, day_number,
            seconds_left, str(tz))


def _challenge_progress(db, user, week_start, week_end):
    """Phase 260: server-side counts for the 8 challenge tasks,
    from real events in this member's week window. Anti-farm:
    follows count DISTINCT targets (TaskFollowEvent survives
    unfollow); likes count DISTINCT posts (unlike + re-like the
    same post never counts twice); comments only on others'
    posts; referrals count sign-ups only — NOT the monetization
    gate's qualified/posted rule."""
    uid = user.telegram_id
    follows = db.query(models.TaskFollowEvent.target_id).filter(
        models.TaskFollowEvent.user_id == uid,
        models.TaskFollowEvent.created_at >= week_start,
        models.TaskFollowEvent.created_at < week_end).distinct().count()
    followers = db.query(models.Follow.follower_id).filter(
        models.Follow.following_id == uid,
        models.Follow.created_at >= week_start,
        models.Follow.created_at < week_end).distinct().count()
    comments = db.query(models.Comment).join(
        models.Post, models.Comment.post_id == models.Post.id
    ).filter(models.Comment.user_id == uid,
             models.Comment.created_at >= week_start,
             models.Comment.created_at < week_end,
             models.Post.user_id != uid).count()
    likes = db.query(models.Like.post_id).join(
        models.Post, models.Like.post_id == models.Post.id
    ).filter(models.Like.user_id == uid,
             models.Like.created_at >= week_start,
             models.Like.created_at < week_end,
             models.Post.user_id != uid).distinct().count()
    watch = db.query(models.ChallengeWatchEvent).filter(
        models.ChallengeWatchEvent.user_id == uid,
        models.ChallengeWatchEvent.created_at >= week_start,
        models.ChallengeWatchEvent.created_at < week_end).count()
    ads = 0
    if ADS_PROVIDER_LIVE:
        ads = db.query(models.AdEvent).filter(
            models.AdEvent.user_id == uid,
            models.AdEvent.created_at >= week_start,
            models.AdEvent.created_at < week_end).count()
    # "Open the app": last_seen_at is written on every authenticated
    # request (at most once a minute), so a member in the app today
    # is already recorded; reading the state is itself proof.
    tz = _user_tz(user)
    today_local = datetime.now(timezone.utc).astimezone(tz).date()
    today_start = datetime(today_local.year, today_local.month,
                           today_local.day, tzinfo=tz).astimezone(
        timezone.utc).replace(tzinfo=None)
    openapp = 1 if (user.last_seen_at
                    and user.last_seen_at >= today_start) else 0
    referrals = db.query(models.Referral).filter(
        models.Referral.referrer_id == uid,
        models.Referral.created_at >= week_start,
        models.Referral.created_at < week_end).count()
    return {"follows": follows, "followers": followers,
            "comments": comments, "likes": likes, "watch": watch,
            "ads": ads, "openapp": openapp, "referrals": referrals}


def _challenge_leader_rows(db, rows):
    out = []
    for r in rows:
        u = db.get(models.User, r.user_id)
        if u is None:
            continue
        out.append({"telegram_id": r.user_id,
                    "first_name": u.first_name or "",
                    "username": u.username,
                    "photo_file_id": u.photo_file_id,
                    "rank": r.rank, "prize_months": r.prize_months,
                    "completed_at": r.completed_at.isoformat()})
    return out


def _challenge_state(db, user):
    week_key, ws, we, day_number, seconds_left, tz_name = \
        _challenge_week(user)
    counts = _challenge_progress(db, user, ws, we)
    tasks = []
    all_done = True
    for t in _CHALLENGE_TASKS:
        progress = counts[t["metric"]]
        # Phase 260: while no ad provider is live the rewarded-ads
        # task auto-shows complete and never blocks the challenge.
        # Never fake ad views or earnings — the task is complete
        # only because there is no ad to watch yet.
        auto = t["metric"] == "ads" and not ADS_PROVIDER_LIVE
        if auto:
            progress = t["target"]
        done = progress >= t["target"]
        all_done = all_done and done
        row = {"key": t["key"], "title": t["title"], "icon": t["icon"],
               "target": t["target"],
               "progress": min(progress, t["target"]),
               "done": done, "auto_complete": auto}
        if t.get("note"):
            row["note"] = t["note"]
        tasks.append(row)
    comp = db.query(models.ChallengeCompletion).filter_by(
        user_id=user.telegram_id, week_key=week_key).first()
    leaders = (db.query(models.ChallengeCompletion)
               .filter_by(week_key=week_key)
               .order_by(models.ChallengeCompletion.completed_at,
                         models.ChallengeCompletion.id).limit(50).all())
    return {"week_key": week_key, "day_number": day_number,
            "seconds_left": seconds_left, "timezone": tz_name,
            "tasks": tasks, "all_done": all_done,
            "completed": bool(comp),
            "rank": comp.rank if comp else None,
            "prize_months": comp.prize_months if comp else None,
            "prize_until": (comp.prize_until.isoformat()
                            if comp and comp.prize_until else None),
            "leaders": _challenge_leader_rows(db, leaders)}


def _challenge_history(db, week_key, limit_weeks=12):
    """Phase 260: past weeks' winners, newest week first — the
    History tab. Each week lists its winners in rank order with
    the tick each won."""
    rows = (db.query(models.ChallengeCompletion)
            .filter(models.ChallengeCompletion.week_key < week_key)
            .order_by(models.ChallengeCompletion.week_key.desc(),
                      models.ChallengeCompletion.rank).all())
    weeks = {}
    order = []
    for r in rows:
        if r.week_key not in weeks:
            if len(order) >= limit_weeks:
                continue
            weeks[r.week_key] = []
            order.append(r.week_key)
        weeks[r.week_key].append(r)
    return [{"week_key": k,
             "winners": _challenge_leader_rows(db, weeks[k])}
            for k in order]


class ChallengeWatchIn(BaseModel):
    post_id: int = Field()


class TimezoneIn(BaseModel):
    timezone: str = Field(max_length=64)


@app.get("/me/challenge")
def my_challenge(user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    _enforce_rate("feed", f"u{user.telegram_id}")
    state = _challenge_state(db, user)
    state["history"] = _challenge_history(db, state["week_key"])
    return state


@app.post("/me/challenge/complete")
async def complete_challenge(user: models.User = Depends(current_user),
                             db: Session = Depends(get_db)):
    """Phase 260: claim the Weekly Challenge prize — all 8 tasks
    done, once per week. Rank is completion order; the prize is a
    time-limited blue tick (1st 3 months, 2nd 2 months, rest 1
    month) granted through the Phase 259 machinery. An earned
    (permanent) tick is never downgraded; a live timed tick is
    never shortened."""
    _enforce_rate("challenge", f"u{user.telegram_id}")
    state = _challenge_state(db, user)
    if not state["all_done"]:
        raise HTTPException(400, "Finish all tasks first")
    if state["completed"]:
        raise HTTPException(400, "Already completed this week")
    week_key = state["week_key"]
    now = datetime.utcnow()
    try:
        row = models.ChallengeCompletion(
            user_id=user.telegram_id, week_key=week_key,
            completed_at=now, rank=0, prize_months=1)
        db.add(row)
        db.flush()
        earlier = db.query(models.ChallengeCompletion).filter(
            models.ChallengeCompletion.week_key == week_key,
            models.ChallengeCompletion.completed_at < now).count()
        same_time = db.query(models.ChallengeCompletion).filter(
            models.ChallengeCompletion.week_key == week_key,
            models.ChallengeCompletion.completed_at == now,
            models.ChallengeCompletion.id < row.id).count()
        rank = earlier + same_time + 1
        months = 3 if rank == 1 else (2 if rank == 2 else 1)
        row.rank = rank
        row.prize_months = months
        # Grant the tick (259 machinery): permanent ticks stay
        # permanent; a longer live tick is never shortened.
        until = _add_months(now, months)
        if _verified(user) and user.verified_until is None:
            row.prize_until = None
        elif (user.verified_until is not None
              and user.verified_until > until):
            row.prize_until = user.verified_until
        else:
            user.is_verified = True
            user.verified_until = until
            row.prize_until = until
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, "Already completed this week")
    db.refresh(user)
    if row.prize_until is None:
        text = (f"You completed the Weekly Challenge! You ranked "
                f"#{rank} — your blue tick is already permanent \u2713")
    else:
        text = (f"You completed the Weekly Challenge! You ranked "
                f"#{rank} and won a {months}-month blue tick \u2713")
    if user.telegram_id != OFFICIAL_ID:
        notify.record(db, user.telegram_id, "challenge",
                      actor_id=None, text=text)
        await notify.notify_user(db, user.telegram_id, "challenge",
                                 "\U0001f3c6 Nexora Social\n" + text)
    return {"ok": True, "rank": rank, "prize_months": months,
            "prize_until": (row.prize_until.isoformat()
                            if row.prize_until else None)}


@app.post("/me/challenge/watch")
def challenge_watch(body: ChallengeWatchIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 260: the client reports a member video watched 20
    seconds or more. One row per (member, video, day) — rewatches
    never inflate the count, and a report for a video the member
    may not see (or a non-video post) is refused, same rule as
    /posts/{id}/view."""
    _enforce_rate("view", f"u{user.telegram_id}")
    p = get_live_post(db, body.post_id)
    if p.type != "video":
        raise HTTPException(400, "Only video posts count")
    _require_post_visible(db, user.telegram_id, p)
    week_key, _ws, _we, _dn, _sl, _tz = _challenge_week(user)
    today_local = datetime.now(_user_tz(user)).date().isoformat()
    try:
        db.add(models.ChallengeWatchEvent(
            user_id=user.telegram_id, post_id=p.id, day=today_local,
            week_key=week_key))
        db.commit()
    except IntegrityError:
        db.rollback()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Phase 269: 90-day daily check-in challenge (owner order Dec 9).
# Sidebar section: check in every day for 90 days. Each check-in
# shows 2-3 rewarded ads; the day's USD reward credits ONLY when
# every shown ad completes (verified) — never on check-in alone,
# never while no ad provider is live. Day 1 $0.003, +$0.001/day,
# Day 90 $0.092, 90-day total $4.275. Miss a day and the cycle
# restarts at Day 1. After 90 days it repeats from Day 1. Payout
# only after a full cycle, in TON via the existing payout flow
# (admin approves, amount/currency admin-set, no hardcoded rate).
# Completing a cycle also unlocks a gift, picked by the member:
# $2 or a 3-month blue tick (Phase 259 machinery). Money is
# stored as integer MILLI-dollars (thousandths of a dollar) —
# $0.003 is 3 milli, never a float. Zero points: the 5,000-point
# monetization gate cannot be farmed through this challenge.
# Day boundary: the member's own timezone (User.timezone, same as
# the Weekly Challenge). Ads are GATED: no network has approved
# rewarded ads in writing (Monetag inquiry Dec 4 unanswered;
# AdsGram declined Nov 13; Earn page 248 blocked on the same
# approval), so CHALLENGE90_ADS_LIVE stays False and the
# ad-complete endpoint 410s — a bare client POST credits nothing.
# ---------------------------------------------------------------------------

_C90_DAYS = 90
_C90_GIFT_MILLI = 2000  # $2 gift
_C90_TICK_MONTHS = 3
# No ad network is live (see header) — flip ONLY on a network's
# written approval for rewarded ads.
CHALLENGE90_ADS_LIVE = False
# Ads per check-in when a provider is live (brief: 2-3).
CHALLENGE90_ADS_PER_CHECKIN = 3


def _c90_reward_milli(day):
    """Phase 269: Day 1 pays 3 milli ($0.003), +1 milli a day."""
    return 2 + day


def _c90_total_milli():
    return sum(_c90_reward_milli(d) for d in range(1, _C90_DAYS + 1))


def _c90_fmt_milli(milli):
    """Phase 269: milli-dollars as a dollars string ($0.003)."""
    return f"{(milli or 0) / 1000:.3f}"


def _c90_balance(db, user_id):
    """Phase 269: the separate USD balance (milli), summed from the
    ledger — the single source of truth for gift/payout checks."""
    return db.query(func.coalesce(func.sum(
        models.Challenge90Ledger.amount_milli), 0)).filter(
        models.Challenge90Ledger.user_id == user_id).scalar() or 0


def _c90_spend(db, user_id, amount_milli, ref_id):
    """Phase 269: spend challenge USD on an approved payout — a
    negative ledger row, so the balance and the audit trail stay
    exact. Rejected requests spend nothing."""
    db.add(models.Challenge90Ledger(
        user_id=user_id, kind="payout",
        amount_milli=-amount_milli, ref_id=ref_id))


def _c90_ads_for_checkin():
    """Phase 269: the ad-provider interface — the single place a
    future approved network plugs in. While no provider is live
    this returns [] (0 ads, 0 reward possible that day). A live
    provider returns 2-3 ad slots here."""
    if not CHALLENGE90_ADS_LIVE:
        return []
    return [{"slot": i} for i in range(CHALLENGE90_ADS_PER_CHECKIN)]


def _c90_today(user, now=None):
    """Phase 269: today in the member's own timezone (same helper
    as the Weekly Challenge)."""
    return (now or datetime.now(timezone.utc)).astimezone(
        _user_tz(user)).date()


def _c90_state(db, user):
    """Phase 269: the member's 90-day state. The current cycle is
    the cycle of the latest check-in, alive only while its last
    check-in was today or yesterday (member tz) — any older last
    check-in means a day was missed and the cycle restarts at Day 1
    on the next check-in. A cycle with a Day-90 row is complete;
    its gift stays pickable even after the next cycle starts."""
    today = _c90_today(user)
    rows = (db.query(models.Challenge90Day)
            .filter_by(user_id=user.telegram_id)
            .order_by(models.Challenge90Day.cycle_start,
                      models.Challenge90Day.day).all())
    by_cycle = {}
    for r in rows:
        by_cycle.setdefault(r.cycle_start, []).append(r)
    latest = rows[-1] if rows else None
    day = 0
    cycle_start = None
    streak_broken = False
    today_done = False
    today_row = None
    if latest is not None:
        last_date = (datetime.fromisoformat(latest.cycle_start)
                     + timedelta(days=latest.day - 1)).date()
        if last_date == today:
            day = latest.day
            cycle_start = latest.cycle_start
            today_done = True
            today_row = latest
        elif last_date == today - timedelta(days=1):
            if latest.day >= _C90_DAYS:
                # Cycle complete — the next check-in starts a new one.
                day = 0
            else:
                day = latest.day
                cycle_start = latest.cycle_start
        else:
            streak_broken = True
    days = ([r.day for r in by_cycle.get(cycle_start, [])]
            if cycle_start else [])
    completed = [cs for cs, rs in by_cycle.items()
                 if any(r.day >= _C90_DAYS for r in rs)]
    gift_choice = None
    gift_available = False
    if completed:
        last_cs = max(completed)
        row90 = next(r for r in by_cycle[last_cs]
                     if r.day >= _C90_DAYS)
        gift_choice = row90.gift_choice
        gift_available = row90.gift_choice is None
    balance = _c90_balance(db, user.telegram_id)
    pending = db.query(models.PayoutRequest).filter_by(
        user_id=user.telegram_id, status="pending").filter(
        models.PayoutRequest.source == "challenge90").first() is not None
    next_day = 1 if day in (0, _C90_DAYS) else day + 1
    return {
        "day": day, "cycle_start": cycle_start, "days": days,
        "today_done": today_done, "streak_broken": streak_broken,
        "next_day": next_day,
        "next_reward_milli": _c90_reward_milli(next_day),
        "today_ads_required": today_row.ads_required if today_row else 0,
        "today_ads_completed": today_row.ads_completed if today_row else 0,
        "today_reward_milli": today_row.reward_milli if today_row else 0,
        "balance_milli": balance, "balance_usd": _c90_fmt_milli(balance),
        "completed_cycles": len(completed),
        "gift_available": gift_available, "gift_choice": gift_choice,
        "payout_available": bool(completed) and balance > 0 and not pending,
        "payout_pending": pending,
        "ads_live": CHALLENGE90_ADS_LIVE,
        "wallet_saved": bool(user.wallet_address and user.wallet_network),
        "timezone": str(_user_tz(user)),
    }


class C90AdCompleteIn(BaseModel):
    slot: int = 0


class C90GiftIn(BaseModel):
    choice: str = ""


@app.get("/me/challenge90")
def my_challenge90(user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 269: the member's 90-day challenge state."""
    return _c90_state(db, user)


@app.post("/me/challenge90/checkin")
def c90_checkin(user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Phase 269: record today's check-in. The day counts even
    while no ad provider is live — but the reward credits only
    when the shown ads complete, so a check-in with 0 ads earns
    $0 that day (honest, never faked)."""
    _enforce_rate("challenge90", f"u{user.telegram_id}")
    state = _c90_state(db, user)
    if state["today_done"]:
        return {"ok": True, "already": True, **state}
    today = _c90_today(user)
    if state["day"] == 0:
        cycle_start = today.isoformat()
        day = 1
    else:
        cycle_start = state["cycle_start"]
        day = state["day"] + 1
    ads = _c90_ads_for_checkin()
    row = models.Challenge90Day(
        user_id=user.telegram_id, cycle_start=cycle_start, day=day,
        ads_required=len(ads), ads_completed=0, reward_milli=0)
    try:
        db.add(row)
        db.commit()
    except IntegrityError:
        db.rollback()
        # A concurrent double-tap landed the same day first.
        return {"ok": True, "already": True, **_c90_state(db, user)}
    db.refresh(row)
    out = _c90_state(db, user)
    out.update({"ok": True, "already": False, "day": day,
                "cycle_start": cycle_start, "ads": ads,
                "ads_required": len(ads),
                "reward_milli": _c90_reward_milli(day)})
    return out


@app.post("/me/challenge90/ad-complete")
def c90_ad_complete(body: C90AdCompleteIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 269: one rewarded ad finished. While no provider is
    live this 410s — a bare client POST can never mint a reward
    (same guard as /ads/shown, Phase 180). A live provider
    verifies the completion here (SDK postback / server callback)
    before any credit — that verification is the integration
    point, not client trust. One completion per slot per day;
    the reward credits exactly once, when the last required ad
    completes."""
    _enforce_rate("challenge90_ad", f"u{user.telegram_id}")
    if not CHALLENGE90_ADS_LIVE:
        raise HTTPException(410, "Rewarded ads are not available right now")
    today = _c90_today(user)
    row = (db.query(models.Challenge90Day)
           .filter_by(user_id=user.telegram_id)
           .order_by(models.Challenge90Day.id.desc()).first())
    if row is None:
        raise HTTPException(400, "Check in first")
    row_date = (datetime.fromisoformat(row.cycle_start)
                + timedelta(days=row.day - 1)).date()
    if row_date != today:
        raise HTTPException(400, "Check in first")
    if row.ads_required <= 0:
        raise HTTPException(400, "No ads for this check-in")
    slot = body.slot or 0
    if slot < 0 or slot >= row.ads_required:
        raise HTTPException(400, "Unknown ad slot")
    if row.completed_mask & (1 << slot):
        return {"ok": True, "counted": False,
                "ads_completed": row.ads_completed,
                "ads_required": row.ads_required,
                "credited": False, "reward_milli": row.reward_milli,
                "balance_milli": _c90_balance(db, user.telegram_id)}
    row.completed_mask |= (1 << slot)
    row.ads_completed += 1
    credited = False
    if (row.ads_completed >= row.ads_required
            and row.reward_milli == 0):
        row.reward_milli = _c90_reward_milli(row.day)
        db.add(models.Challenge90Ledger(
            user_id=user.telegram_id, kind="reward",
            amount_milli=row.reward_milli, ref_id=row.id))
        credited = True
    db.commit()
    return {"ok": True, "counted": True,
            "ads_completed": row.ads_completed,
            "ads_required": row.ads_required,
            "credited": credited, "reward_milli": row.reward_milli,
            "balance_milli": _c90_balance(db, user.telegram_id)}


@app.post("/me/challenge90/gift")
async def c90_gift(body: C90GiftIn,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    """Phase 269: pick the cycle-completion gift — $2 or a 3-month
    blue tick, chosen by the member who completed the 90 days.
    One pick per cycle. The tick reuses the Phase 259 machinery:
    a permanent tick is never downgraded; a longer live tick is
    never shortened."""
    _enforce_rate("challenge90", f"u{user.telegram_id}")
    choice = (body.choice or "").strip().lower()
    if choice not in ("usd", "tick"):
        raise HTTPException(400, 'Gift must be "usd" or "tick"')
    state = _c90_state(db, user)
    if not state["completed_cycles"]:
        raise HTTPException(400, "Complete 90 days first")
    if not state["gift_available"]:
        raise HTTPException(400, "Gift already picked")
    # The latest completed cycle's Day-90 row holds the pick.
    row90 = (db.query(models.Challenge90Day)
             .filter_by(user_id=user.telegram_id, day=_C90_DAYS)
             .order_by(models.Challenge90Day.cycle_start.desc()).first())
    if row90 is None:
        raise HTTPException(400, "Complete 90 days first")
    now = datetime.utcnow()
    if choice == "usd":
        db.add(models.Challenge90Ledger(
            user_id=user.telegram_id, kind="gift",
            amount_milli=_C90_GIFT_MILLI, ref_id=row90.id))
        text = ("You completed the 90-Day Challenge! You picked the "
                "$2 gift — it is added to your challenge balance.")
        tick_until = None
    else:
        until = _add_months(now, _C90_TICK_MONTHS)
        if _verified(user) and user.verified_until is None:
            tick_until = None
        elif (user.verified_until is not None
              and user.verified_until > until):
            tick_until = user.verified_until
        else:
            user.is_verified = True
            user.verified_until = until
            tick_until = until
        text = ("You completed the 90-Day Challenge! You picked the "
                "3-month blue tick \u2713")
    row90.gift_choice = choice
    row90.gift_granted_at = now
    db.commit()
    db.refresh(user)
    if user.telegram_id != OFFICIAL_ID:
        notify.record(db, user.telegram_id, "challenge90",
                      actor_id=None, text=text)
        await notify.notify_user(db, user.telegram_id, "challenge90",
                                 "\U0001f3c6 Nexora Social\n" + text)
    return {"ok": True, "gift": choice,
            "balance_milli": _c90_balance(db, user.telegram_id),
            "tick_until": (tick_until.isoformat() if tick_until else None)}


@app.post("/me/challenge90/payout")
def c90_payout(user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Phase 269: request payout of the whole 90-day balance — only
    after a full cycle, in TON via the existing payout flow (the
    admin approves and sets the TON amount; no hardcoded rate).
    The monetization gate does NOT apply here: the challenge is
    its own track, and the owner set no gate for it. One pending
    request at a time."""
    _enforce_rate("payout", str(user.telegram_id))
    if not user.wallet_address or not user.wallet_network:
        raise HTTPException(400, "Save your crypto wallet first")
    state = _c90_state(db, user)
    if not state["completed_cycles"]:
        raise HTTPException(
            400, "Complete a full 90-day cycle first")
    balance = state["balance_milli"]
    if balance <= 0:
        raise HTTPException(400, "Nothing to withdraw yet")
    if state["payout_pending"]:
        raise HTTPException(
            400, "You already have a payout request waiting")
    req = models.PayoutRequest(
        user_id=user.telegram_id,
        wallet_address=user.wallet_address,
        wallet_network=user.wallet_network,
        points=0, status="pending",
        source="challenge90", amount_milli=balance)
    db.add(req)
    db.commit()
    db.refresh(req)
    return _payout_dict(req, user)


@app.post("/me/timezone")
def set_my_timezone(body: TimezoneIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 260: the client reports the device timezone once per
    app load; the Weekly Challenge week ends at 11:59 PM in it.
    Unknown names are refused — the member keeps their previous
    timezone (or the Asia/Dhaka fallback)."""
    _enforce_rate("challenge", f"u{user.telegram_id}")
    name = (body.timezone or "").strip()
    try:
        ZoneInfo(name)
    except Exception:
        raise HTTPException(400, "Unknown timezone")
    user.timezone = name
    db.commit()
    return {"ok": True, "timezone": name}



# ---------------------------------------------------------------------------
# Monetization gate (owner request, Oct 31): a creator unlocks monetization
# only after meeting every target in config.MONETIZATION. This endpoint is
# the status/checklist; payouts themselves are a later phase.
# ---------------------------------------------------------------------------

def _monetization_checks(db, user):
    """The six gate checks, shared by /me/monetization and the
    payout request (Phase 127) — one definition, so the gate can
    never drift between the two."""
    followers = db.query(models.Follow).filter_by(
        following_id=user.telegram_id).count()
    # Phase 58 (owner): a 6th gate target — QUALIFIED referrals
    # only (a referral qualifies when the new member posts,
    # the same rule that pays the referral points).
    referrals = db.query(models.Referral).filter_by(
        referrer_id=user.telegram_id, qualified=True).count()
    posts = db.query(models.Post).filter_by(
        user_id=user.telegram_id, is_deleted=False).filter(models.Post.type != "repost").count()
    age_days = (datetime.utcnow() - user.created_at).days \
        if user.created_at else 0
    # SQL aggregate instead of loading the member's whole ledger
    # into Python to sum it (second-pass audit, perf hygiene).
    earned = db.query(func.coalesce(func.sum(
        models.PointsLedger.amount), 0)).filter(
        models.PointsLedger.user_id == user.telegram_id,
        models.PointsLedger.amount > 0).scalar()
    checks = [
        {"key": "followers", "label": "Followers",
         "current": followers, "required": MONETIZATION["followers"]},
        {"key": "referrals", "label": "Referrals",
         "current": referrals, "required": MONETIZATION["referrals"]},
        {"key": "posts", "label": "Posts published",
         "current": posts, "required": MONETIZATION["posts"]},
        {"key": "account_days", "label": "Account age (days)",
         "current": age_days, "required": MONETIZATION["account_days"]},
        {"key": "lifetime_points", "label": "Total points earned",
         "current": earned, "required": MONETIZATION["lifetime_points"]},
        {"key": "checkin_streak", "label": "Check-in streak (days, no misses)",
         "current": _checkin_streak(db, user.telegram_id),
         "required": MONETIZATION["checkin_streak"]},
    ]
    for c in checks:
        c["done"] = c["current"] >= c["required"]
    return all(c["done"] for c in checks), checks


@app.get("/me/monetization")
def my_monetization(user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    unlocked, checks = _monetization_checks(db, user)
    return {"unlocked": unlocked, "checks": checks}


# ---------------------------------------------------------------------------
# Phase 236: upload-failure diagnostics. The server never sees a
# network-level death (the request dies in the phone / WebView), so
# the client reports it: POST /me/upload-failure with path, kind,
# status, file name/size/type and initData age. Each entry becomes
# an "upload_fail" security event, visible in the Admin Security
# Log and Admin Health — the next "uploads broken" report arrives
# with evidence instead of a guess. A batch {"entries": [...]}
# (max 10) carries the queue flushed on the next boot.
# ---------------------------------------------------------------------------
_UPLOAD_FAIL_KINDS = ("network", "session", "server", "stalled")


def _upload_fail_detail(e):
    path = str(e.get("path") or "")[:128]
    kind = str(e.get("kind") or "server")
    if kind not in _UPLOAD_FAIL_KINDS:
        kind = "server"
    try:
        status = int(e.get("status") or 0)
    except (TypeError, ValueError):
        status = 0
    status = max(0, min(status, 599))
    name = str(e.get("file_name") or "")[:128]
    try:
        size = int(e.get("file_size") or 0)
    except (TypeError, ValueError):
        size = 0
    size = max(0, size)
    ftype = str(e.get("file_type") or "")[:64]
    try:
        age = e.get("init_data_age")
        age = None if age is None else max(0, int(age))
    except (TypeError, ValueError):
        age = None
    age_txt = f"{age}s" if age is not None else "?"
    # Phase 345: where the upload died, how hard it tried, and
    # whether the server answered a health ping right after.
    def _num(key):
        try:
            return max(0, int(e.get(key) or 0))
        except (TypeError, ValueError):
            return 0
    stage = "".join(ch for ch in str(e.get("stage") or "")
                    if ch.isalnum() or ch in "_-")[:16] or "?"
    health = "".join(ch for ch in str(e.get("health") or "")
                     if ch.isalnum() or ch in "_-")[:16] or "?"
    return (f"path={path} kind={kind} status={status} "
            f"file={name} {size}B {ftype} initdata_age={age_txt} "
            f"stage={stage} tries={_num('tries')} "
            f"elapsed={_num('elapsed_ms')}ms "
            f"pct={_num('last_pct')} health={health} "
            f"app_v={_num('app_v')}")


@app.post("/me/upload-failure")
def report_upload_failure(payload: dict = Body(...),
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    entries = payload.get("entries")
    if isinstance(entries, list):
        batch = entries[:10]
    else:
        batch = [payload]
    if not batch or not all(isinstance(e, dict) for e in batch):
        raise HTTPException(400, "Invalid upload-failure report")
    _enforce_rate("upload_diag", f"u{user.telegram_id}")
    for e in batch:
        log_security_event(db, "upload_fail", actor_id=user.telegram_id,
                           detail=_upload_fail_detail(e))
    return {"ok": True, "logged": len(batch)}

# ---------------------------------------------------------------------------
# Phase 127: crypto payouts (owner, Nov 14). Monetization-unlocked
# members save a wallet (TON / Gram / USDT), request a payout in
# points — one pending request at a time — and the admin reviews it:
# approve (sets the crypto amount, points leave the balance), reject,
# then mark paid with the transaction reference once the crypto is
# sent manually. NO points->money rate is hardcoded anywhere; the
# admin sets the amount at approval from real income.
# ---------------------------------------------------------------------------


class WalletIn(BaseModel):
    network: str = ""
    address: str = ""


class PayoutRequestIn(BaseModel):
    points: int = 0


class PayoutDecideIn(BaseModel):
    action: str = ""
    amount: Optional[str] = None
    currency: Optional[str] = None


class PayoutPaidIn(BaseModel):
    tx_ref: str = ""


def _payout_dict(req, user=None):
    return {
        "id": req.id,
        "user_id": req.user_id,
        "first_name": user.first_name if user else None,
        "username": user.username if user else None,
        "wallet_address": req.wallet_address,
        "wallet_network": req.wallet_network,
        "points": req.points,
        "source": getattr(req, "source", None) or "points",
        "amount_usd": (_c90_fmt_milli(req.amount_milli)
                       if getattr(req, "amount_milli", None) is not None
                       else None),
        "status": req.status,
        "amount": req.amount,
        "currency": req.currency,
        "tx_ref": req.tx_ref,
        "requested_at": req.requested_at.isoformat()
            if req.requested_at else None,
        "decided_at": req.decided_at.isoformat()
            if req.decided_at else None,
        "decided_by": req.decided_by,
        "paid_at": req.paid_at.isoformat() if req.paid_at else None,
    }


def _ledger_balance(db, user_id):
    """Spendable points, summed from the ledger (the same aggregate
    style the monetization endpoint uses) — the single source of
    truth for payout checks."""
    return db.query(func.coalesce(func.sum(
        models.PointsLedger.amount), 0)).filter(
        models.PointsLedger.user_id == user_id).scalar() or 0


@app.post("/me/wallet")
def save_wallet(body: WalletIn,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    network = (body.network or "").strip()
    address = (body.address or "").strip()
    if network not in PAYOUT_NETWORKS:
        raise HTTPException(400, "Network must be TON, Gram or USDT")
    if not address or len(address) > 256:
        raise HTTPException(
            400, "Enter your wallet address (max 256 characters)")
    user.wallet_network = network
    user.wallet_address = address
    db.commit()
    return {"ok": True, "wallet_network": network,
            "wallet_address": address}


@app.get("/me/wallet")
def my_wallet(user: models.User = Depends(current_user)):
    return {"wallet_network": user.wallet_network,
            "wallet_address": user.wallet_address}


@app.post("/me/payout/request")
def request_payout(body: PayoutRequestIn,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db),
                   x_idempotency_key: str = Header(default="")):
    _hit = _idem_get397(db, user.telegram_id,
                        x_idempotency_key, "/me/payout/request")
    if _hit is not None:
        return _hit
    _enforce_rate("payout", str(user.telegram_id))
    points = body.points or 0
    if points <= 0:
        raise HTTPException(400, "Points must be more than 0")
    if not user.wallet_address or not user.wallet_network:
        raise HTTPException(400, "Save your crypto wallet first")
    unlocked, _checks = _monetization_checks(db, user)
    if not unlocked:
        raise HTTPException(
            403, "Monetization is locked — meet every target first")
    if points > _ledger_balance(db, user.telegram_id):
        raise HTTPException(400, "Not enough points for that payout")
    pending = db.query(models.PayoutRequest).filter_by(
        user_id=user.telegram_id, status="pending").first()
    if pending is not None:
        raise HTTPException(
            400, "You already have a payout request waiting")
    req = models.PayoutRequest(
        user_id=user.telegram_id,
        wallet_address=user.wallet_address,
        wallet_network=user.wallet_network,
        points=points, status="pending")
    db.add(req)
    db.commit()
    db.refresh(req)
    return _idem_put397(db, user.telegram_id,
                        x_idempotency_key, "/me/payout/request",
                        _payout_dict(req, user))


@app.get("/me/payouts")
def my_payouts(limit: int = 50, offset: int = 0,
               user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    limit, offset = _page395(limit, offset, 50, 100)
    rows = db.query(models.PayoutRequest).filter_by(
        user_id=user.telegram_id).order_by(
        models.PayoutRequest.id.desc()).offset(offset) \
        .limit(limit + 1).all()
    return {"requests": [_payout_dict(r, user) for r in rows[:limit]],
            "has_more": len(rows) > limit,
            "next_offset": offset + limit}


# ---------------------------------------------------------------------------
# Phase 133: Telegram Stars tipping — a member tips a creator with
# Stars. A Mini App cannot take a Stars payment itself, so the flow
# is: the app asks the bot to send an XTR invoice into the tipper's
# Telegram chat; the tipper pays there; the bot's PreCheckoutQuery
# + successful_payment handlers record the tip. A tip row exists
# ONLY once the payment has landed — never at invoice time. Stars
# land in the BOT's Stars balance (the owner withdraws them via
# BotFather/Fragment); the app tracks per-creator totals so the
# admin knows who earned what. Paying creators out reuses the
# Phase 127 crypto payout flow — this phase builds no Stars-to-
# creator transfer.
# ---------------------------------------------------------------------------


def _tip_payload(from_id, to_id, post_id, amount):
    """Phase 133: tip:<from>:<to>:<post>:<amount> — post 0 means
    the tip was on a profile, not a post."""
    return f"tip:{from_id}:{to_id}:{post_id or 0}:{amount}"


class TipCreateIn(BaseModel):
    post_id: Optional[int] = None
    user_id: Optional[int] = None
    amount_stars: int = 0


@app.post("/tips/create")
async def create_tip(body: TipCreateIn,
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("tip", f"u{user.telegram_id}")
    amount = body.amount_stars or 0
    if not 1 <= amount <= 10000:
        raise HTTPException(400, "Tip must be 1–10000 Stars")
    if bool(body.post_id) == bool(body.user_id):
        raise HTTPException(400, "Tip a post or a member, not both")
    post_id = None
    if body.post_id:
        post = db.get(models.Post, body.post_id)
        if post is None or post.is_deleted:
            raise HTTPException(404, "Unknown post")
        # A repost card tips the ORIGINAL author, not the reposter.
        orig = db.get(models.Post, _eff_id(post))
        if orig is None or orig.is_deleted:
            raise HTTPException(404, "Unknown post")
        # Phase 184 (audit L25): the user_id branch rejects banned
        # targets — the post branch must too (resolved to the
        # original author for reposts, as elsewhere).
        orig_author = db.get(models.User, orig.user_id)
        if orig_author is not None and orig_author.is_banned:
            raise HTTPException(400, "That member is unavailable")
        to_id = orig.user_id
        post_id = orig.id
    else:
        target = db.get(models.User, body.user_id)
        if target is None:
            raise HTTPException(404, "Unknown member")
        if target.is_banned:
            raise HTTPException(400, "That member is unavailable")
        to_id = target.telegram_id
    to_user = db.get(models.User, to_id)
    to_name = to_user.first_name if to_user else "Nexora member"
    if to_id == user.telegram_id:
        raise HTTPException(400, "You cannot tip yourself")
    if _blocked_by(db, user.telegram_id, to_id) or _blocked_by(
            db, to_id, user.telegram_id):
        raise HTTPException(403, "You cannot tip this member")
    if _bot_app is None:
        raise HTTPException(
            503, "Tip invoices are unavailable right now")
    payload = _tip_payload(user.telegram_id, to_id, post_id, amount)
    title = f"Tip for {to_name}"
    desc = (f"Send {amount} Telegram Stars to {to_name} on "
            "Nexora Social"
            + (f" for post #{post_id}." if post_id else "."))
    try:
        await _bot_app.bot.send_invoice(
            chat_id=user.telegram_id, title=title, description=desc,
            payload=payload, currency="XTR",
            prices=[LabeledPrice("Tip", amount)])
    except Exception:
        raise HTTPException(
            503, "Could not send the invoice — try again")
    return {"invoice": True, "amount_stars": amount,
            "to_name": to_name,
            "bot_username": settings.BOT_USERNAME}


def _tip_dict(t, db):
    frm = db.get(models.User, t.from_user_id)
    to = db.get(models.User, t.to_user_id)
    return {
        "id": t.id,
        "from_user_id": t.from_user_id,
        "from_name": frm.first_name if frm else None,
        "to_user_id": t.to_user_id,
        "to_name": to.first_name if to else None,
        "post_id": t.post_id,
        "amount_stars": t.amount_stars,
        "created_at": t.created_at.isoformat()
            if t.created_at else None,
    }


@app.get("/me/tips")
def my_tips(user: models.User = Depends(current_user),
            db: Session = Depends(get_db)):
    sent = db.query(models.Tip).filter_by(
        from_user_id=user.telegram_id).order_by(
        models.Tip.id.desc()).limit(50).all()
    received = db.query(models.Tip).filter_by(
        to_user_id=user.telegram_id).order_by(
        models.Tip.id.desc()).limit(50).all()
    return {"sent": [_tip_dict(t, db) for t in sent],
            "received": [_tip_dict(t, db) for t in received]}


@app.get("/users/{telegram_id}/tips")
def user_tips(telegram_id: int,
              user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """Tip totals for a profile — the total and the count, plus
    recent tippers' names (no per-tip amounts). Phase 317:
    authenticated + rate-limited (was public/enumerable)."""
    _enforce_rate("tips_read", f"u{user.telegram_id}")
    total = db.query(func.coalesce(
        func.sum(models.Tip.amount_stars), 0)).filter(
        models.Tip.to_user_id == telegram_id).scalar() or 0
    count = db.query(models.Tip).filter_by(
        to_user_id=telegram_id).count()
    rows = db.query(models.Tip).filter_by(
        to_user_id=telegram_id).order_by(
        models.Tip.id.desc()).limit(10).all()
    recent = []
    for t in rows:
        frm = db.get(models.User, t.from_user_id)
        recent.append({
            "from_name": frm.first_name if frm else None,
            "created_at": t.created_at.isoformat()
                if t.created_at else None,
        })
    return {"telegram_id": telegram_id,
            "total_stars_received": int(total),
            "tip_count": count, "recent": recent}


# ---------------------------------------------------------------------------
# Phase 134: post insights (creator analytics). Everything is
# computed from existing tables — PostView / Like / Comment /
# Tip all carry created_at, so the 14-day daily series is exact.
# (Views are UNIQUE views: one PostView row per viewer, so a
# viewer counts on the day they first saw the post.)
# ---------------------------------------------------------------------------

def _insights_daily(db, post_id, start):
    """Per-day {views, likes, comments} for the 14 days from
    `start` (a UTC date) — days with no activity get zeros."""
    days = [start + timedelta(days=i) for i in range(14)]
    out = {d: {"date": d.isoformat(), "views": 0, "likes": 0,
               "comments": 0} for d in days}
    start_dt = datetime(start.year, start.month, start.day)
    for model, key in ((models.PostView, "views"),
                       (models.Like, "likes"),
                       (models.Comment, "comments")):
        for (ts,) in db.query(model.created_at).filter(
                model.post_id == post_id,
                model.created_at >= start_dt).all():
            if ts is None:
                continue
            d = ts.date()
            if d in out:
                out[d][key] += 1
    return [out[d] for d in days]


def _post_insights_totals(db, post):
    """All-time totals for one post (by original id)."""
    pid = post.id
    return {
        "views": db.query(models.PostView).filter_by(
            post_id=pid).count(),
        "likes": db.query(models.Like).filter_by(
            post_id=pid).count(),
        "comments": db.query(models.Comment).filter_by(
            post_id=pid).count(),
        "reposts": post.repost_count or 0,
        "tips_stars": int(db.query(func.coalesce(
            func.sum(models.Tip.amount_stars), 0)).filter(
            models.Tip.post_id == pid).scalar() or 0),
        "tips_count": db.query(models.Tip).filter_by(
            post_id=pid).count(),
    }


@app.get("/posts/{post_id}/insights")
def post_insights(post_id: int,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Author-only analytics for one post: all-time totals +
    the last 14 days of daily views/likes/comments (UTC dates,
    newest last) + the best (highest-view) day."""
    _enforce_rate("insights", f"u{user.telegram_id}")
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    eff_id = p.repost_of_id or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if eff is None or eff.is_deleted:
        raise HTTPException(404, "Post not found")
    if eff.user_id != user.telegram_id:
        raise HTTPException(403, "Only the author can see insights")
    totals = _post_insights_totals(db, eff)
    today = datetime.utcnow().date()
    daily = _insights_daily(db, eff_id, today - timedelta(days=13))
    best = None
    for d in daily:
        if d["views"] and (best is None or d["views"] > best["views"]):
            best = {"date": d["date"], "views": d["views"]}
    return {"post_id": eff_id, "totals": totals,
            "best_day": best, "daily": daily}


@app.get("/me/insights")
def my_insights(days: int = 30,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Phase 359 Creator Analytics: author's own dashboard.

    Real rows only: PostView/Like/Comment/PostShare/SavedPost/
    Follow/ProfileView/Tip, all with created_at. Views and
    profile views are unique-viewer rows (first-seen day).
    days is 7 or 30; period is compared with the equal-length
    period before it. Totals/top_posts keys from Phase 134 are
    kept for compatibility."""
    _enforce_rate("insights", f"u{user.telegram_id}")
    if days not in (7, 30):
        raise HTTPException(400, "days must be 7 or 30")
    mine = db.query(models.Post).filter(
        models.Post.user_id == user.telegram_id,
        models.Post.is_deleted == False,
        models.Post.type != "repost").all()
    ids = [p.id for p in mine]

    def _counts(model):
        if not ids:
            return {}
        rows = db.query(model.post_id, func.count()).filter(
            model.post_id.in_(ids)).group_by(model.post_id).all()
        return {pid: n for pid, n in rows}

    views = _counts(models.PostView)
    likes = _counts(models.Like)
    comments = _counts(models.Comment)
    shares = _counts(models.PostShare)
    saves = _counts(models.SavedPost)
    followers = db.query(models.Follow).filter_by(
        following_id=user.telegram_id).count()
    following = db.query(models.Follow).filter_by(
        follower_id=user.telegram_id).count()
    profile_views = db.query(models.ProfileView).filter_by(
        profile_id=user.telegram_id).count()
    eng = (sum(likes.values()) + sum(comments.values())
           + sum(shares.values()) + sum(saves.values()))
    totals = {
        "views": sum(views.values()),
        "likes": sum(likes.values()),
        "comments": sum(comments.values()),
        "shares": sum(shares.values()),
        "saves": sum(saves.values()),
        "posts": len(mine),
        "followers": followers,
        "following": following,
        "profile_views": profile_views,
        "engagement_rate": (round(eng * 100.0 / totals_views, 1)
                            if (totals_views := sum(views.values()))
                            else 0.0),
        "tips_stars": int(db.query(func.coalesce(
            func.sum(models.Tip.amount_stars), 0)).filter(
            models.Tip.to_user_id == user.telegram_id).scalar() or 0),
    }
    # Daily series for current + previous period in one pass.
    today = datetime.utcnow().date()
    start = today - timedelta(days=days - 1)
    prev_start = start - timedelta(days=days)
    series = {prev_start + timedelta(days=i): {
        "date": (prev_start + timedelta(days=i)).isoformat(),
        "views": 0, "likes": 0, "comments": 0,
        "followers": 0, "profile_views": 0}
        for i in range(days * 2)}
    start_dt = datetime(prev_start.year, prev_start.month,
                        prev_start.day)

    def _fill(query, key):
        for (ts,) in query.all():
            if ts is not None and ts.date() in series:
                series[ts.date()][key] += 1

    if ids:
        for model, key in ((models.PostView, "views"),
                           (models.Like, "likes"),
                           (models.Comment, "comments")):
            _fill(db.query(model.created_at).filter(
                model.post_id.in_(ids),
                model.created_at >= start_dt), key)
    _fill(db.query(models.Follow.created_at).filter(
        models.Follow.following_id == user.telegram_id,
        models.Follow.created_at >= start_dt), "followers")
    _fill(db.query(models.ProfileView.created_at).filter(
        models.ProfileView.profile_id == user.telegram_id,
        models.ProfileView.created_at >= start_dt),
        "profile_views")
    ordered = [series[prev_start + timedelta(days=i)]
               for i in range(days * 2)]
    daily, prev_daily = ordered[days:], ordered[:days]

    def _sum(rows, key):
        return sum(r[key] for r in rows)

    period = {k: _sum(daily, k) for k in
              ("views", "likes", "comments", "followers",
               "profile_views")}
    previous = {k: _sum(prev_daily, k) for k in period}
    period["posts"] = sum(
        1 for p in mine if p.created_at
        and start <= p.created_at.date() <= today)
    previous["posts"] = sum(
        1 for p in mine if p.created_at
        and prev_start <= p.created_at.date() < start)
    # Cumulative follower count at each day end (real Follow rows;
    # unfollows delete rows, so history before today is net of
    # still-present follows — labelled "Followers gained" in UI).
    running = followers - _sum(ordered, "followers")
    for row in ordered:
        running += row["followers"]
        row["followers_total"] = running
    best = max(daily, key=lambda d: d["views"], default=None)
    top = sorted(mine, key=lambda p: (views.get(p.id, 0),
                                      likes.get(p.id, 0)),
                 reverse=True)[:5]
    return {"days": days, "totals": totals, "period": period,
            "previous": previous, "daily": daily,
            "best_day": ({"date": best["date"],
                          "views": best["views"]}
                         if best and best["views"] else None),
            "top_posts": [{
                "id": p.id,
                "caption_excerpt": (p.caption or "")[:60],
                "type": p.type,
                "created_at": (p.created_at.isoformat()
                               if p.created_at else None),
                "views": views.get(p.id, 0),
                "likes": likes.get(p.id, 0),
                "comments": comments.get(p.id, 0),
                "shares": shares.get(p.id, 0),
                "saves": saves.get(p.id, 0)} for p in top]}


@app.get("/posts/{post_id}")
def get_post(post_id: int,
             user: models.User = Depends(current_user),
             db: Session = Depends(get_db)):
    # Phase 179 (audit M4): "post_read" budget, shared with
    # GET /posts/{id}/comments — a single-post view per tap.
    _enforce_rate("post_read", f"u{user.telegram_id}")
    """One post as a feed-shaped card (Phase 134: the My-insights
    top-posts tap target — the app has no single-post view, so
    the card itself is the view). Any signed-in member may read
    a post; a deleted post or a gone original is a 404."""
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    # Phase 136: a private account's post — even via a repost —
    # is visible only to its followers and itself.
    eff_id = p.repost_of_id or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if eff is None or eff.is_deleted:
        raise HTTPException(404, "Post not found")
    # Phase 178 (audit H1): a blocked author's post 404s for
    # both sides — the blocker and the blocked — same as a
    # deleted post. Checked before the private rule so a
    # blocked private author 404s instead of 403ing.
    if (_blocked_by(db, eff.user_id, user.telegram_id)
            or _blocked_by(db, user.telegram_id, eff.user_id)):
        raise HTTPException(404, "Post not found")
    if not _can_see_posts(db, user.telegram_id, eff.user_id):
        raise HTTPException(403, "This account is private")
    counts = _post_view_counts(db, [p])
    out = _post_list(db, [p], user.telegram_id, counts=counts)
    if not out:
        raise HTTPException(404, "Post not found")
    return out[0]




# ---------------------------------------------------------------------------
# Phase 176 — Public post link: a shareable page outside Telegram.
#
# GET /p/{post_id} serves a lightweight public HTML page (no auth)
# with Open Graph meta + the post content + an "Open in Nexora"
# button. Privacy is the point: deleted posts 404; private-account
# posts show only a generic notice; and when the opener is
# identified (a valid Telegram X-Init-Data header — the page opened
# from inside the app), a post by an author who blocked that viewer
# also shows only the notice. An anonymous browser carries no
# identity, so no block can be checked for it — the page never
# exposes media (post photos live behind the authenticated,
# user-bound /media token) or any API data beyond the single post:
# no counts, no comments, no usernames.
# ---------------------------------------------------------------------------


def _public_base_url():
    """Phase 176: the app origin for public links (WEBAPP_URL is
    the /webapp/ URL; /p/ lives at the origin)."""
    base = (settings.WEBAPP_URL or "").rstrip("/")
    if base.endswith("/webapp"):
        base = base[: -len("/webapp")]
    return base


def _public_page_html(*, title, description, body, post_url, image_url):
    """Phase 176: one tiny page shell for /p/{id} — everything
    user-supplied arrives already escaped."""
    return ("<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{title}</title>"
            f"<meta name=\"description\" content=\"{description}\">"
            "<meta property=\"og:type\" content=\"website\">"
            f"<meta property=\"og:title\" content=\"{title}\">"
            f"<meta property=\"og:description\" content=\"{description}\">"
            f"<meta property=\"og:image\" content=\"{image_url}\">"
            f"<meta property=\"og:url\" content=\"{post_url}\">"
            "<style>body{font-family:system-ui,sans-serif;margin:0;"
            "background:#F6F1E7;color:#3A2E33;padding:24px 16px;}"
            ".card{max-width:560px;margin:0 auto;background:#fff;"
            "border-radius:16px;padding:20px;box-shadow:0 2px 12px rgba(0,0,0,.08);}"
            "h1{font-size:18px;margin:0 0 4px}.meta{color:#888;font-size:13px;"
            "margin-bottom:12px}p{white-space:pre-wrap;line-height:1.5;}"
            ".btn{display:inline-block;margin-top:16px;background:#3E8FD0;"
            "color:#fff;padding:10px 18px;border-radius:999px;"
            "text-decoration:none;font-weight:700}</style></head><body>"
            f"<div class=\"card\">{body}</div></body></html>")


def _open_in_nexora_button(post_id):
    bot = settings.BOT_USERNAME or "NexoraSocial_bot"
    href = f"https://t.me/{bot}?start=post_{post_id}"
    return f"<a class=\"btn\" href=\"{href}\">Open in Nexora</a>"


def _public_not_found(post_id, post_url, image_url):
    return HTMLResponse(
        content=_public_page_html(
            title="Nexora Social", description="Post not found.",
            body=("<h1>Post not found.</h1><p>This post may have "
                  "been deleted.</p>"
                  + _open_in_nexora_button(post_id)),
            post_url=post_url, image_url=image_url),
        status_code=404)


def _public_notice(post_id, post_url, image_url):
    return HTMLResponse(content=_public_page_html(
        title="Nexora Social", description="This post isn't public.",
        body=("<h1>This post isn't public.</h1>"
              "<p>The post may have been deleted, or its author "
              "keeps it private.</p>"
              + _open_in_nexora_button(post_id)),
        post_url=post_url, image_url=image_url))


@app.get("/p/{post_id}")
def public_post_page(post_id: int, request: Request,
                     x_init_data: str = Header(default=""),
                     db: Session = Depends(get_db)):
    """Phase 176: the public post page (see the block comment above)."""
    base = _public_base_url()
    post_url = (base + f"/p/{post_id}") if base else f"/p/{post_id}"
    image_url = (base + "/webapp/og-image.png") if base \
        else "/webapp/og-image.png"
    viewer_id = None
    if x_init_data:
        # Phase 179 (audit M3): a PRESENT-but-invalid/expired
        # header is a 401, not a silent fall back to anonymous —
        # a forged or stale identity must not degrade to the
        # anonymous path. An ABSENT header stays anonymous
        # (public browsers carry no identity).
        tg = validate_init_data(x_init_data, settings.BOT_TOKEN)
        if tg is None:
            raise HTTPException(401, "Invalid Telegram login")
        viewer_id = tg.get("id")
    # Phase 186 (RLS H4): the post row itself is RLS-filtered, so
    # the identity must be bound BEFORE the first db.get — a
    # follower reading a private author's public page would
    # otherwise 404 on the row before the visibility check below
    # ever runs. Anonymous stays unbound (the policies' anonymous
    # view: public posts only, no DMs).
    if viewer_id:
        set_rls_context_for(int(viewer_id))
        apply_rls_context(db)
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        return _public_not_found(post_id, post_url, image_url)
    eff = db.get(models.Post, p.repost_of_id) \
        if getattr(p, "repost_of_id", None) else p
    if eff is None or eff.is_deleted:
        return _public_not_found(post_id, post_url, image_url)
    author = db.get(models.User, eff.user_id)
    if author is None:
        return _public_not_found(post_id, post_url, image_url)
    if not _can_see_posts(db, viewer_id or -1, author.telegram_id):
        return _public_notice(post_id, post_url, image_url)
    # Phase 177: either block direction hides the post on the
    # public page — a viewer who blocked the author sees the
    # notice too, same as an author who blocked the viewer.
    if viewer_id and (_blocked_by(db, author.telegram_id, viewer_id)
                      or _blocked_by(db, viewer_id, author.telegram_id)):
        return _public_notice(post_id, post_url, image_url)
    # Phase 179 (audit M3): an identified viewer who muted the
    # author gets the generic notice too — mute hides the post
    # for the muter on every surface, including this one.
    if viewer_id and _muted_by(db, viewer_id, author.telegram_id):
        return _public_notice(post_id, post_url, image_url)
    name = html.escape(author.first_name or "Nexora member")
    caption = html.escape(eff.caption or "")
    desc = (caption[:197] + "…") if len(caption) > 200 else caption
    if not desc:
        desc = "A post on Nexora Social"
    body = (f"<h1>{name} on Nexora Social</h1>"
            "<p class=\"meta\">Nexora Social</p>"
            f"<p>{caption.replace(chr(10), '<br>')}</p>"
            + _open_in_nexora_button(post_id))
    return HTMLResponse(content=_public_page_html(
        title=f"{name} on Nexora Social", description=desc,
        body=body, post_url=post_url, image_url=image_url))


@app.get("/posts/{post_id}/share-link")
def post_share_link(post_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 176: the public URL for a post the caller may see
    (same visibility as GET /posts/{id}: deleted 404, private 403)."""
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    eff_id = p.repost_of_id or p.id
    eff = db.get(models.Post, eff_id) if eff_id != p.id else p
    if eff is None or eff.is_deleted:
        raise HTTPException(404, "Post not found")
    if not _can_see_posts(db, user.telegram_id, eff.user_id):
        raise HTTPException(403, "This account is private")
    base = _public_base_url()
    url = (base + f"/p/{p.id}") if base else f"/p/{p.id}"
    return {"share_link": url}


# ---------------------------------------------------------------------------
# Phase 22: verification (blue tick) applications. Phase 117
# (owner): TWO conditions, either one qualifies — 50 QUALIFIED
# referrals or 1,000 followers. The admin reviews applications in
# the Admin Panel.
# ---------------------------------------------------------------------------

def _followers_count(db, telegram_id):
    return db.query(models.Follow).filter_by(
        following_id=telegram_id).count()


def _qualified_referrals_count(db, telegram_id):
    # Phase 117: the monetization gate's definition — a referral
    # qualifies only once the referred member has posted.
    return db.query(models.Referral).filter_by(
        referrer_id=telegram_id, qualified=True).count()


def _verification_met(db, telegram_id):
    followers = _followers_count(db, telegram_id)
    referrals = _qualified_referrals_count(db, telegram_id)
    met = []
    if followers >= VERIFICATION_MIN_FOLLOWERS:
        met.append("followers")
    if referrals >= VERIFICATION_MIN_REFERRALS:
        met.append("referrals")
    return followers, referrals, met


def _pending_verification(db, telegram_id):
    return db.query(models.VerificationRequest).filter_by(
        user_id=telegram_id, status="pending") \
        .order_by(models.VerificationRequest.id.desc()).first()


@app.get("/me/verification")
def my_verification(user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    followers, referrals, met = _verification_met(
        db, user.telegram_id)
    latest = db.query(models.VerificationRequest).filter_by(
        user_id=user.telegram_id) \
        .order_by(models.VerificationRequest.id.desc()).first()
    pending = latest if latest and latest.status == "pending" else None
    return {
        "followers": followers,
        "required": VERIFICATION_MIN_FOLLOWERS,
        "referrals": referrals,
        "referrals_required": VERIFICATION_MIN_REFERRALS,
        "met": met,
        "is_verified": _verified(user),
        "pending": pending is not None,
        "last_status": latest.status if latest else None,
        "can_apply": (not _verified(user) and pending is None
                      and bool(met)),
    }


@app.post("/me/verification/apply")
def apply_verification(user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    if _verified(user):
        raise HTTPException(400, "Your account is already verified")
    followers, referrals, met = _verification_met(
        db, user.telegram_id)
    if not met:
        raise HTTPException(
            400, f"You need {VERIFICATION_MIN_FOLLOWERS} followers or "
                 f"{VERIFICATION_MIN_REFERRALS} referrals to apply for "
                 f"the blue tick (you have {followers} followers and "
                 f"{referrals} referrals)")
    if _pending_verification(db, user.telegram_id):
        raise HTTPException(400, "Your application is already pending")
    db.add(models.VerificationRequest(user_id=user.telegram_id))
    db.commit()
    return {"ok": True, "status": "pending"}


# ---------------------------------------------------------------------------
# Phase 19: usage analytics — heartbeat time tracking + ad impressions.
# The dashboard reads user_activity / ad_events; see /admin/dashboard.
# ---------------------------------------------------------------------------

@app.post("/me/theme")
def save_my_theme(body: ThemeIn, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Phase 96: save THIS member's Theme Colours picks on their own
    account. Only the caller's row is touched."""
    _enforce_rate("theme", f"u{user.telegram_id}")
    picks = {"bg": None, "card": None, "accent": None}
    incoming = body.picks or {}
    for zone in picks:
        v = incoming.get(zone)
        if v is None:
            continue
        if not isinstance(v, str) or not _THEME_ID_RE.match(v):
            raise HTTPException(422, "Invalid theme shade")
        picks[zone] = v
    user.theme = None if not any(picks.values()) else json.dumps(picks)
    db.commit()
    return {"ok": True, "theme": picks}


@app.post("/me/heartbeat")
def heartbeat(user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """The Mini App beats every ~30s while open. Each beat credits the
    seconds since the previous beat (capped at 120s, so a forgotten
    background tab cannot inflate the numbers); a beat after a longer
    gap starts a new session instead of crediting the gap."""
    _enforce_rate("heartbeat", f"u{user.telegram_id}")
    now = datetime.utcnow()
    user.last_seen_at = now
    day = now.date().isoformat()
    row = db.query(models.UserActivity).filter_by(
        user_id=user.telegram_id, day=day).first()
    if row is None:
        row = models.UserActivity(user_id=user.telegram_id, day=day,
                                  seconds=0, sessions=1, last_beat_at=now)
        db.add(row)
    else:
        if row.last_beat_at is not None:
            delta = (now - row.last_beat_at).total_seconds()
            if 0 <= delta <= 120:
                row.seconds += int(delta)
            elif delta > 120:
                row.sessions += 1
        row.last_beat_at = now
    db.commit()
    return {"ok": True, "seconds_today": row.seconds,
            "sessions_today": row.sessions}


@app.post("/ads/shown")
def ad_shown(user: models.User = Depends(current_user),
             db: Session = Depends(get_db)):
    """The Mini App reports each interstitial that actually finished
    showing. Reports closer than 5s together count once (SDK retries
    and double-fires must not inflate the owner's ad figures).

    Phase 180 (audit H14): while no ad provider is live (AdsGram
    declined), a bare client POST must NOT create a point-unlocking
    AdEvent — 410 Gone, nothing recorded. The rate budget still
    runs first, so the budget wiring stays provable. The endpoint
    and the AdEvent model stay for a provider's return."""
    _enforce_rate("ad_shown", f"u{user.telegram_id}")
    if not ADS_PROVIDER_LIVE:
        raise HTTPException(410, "Ads are not available right now")
    now = datetime.utcnow()
    last = db.query(models.AdEvent).filter_by(
        user_id=user.telegram_id) \
        .order_by(models.AdEvent.id.desc()).first()
    if last is not None and (now - last.created_at).total_seconds() < 5:
        return {"ok": True, "counted": False}
    db.add(models.AdEvent(user_id=user.telegram_id))
    db.commit()
    return {"ok": True, "counted": True}


# ---------------------------------------------------------------------------
# Phase 20: in-app notifications (the 🔔 list). Until now members only
# got bot DMs; this is the same events, readable inside the app.
# ---------------------------------------------------------------------------

_NOTIF_PHRASES = {
    "like": "liked your post",
    "comment": "commented on your post",
    "follow": "started following you",
    "follow_request": "wants to follow you",
    "share": "shared a post with you",
    "repost": "reposted your post",
    "reply": "replied to your comment",
    "tip": "tipped you",
    "post_live": "Your video is now live",
    "announcement": "Announcement",
    "verification": "Verification update",
}


# Phase 286: filter tabs over the same records. Types not listed
# (share, repost, tip, post_live, verification, blood, skills,
# challenge, payout, message) live in All only — nothing vanishes.
_NOTIF_FILTERS = {
    "likes": ("like",),
    "comments": ("comment", "reply", "mention"),
    "follows": ("follow", "follow_request"),
    "announcements": ("announcement",),
}
# Phase 286: these group by (type, post) — "A, B and 2 others liked
# your post" instead of one identical row per actor.
_NOTIF_GROUP_TYPES = ("like", "comment", "reply", "repost", "share",
                      "mention", "tip")


def _announce_visible(db):
    """Phase 286: announcements members see right now — active and
    not past their show-for-N-days expiry."""
    now = datetime.utcnow()
    return db.query(models.Announcement).filter(
        models.Announcement.is_active == True,  # noqa: E712
        (models.Announcement.expires_at.is_(None)) |
        (models.Announcement.expires_at > now)) \
        .order_by(models.Announcement.id.desc()).all()


def _announce_read_ids(db, user_id, ann_ids):
    if not ann_ids:
        return set()
    return {r.announcement_id for r in db.query(
        models.AnnouncementRead).filter(
        models.AnnouncementRead.user_id == user_id,
        models.AnnouncementRead.announcement_id.in_(ann_ids)).all()}


def _announce_item(a, is_read):
    return {
        "kind": "announcement", "id": a.id, "title": a.title,
        "message": a.message, "action_label": a.action_label or "",
        "action_target": a.action_target or "",
        "is_read": bool(is_read),
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


def _notif_actor(actor):
    if actor is None:
        return None
    return {"id": actor.telegram_id, "name": actor.first_name,
            "username": actor.username,
            "photo": actor.photo_file_id,
            "verified": _verified(actor),
            "is_private": bool(getattr(actor, "is_private", False))}


@app.get("/me/notifications")
def my_notifications(cursor: int = 0, limit: int = 30,
                     filter: str = "all",
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    if filter != "all" and filter not in _NOTIF_FILTERS:
        raise HTTPException(400, "Unknown notification filter")
    # Phase 182 (audit L15): notifications from a muted actor
    # are hidden from the viewer — the rows AND the unread
    # count, so the bell badge cannot inflate from a member
    # the viewer muted. (DMs are untouched: mute never
    # changes DM delivery, Phase 174.)
    muted = _muted_ids(db, user.telegram_id)
    # Phase 183 (audit L13): a later-blocked actor is hidden
    # too — same as muted (Phase 182), either direction.
    # Muted + blocked are unioned before subtracting, so an
    # actor who is both is never counted twice.
    hidden = muted | _block_related_ids(db, user.telegram_id)
    unread = db.query(models.Notification).filter_by(
        user_id=user.telegram_id, is_read=False).count()
    if hidden:
        unread -= db.query(models.Notification).filter(
            models.Notification.user_id == user.telegram_id,
            models.Notification.is_read == False,
            models.Notification.actor_id.in_(hidden)).count()
    # Phase 286: unread announcement cards count toward the bell
    # badge too (the badge reflects unread items, cards included).
    visible_ann = _announce_visible(db)
    ann_read = _announce_read_ids(
        db, user.telegram_id, [a.id for a in visible_ann])
    unread += sum(1 for a in visible_ann if a.id not in ann_read)
    q = db.query(models.Notification).filter_by(
        user_id=user.telegram_id)
    if filter != "all":
        q = q.filter(models.Notification.type.in_(
            _NOTIF_FILTERS[filter]))
    if cursor:
        q = q.filter(models.Notification.id < cursor)
    rows = q.order_by(models.Notification.id.desc()) \
        .limit(max(1, min(limit, 50))).all()
    # Cursor/length semantics stay the pre-286 ones: based on the
    # raw page, before muted/blocked actors are hidden.
    raw_last = rows[-1].id if rows else None
    raw_len = len(rows)
    rows = [n for n in rows
            if not (n.actor_id is not None and n.actor_id in hidden)]
    actor_ids = {n.actor_id for n in rows if n.actor_id}
    actors = {}
    if actor_ids:
        actors = {u.telegram_id: u for u in db.query(models.User)
                  .filter(models.User.telegram_id.in_(actor_ids))
                  .all()}
    # Phase 286: post thumbnails for the rows (photo media, else the
    # video poster; a repost shows the original; deleted = none).
    post_ids = {n.post_id for n in rows if n.post_id}
    thumbs = {}
    if post_ids:
        posts = {p.id: p for p in db.query(models.Post)
                 .filter(models.Post.id.in_(post_ids)).all()}
        orig_ids = {p.repost_of_id for p in posts.values()
                    if p.repost_of_id}
        origs = {}
        if orig_ids:
            origs = {p.id: p for p in db.query(models.Post)
                     .filter(models.Post.id.in_(orig_ids)).all()}
        for pid, p in posts.items():
            src = origs.get(p.repost_of_id, p) if p.repost_of_id else p
            if src is not None and not src.is_deleted:
                thumbs[pid] = src.thumb_file_id or (
                    src.media_file_id if src.type == "photo" else None)
    out = []
    for n in rows:
        actor = actors.get(n.actor_id) if n.actor_id else None
        out.append({
            "id": n.id, "type": n.type, "post_id": n.post_id,
            "text": n.text or _NOTIF_PHRASES.get(n.type, ""),
            "is_read": bool(n.is_read),
            "actor_id": n.actor_id,
            "actor_name": actor.first_name if actor else None,
            "actor_username": actor.username if actor else None,
            "actor_photo": actor.photo_file_id if actor else None,
            "actor_verified": _verified(actor) if actor else False,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        })
    # Phase 286: grouped items for the redesigned list. Grouping is
    # over this page of real records — every count is a real record
    # count, every named actor a real actor.
    follow_state = {}
    if actor_ids:
        follow_state = {fid: "following" for (fid,) in db.query(
            models.Follow.following_id).filter(
            models.Follow.follower_id == user.telegram_id,
            models.Follow.following_id.in_(actor_ids)).all()}
        for (tid,) in db.query(models.FollowRequest.target_id).filter(
                models.FollowRequest.requester_id == user.telegram_id,
                models.FollowRequest.target_id.in_(actor_ids),
                models.FollowRequest.status == "pending").all():
            follow_state.setdefault(tid, "requested")
    items = []
    groups = {}
    for n in rows:
        actor = actors.get(n.actor_id) if n.actor_id else None
        if n.type in _NOTIF_GROUP_TYPES and n.post_id:
            key = (n.type, n.post_id)
            g = groups.get(key)
            if g is None:
                g = {"kind": "group", "type": n.type,
                     "post_id": n.post_id, "count": 0,
                     "actors": [], "others": 0, "actor_count": 0,
                     "is_read": True,
                     "text": _NOTIF_PHRASES.get(n.type, ""),
                     "post_thumb": thumbs.get(n.post_id),
                     "preview": None, "preview_by": None,
                     "created_at": (n.created_at.isoformat()
                                    if n.created_at else None),
                     "_seen": set()}
                groups[key] = g
                items.append(g)
            g["count"] += 1
            if not n.is_read:
                g["is_read"] = False
            if n.actor_id and n.actor_id not in g["_seen"]:
                g["_seen"].add(n.actor_id)
                g["actor_count"] += 1
                if len(g["actors"]) < 2 and actor is not None:
                    g["actors"].append(_notif_actor(actor))
        else:
            items.append({
                "kind": "single", "id": n.id, "type": n.type,
                "post_id": n.post_id,
                "text": n.text or _NOTIF_PHRASES.get(n.type, ""),
                "is_read": bool(n.is_read),
                "actor": _notif_actor(actor),
                "post_thumb": thumbs.get(n.post_id),
                "follow_state": follow_state.get(n.actor_id),
                "created_at": (n.created_at.isoformat()
                               if n.created_at else None),
            })
    for g in groups.values():
        seen = g.pop("_seen")
        g["others"] = max(0, g["actor_count"] - len(g["actors"]))
        # Phase 286: the newest real comment behind a comment/reply
        # group rides as the preview pill — never invented text.
        if g["type"] in ("comment", "reply") and seen:
            c = db.query(models.Comment).filter(
                models.Comment.post_id == g["post_id"],
                models.Comment.user_id.in_(seen)) \
                .order_by(models.Comment.id.desc()).first()
            if c is not None and c.text:
                g["preview"] = c.text[:140]
                by = actors.get(c.user_id)
                g["preview_by"] = (("@" + by.username)
                                   if by is not None and by.username
                                   else (by.first_name if by else None))
    # Phase 286: announcement cards merge into the first page of
    # All / Announcements, newest first with everything else.
    if not cursor and filter in ("all", "announcements"):
        items += [_announce_item(a, a.id in ann_read)
                  for a in visible_ann]
        items.sort(key=lambda it: it["created_at"] or "",
                   reverse=True)
    return {"notifications": out, "items": items, "filter": filter,
            "unread_count": unread,
            "next_cursor": raw_last if raw_len == limit else None}


@app.post("/me/notifications/read")
def my_notifications_read(user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    db.query(models.Notification).filter_by(
        user_id=user.telegram_id, is_read=False) \
        .update({"is_read": True})
    # Phase 286: opening the list also clears the announcement
    # dots — every currently visible card counts as seen.
    visible = _announce_visible(db)
    done = _announce_read_ids(db, user.telegram_id,
                              [a.id for a in visible])
    for a in visible:
        if a.id not in done:
            db.add(models.AnnouncementRead(
                announcement_id=a.id, user_id=user.telegram_id))
    db.commit()
    return {"ok": True, "unread_count": 0}


@app.post("/me/announcements/{ann_id}/read")
def my_announcement_read(ann_id: int,
                         user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """Phase 286: tapping an announcement card marks just that
    card read (idempotent)."""
    if db.get(models.Announcement, ann_id) is None:
        raise HTTPException(404, "Announcement not found")
    exists = db.query(models.AnnouncementRead).filter_by(
        announcement_id=ann_id, user_id=user.telegram_id).first()
    if exists is None:
        db.add(models.AnnouncementRead(
            announcement_id=ann_id, user_id=user.telegram_id))
        db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Admin and moderation (PRD section 4, MVP item 10). Admins are the
# telegram ids listed in the ADMIN_IDS env var.
# ---------------------------------------------------------------------------

# Phase 164 (H1): admin step-up — a stolen initData stays dangerous
# for 24h, so MUTATING admin calls need fresh proof the owner just
# opened the app: auth_date within the last 5 minutes. Read-only
# admin calls keep the 24h window. Automated server-side jobs (the
# Phase 141 auto-backup loop, the scheduled-post sweeper) never go
# through HTTP, so this cannot lock them out.
ADMIN_STEP_UP_SECONDS = 300


def _require_admin_fresh(request, x_init_data: str, force=False,
                         user_id=None):
    """Raise when a sensitive admin request rides on stale
    initData. Phase 329: a TOTP code verified in the last
    30 minutes is fresh proof too (the owner adding banners
    past the 5-minute mark was locked out with no way to
    answer); stale without one asks for the code inline
    (403) when a secret is configured, else 401 reopen.
    `force` covers secret-revealing GETs (TOTP setup)."""
    method = getattr(request, "method", "GET") or "GET"
    if not force and method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    auth_date = init_data_auth_date(x_init_data)
    if auth_date is not None \
            and int(time.time()) - auth_date <= ADMIN_STEP_UP_SECONDS:
        return
    if user_id is not None and _totp_recent(user_id):
        return
    if user_id in settings.ADMIN_IDS and getattr(
            settings, "ADMIN_TOTP_SECRET", ""):
        raise HTTPException(
            403, "Admin verification required — enter the code "
                 "from your authenticator app")
    raise HTTPException(
        401, "Admin session is older than 5 minutes — please close "
             "and reopen the app, then try again")


# Phase 164 (H1): per-admin TOTP verification flags — in-memory,
# 12 hours per verified code. Single instance only (same assumption
# as the rate limiter); a restart simply asks for the code again.
_TOTP_VERIFIED = {}
_TOTP_VERIFIED_AT = {}
_TOTP_VERIFIED_LOCK = threading.Lock()
_TOTP_SESSION_SECONDS = 12 * 3600
_TOTP_FRESH_SECONDS = 30 * 60  # Phase 329 step-up window


def _totp_verified(user_id: int) -> bool:
    with _TOTP_VERIFIED_LOCK:
        until = _TOTP_VERIFIED.get(user_id)
    return bool(until and until > time.time())


def _totp_recent(user_id: int) -> bool:
    with _TOTP_VERIFIED_LOCK:
        at = _TOTP_VERIFIED_AT.get(user_id)
    return bool(at and time.time() - at <= _TOTP_FRESH_SECONDS)


def _totp_mark_verified(user_id: int):
    with _TOTP_VERIFIED_LOCK:
        _TOTP_VERIFIED[user_id] = time.time() + _TOTP_SESSION_SECONDS
        _TOTP_VERIFIED_AT[user_id] = time.time()


def _require_totp(user_id: int):
    """Phase 312 (audit #4): one TOTP gate for every admin power
    — Admin Panel, act-as writes, design upload/edit/delete,
    admin story/highlight delete, and admin use of moderator
    routes. No-op when no secret is configured (dev/tests)."""
    if getattr(settings, "ADMIN_TOTP_SECRET", ""):
        if not _totp_verified(user_id):
            raise HTTPException(
                403, "Admin verification required — enter the code "
                     "from your authenticator app")


def _admin_check(user: models.User):
    if user.telegram_id not in settings.ADMIN_IDS:
        sec_log.warning("admin route denied for user %s",
                        user.telegram_id)
        log_security_event(None, "admin_denied",
                           actor_id=user.telegram_id,
                           detail="Admin route denied")
        raise HTTPException(403, "Admins only")
    return user


def admin_user(user: models.User = Depends(current_user),
               request: Request = None,
               x_init_data: str = Header(default="")):
    _admin_check(user)
    # Phase 164 (H1): when an authenticator secret is configured,
    # admin calls need a verified TOTP code for this session.
    _require_totp(user.telegram_id)
    if request is not None:
        _require_admin_fresh(request, x_init_data,
                             user_id=user.telegram_id)
    return user


def admin_user_bootstrap(user: models.User = Depends(current_user),
                         request: Request = None,
                         x_init_data: str = Header(default="")):
    """Admin check + step-up WITHOUT the TOTP gate — used only by
    the TOTP status/setup/verify endpoints themselves, so the owner
    can never lock himself out of enrolling."""
    _admin_check(user)
    # Phase 329: the verify POST itself is exempt from
    # freshness — the code IS the fresh proof, and a stale
    # session must be able to answer the inline prompt.
    path = getattr(getattr(request, "url", None), "path", "")
    if request is not None and not path.endswith("/admin/totp/verify"):
        _require_admin_fresh(request, x_init_data,
                             user_id=user.telegram_id)
    return user


def moderator_user(user: models.User = Depends(current_user),
                   request: Request = None,
                   x_init_data: str = Header(default="")):
    """Phase 28 (M1, least privilege): moderators get the moderation
    subset only — reports, comment/post removal, bans. Points, verify
    grants, profile edits, member deletion, broadcasts, managed
    users and verification decisions stay ADMIN_IDS-only."""
    if user.telegram_id not in settings.ADMIN_IDS \
            and user.telegram_id not in settings.MODERATOR_IDS \
            and getattr(user, "role", "member") != "moderator":
        sec_log.warning("moderator route denied for user %s",
                        user.telegram_id)
        log_security_event(None, "admin_denied",
                           actor_id=user.telegram_id,
                           detail="Moderator route denied")
        raise HTTPException(403, "Moderators only")
    # Phase 312 (audit #4): an ADMIN using a moderator route gets
    # no TOTP bypass — the same gate as admin_user. Pure
    # moderators have no authenticator secret in this system, so
    # they keep freshness-only (documented Partially Implemented).
    if user.telegram_id in settings.ADMIN_IDS:
        _require_totp(user.telegram_id)
    if request is not None:
        _require_admin_fresh(request, x_init_data,
                             user_id=user.telegram_id)
    return user


# ---------------------------------------------------------------------------
# Phase 258: Services marketplace — book app/site testing, Play
# Store 14 testers, bug hunting, UI/UX feedback, or a promotion,
# from the sidebar. Payment is UPFRONT (owner decision Dec 7):
# Stars via a bot XTR invoice (Phase 133 rail — the app asks
# the bot, the member pays in the bot chat, a row is marked paid
# ONLY once the payment lands), or TON to Nexora's receiving
# wallet (the payer submits the tx hash; the server checks it
# against the public TON API and the admin can also attest it
# after checking TONScan). Amounts are FIXED per service — the
# client never sends an amount; the server prices from the
# catalog. The admin approves only when payment has landed, and
# rejects when it has not arrived. Requests live in the Admin
# Panel. Refund on reject: NOT decided by the owner — rejected
# requests simply stay rejected (open point, see PRD).
# ---------------------------------------------------------------------------

# Nexora's TON receiving wallet (owner-provided Dec 7 ~09:14).
# Receiving address only — no key or seed exists anywhere here.
NEXORA_TON_WALLET = "UQB9biwIr_ihR9sdiFO7RigtJToPumCAyoNTzZjrEfGofWOo"
TON_NANOS = 1_000_000_000

SERVICE_CATALOG = {
    "app_test": {"name": "App / site testing", "stars": 750,
                 "ton": 12, "usd": 10,
                 "blurb": "One tester checks your app or site and "
                          "reports problems with screenshots."},
    "play_testers": {"name": "Play Store 14 testers", "stars": 2300,
                     "ton": 37, "usd": 30,
                     "blurb": "14 testers opted in for 14 days, so "
                              "your app meets the Play Store closed-"
                              "testing rule (12 testers, 14 days)."},
    "bug_hunt": {"name": "Bug hunting", "stars": 1150,
                 "ton": 19, "usd": 15,
                 "blurb": "A tester hunts bugs in your app or site "
                          "and sends a report with repro steps."},
    "uiux": {"name": "UI/UX feedback", "stars": 1500,
             "ton": 25, "usd": 20,
             "blurb": "First-impression notes and usability "
                      "suggestions for your app or site."},
    "promotion": {"name": "Promotion", "stars": 0, "ton": 0,
                  "usd": 0,
                  "blurb": "A sponsored post in the Nexora feed. "
                           "Pick a tier below.",
                  "tiers": {
                      "standard": {"name": "Standard sponsored post",
                                   "stars": 30, "ton": 0.5, "usd": 0.40,
                                   "blurb": "One sponsored post, 24 hours "
                                            "in the feed."},
                      "pinned7": {"name": "Pinned 7-day featured",
                                  "stars": 304, "ton": 5, "usd": 3.95,
                                  "blurb": "Pinned at the top of the feed "
                                           "for 7 days."},
                  }},
}


def _service_price(service, tier=None):
    """Fixed price for a service (+tier) from the catalog — the
    client never sets an amount. None for an unknown service or
    a promotion without a tier."""
    item = SERVICE_CATALOG.get(service)
    if item is None:
        return None
    if service == "promotion":
        t = (item.get("tiers") or {}).get(tier or "")
        if t is None:
            return None
        return {"stars": t["stars"], "ton": t["ton"],
                "usd": t["usd"]}
    return {"stars": item["stars"], "ton": item["ton"],
            "usd": item["usd"]}


def _service_dict(r, user=None):
    try:
        details = json.loads(r.details or "{}")
    except (ValueError, TypeError):
        details = {}
    try:
        tester_ids = json.loads(r.tester_ids or "[]")
    except (ValueError, TypeError):
        tester_ids = []
    return {
        "id": r.id,
        "user_id": r.user_id,
        "first_name": user.first_name if user else None,
        "username": user.username if user else None,
        "service": r.service,
        "tier": r.tier,
        "details": details,
        "pay_method": r.pay_method,
        "amount_stars": r.amount_stars,
        "amount_ton": r.amount_ton,
        "status": r.status,
        "ton_tx_hash": r.ton_tx_hash,
        "ton_memo": _ton_memo(r.id),
        "ton_sender": getattr(r, "ton_sender", None),
        "ton_verified_by": r.ton_verified_by,
        "tester_pay": r.tester_pay,
        "tester_duration_days": r.tester_duration_days,
        "tester_count": r.tester_count,
        "tester_ids": tester_ids,
        "published_post_id": r.published_post_id,
        "created_at": r.created_at.isoformat()
            if r.created_at else None,
        "decided_at": r.decided_at.isoformat()
            if r.decided_at else None,
        "decided_by": r.decided_by,
    }


@app.get("/services")
def service_catalog(user: models.User = Depends(current_user)):
    return {"wallet": NEXORA_TON_WALLET,
            "services": SERVICE_CATALOG}


class ServiceRequestIn(BaseModel):
    service: str = ""
    tier: Optional[str] = None
    pay_method: str = ""
    details: Optional[dict] = None


@app.post("/services/request")
def create_service_request(body: ServiceRequestIn,
                           user: models.User = Depends(current_user),
                           db: Session = Depends(get_db)):
    _enforce_rate("service", str(user.telegram_id))
    service = (body.service or "").strip()
    tier = (body.tier or "").strip() or None
    price = _service_price(service, tier)
    if price is None:
        raise HTTPException(400, "Unknown service")
    if service == "promotion" and not tier:
        raise HTTPException(400, "Pick a promotion tier")
    pay_method = (body.pay_method or "").strip()
    if pay_method not in ("stars", "ton"):
        raise HTTPException(400, "Pick Stars or TON")
    details = body.details or {}
    if not isinstance(details, dict):
        raise HTTPException(400, "Details must be an object")
    if service == "promotion":
        if not (details.get("promo_text") or "").strip():
            raise HTTPException(400, "Write the post text first")
    else:
        if not (details.get("url") or "").strip():
            raise HTTPException(400, "Add the app or site link first")
    req = models.ServiceRequest(
        user_id=user.telegram_id, service=service, tier=tier,
        details=json.dumps(details, ensure_ascii=False)[:2000],
        pay_method=pay_method, amount_stars=price["stars"],
        amount_ton=price["ton"], status="awaiting_payment")
    db.add(req)
    db.commit()
    db.refresh(req)
    return _service_dict(req, user)


def _svc_payload(req_id, amount):
    """Phase 258: svc:<request_id>:<amount_stars>."""
    return f"svc:{req_id}:{amount}"


@app.post("/services/{req_id}/invoice")
async def service_invoice(req_id: int,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    _enforce_rate("service", str(user.telegram_id))
    req = db.get(models.ServiceRequest, req_id)
    if req is None or req.user_id != user.telegram_id:
        raise HTTPException(404, "Unknown service request")
    if req.pay_method != "stars":
        raise HTTPException(
            400, "This request pays in TON, not Stars")
    if req.status != "awaiting_payment":
        raise HTTPException(
            400, "This request is already paid or closed")
    if _bot_app is None:
        raise HTTPException(
            503, "Invoices are unavailable right now")
    item = SERVICE_CATALOG[req.service]
    name = item["name"]
    if req.service == "promotion":
        name = item["tiers"][req.tier]["name"]
    payload = _svc_payload(req.id, req.amount_stars)
    try:
        await _bot_app.bot.send_invoice(
            chat_id=user.telegram_id,
            title=f"Service: {name}",
            description=(f"Pay {req.amount_stars} Telegram Stars for "
                         f"{name} on Nexora Social."),
            payload=payload, currency="XTR",
            prices=[LabeledPrice("Service", req.amount_stars)])
    except Exception:
        raise HTTPException(
            503, "Could not send the invoice — try again")
    return {"invoice": True, "amount_stars": req.amount_stars,
            "bot_username": settings.BOT_USERNAME}


def _ton_hash_b64(tx_hash):
    """Normalize a TON tx hash to the base64 form toncenter
    returns: a 64-hex-char hash becomes base64; anything else
    passes through unchanged. None when it is not a hash."""
    h = (tx_hash or "").strip()
    if not h:
        return None
    if len(h) == 64:
        try:
            return base64.b64encode(bytes.fromhex(h)).decode()
        except ValueError:
            return None
    return h


def _ton_memo(req_id):
    """Phase 312: the payment comment that binds a TON transfer
    to exactly one service request."""
    return f"nexora-svc-{req_id}"


def _ton_hash_used(db, tx_hash, exclude_req_id):
    """Phase 312 (audit #1): one payment, one request — True when
    another service request already carries this tx hash (either
    hex or base64 spelling)."""
    h64 = _ton_hash_b64(tx_hash)
    if h64 is None:
        return False
    rows = db.query(models.ServiceRequest).filter(
        models.ServiceRequest.id != exclude_req_id,
        models.ServiceRequest.ton_tx_hash.isnot(None)).all()
    return any(_ton_hash_b64(r.ton_tx_hash) == h64 for r in rows)


async def _verify_ton_tx(tx_hash, expected_ton, req_id=None):
    """Read-only check against the public TON API: does a
    transaction with this hash exist, sent TO Nexora's wallet,
    for at least the expected amount, carrying this request's
    memo comment (Phase 312 sender/request binding)?
    Returns (verdict, sender): verdict True = verified,
    False = looked up and not found / not bound, None = the
    lookup itself failed (network) — the admin then checks
    TONScan by hand. Sender is the source address when seen."""
    h64 = _ton_hash_b64(tx_hash)
    if h64 is None:
        return False, None
    try:
        async with httpx.AsyncClient(timeout=10) as cl:
            r = await cl.get(
                "https://toncenter.com/api/v2/getTransactions",
                params={"address": NEXORA_TON_WALLET, "limit": 20})
            if r.status_code != 200:
                return None, None
            txs = r.json().get("result") or []
    except Exception:
        return None, None
    want = int(expected_ton * TON_NANOS)
    for tx in txs:
        tid = (tx.get("transaction_id") or {}).get("hash") or ""
        if tid != h64:
            continue
        msg = tx.get("in_msg") or {}
        if (msg.get("destination") or "") != NEXORA_TON_WALLET:
            continue
        sender = (msg.get("source") or "") or None
        # Phase 312: the transfer must carry this request's memo,
        # so somebody else's payment can never be claimed here.
        if req_id is not None and _ton_memo(req_id) not in (
                msg.get("message") or ""):
            return False, sender
        try:
            value = int(msg.get("value") or 0)
        except (TypeError, ValueError):
            continue
        return value >= want, sender
    return False, None


class ServiceTonTxIn(BaseModel):
    tx_hash: str = ""


@app.post("/services/{req_id}/ton-tx")
async def service_ton_tx(req_id: int, body: ServiceTonTxIn,
                         user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)):
    _enforce_rate("service", str(user.telegram_id))
    req = db.get(models.ServiceRequest, req_id)
    if req is None or req.user_id != user.telegram_id:
        raise HTTPException(404, "Unknown service request")
    if req.pay_method != "ton":
        raise HTTPException(
            400, "This request pays in Stars, not TON")
    if req.status not in ("awaiting_payment", "tx_unverified"):
        raise HTTPException(
            400, "This request is already paid or closed")
    tx_hash = (body.tx_hash or "").strip()
    if not tx_hash or len(tx_hash) > 256:
        raise HTTPException(
            400, "Paste the TON transaction hash first")
    # Phase 312 (audit #1): replay guard — a hash already used by
    # another request can never pay for this one.
    if _ton_hash_used(db, tx_hash, req.id):
        raise HTTPException(
            400, "This transaction was already used for another "
                 "request")
    req.ton_tx_hash = _ton_hash_b64(tx_hash) or tx_hash
    ok, sender = await _verify_ton_tx(tx_hash, req.amount_ton, req.id)
    if sender:
        req.ton_sender = sender[:128]
    if ok is True:
        req.status = "paid"
        req.ton_verified_by = "server"
        note = None
    elif ok is False:
        req.status = "tx_unverified"
        note = ("Transaction not found, or its comment does "
                f"not say {_ton_memo(req.id)} — check the hash "
                "and comment, or wait a minute and try again.")
    else:
        req.status = "tx_unverified"
        note = ("Could not check the transaction right now — the "
                "admin will check it by hand.")
    db.commit()
    db.refresh(req)
    out = _service_dict(req, user)
    if note:
        out["ton_note"] = note
    return out


@app.get("/me/services")
def my_services(user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    rows = db.query(models.ServiceRequest).filter_by(
        user_id=user.telegram_id).order_by(
        models.ServiceRequest.id.desc()).limit(50).all()
    return {"requests": [_service_dict(r, user) for r in rows]}


@app.get("/admin/services")
def admin_services(status: str = "",
                   admin: models.User = Depends(admin_user),
                   db: Session = Depends(get_db)):
    q = db.query(models.ServiceRequest).order_by(
        models.ServiceRequest.id.desc())
    if status:
        q = q.filter_by(status=status)
    rows = q.limit(100).all()
    out = []
    for r in rows:
        u = db.get(models.User, r.user_id)
        out.append(_service_dict(r, u))
    return {"requests": out}


@app.get("/admin/challenge/completions")
def admin_challenge_completions(week: str = "",
                                admin: models.User = Depends(admin_user),
                                db: Session = Depends(get_db)):
    """Phase 264: Admin Panel — Weekly Challenge completions, read-only.
    The tick is granted automatically on claim (Phase 259 machinery);
    this list only shows who completed, when, and what tick they won.
    No write endpoints: tracking only, the admin does nothing here."""
    cur = _challenge_week(admin)[0]
    keys = [r[0] for r in db.query(
        models.ChallengeCompletion.week_key).distinct().order_by(
        models.ChallengeCompletion.week_key.desc()).limit(13).all()]
    if cur not in keys:
        keys = [cur] + keys[:12]
    wk = week or cur
    rows = (db.query(models.ChallengeCompletion)
            .filter_by(week_key=wk)
            .order_by(models.ChallengeCompletion.rank).limit(100).all())
    out = []
    for r in rows:
        u = db.get(models.User, r.user_id)
        out.append({"rank": r.rank, "telegram_id": r.user_id,
                    "first_name": u.first_name if u else "",
                    "username": u.username if u else None,
                    "completed_at": r.completed_at.isoformat(),
                    "prize_months": r.prize_months,
                    "prize_until": (r.prize_until.isoformat()
                                    if r.prize_until else None)})
    return {"week": wk, "weeks": keys, "total": len(out),
            "completions": out}


class ServiceDecideIn(BaseModel):
    action: str = ""


@app.post("/admin/services/{req_id}/decide")
def decide_service(req_id: int, body: ServiceDecideIn,
                   admin: models.User = Depends(admin_user),
                   db: Session = Depends(get_db)):
    req = db.get(models.ServiceRequest, req_id)
    if req is None:
        raise HTTPException(404, "Unknown service request")
    action = (body.action or "").strip()
    if action not in ("approve", "reject"):
        raise HTTPException(400, "Action must be approve or reject")
    if req.status == "approved":
        raise HTTPException(400, "This request is already approved")
    if req.status == "rejected":
        raise HTTPException(400, "This request is already rejected")
    if action == "approve" and req.status != "paid":
        raise HTTPException(
            400, "Payment has not landed yet — approve only once "
                 "the Stars payment or TON transaction is confirmed")
    req.status = "approved" if action == "approve" else "rejected"
    req.decided_at = datetime.utcnow()
    req.decided_by = admin.telegram_id
    db.commit()
    db.refresh(req)
    u = db.get(models.User, req.user_id)
    item = SERVICE_CATALOG[req.service]
    name = item["name"]
    if req.service == "promotion":
        name = item["tiers"][req.tier]["name"]
    text = (f"Your {name} request was "
            f"{'approved' if action == 'approve' else 'rejected'}.")
    # In-app notification row (sync, like the Phase 231 pattern);
    # the Admin Panel list is the record of the decision.
    notify.record(db, req.user_id, "service", text=text)
    return _service_dict(req, u)


class ServiceTonVerifyIn(BaseModel):
    tx_hash: Optional[str] = None


@app.post("/admin/services/{req_id}/ton-verify")
def admin_ton_verify(req_id: int, body: ServiceTonVerifyIn,
                     admin: models.User = Depends(admin_user),
                     db: Session = Depends(get_db)):
    req = db.get(models.ServiceRequest, req_id)
    if req is None:
        raise HTTPException(404, "Unknown service request")
    if req.pay_method != "ton":
        raise HTTPException(
            400, "This request pays in Stars, not TON")
    if req.status not in ("awaiting_payment", "tx_unverified"):
        raise HTTPException(
            400, "This request is already paid or closed")
    h = (body.tx_hash or "").strip()
    if h:
        # Phase 312: even the admin path cannot reuse a hash that
        # already paid for another request.
        if _ton_hash_used(db, h, req.id):
            raise HTTPException(
                400, "This transaction was already used for "
                     "another request")
        req.ton_tx_hash = _ton_hash_b64(h) or h
    if not req.ton_tx_hash:
        raise HTTPException(400, "No transaction hash to verify")
    if _ton_hash_used(db, req.ton_tx_hash, req.id):
        raise HTTPException(
            400, "This transaction was already used for another "
                 "request")
    req.status = "paid"
    req.ton_verified_by = "admin"
    db.commit()
    db.refresh(req)
    u = db.get(models.User, req.user_id)
    return _service_dict(req, u)


class ServiceAssignIn(BaseModel):
    tester_ids: Optional[list] = None
    pay: str = ""
    duration_days: int = 0
    count: int = 0


@app.post("/admin/services/{req_id}/assign")
def assign_service_testers(req_id: int, body: ServiceAssignIn,
                           admin: models.User = Depends(admin_user),
                           db: Session = Depends(get_db)):
    req = db.get(models.ServiceRequest, req_id)
    if req is None:
        raise HTTPException(404, "Unknown service request")
    if req.service == "promotion":
        raise HTTPException(
            400, "Promotions have no testers to assign")
    if req.status != "approved":
        raise HTTPException(
            400, "Approve the request before assigning testers")
    ids = []
    for t in (body.tester_ids or [])[:50]:
        try:
            ids.append(int(t))
        except (TypeError, ValueError):
            continue
    req.tester_ids = json.dumps(ids)
    req.tester_pay = (body.pay or "").strip()[:64] or None
    req.tester_duration_days = body.duration_days or None
    req.tester_count = body.count or None
    db.commit()
    db.refresh(req)
    u = db.get(models.User, req.user_id)
    return _service_dict(req, u)


class ServicePublishIn(BaseModel):
    post_id: int = 0


@app.post("/admin/services/{req_id}/publish")
def publish_service_promo(req_id: int, body: ServicePublishIn,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    req = db.get(models.ServiceRequest, req_id)
    if req is None:
        raise HTTPException(404, "Unknown service request")
    if req.service != "promotion":
        raise HTTPException(
            400, "Only promotion requests are published")
    if req.status != "approved":
        raise HTTPException(
            400, "Approve the promotion before publishing it")
    post = db.get(models.Post, body.post_id or 0)
    if post is None or post.is_deleted:
        raise HTTPException(404, "Unknown post")
    req.published_post_id = post.id
    req.status = "published"
    db.commit()
    db.refresh(req)
    u = db.get(models.User, req.user_id)
    return _service_dict(req, u)


class TotpVerifyIn(BaseModel):
    code: str = Field(default="", max_length=16)


@app.get("/admin/totp/status")
def admin_totp_status(admin: models.User = Depends(admin_user_bootstrap)):
    """Phase 164 (H1): is authenticator verification configured,
    and is this admin verified for the session?"""
    configured = bool(getattr(settings, "ADMIN_TOTP_SECRET", ""))
    return {"configured": configured,
            "verified": _totp_verified(admin.telegram_id) if configured else True,
            "fresh": _totp_recent(admin.telegram_id) if configured else True}


@app.get("/admin/totp/setup")
def admin_totp_setup(request: Request,
                     x_init_data: str = Header(default=""),
                     admin: models.User = Depends(admin_user_bootstrap),
                     db: Session = Depends(get_db)):
    """Phase 164 (H1): enrollment — returns the otpauth URL for the
    env-stored secret so the owner can add it to his authenticator
    app. A secret-revealing GET, so it needs fresh initData even
    though it is a GET."""
    secret = getattr(settings, "ADMIN_TOTP_SECRET", "")
    if not secret:
        raise HTTPException(
            400, "Authenticator verification is not set up — set "
                 "ADMIN_TOTP_SECRET in Render first")
    _require_admin_fresh(request, x_init_data, force=True,
                         user_id=admin.telegram_id)
    import pyotp
    uri = pyotp.TOTP(secret).provisioning_uri(
        name="Nexora Admin", issuer_name="Nexora Social")
    # Phase 181 (audit H10): every fetch is audit-logged (who +
    # when) — the secret value itself is NEVER written to the log.
    # Phase 280 (audit L2): the response no longer returns the
    # secret — the otpauth_url is the whole enrolment path (the
    # client never called setup since Phase 166). Recovery after a
    # rotation is the same endpoint with fresh initData: setup and
    # verify both use admin_user_bootstrap, so no valid TOTP is
    # ever needed to re-enrol — the owner cannot lock himself out.
    _audit(db, admin, "totp_setup_fetch",
           detail="TOTP setup fetched (secret not logged)")
    db.commit()
    return {"otpauth_url": uri}


@app.post("/admin/totp/verify")
def admin_totp_verify(body: TotpVerifyIn,
                      admin: models.User = Depends(admin_user_bootstrap),
                      db: Session = Depends(get_db)):
    """Phase 164 (H1): check one TOTP code; success marks this admin
    verified for 12 hours (in-memory, per process)."""
    secret = getattr(settings, "ADMIN_TOTP_SECRET", "")
    if not secret:
        raise HTTPException(400, "Authenticator verification is not set up")
    import pyotp
    code = (body.code or "").strip().replace(" ", "")
    if not code.isdigit() or len(code) != 6:
        raise HTTPException(400, "Enter the 6-digit code")
    # Phase 181 (audit H10): 5 attempts per 15 min per admin —
    # the sliding window IS the lockout (it expires on its own,
    # so the owner can never be locked out permanently);
    # _enforce_rate logs the 429 as a security event.
    _enforce_rate("totp_verify", f"a{admin.telegram_id}")
    if not pyotp.TOTP(secret).verify(code, valid_window=1):
        sec_log.warning("totp verify failed for admin %s", admin.telegram_id)
        log_security_event(db, "auth_reject", actor_id=admin.telegram_id,
                           detail="TOTP code rejected")
        _audit(db, admin, "totp_verify_failed",
               detail="TOTP code rejected")
        db.commit()
        raise HTTPException(400, "Wrong code — try again")
    _totp_mark_verified(admin.telegram_id)
    _audit(db, admin, "totp_verified", detail="Admin TOTP verified")
    db.commit()
    return {"verified": True}


class BanIn(BaseModel):
    telegram_id: int
    banned: bool = True


@app.post("/admin/ban")
def admin_ban(body: BanIn, admin: models.User = Depends(moderator_user),
              db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if body.banned and (body.telegram_id == OFFICIAL_ID
                        or body.telegram_id in settings.ADMIN_IDS):
        raise HTTPException(400, "The official account and admins cannot be banned")
    if body.banned and body.telegram_id in settings.MODERATOR_IDS \
            and admin.telegram_id not in settings.ADMIN_IDS:
        raise HTTPException(403, "Only an admin can ban a moderator")
    target = db.get(models.User, body.telegram_id)
    if target is None:
        raise HTTPException(404, "User not found")
    target.is_banned = body.banned
    _audit(db, admin, "ban" if body.banned else "unban",
           target_id=target.telegram_id)
    db.commit()
    return {"telegram_id": target.telegram_id, "is_banned": target.is_banned}


@app.get("/admin/dashboard")
def admin_dashboard(admin: models.User = Depends(admin_user),
                    db: Session = Depends(get_db)):
    """Phase 19 owner dashboard: member totals, signups, who is active
    and when, time-in-app, countries/languages and ad impressions.
    The official account is excluded from member figures. Country is
    IP-approximated at sign-in (Telegram shares only the language);
    time and ads are counted from Phase 19 onward — no backfill."""
    now = datetime.utcnow()
    today = now.date()
    today_start = datetime(today.year, today.month, today.day)
    members = db.query(models.User).filter(
        models.User.telegram_id != OFFICIAL_ID)

    def day_series(model_col, rows_by_day, days=14):
        out = []
        for i in range(days - 1, -1, -1):
            d = (today - timedelta(days=i)).isoformat()
            out.append({"day": d, "count": rows_by_day.get(d, 0)})
        return out

    signup_rows = db.query(models.User).filter(
        models.User.telegram_id != OFFICIAL_ID,
        models.User.created_at >= today_start - timedelta(days=30)).all()
    signups_by_day = {}
    for u in signup_rows:
        if u.created_at:
            k = u.created_at.date().isoformat()
            signups_by_day[k] = signups_by_day.get(k, 0) + 1
    act_rows = db.query(models.UserActivity).filter(
        models.UserActivity.day >= (today - timedelta(days=30)).isoformat(),
        models.UserActivity.user_id != OFFICIAL_ID).all()
    active_by_day = {}
    for r in act_rows:
        active_by_day[r.day] = active_by_day.get(r.day, 0) + 1

    # Phase 224: posts-per-day series for the 7/30-day growth chart.
    post_rows = db.query(models.Post).filter(
        models.Post.is_deleted.is_(False),
        models.Post.created_at >= today_start - timedelta(days=30)).all()
    posts_by_day = {}
    for p in post_rows:
        if p.created_at:
            k = p.created_at.date().isoformat()
            posts_by_day[k] = posts_by_day.get(k, 0) + 1

    def grouped(col):
        rows = db.query(col, func.count()).filter(
            models.User.telegram_id != OFFICIAL_ID) \
            .group_by(col).order_by(func.count().desc()).limit(12).all()
        return [{"name": (name or "Unknown"), "count": n}
                for name, n in rows]

    today_key = today.isoformat()
    act_today = [r for r in act_rows if r.day == today_key]
    time_today = sum(r.seconds for r in act_today)
    top_time = []
    for r in sorted(act_today, key=lambda r: -r.seconds)[:5]:
        u = db.get(models.User, r.user_id)
        if u:
            top_time.append({"telegram_id": u.telegram_id,
                             "first_name": u.first_name,
                             "username": u.username,
                             "seconds": r.seconds,
                             "sessions": r.sessions})
    return {
        "total_members": members.count(),
        "managed_members": members.filter(
            models.User.is_managed.is_(True)).count(),
        "new_today": members.filter(
            models.User.created_at >= today_start).count(),
        "active_now": members.filter(
            models.User.last_seen_at >= now - timedelta(minutes=10)).count(),
        "active_last_hour": members.filter(
            models.User.last_seen_at >= now - timedelta(minutes=60)).count(),
        "active_today": members.filter(
            models.User.last_seen_at >= today_start).count(),
        "posts": db.query(models.Post).filter_by(is_deleted=False).count(),
        "ads_today": db.query(models.AdEvent).filter(
            models.AdEvent.created_at >= today_start).count(),
        "ads_total": db.query(models.AdEvent).count(),
        "time_today_seconds": time_today,
        "avg_time_today_seconds":
            time_today // len(act_today) if act_today else 0,
        "countries": grouped(models.User.country),
        "languages": grouped(models.User.language_code),
        "signups_14d": day_series(None, signups_by_day),
        "active_14d": day_series(None, active_by_day),
        # Phase 224: 30-day series for the growth chart (the
        # 7-day view is the last 7 entries of these, client-side).
        "signups_30d": day_series(None, signups_by_day, 30),
        "active_30d": day_series(None, active_by_day, 30),
        "posts_30d": day_series(None, posts_by_day, 30),
        "top_time_today": top_time,
    }


def _ad_rate(db: Session) -> float:
    """The owner-set earnings rate (BDT per 1000 ad impressions),
    0 until the owner sets it in the Earning Panel."""
    row = db.get(models.AppSetting, "ad_rate_per_1000")
    try:
        return float(row.value) if row and row.value else 0.0
    except (TypeError, ValueError):
        return 0.0


@app.get("/admin/earnings")
def admin_earnings(admin: models.User = Depends(admin_user),
                   db: Session = Depends(get_db)):
    """Phase 44 — the Earning Panel (owner's spec): today's and
    this month's ad impressions, member points (top balances and
    today's top earners). The impression and points figures are
    REAL platform data. The money figures are ESTIMATES —
    impressions × the owner-set rate — because the actual ad
    revenue lives only in the owner's AdsGram partner panel; this
    app never sees it."""
    now = datetime.utcnow()
    today = now.date()
    today_start = datetime(today.year, today.month, today.day)
    month_start = datetime(today.year, today.month, 1)
    rate = _ad_rate(db)
    ads_q = db.query(models.AdEvent)
    ads_today = ads_q.filter(models.AdEvent.created_at >= today_start).count()
    ads_month = ads_q.filter(models.AdEvent.created_at >= month_start).count()
    ads_total = ads_q.count()
    recent = ads_q.filter(
        models.AdEvent.created_at >= today_start - timedelta(days=13)).all()
    by_day = {}
    for r in recent:
        k = r.created_at.date().isoformat()
        by_day[k] = by_day.get(k, 0) + 1
    daily = [{"day": (today - timedelta(days=i)).isoformat(),
              "ads": by_day.get((today - timedelta(days=i)).isoformat(), 0)}
             for i in range(13, -1, -1)]
    top_points = [{
        "telegram_id": u.telegram_id, "first_name": u.first_name,
        "username": u.username, "points": u.points_balance,
    } for u in db.query(models.User).filter(
        models.User.telegram_id != OFFICIAL_ID)
        .order_by(models.User.points_balance.desc()).limit(10).all()]
    earn_rows = db.query(
        models.PointsLedger.user_id,
        func.coalesce(func.sum(models.PointsLedger.amount), 0)) \
        .filter(models.PointsLedger.amount > 0,
                models.PointsLedger.created_at >= today_start) \
        .group_by(models.PointsLedger.user_id) \
        .order_by(func.sum(models.PointsLedger.amount).desc()) \
        .limit(10).all()
    names = {u.telegram_id: u for u in db.query(models.User).filter(
        models.User.telegram_id.in_([uid for uid, _ in earn_rows])).all()} \
        if earn_rows else {}
    top_earners = [{
        "telegram_id": uid,
        "first_name": names[uid].first_name if uid in names else "Member",
        "username": names[uid].username if uid in names else None,
        "earned": int(total),
    } for uid, total in earn_rows]
    return {
        "ads_today": ads_today, "ads_month": ads_month,
        "ads_total": ads_total,
        "rate_per_1000": rate, "rate_per_ad": rate / 1000.0,
        "est_today": round(ads_today * rate / 1000.0, 2),
        "est_month": round(ads_month * rate / 1000.0, 2),
        "daily_14d": daily,
        "top_points": top_points,
        "top_earners_today": top_earners,
    }


class RateIn(BaseModel):
    rate_per_1000: float = Field(ge=0, le=1000000)


@app.post("/admin/earnings/rate")
def set_earnings_rate(body: RateIn,
                      admin: models.User = Depends(admin_user),
                      db: Session = Depends(get_db)):
    """Save the owner-set rate the Earning Panel estimates with."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    row = db.get(models.AppSetting, "ad_rate_per_1000")
    if row is None:
        row = models.AppSetting(key="ad_rate_per_1000")
        db.add(row)
    row.value = str(body.rate_per_1000)
    _audit(db, admin, "earnings_rate",
           detail=f"rate_per_1000={body.rate_per_1000}")
    db.commit()
    return {"rate_per_1000": body.rate_per_1000}


@app.get("/admin/stats")
def admin_stats(admin: models.User = Depends(admin_user),
                db: Session = Depends(get_db)):
    return {
        "users": db.query(models.User).count(),
        "posts": db.query(models.Post).filter_by(is_deleted=False).count(),
        "comments": db.query(models.Comment).count(),
        "open_reports": db.query(models.Report).filter_by(status="open").count(),
        "banned_users": db.query(models.User).filter_by(is_banned=True).count(),
        "total_points": db.query(models.User).with_entities(
            func.coalesce(func.sum(models.User.points_balance), 0)).scalar(),
        # Phase 119 (Control Panel Overview): designs + pending
        # blue-tick applications, so the panel nav shows live counts.
        "designs": db.query(models.Design).count(),
        "pending_verifications": db.query(models.VerificationRequest)
            .filter_by(status="pending").count(),
        # Phase 127: pending payout requests, for the nav badge.
        "pending_payouts": db.query(models.PayoutRequest)
            .filter_by(status="pending").count(),
        # Phase 258: service requests awaiting an admin decision
        # (payment landed, or a TON tx the server could not verify).
        "pending_services": db.query(models.ServiceRequest)
            .filter(models.ServiceRequest.status.in_(
                ["paid", "tx_unverified"])).count(),
        # Phase 265: hero dial "active now" + DB meter live on the
        # always-visible panel chrome, so the single /admin/stats
        # call on panel open feeds them (dashboard/health load
        # lazily on first expand of their sections now).
        "active_now": db.query(models.User).filter(
            models.User.last_seen_at >= datetime.utcnow()
            - timedelta(minutes=10)).count(),
        "db_size_bytes": _health_db_size_bytes(),
    }


@app.get("/admin/overview")
def admin_overview(admin: models.User = Depends(admin_user),
                   db: Session = Depends(get_db)):
    """Phase 224: one call for the Admin Panel's new summary
    widgets — this week's Top posts & Top members, the pending
    scheduled-posts list, and the Top-designs summary (reusing
    Phase 223's distinct-member counts). Read-only, admin-only,
    same gating as the neighbouring admin GETs. "This week"
    means the last 7 days: posts created in that window ranked
    by likes + comments; members ranked by points earned in
    that window (positive ledger rows)."""
    now = datetime.utcnow()
    week_ago = now - timedelta(days=7)

    def _snip(text, n=80):
        t = (text or "").strip()
        return t if len(t) <= n else t[:n - 1] + "…"

    # --- this week's top posts: engagement (likes + comments) ---
    top_posts = []
    for p in db.query(models.Post).filter(
            models.Post.is_deleted.is_(False),
            models.Post.created_at >= week_ago) \
            .order_by((models.Post.like_count
                       + models.Post.comment_count).desc(),
                      models.Post.id.desc()).limit(5).all():
        u = db.get(models.User, p.user_id)
        top_posts.append({
            "id": p.id,
            "first_name": u.first_name if u else "Member",
            "username": u.username if u else None,
            "caption": _snip(p.caption),
            "like_count": p.like_count or 0,
            "comment_count": p.comment_count or 0,
            "created_at": p.created_at.isoformat()
                        if p.created_at else None,
        })

    # --- this week's top members: points earned in the window ---
    earn_rows = db.query(
        models.PointsLedger.user_id,
        func.coalesce(func.sum(models.PointsLedger.amount), 0)) \
        .filter(models.PointsLedger.amount > 0,
                models.PointsLedger.created_at >= week_ago) \
        .group_by(models.PointsLedger.user_id) \
        .order_by(func.sum(models.PointsLedger.amount).desc()) \
        .limit(5).all()
    earn_names = {u.telegram_id: u for u in db.query(models.User).filter(
        models.User.telegram_id.in_([uid for uid, _ in earn_rows])).all()} \
        if earn_rows else {}
    top_members = [{
        "telegram_id": uid,
        "first_name": earn_names[uid].first_name if uid in earn_names
                      else "Member",
        "username": earn_names[uid].username if uid in earn_names else None,
        "earned": int(total),
        "is_verified": _verified(earn_names[uid])
                       if uid in earn_names else False,
    } for uid, total in earn_rows]

    # --- pending scheduled posts, soonest first ---
    sched_rows = db.query(models.ScheduledPost).filter_by(
        status="pending").order_by(
        models.ScheduledPost.scheduled_at.asc()).limit(10).all()
    sched_names = {u.telegram_id: u for u in db.query(models.User).filter(
        models.User.telegram_id.in_(
            [r.user_id for r in sched_rows])).all()} if sched_rows else {}
    scheduled = [{
        "id": r.id,
        "first_name": sched_names[r.user_id].first_name
                      if r.user_id in sched_names else "Member",
        "username": sched_names[r.user_id].username
                    if r.user_id in sched_names else None,
        "text": _snip(r.text),
        "media_type": r.media_type,
        "scheduled_at": r.scheduled_at.isoformat()
                        if r.scheduled_at else None,
        "status": r.status,
    } for r in sched_rows]

    # --- top designs: distinct-member counts (Phase 223 tables) ---
    def _top_designs(model, key):
        rows = db.query(model.design_id, func.count()) \
            .group_by(model.design_id) \
            .order_by(func.count().desc(), model.design_id.desc()) \
            .limit(5).all()
        ds = {d.id: d for d in db.query(models.Design).filter(
            models.Design.id.in_([did for did, _ in rows])).all()} \
            if rows else {}
        return [{"id": did, "prompt": _snip(ds[did].prompt, 50)
                 if did in ds else "", key: int(n)}
                for did, n in rows]

    return {
        "top_posts": top_posts,
        "top_members": top_members,
        "scheduled": scheduled,
        "designs": {
            "top_views": _top_designs(models.DesignView, "views"),
            "top_copies": _top_designs(models.DesignPromptCopy,
                                       "prompt_copies"),
            "top_downloads": _top_designs(models.DesignDownload,
                                          "downloads"),
        },
    }


# Phase 129: Members browse — the Members section was search-only.
# Without `q` the endpoint now browses: sort (points|followers|
# joined|name), order (desc|asc), filter (all|verified|banned),
# limit (default 20, max 100) + offset paging, with `total` and
# `next_offset`. Search mode (q present) is byte-identical to
# before: same dicts, no total/next_offset. Points sort uses
# lifetime points (sum of positive ledger rows — the same figure
# the admin detail and monetization gate use), not the balance.
_BROWSE_SORTS = ("points", "followers", "joined", "name")
_BROWSE_FILTERS = ("all", "verified", "banned")


@app.get("/admin/users")
def admin_users(q: str = "", limit: Optional[int] = None, managed: int = 0,
                sort: str = "points", order: str = "desc",
                filter: str = "all", offset: int = 0,
                admin: models.User = Depends(admin_user),
                db: Session = Depends(get_db)):
    def _user_dict(u):
        return {
            "telegram_id": u.telegram_id, "first_name": u.first_name,
            "username": u.username, "is_banned": bool(u.is_banned),
            "is_verified": _verified(u), "points": u.points_balance,
            "is_managed": bool(u.is_managed),
            "country": u.country, "language_code": u.language_code,
            "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }

    query = db.query(models.User)
    if managed:
        query = query.filter(models.User.is_managed.is_(True))
    if q:
        like = _like_pattern(q)
        query = query.filter(or_(
            models.User.first_name.ilike(like, escape="\\"),
            models.User.username.ilike(like, escape="\\"),
            models.User.telegram_id == (int(q) if q.isdigit() else -1)))
        rows = query.order_by(models.User.telegram_id.desc()) \
            .limit(max(1, min(limit if limit is not None else 50, 100))).all()
        return {"users": [_user_dict(u) for u in rows]}

    if sort not in _BROWSE_SORTS:
        raise HTTPException(400, "Unknown sort")
    if order not in ("desc", "asc"):
        raise HTTPException(400, "Unknown order")
    if filter not in _BROWSE_FILTERS:
        raise HTTPException(400, "Unknown filter")
    limit = max(1, min(limit if limit is not None else 20, 100))
    offset = max(0, offset)
    lifetime_sq = db.query(
        models.PointsLedger.user_id.label("uid"),
        func.coalesce(func.sum(models.PointsLedger.amount), 0).label("pts")) \
        .filter(models.PointsLedger.amount > 0) \
        .group_by(models.PointsLedger.user_id).subquery()
    followers_sq = db.query(
        models.Follow.following_id.label("uid"),
        func.count().label("cnt")) \
        .group_by(models.Follow.following_id).subquery()
    lp = func.coalesce(lifetime_sq.c.pts, 0)
    fc = func.coalesce(followers_sq.c.cnt, 0)
    bquery = db.query(models.User, lp.label("lifetime_points"),
                      fc.label("followers")) \
        .outerjoin(lifetime_sq,
                   lifetime_sq.c.uid == models.User.telegram_id) \
        .outerjoin(followers_sq,
                   followers_sq.c.uid == models.User.telegram_id)
    if managed:
        bquery = bquery.filter(models.User.is_managed.is_(True))
    if filter == "verified":
        bquery = bquery.filter(models.User.is_verified.is_(True)).filter(
            or_(models.User.verified_until.is_(None),
                models.User.verified_until > datetime.utcnow()))
    elif filter == "banned":
        bquery = bquery.filter(models.User.is_banned.is_(True))
    total = bquery.count()
    if sort == "points":
        key = lp
    elif sort == "followers":
        key = fc
    elif sort == "joined":
        key = models.User.created_at
    else:
        key = func.lower(models.User.first_name)
    if sort == "name":
        cols = [key, func.lower(models.User.username)]
    else:
        cols = [key, models.User.telegram_id]
    cols = [c.desc() if order == "desc" else c.asc() for c in cols]
    rows = bquery.order_by(*cols).offset(offset).limit(limit).all()
    users = []
    for u, lifetime, nfollowers in rows:
        d = _user_dict(u)
        d["lifetime_points"] = int(lifetime or 0)
        d["followers"] = int(nfollowers or 0)
        users.append(d)
    nxt = offset + len(users) if offset + len(users) < total else None
    return {"users": users, "total": total, "next_offset": nxt}


# Phase 253: this literal route MUST stay above
# /admin/users/{telegram_id} — FastAPI matches routes in
# registration order, and "search" would otherwise be parsed
# as a telegram_id (422).
@app.get("/admin/users/search")
def admin_users_search(q: str = "", admin: models.User = Depends(admin_user),
                       db: Session = Depends(get_db)):
    """Control Panel -> Verify by Username (Phase 253): search by
    @username (exact, case-insensitive — first when present) or by
    display name (partial, case-insensitive substring on first_name).
    Returns up to 10 member cards in the by-username shape; an empty
    list when nothing matches. The old exact lookup stays untouched."""
    name = _normalize_username(q)
    if not name:
        raise HTTPException(400, "Type a name or @username first")
    users = []
    exact = db.query(models.User).filter(
        func.lower(models.User.username) == name).first()
    if exact is not None:
        users.append(exact)
    seen = {u.telegram_id for u in users}
    hits = db.query(models.User).filter(
        func.lower(models.User.first_name).contains(name)).order_by(
        models.User.first_name, models.User.telegram_id).limit(10).all()
    for h in hits:
        if h.telegram_id not in seen:
            users.append(h)
            seen.add(h.telegram_id)
    return {"users": [_vbu_card(db, u) for u in users[:10]]}


@app.get("/admin/users/{telegram_id}")
def admin_user_detail(telegram_id: int,
                      admin: models.User = Depends(admin_user),
                      db: Session = Depends(get_db)):
    """Phase 19: everything the owner asked to see about one member —
    joined/last seen, country, language, posts, points, ads watched
    and total time spent in the app."""
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "User not found")
    today = datetime.utcnow().date().isoformat()
    act = db.query(models.UserActivity).filter_by(
        user_id=telegram_id).all()
    act_today = next((r for r in act if r.day == today), None)
    earned = db.query(models.PointsLedger).with_entities(
        func.coalesce(func.sum(models.PointsLedger.amount), 0)).filter(
        models.PointsLedger.user_id == telegram_id,
        models.PointsLedger.amount > 0).scalar()
    return {
        "telegram_id": u.telegram_id, "first_name": u.first_name,
        "username": u.username, "bio": u.bio,
        "photo_file_id": u.photo_file_id,
        "is_banned": bool(u.is_banned), "is_verified": _verified(u),
        "is_managed": bool(u.is_managed),
        "country": u.country, "language_code": u.language_code,
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
        "referrer_id": u.referrer_id,
        "points": u.points_balance, "points_earned_total": int(earned),
        "posts": db.query(models.Post).filter_by(
            user_id=telegram_id, is_deleted=False).filter(models.Post.type != "repost").count(),
        "comments": db.query(models.Comment).filter_by(
            user_id=telegram_id).count(),
        "followers": db.query(models.Follow).filter_by(
            following_id=telegram_id).count(),
        "following": db.query(models.Follow).filter_by(
            follower_id=telegram_id).count(),
        "ads_watched": db.query(models.AdEvent).filter_by(
            user_id=telegram_id).count(),
        "seconds_total": sum(r.seconds for r in act),
        "seconds_today": act_today.seconds if act_today else 0,
        "sessions_today": act_today.sessions if act_today else 0,
        "active_days": len(act),
    }



# Phase 375: Admin Sidebar Builder (safe no-code). Items live
# in app_settings; validation is strict — name/icon/page/link
# allowlists only, never arbitrary code or HTML.
_SB375_PAGES = {"feed","videos","trending","designs","games",
  "nearby","blood","skills","habits","services","challenge90",
  "messages","notifications","tasks","leaderboard","saved",
  "shared","profile","settings","qr","search","assistant"}
_SB375_ICONS = {"home","play","trending-up","palette","gamepad",
  "pin","check","tag","calendar","message-circle","bell","star",
  "trophy","bookmark","download","user","settings","grid",
  "shield","megaphone","search","heart","users","link","folder",
  "image","film","camera","coins","info","help-circle","clock",
  "book-open","grad-cap","package","bulb","flag"}
def _sb375_items(db):
    row = db.get(models.AppSetting, "sidebar_items375")
    if not row or not row.value:
        return []
    try:
        items = json.loads(row.value)
        return items if isinstance(items, list) else []
    except Exception:
        return []
def _sb375_clean(raw):
    if not isinstance(raw, list) or len(raw) > 30:
        raise HTTPException(400, "At most 30 sidebar items")
    out = []
    for it in raw:
        if not isinstance(it, dict):
            raise HTTPException(400, "Bad sidebar item")
        name = str(it.get("name") or "").strip()[:40]
        group = str(it.get("group") or "").strip()[:40]
        icon = str(it.get("icon") or "star").strip()
        kind = str(it.get("kind") or "page").strip()
        target = str(it.get("target") or "").strip()[:300]
        if not name or any(c in name + group for c in '<>"\''):
            raise HTTPException(400, "Item name is required (no HTML)")
        if icon not in _SB375_ICONS:
            raise HTTPException(400, "Pick an icon from the list")
        if kind == "page":
            if target not in _SB375_PAGES:
                raise HTTPException(400, "Pick a page from the list")
        elif kind == "link":
            if not target.startswith("https://") or " " in target \
               or any(c in target for c in '<>"\''):
                raise HTTPException(400, "Link must be a safe https:// address")
        else:
            raise HTTPException(400, "Kind must be page or link")
        try:
            order = int(it.get("order") or 0)
        except Exception:
            order = 0
        out.append({"name": name, "group": group, "icon": icon,
                    "kind": kind, "target": target,
                    "order": max(-999, min(999, order)),
                    "enabled": bool(it.get("enabled", True))})
    out.sort(key=lambda x: x["order"])
    return out
@app.get("/sidebar-items")
def sidebar_items375(user=Depends(current_user),
                     db=Depends(get_db)):
    from app.cache394 import cache_get, cache_set
    hit = cache_get("nx394:sidebar-items")
    if hit is not None:
        return hit
    out = {"items": [i for i in _sb375_items(db) if i.get("enabled")]}
    cache_set("nx394:sidebar-items", out, ttl=120)
    return out
@app.get("/admin/sidebar-items")
def admin_sidebar_items375(admin=Depends(admin_user),
                           db=Depends(get_db)):
    return {"items": _sb375_items(db),
            "pages": sorted(_SB375_PAGES),
            "icons": sorted(_SB375_ICONS)}
@app.post("/admin/sidebar-items")
def admin_sidebar_save375(payload: dict = Body(...),
                          admin=Depends(admin_user),
                          db=Depends(get_db)):
    items = _sb375_clean(payload.get("items"))
    row = db.get(models.AppSetting, "sidebar_items375")
    if row is None:
        row = models.AppSetting(key="sidebar_items375")
        db.add(row)
    row.value = json.dumps(items)
    _audit(db, admin, "sidebar_builder375",
           detail=f"{len(items)} items")
    db.commit()
    from app.cache394 import cache_del
    cache_del("nx394:sidebar-items")
    return {"ok": True, "items": items}


# Phase 402: safe admin code upload inside the bot. Staged only —
# validated, hashed, audit-logged, downloadable; NEVER executed or
# deployed automatically (deploy stays GitHub -> Render, so a bad
# upload cannot break or take over the live bot). Admin+TOTP+fresh
# via admin_user. Previous uploads are the backup/rollback copies.
_CODE402_EXT={".py",".js",".css",".html",".json",".md",".txt",".zip"}
_CODE402_BAD=("..",".env","id_rsa","credentials","secret",".pem",".key")
def _code402_validate(name,data):
    import ast as _ast, io as _io, zipfile as _zip
    low=name.lower()
    if any(b in low for b in _CODE402_BAD): raise HTTPException(400,"secret-looking filename refused")
    ext="."+low.rsplit(".",1)[-1] if "." in low else ""
    if ext not in _CODE402_EXT: raise HTTPException(400,"allowed: py js css html json md txt zip")
    if len(data)>2*1024*1024: raise HTTPException(400,"max 2 MB")
    notes=[]
    if ext==".zip":
        try: z=_zip.ZipFile(_io.BytesIO(data))
        except Exception: raise HTTPException(400,"bad zip")
        names=z.namelist()
        if len(names)>500: raise HTTPException(400,"too many files")
        for n in names:
            nl=n.lower()
            if n.startswith("/") or ".." in n.split("/") or any(b in nl for b in _CODE402_BAD):
                raise HTTPException(400,f"unsafe zip entry {n}")
            if nl.endswith(".py"):
                try: _ast.parse(z.read(n).decode("utf-8","replace"))
                except SyntaxError as e: raise HTTPException(400,f"python syntax {n}:{e.lineno}")
        notes.append(f"{len(names)} files, paths safe, python syntax ok")
    elif ext==".py":
        try: _ast.parse(data.decode("utf-8"))
        except Exception as e: raise HTTPException(400,f"python syntax error {e}")
        notes.append("python syntax ok")
    elif ext==".json":
        try: json.loads(data.decode("utf-8"))
        except Exception: raise HTTPException(400,"bad json")
        notes.append("json ok")
    else:
        try: data.decode("utf-8")
        except Exception: raise HTTPException(400,"not utf-8 text")
        notes.append("utf-8 text ok")
    return "; ".join(notes)
@app.post("/admin/code-upload")
async def admin_code_upload402(file: UploadFile = File(...),
    admin: models.User = Depends(admin_user), db: Session = Depends(get_db)):
    import base64 as _b64, hashlib as _hl
    data=await file.read()
    name=(file.filename or "code.txt")[:200]
    report=_code402_validate(name,data)
    row=models.CodeUpload402(filename=name,size=len(data),
        sha256=_hl.sha256(data).hexdigest(),report=report,
        content_b64=_b64.b64encode(data).decode(),status="staged",
        uploaded_by=admin.telegram_id)
    db.add(row);db.flush()
    _audit(db,admin,"code_upload402",detail=f"{name} {len(data)}B staged")
    db.commit()
    return {"id":row.id,"filename":name,"size":len(data),
      "sha256":row.sha256,"report":report,"status":"staged",
      "note":"Staged only — not executed/deployed. Deploy via GitHub."}
@app.get("/admin/code-upload")
def admin_code_list402(admin: models.User = Depends(admin_user),
    db: Session = Depends(get_db)):
    rows=db.query(models.CodeUpload402).order_by(
        models.CodeUpload402.id.desc()).limit(20).all()
    return {"uploads":[{"id":r.id,"filename":r.filename,"size":r.size,
      "sha256":r.sha256,"report":r.report,"status":r.status,
      "created_at":r.created_at.isoformat() if r.created_at else None}
      for r in rows]}
@app.get("/admin/code-upload/{uid}")
def admin_code_download402(uid: int, admin: models.User = Depends(admin_user),
    db: Session = Depends(get_db)):
    import base64 as _b64
    from fastapi.responses import Response as _Resp
    r=db.get(models.CodeUpload402,uid)
    if r is None: raise HTTPException(404,"not found")
    _audit(db,admin,"code_download402",detail=r.filename);db.commit()
    return _Resp(content=_b64.b64decode(r.content_b64),
        media_type="application/octet-stream",
        headers={"Content-Disposition":f'attachment; filename="{r.filename}"'})
@app.delete("/admin/code-upload/{uid}")
def admin_code_delete402(uid: int, admin: models.User = Depends(admin_user),
    db: Session = Depends(get_db)):
    r=db.get(models.CodeUpload402,uid)
    if r is None: raise HTTPException(404,"not found")
    _audit(db,admin,"code_delete402",detail=r.filename)
    db.delete(r);db.commit();return {"ok":True}

# Phase 376: Facebook data import — accepts the Facebook
# download exactly as-is (ZIP, JSON or HTML export, nested
# folders, no conversion/rename by the user). Preview first,
# choose categories, consent required, dedupe, limits.
# Friends' names are preview-only: never auto-created or
# contacted.
def _fb376_fix(t):
    # Facebook JSON mojibake: latin-1 bytes of UTF-8 text.
    try:
        return t.encode("latin-1").decode("utf-8")
    except Exception:
        return t
def _fb376_entries(name, data):
    import io, zipfile
    low = (name or "").lower()
    if low.endswith(".zip") or data[:2] == b"PK":
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except Exception:
            raise HTTPException(400, "That ZIP could not be opened")
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > 5000:
            raise HTTPException(400, "Export has too many files (max 5000)")
        if sum(i.file_size for i in infos) > 200 * 1024 * 1024:
            raise HTTPException(400, "Export is too large uncompressed (max 200 MB)")
        out = []
        for i in infos:
            # nested folders kept; path traversal impossible
            # because everything stays in memory.
            out.append((i.filename, z.read(i)))
        return out
    if low.endswith((".json", ".html", ".htm")):
        return [(name, data)]
    raise HTTPException(400,
        "Upload your Facebook download as-is: the ZIP, or a JSON/HTML file from it")
def _fb376_parse(name, data):
    if len(data) > 50 * 1024 * 1024:
        raise HTTPException(400, "File too large (max 50 MB)")
    entries = _fb376_entries(name, data)
    profile, posts, friends, photos = {}, [], [], []
    seen_post = set()
    for path, raw in entries:
        base = path.rsplit("/", 1)[-1].lower()
        low = path.lower()
        if base.endswith((".jpg", ".jpeg", ".png", ".webp")):
            if len(photos) < 500:
                photos.append((path, raw))
            continue
        if base.endswith(".json"):
            try:
                doc = json.loads(raw.decode("utf-8", "ignore"))
            except Exception:
                continue
            if "profile" in low and isinstance(doc, dict):
                prof = doc.get("profile_v2") or doc.get("profile") or doc
                if isinstance(prof, dict):
                    nm = prof.get("name") or {}
                    if isinstance(nm, dict):
                        profile["name"] = _fb376_fix(
                            str(nm.get("full_name") or ""))
                    elif nm:
                        profile["name"] = _fb376_fix(str(nm))
                    for k_src, k_dst in (("bio", "bio"),
                                         ("current_city", "location"),
                                         ("hometown", "location")):
                        v = prof.get(k_src)
                        if isinstance(v, dict):
                            v = v.get("name") or ""
                        if v and k_dst not in profile:
                            profile[k_dst] = _fb376_fix(str(v))[:300]
            if ("your_posts" in base or "posts" in low) \
               and isinstance(doc, list):
                for item in doc:
                    if not isinstance(item, dict):
                        continue
                    text = ""
                    for d in item.get("data") or []:
                        if isinstance(d, dict) and d.get("post"):
                            text = _fb376_fix(str(d["post"]))
                    if not text and item.get("title"):
                        text = _fb376_fix(str(item["title"]))
                    text = text.strip()[:2000]
                    if text and text not in seen_post:
                        seen_post.add(text)
                        posts.append({"text": text,
                                      "timestamp": item.get("timestamp")})
            if "friends" in low and isinstance(doc, dict):
                for fr in doc.get("friends_v2") or doc.get("friends") or []:
                    if isinstance(fr, dict) and fr.get("name"):
                        friends.append(_fb376_fix(str(fr["name"])))
            if "friends" in low and isinstance(doc, list):
                for fr in doc:
                    if isinstance(fr, dict) and fr.get("name"):
                        friends.append(_fb376_fix(str(fr["name"])))
        elif base.endswith((".html", ".htm")):
            txt = raw.decode("utf-8", "ignore")
            plain = html.unescape(re.sub(r"<[^>]+>", "\n", txt))
            lines = [l.strip() for l in plain.splitlines()
                     if len(l.strip()) > 2]
            if "profile" in low and lines and "name" not in profile:
                profile["name"] = lines[0][:80]
            if "posts" in low or "your_posts" in base:
                for l in lines:
                    if len(l) > 20 and l not in seen_post \
                       and "facebook" not in l.lower()[:12]:
                        seen_post.add(l)
                        posts.append({"text": l[:2000],
                                      "timestamp": None})
            if "friends" in low:
                for l in lines:
                    if 2 < len(l) < 60 and l not in friends:
                        friends.append(l)
    return {"profile": profile, "posts": posts[:500],
            "friends": friends[:1000], "photos": photos}
@app.post("/me/facebook-import/preview")
async def fb_import_preview376(file: UploadFile = File(...),
                               user=Depends(current_user)):
    data = await file.read()
    parsed = _fb376_parse(file.filename or "", data)
    return {"profile": parsed["profile"],
            "posts_found": len(parsed["posts"]),
            "posts_sample": [p["text"][:160]
                             for p in parsed["posts"][:5]],
            "photos_found": len(parsed["photos"]),
            "friends_found": len(parsed["friends"]),
            "friends_sample": parsed["friends"][:20],
            "note": "Friends are preview only — nobody is "
                    "created or contacted."}
@app.post("/me/facebook-import")
async def fb_import376(file: UploadFile = File(...),
                       categories: str = Form("posts"),
                       consent: str = Form(""),
                       user=Depends(current_user),
                       db=Depends(get_db)):
    if consent != "yes":
        raise HTTPException(400,
            "Tick the consent box to import your own Facebook data")
    cats = {c.strip() for c in categories.split(",") if c.strip()}
    data = await file.read()
    parsed = _fb376_parse(file.filename or "", data)
    result = {"profile_updated": [], "posts_imported": 0,
              "posts_skipped_duplicate": 0, "photos_imported": 0,
              "photos_skipped": 0,
              "friends_preview_only": len(parsed["friends"])}
    if "profile" in cats:
        prof = parsed["profile"]
        if prof.get("bio") and not (user.bio or "").strip():
            user.bio = prof["bio"][:500]
            result["profile_updated"].append("bio")
        if prof.get("location") and not user.location:
            user.location = prof["location"][:128]
            result["profile_updated"].append("location")
    if "posts" in cats:
        existing = {c for (c,) in db.query(models.Post.caption)
                    .filter(models.Post.user_id == user.telegram_id)
                    .all()}
        for p in parsed["posts"][:200]:
            if p["text"] in existing:
                result["posts_skipped_duplicate"] += 1
                continue
            db.add(models.Post(user_id=user.telegram_id,
                               type="text", caption=p["text"],
                               category="General"))
            existing.add(p["text"])
            result["posts_imported"] += 1
    db.commit()
    if "photos" in cats:
        for path, raw in parsed["photos"][:20]:
            if len(raw) > 10 * 1024 * 1024:
                result["photos_skipped"] += 1
                continue
            try:
                kind, file_id = await _send_to_telegram(
                    user, path.rsplit("/", 1)[-1], raw,
                    "image/jpeg")
            except Exception:
                result["photos_skipped"] += 1
                continue
            db.add(models.Post(user_id=user.telegram_id,
                               type="photo", media_file_id=file_id,
                               caption="Imported from Facebook",
                               category="General"))
            result["photos_imported"] += 1
        db.commit()
    return result

@app.get("/admin/users/{telegram_id}/preview373")
def admin_user_preview373(telegram_id: int,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    """Phase 373: Admin Dashboard member preview — the profile
    as the member sees it (own view, private fields included
    and labelled), plus an activity summary. Read-only, no
    impersonation; opening it is audit-logged. DM content is
    never included, only counts."""
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "User not found")
    _audit(db, admin, "member_preview373", target_id=telegram_id)
    db.commit()
    detail = admin_user_detail(telegram_id, admin, db)
    personal = _personal_info_payload(db, u)
    recent_posts = db.query(models.Post).filter_by(
        user_id=telegram_id, is_deleted=False).order_by(
        models.Post.id.desc()).limit(5).all()
    recent_comments = db.query(models.Comment).filter_by(
        user_id=telegram_id).order_by(
        models.Comment.id.desc()).limit(5).all()
    recent_points = db.query(models.PointsLedger).filter_by(
        user_id=telegram_id).order_by(
        models.PointsLedger.id.desc()).limit(5).all()
    def _iso(dt):
        return dt.isoformat() if dt else None
    return {
        "label373": "Admin preview — as this member sees it",
        "profile": {
            "telegram_id": u.telegram_id,
            "first_name": u.first_name, "username": u.username,
            "bio": u.bio, "photo_file_id": u.photo_file_id,
            "cover_file_id": u.cover_file_id,
            "is_verified": _verified(u),
            "is_private": bool(getattr(u, "is_private", False)),
            "is_banned": bool(u.is_banned),
            "is_managed": bool(u.is_managed),
            "points": u.points_balance,
            "followers": detail["followers"],
            "following": detail["following"],
            "posts": detail["posts"],
            "personal": personal,
        },
        "activity": {
            "joined": detail["created_at"],
            "last_seen": detail["last_seen_at"],
            "country": detail["country"],
            "language": detail["language_code"],
            "comments": detail["comments"],
            "likes_given": db.query(models.Like).filter_by(
                user_id=telegram_id).count(),
            "stories": db.query(models.Story).filter_by(
                user_id=telegram_id).count(),
            "messages_sent": db.query(models.Message).filter_by(
                sender_id=telegram_id).count(),
            "points_earned_total": detail["points_earned_total"],
            "seconds_total": detail["seconds_total"],
            "seconds_today": detail["seconds_today"],
            "active_days": detail["active_days"],
            "recent_posts": [{
                "id": r.id, "type": r.type,
                "caption": (r.caption or "")[:140],
                "created_at": _iso(r.created_at)}
                for r in recent_posts],
            "recent_comments": [{
                "id": r.id, "post_id": r.post_id,
                "text": (r.text or "")[:140],
                "created_at": _iso(r.created_at)}
                for r in recent_comments],
            "recent_points": [{
                "amount": r.amount, "reason": r.reason,
                "created_at": _iso(r.created_at)}
                for r in recent_points],
        },
    }


@app.post("/admin/users/{telegram_id}/act-as373/start")
def admin_actas373_start(telegram_id: int,
                         admin: models.User = Depends(admin_user),
                         db: Session = Depends(get_db)):
    """Phase 373: start a labelled, audit-logged act-as session
    for a real member. admin_user already enforces TOTP and
    the fresh-session step-up for this POST. The signed token
    expires in 30 minutes."""
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "User not found")
    if telegram_id == admin.telegram_id:
        raise HTTPException(400, "That is your own account")
    if u.is_banned:
        raise HTTPException(403, "Account suspended")
    token, exp = _actas373_token(admin.telegram_id, telegram_id)
    _audit(db, admin, "act_as_start373", target_id=telegram_id,
           detail=f"expires {exp}")
    db.commit()
    return {"token": token, "expires_at": exp,
            "telegram_id": telegram_id,
            "first_name": u.first_name, "username": u.username}


@app.post("/admin/users/{telegram_id}/act-as373/stop")
def admin_actas373_stop(telegram_id: int,
                        admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    _audit(db, admin, "act_as_stop373", target_id=telegram_id)
    db.commit()
    return {"ok": True}


class FakeUserIn(BaseModel):
    first_name: str = Field(max_length=128)
    username: Optional[str] = Field(default=None, max_length=64)
    bio: Optional[str] = Field(default=None, max_length=1000)
    country: Optional[str] = Field(default=None, max_length=64)
    language_code: Optional[str] = Field(default=None, max_length=16)
    count: int = 1


@app.post("/admin/fake-users")
def admin_create_fake_users(body: FakeUserIn,
                            admin: models.User = Depends(admin_user),
                            db: Session = Depends(get_db)):
    """Phase 20: the owner can create managed accounts — members with
    no Telegram account behind them, which he alone can operate via
    Act-as (see _resolve_act_as). IDs live in a reserved 9.000.000.00x
    range that real Telegram accounts do not use, so a managed account
    can never collide with, or be confused for, a real member."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    name = body.first_name.strip()
    if not name:
        raise HTTPException(400, "A name is required")
    count = max(1, min(body.count or 1, 20))
    from .users import _follow_official
    top = db.query(func.max(models.User.telegram_id)).filter(
        models.User.is_managed.is_(True)).scalar()
    next_id = max(top or 0, 9_000_000_000) + 1
    created = []
    for i in range(count):
        while db.get(models.User, next_id) is not None:
            next_id += 1
        uname = body.username.strip().lstrip("@") if body.username else None
        if uname and count > 1:
            uname = f"{uname}{i + 1}"
        u = models.User(
            telegram_id=next_id,
            first_name=name if count == 1 else f"{name} {i + 1}",
            username=uname, bio=body.bio or "",
            country=body.country or None,
            language_code=body.language_code or None,
            is_managed=True)
        db.add(u)
        db.commit()
        _follow_official(db, u)
        created.append({"telegram_id": u.telegram_id,
                        "first_name": u.first_name,
                        "username": u.username})
        next_id += 1
    _audit(db, admin, "managed_create",
           detail=f"{len(created)} account(s): "
                  + ",".join(str(x["telegram_id"]) for x in created))
    db.commit()
    return {"created": created}


@app.delete("/admin/fake-users/{telegram_id}")
def admin_delete_fake_user(telegram_id: int,
                           admin: models.User = Depends(admin_user),
                           db: Session = Depends(get_db)):
    """Remove a managed account completely. Since Phase 24 (full
    admin control) this wipes its posts and every other trace too —
    see _wipe_member. Phase 185: shares the admin_mutation budget
    (120/h) like the other mutating admin endpoints."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    u = db.get(models.User, telegram_id)
    if u is None or not u.is_managed:
        raise HTTPException(404, "Managed user not found")
    _wipe_member(db, u)
    _audit(db, admin, "managed_delete", target_id=telegram_id)
    db.commit()
    return {"deleted": telegram_id}


@app.get("/admin/posts")
def admin_posts(limit: int = 30, admin: models.User = Depends(moderator_user),
                db: Session = Depends(get_db)):
    rows = db.query(models.Post).order_by(models.Post.id.desc()) \
        .limit(max(1, min(limit, 100))).all()
    out = []
    for p in rows:
        author = db.get(models.User, p.user_id)
        out.append({
            "id": p.id, "type": p.type,
            "caption": (p.caption or "")[:120],
            "is_deleted": bool(p.is_deleted),
            "author_id": p.user_id,
            "author_name": author.first_name if author else "",
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return {"posts": out}


@app.post("/admin/posts/{post_id}/remove")
def admin_remove_post(post_id: int, admin: models.User = Depends(moderator_user),
                      db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    p = db.get(models.Post, post_id)
    if p is None or p.is_deleted:
        raise HTTPException(404, "Post not found")
    p.is_deleted = True
    _delete_post_cascade(db, p)
    _audit(db, admin, "post_remove", target_id=p.user_id,
           detail=f"post {p.id}")
    db.commit()
    return {"ok": True, "id": p.id}


@app.get("/admin/content/search")
def admin_content_search(q: str = "", limit: int = 20, offset: int = 0,
                         admin: models.User = Depends(admin_user),
                         db: Session = Depends(get_db)):
    """Phase 142: search posts by text/caption or author
    name/username (case-insensitive), newest first, with
    limit/offset paging. Admin only. Search does NOT add a
    delete action — results reuse the Content section's
    existing Remove button."""
    q = (q or "").strip()
    if not q:
        raise HTTPException(400, "Search text is empty")
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    like = _like_pattern(q)
    query = db.query(models.Post, models.User).join(
        models.User, models.User.telegram_id == models.Post.user_id
    ).filter(or_(
        models.Post.caption.ilike(like, escape="\\"),
        models.User.first_name.ilike(like, escape="\\"),
        models.User.username.ilike(like, escape="\\")))
    total = query.count()
    rows = query.order_by(models.Post.id.desc()) \
        .offset(offset).limit(limit).all()
    out = []
    for p, author in rows:
        out.append({
            "id": p.id, "type": p.type,
            "caption": (p.caption or "")[:120],
            "is_deleted": bool(p.is_deleted),
            "author_id": p.user_id,
            "author_name": author.first_name if author else "",
            "author_username": author.username if author else "",
            "author_photo": author.photo_file_id if author else None,
            "has_media": bool(p.media_file_id),
            "created_at": p.created_at.isoformat()
            if p.created_at else None,
        })
    nxt = offset + len(out) if offset + len(out) < total else None
    return {"posts": out, "total": total, "next_offset": nxt}


@app.get("/admin/reports")
def admin_reports(status: str = "open",
                  admin: models.User = Depends(moderator_user),
                  db: Session = Depends(get_db)):
    rows = db.query(models.Report).filter_by(status=status) \
        .order_by(models.Report.id.desc()).limit(100).all()
    out = []
    for r in rows:
        p = db.get(models.Post, r.post_id)
        reporter = db.get(models.User, r.reporter_id)
        out.append({
            "id": r.id, "post_id": r.post_id, "reason": r.reason,
            "status": r.status,
            "reporter_id": r.reporter_id,
            "reporter_name": reporter.first_name if reporter else "",
            "post_caption": (p.caption[:120] if p else None),
            "post_deleted": bool(p.is_deleted) if p else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    return {"reports": out}


class ResolveIn(BaseModel):
    action: str  # "remove_post" | "dismiss"


@app.post("/admin/reports/{report_id}/resolve")
def admin_resolve_report(report_id: int, body: ResolveIn,
                         admin: models.User = Depends(moderator_user),
                         db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    r = db.get(models.Report, report_id)
    if r is None:
        raise HTTPException(404, "Report not found")
    if body.action not in ("remove_post", "dismiss"):
        raise HTTPException(400, "action must be remove_post or dismiss")
    if body.action == "remove_post":
        p = db.get(models.Post, r.post_id)
        if p is not None:
            p.is_deleted = True
            _delete_post_cascade(db, p)
    r.status = "resolved"
    _audit(db, admin, "report_resolve", target_id=r.reporter_id,
           detail=f"report {r.id}: {body.action}")
    db.commit()
    return {"ok": True, "id": r.id, "status": r.status}


# Phase 131: broadcast history + targeting. Targets: all (every
# member), verified (blue-tick members only), new_7d (joined in the
# last 7 days), inactive_30d (no post AND no app activity in the
# last 30 days — activity comes from the per-day UserActivity rows,
# which carry last_beat_at; a brand-new member with no activity yet
# matches inactive_30d too, by that definition).
_BROADCAST_TARGETS = ("all", "verified", "new_7d", "inactive_30d")


def _broadcast_targets(db, target):
    now = datetime.utcnow()
    q = db.query(models.User).filter_by(is_banned=False) \
        .filter(models.User.telegram_id != OFFICIAL_ID)
    if target == "verified":
        q = q.filter(models.User.is_verified.is_(True)).filter(
            or_(models.User.verified_until.is_(None),
                models.User.verified_until > datetime.utcnow()))
    elif target == "new_7d":
        q = q.filter(models.User.created_at >= now - timedelta(days=7))
    elif target == "inactive_30d":
        cutoff = now - timedelta(days=30)
        recent_post = db.query(models.Post.id).filter(
            models.Post.user_id == models.User.telegram_id,
            models.Post.created_at >= cutoff).exists()
        recent_app = db.query(models.UserActivity.id).filter(
            models.UserActivity.user_id == models.User.telegram_id,
            models.UserActivity.last_beat_at >= cutoff).exists()
        q = q.filter(~recent_post).filter(~recent_app)
    return q.all()


# Pack C 397: roles (env ADMIN_IDS = owner/admin root trust;
# DB role can only be member/moderator), durable queue,
# idempotency for money endpoints.
_ROLE_MATRIX397 = {
    "owner": ["all"],
    "admin": ["all (env ADMIN_IDS only)"],
    "moderator": ["reports", "comment/post removal", "bans"],
    "member": ["own account"],
}


def _role397(user):
    if user.telegram_id in settings.ADMIN_IDS:
        return "admin"
    if getattr(user, "role", "member") == "moderator" \
            or user.telegram_id in settings.MODERATOR_IDS:
        return "moderator"
    return "member"


class RoleIn397(BaseModel):
    role: str = Field(max_length=16)


@app.get("/admin/roles")
def admin_roles(admin: models.User = Depends(admin_user),
                db: Session = Depends(get_db)):
    mods = db.query(models.User).filter_by(role="moderator").all()
    return {"matrix": _ROLE_MATRIX397,
            "moderators": [{"telegram_id": u.telegram_id,
                            "first_name": u.first_name}
                           for u in mods]}


@app.post("/admin/users/{telegram_id}/role")
def admin_set_role(telegram_id: int, body: RoleIn397,
                   admin: models.User = Depends(admin_user),
                   db: Session = Depends(get_db)):
    if body.role not in ("member", "moderator"):
        raise HTTPException(
            400, "Role must be member or moderator "
                 "(admin is env-only)")
    if telegram_id in settings.ADMIN_IDS:
        raise HTTPException(400, "Admin role is env-only")
    target = db.get(models.User, telegram_id)
    if target is None:
        raise HTTPException(404, "User not found")
    target.role = body.role
    _audit(db, admin, "role397", target_id=telegram_id,
           detail=body.role)
    db.commit()
    return {"telegram_id": telegram_id, "role": body.role}


def enqueue_job397(db, kind, payload):
    job = models.JobQueue(kind=kind,
                          payload=json.dumps(payload or {}))
    db.add(job); db.commit(); db.refresh(job)
    return job


async def process_jobs397(db, limit=20):
    from datetime import datetime as _dt
    rows = db.query(models.JobQueue).filter_by(
        status="pending").filter(
        models.JobQueue.run_after <= _dt.utcnow()).order_by(
        models.JobQueue.id.asc()).limit(limit).all()
    done = 0
    for job in rows:
        try:
            payload = json.loads(job.payload or "{}")
            if job.kind == "notify":
                ok = await notify.send_message(
                    int(payload["user_id"]), str(payload["text"]))
                if not ok:
                    raise RuntimeError("send failed")
            elif job.kind == "broadcast":
                pass  # delivered inline; durable record only
            else:
                raise RuntimeError("unknown job kind")
            job.status = "done"; done += 1
        except Exception as e:
            job.attempts = (job.attempts or 0) + 1
            job.last_error = str(e)[:500]
            if job.attempts >= 5:
                job.status = "failed"
            else:
                from datetime import timedelta as _td
                job.run_after = _dt.utcnow() + _td(
                    minutes=min(60, 2 ** job.attempts))
        db.commit()
    return done


async def _queue_loop397():
    while True:
        try:
            await asyncio.sleep(30)
            with system_session() as _db:
                await process_jobs397(_db)
        except asyncio.CancelledError:
            raise
        except Exception:
            pass


@app.get("/admin/queue")
def admin_queue(admin: models.User = Depends(admin_user),
                db: Session = Depends(get_db)):
    rows = db.query(models.JobQueue).order_by(
        models.JobQueue.id.desc()).limit(50).all()
    return {"jobs": [{"id": j.id, "kind": j.kind,
                      "status": j.status,
                      "attempts": j.attempts} for j in rows]}


def _idem_get397(db, user_id, key, path):
    if not key:
        return None
    row = db.query(models.IdempotencyKey).filter_by(
        user_id=user_id, key=key[:128], path=path).first()
    return json.loads(row.response) if row else None


def _idem_put397(db, user_id, key, path, response):
    if not key:
        return response
    db.add(models.IdempotencyKey(
        user_id=user_id, key=key[:128], path=path,
        response=json.dumps(response)))
    db.commit()
    return response


class BroadcastIn(BaseModel):
    text: str = Field(max_length=4000)
    target: str = "all"
    # Phase 181 (audit M9): resume a broadcast that was cut short
    # (crash/restart mid-send) — targets already in the row's
    # delivered_targets are skipped, never DM'd twice.
    broadcast_id: Optional[int] = None


@app.post("/admin/broadcast")
async def admin_broadcast(body: BroadcastIn,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    # Phase 181 (audit M9/M10): one shared admin-mutation budget.
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if body.broadcast_id is not None:
        # Resume: the row already exists (committed before the
        # first delivery), so reuse its text/target and skip the
        # members it already reached.
        row = db.get(models.Broadcast, body.broadcast_id)
        if row is None or row.sent_by != admin.telegram_id:
            raise HTTPException(404, "Broadcast not found")
        text = row.text
        targets = _broadcast_targets(db, row.target)
    else:
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "Broadcast text is empty")
        if body.target not in _BROADCAST_TARGETS:
            raise HTTPException(400, "Unknown broadcast target")
        targets = _broadcast_targets(db, body.target)
        # The history row is COMMITTED first, before any DM goes
        # out — a crash/restart mid-broadcast no longer rolls the
        # row back while Telegram DMs already sent stay sent.
        row = models.Broadcast(text=text, target=body.target,
                               sent_by=admin.telegram_id,
                               total_count=len(targets))
        db.add(row)
        db.commit()
    try:
        delivered = set(json.loads(row.delivered_targets or "[]"))
    except (ValueError, TypeError):
        delivered = set()
    sent = 0
    for u in targets:
        if u.telegram_id in delivered:
            # Already reached by an earlier attempt — never DM
            # (or re-row) the same member twice.
            continue
        # Phase 144: a member who turned off System
        # notifications does not get the admin broadcast DM (they
        # still count in total_count — they were a target,
        # just not sent).
        if notify.notif_allowed(db, u.telegram_id, "broadcast"):
            try:
                ok = await notify.send_message(u.telegram_id, text)
            except Exception:
                ok = False
            if ok:
                sent += 1
                db.add(models.NotificationLog(user_id=u.telegram_id,
                                               type="broadcast"))
        # Phase 181 (audit M14): the in-app row goes through
        # record()'s gating, not a direct add — a member who
        # turned System off gets no announcement in the in-app
        # list either. Managed accounts still get the row (they
        # have no Telegram chat to DM); record() commits, which
        # also commits the NotificationLog above.
        notify.record(db, u.telegram_id, "announcement",
                      text=text[:250])
        delivered.add(u.telegram_id)
        row.delivered_targets = json.dumps(sorted(delivered))
        row.delivered_count = sent
        db.commit()
    enqueue_job397(db, "broadcast",
                   {"broadcast_id": row.id,
                    "delivered": len(delivered)})
    _audit(db, admin, "broadcast",
           detail=f"{row.target}: {sent}/{len(targets)} delivered "
                  f"this attempt, {len(delivered)}/{len(targets)} total")
    db.commit()
    return {"recipients": len(targets), "sent": sent,
            "delivered": len(delivered), "broadcast_id": row.id}


@app.get("/admin/broadcasts")
def admin_broadcasts(limit: int = 20,
                     admin: models.User = Depends(admin_user),
                     db: Session = Depends(get_db)):
    rows = db.query(models.Broadcast) \
        .order_by(models.Broadcast.id.desc()) \
        .limit(max(1, min(limit, 100))).all()
    return {"broadcasts": [{
        "id": r.id, "text": r.text, "target": r.target,
        "sent_by": r.sent_by,
        "sent_at": r.sent_at.isoformat() if r.sent_at else None,
        "delivered_count": r.delivered_count,
        "total_count": r.total_count,
    } for r in rows]}


# Phase 286: admin-controlled announcements for the Notifications
# page. The admin writes title + message free-form, picks how many
# days it shows, and can toggle/edit/delete it. Expired rows stay
# listed (marked expired) for re-activation.
_ANNOUNCE_TARGETS = {
    "", "feed", "videos", "designs", "tasks", "games", "services",
    "saved", "notifications", "profile", "leaderboard", "blood",
    "skills", "habits", "challenge90", "messages", "nearby",
    "trending", "settings",
}


class AnnouncementIn(BaseModel):
    title: str = Field(max_length=120)
    message: str = Field(max_length=2000)
    action_label: str = Field(default="", max_length=60)
    action_target: str = Field(default="", max_length=64)
    show_days: int = 7
    is_active: bool = True


class AnnouncementEditIn(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    message: Optional[str] = Field(default=None, max_length=2000)
    action_label: Optional[str] = Field(default=None, max_length=60)
    action_target: Optional[str] = Field(default=None, max_length=64)
    show_days: Optional[int] = None
    is_active: Optional[bool] = None


def _announce_check(title, message, action_target, show_days):
    if not (title or "").strip():
        raise HTTPException(400, "Announcement title is empty")
    if not (message or "").strip():
        raise HTTPException(400, "Announcement message is empty")
    if action_target not in _ANNOUNCE_TARGETS:
        raise HTTPException(400, "Unknown announcement target")
    if show_days is None or not (1 <= int(show_days) <= 365):
        raise HTTPException(400, "Show for 1 to 365 days")


def _announce_admin_row(a):
    now = datetime.utcnow()
    expired = bool(a.expires_at and a.expires_at <= now)
    days_left = None
    if a.expires_at and not expired:
        days_left = max(0, (a.expires_at - now).days)
    return {
        "id": a.id, "title": a.title, "message": a.message,
        "action_label": a.action_label or "",
        "action_target": a.action_target or "",
        "show_days": a.show_days, "is_active": bool(a.is_active),
        "expired": expired, "days_remaining": days_left,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "expires_at": a.expires_at.isoformat() if a.expires_at else None,
    }


@app.get("/admin/announcements")
def admin_announcements(admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    rows = db.query(models.Announcement) \
        .order_by(models.Announcement.id.desc()).all()
    return {"announcements": [_announce_admin_row(a) for a in rows]}


@app.post("/admin/announcements")
def admin_announcement_create(body: AnnouncementIn,
                              admin: models.User = Depends(admin_user),
                              db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    _announce_check(body.title, body.message, body.action_target,
                    body.show_days)
    now = datetime.utcnow()
    a = models.Announcement(
        title=body.title.strip(), message=body.message.strip(),
        action_label=(body.action_label or "").strip(),
        action_target=body.action_target or "",
        show_days=int(body.show_days), is_active=bool(body.is_active),
        created_by=admin.telegram_id, created_at=now,
        expires_at=now + timedelta(days=int(body.show_days)))
    db.add(a)
    db.flush()
    _audit(db, admin, "announcement_create", target_id=a.id,
           detail=f"{a.title} ({a.show_days}d)")
    db.commit()
    return {"announcement": _announce_admin_row(a)}


@app.post("/admin/announcements/{ann_id}")
def admin_announcement_edit(ann_id: int, body: AnnouncementEditIn,
                            admin: models.User = Depends(admin_user),
                            db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    a = db.get(models.Announcement, ann_id)
    if a is None:
        raise HTTPException(404, "Announcement not found")
    title = a.title if body.title is None else body.title
    message = a.message if body.message is None else body.message
    target = (a.action_target if body.action_target is None
              else body.action_target)
    days = a.show_days if body.show_days is None else body.show_days
    _announce_check(title, message, target, days)
    a.title = title.strip()
    a.message = message.strip()
    if body.action_label is not None:
        a.action_label = body.action_label.strip()
    a.action_target = target or ""
    if body.is_active is not None:
        a.is_active = bool(body.is_active)
    # Setting the days (re)starts the show window from now — that is
    # how an expired announcement is extended / re-activated.
    if body.show_days is not None:
        a.show_days = int(body.show_days)
        a.expires_at = datetime.utcnow() + timedelta(
            days=int(body.show_days))
    a.updated_at = datetime.utcnow()
    _audit(db, admin, "announcement_edit", target_id=a.id,
           detail=a.title)
    db.commit()
    return {"announcement": _announce_admin_row(a)}


@app.post("/admin/announcements/{ann_id}/delete")
def admin_announcement_delete(ann_id: int,
                              admin: models.User = Depends(admin_user),
                              db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    a = db.get(models.Announcement, ann_id)
    if a is None:
        raise HTTPException(404, "Announcement not found")
    title = a.title
    db.query(models.AnnouncementRead).filter_by(
        announcement_id=ann_id).delete()
    db.delete(a)
    _audit(db, admin, "announcement_delete", target_id=ann_id,
           detail=title)
    db.commit()
    return {"ok": True}


@app.get("/admin/tips")
def admin_tips(admin: models.User = Depends(admin_user),
               db: Session = Depends(get_db)):
    total = db.query(func.coalesce(
        func.sum(models.Tip.amount_stars), 0)).scalar() or 0
    count = db.query(models.Tip).count()
    tops = db.query(models.Tip.to_user_id,
                    func.sum(models.Tip.amount_stars).label("total")) \
        .group_by(models.Tip.to_user_id) \
        .order_by(func.sum(models.Tip.amount_stars).desc()) \
        .limit(10).all()
    top = []
    for uid, tot in tops:
        u = db.get(models.User, uid)
        top.append({"user_id": uid,
                    "name": u.first_name if u else None,
                    "total_stars": int(tot)})
    rows = db.query(models.Tip).order_by(
        models.Tip.id.desc()).limit(50).all()
    return {"total_stars": int(total), "tip_count": count,
            "top": top,
            "recent": [_tip_dict(t, db) for t in rows]}


# ---------------------------------------------------------------------------
# Phase 22 (admin side): review blue-tick applications.
# ---------------------------------------------------------------------------

class VerifyDecideIn(BaseModel):
    approve: bool


@app.get("/admin/payouts")
def admin_payouts(status: str = "",
                  admin: models.User = Depends(admin_user),
                  db: Session = Depends(get_db)):
    q = db.query(models.PayoutRequest).order_by(
        models.PayoutRequest.id.desc())
    if status:
        if status not in ("pending", "approved", "rejected", "paid"):
            raise HTTPException(400, "Unknown payout status")
        q = q.filter_by(status=status)
    rows = q.limit(100).all()
    out = []
    for r in rows:
        out.append(_payout_dict(r, db.get(models.User, r.user_id)))
    return {"requests": out,
            "pending_count": sum(1 for r in out
                                 if r["status"] == "pending")}


@app.post("/admin/payouts/{request_id}/decide")
async def admin_payout_decide(
        request_id: int, body: PayoutDecideIn,
        admin: models.User = Depends(admin_user),
        db: Session = Depends(get_db)):
    _enforce_rate("payout_admin", str(admin.telegram_id))
    req = db.get(models.PayoutRequest, request_id)
    if req is None:
        raise HTTPException(404, "Payout request not found")
    if req.status != "pending":
        raise HTTPException(400, "This payout request was already decided")
    action = (body.action or "").strip().lower()
    if action not in ("approve", "reject"):
        raise HTTPException(400, "Action must be approve or reject")
    member = db.get(models.User, req.user_id)
    # Phase 269: a challenge90 payout spends the separate USD
    # balance (milli), not points — same admin flow, same DM,
    # different ledger. The source column marks it.
    is_c90 = (getattr(req, "source", None) or "points") == "challenge90"
    if action == "approve":
        amount = (body.amount or "").strip()
        currency = (body.currency or "").strip()
        if not amount or currency not in PAYOUT_NETWORKS:
            raise HTTPException(
                400, "Approving needs an amount and a network "
                     "(TON, Gram or USDT)")
        try:
            dec = Decimal(amount)
        except InvalidOperation:
            raise HTTPException(400, "Amount must be a number")
        if dec <= 0:
            raise HTTPException(400, "Amount must be more than 0")
        if is_c90:
            if not req.amount_milli or \
                    req.amount_milli > _c90_balance(db, req.user_id):
                raise HTTPException(
                    400, "The member no longer has enough "
                         "challenge balance")
        elif req.points > _ledger_balance(db, req.user_id):
            raise HTTPException(
                400, "The member no longer has enough points")
        req.status = "approved"
        req.amount = str(dec)
        req.currency = currency
        # The money leaves the balance now — a rejected request
        # costs nothing, and approved money cannot be requested
        # a second time.
        if is_c90:
            _c90_spend(db, req.user_id, req.amount_milli, req.id)
            text = (f"Your 90-day challenge payout of "
                    f"${_c90_fmt_milli(req.amount_milli)} was "
                    f"approved — {req.amount} {req.currency} is on "
                    "its way. You will get the transaction "
                    "reference once it is paid.")
        else:
            award_points(db, req.user_id, -req.points, "payout",
                         ref_id=req.id)
            text = (f"Your payout request for {req.points} points was "
                    f"approved — {req.amount} {req.currency} is on its "
                    "way. You will get the transaction reference once "
                    "it is paid.")
        audit_action = "payout_approve"
    else:
        req.status = "rejected"
        if is_c90:
            text = (f"Your 90-day challenge payout of "
                    f"${_c90_fmt_milli(req.amount_milli)} was not "
                    "approved this time. Your challenge balance was "
                    "not spent — you can request again from the "
                    "90-Day Challenge page.")
        else:
            text = (f"Your payout request for {req.points} points was "
                    "not approved this time. Your points were not "
                    "spent — you can request again from your Me page.")
        audit_action = "payout_reject"
    req.decided_at = datetime.utcnow()
    req.decided_by = admin.telegram_id
    detail = (f"request {req.id}: {req.status} challenge90 "
              f"${_c90_fmt_milli(req.amount_milli)}" if is_c90 else
              f"request {req.id}: {req.status} {req.points} points")
    _audit(db, admin, audit_action, target_id=req.user_id, detail=detail)
    db.commit()
    if member is not None:
        notify.record(db, member.telegram_id, "payout",
                      actor_id=None, text=text)
        await notify.notify_user(db, member.telegram_id,
                                 "payout", "💸 Nexora Social\n" + text)
    return {"ok": True, **_payout_dict(req, member)}


@app.post("/admin/payouts/{request_id}/paid")
async def admin_payout_paid(
        request_id: int, body: PayoutPaidIn,
        admin: models.User = Depends(admin_user),
        db: Session = Depends(get_db)):
    _enforce_rate("payout_admin", str(admin.telegram_id))
    req = db.get(models.PayoutRequest, request_id)
    if req is None:
        raise HTTPException(404, "Payout request not found")
    if req.status != "approved":
        raise HTTPException(
            400, "Only an approved payout can be marked paid")
    tx_ref = (body.tx_ref or "").strip()
    if not tx_ref or len(tx_ref) > 256:
        raise HTTPException(
            400, "Enter the transaction reference (max 256 characters)")
    req.status = "paid"
    req.tx_ref = tx_ref
    req.paid_at = datetime.utcnow()
    member = db.get(models.User, req.user_id)
    _audit(db, admin, "payout_paid", target_id=req.user_id,
           detail=f"request {req.id}: paid {req.amount} "
                  f"{req.currency} tx {tx_ref}")
    db.commit()
    if member is not None:
        text = (f"Your payout of {req.amount} {req.currency} was paid. "
                f"Transaction reference: {tx_ref}")
        notify.record(db, member.telegram_id, "payout",
                      actor_id=None, text=text)
        await notify.notify_user(db, member.telegram_id,
                                 "payout", "💸 Nexora Social\n" + text)
    return {"ok": True, **_payout_dict(req, member)}
@app.get("/admin/verifications")
def admin_verifications(admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    rows = db.query(models.VerificationRequest) \
        .order_by(models.VerificationRequest.id.desc()).limit(100).all()
    out = []
    for r in rows:
        u = db.get(models.User, r.user_id)
        if u is None:
            continue
        out.append({
            "id": r.id, "status": r.status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "telegram_id": u.telegram_id, "first_name": u.first_name,
            "username": u.username, "photo_file_id": u.photo_file_id,
            "is_verified": _verified(u),
            "followers": _followers_count(db, u.telegram_id),
            "referrals": _qualified_referrals_count(db, u.telegram_id),
            "met": _verification_met(db, u.telegram_id)[2],
            "posts": db.query(models.Post).filter_by(
                user_id=u.telegram_id, is_deleted=False).filter(models.Post.type != "repost").count(),
            "joined": u.created_at.isoformat() if u.created_at else None,
        })
    return {"requests": out,
            "pending_count": sum(1 for r in out if r["status"] == "pending")}


@app.post("/admin/verifications/{request_id}/decide")
async def admin_verification_decide(
        request_id: int, body: VerifyDecideIn,
        admin: models.User = Depends(admin_user),
        db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    req = db.get(models.VerificationRequest, request_id)
    if req is None:
        raise HTTPException(404, "Application not found")
    if req.status != "pending":
        raise HTTPException(400, "This application was already decided")
    applicant = db.get(models.User, req.user_id)
    req.status = "approved" if body.approve else "rejected"
    req.decided_at = datetime.utcnow()
    req.decided_by = admin.telegram_id
    if body.approve and applicant is not None:
        applicant.is_verified = True
        # Phase 259: an approved application is an EARNED tick —
        # permanent. Clear any stale timed grant so the approval
        # cannot be masked by an old expiry.
        applicant.verified_until = None
    _audit(db, admin, "verification_decide",
           target_id=req.user_id,
           detail=f"request {req.id}: {req.status}")
    db.commit()
    if applicant is not None:
        if body.approve:
            text = ("Your verification application was approved — "
                    "the blue tick is now live on your profile ✓")
        else:
            text = ("Your verification application was not approved "
                    "this time. You can apply again from your Me page.")
        notify.record(db, applicant.telegram_id, "verification",
                      actor_id=None, text=text)
        await notify.notify_user(db, applicant.telegram_id,
                                 "verification", "🛡️ Nexora Social\n" + text)
    return {"ok": True, "status": req.status,
            "is_verified": _verified(applicant) if applicant else False}


# ---------------------------------------------------------------------------
# Phase 24: FULL admin control (owner: "Admin Panel-এ সবকিছুর
# পারমিশন দাও"). The Admin Panel can now adjust any member's points,
# grant or revoke verification directly, edit any profile (including
# the official account's name/bio), moderate comments, and delete a
# member completely. Two safety rails stay: the official system
# account can never be deleted or unverified, and an admin cannot
# delete his own account (he would lock himself out for good).
# ---------------------------------------------------------------------------

def _wipe_member(db, target):
    """Phase 312 (audit #2): delete EVERY trace of a member.

    The old wipe covered 29 of 67 user-FK columns; on Postgres
    (FKs enforced, no ondelete anywhere) deleting an active
    member failed with an FK violation, and where it succeeded
    it left orphans. This version repairs denormalized counters,
    deletes children before parents in FK-safe order, then runs
    a metadata sweep over every table with a foreign key to
    users.telegram_id — so a future table cannot silently drift
    out of the wipe again. Financial rows (tips, payouts,
    services, challenge ledger) are deleted with the account,
    as the legal deletion promise requires. Admin audit /
    security logs are retained (they are the platform's security
    record; their plain-int actor/target ids no longer resolve).
    Caller commits."""
    tid = target.telegram_id
    post_ids = [p.id for p in
                db.query(models.Post).filter_by(user_id=tid).all()]
    # Other members' reposts of the member's posts go too (they
    # reference the deleted originals); expand until stable.
    while post_ids:
        more = [p.id for p in db.query(models.Post).filter(
            models.Post.repost_of_id.in_(post_ids)).all()
            if p.id not in post_ids]
        if not more:
            break
        post_ids += more
    story_ids = [s.id for s in
                 db.query(models.Story).filter_by(user_id=tid).all()]
    comment_ids = [c.id for c in db.query(models.Comment).filter(
        or_(models.Comment.user_id == tid,
            models.Comment.post_id.in_(post_ids or [-1]))).all()]
    poll_ids = [p.id for p in db.query(models.Poll).filter(
        models.Poll.post_id.in_(post_ids or [-1])).all()]
    message_ids = [m.id for m in db.query(models.Message).filter(
        or_(models.Message.sender_id == tid,
            models.Message.recipient_id == tid)).all()]

    # Counter repair for engagement on other members' content.
    for like in db.query(models.Like).filter_by(user_id=tid).all():
        if like.post_id not in post_ids:
            post = db.get(models.Post, like.post_id)
            if post is not None and post.like_count > 0:
                post.like_count -= 1
    for cm in db.query(models.Comment).filter_by(user_id=tid).all():
        if cm.post_id not in post_ids:
            post = db.get(models.Post, cm.post_id)
            if post is not None and post.comment_count > 0:
                post.comment_count -= 1
    for dl in db.query(models.DesignLike).filter_by(
            user_id=tid).all():
        design = db.get(models.Design, dl.design_id)
        if design is not None and design.like_count > 0:
            design.like_count -= 1
    for rp in db.query(models.Post).filter_by(user_id=tid).filter(
            models.Post.repost_of_id.isnot(None)).all():
        if rp.repost_of_id not in post_ids:
            orig = db.get(models.Post, rp.repost_of_id)
            if orig is not None and (orig.repost_count or 0) > 0:
                orig.repost_count -= 1

    def _del(model, *conds):
        db.query(model).filter(*conds).delete(
            synchronize_session=False)

    # Leaves on the member's posts/comments/polls/messages/stories.
    if post_ids:
        for model in (models.Mention, models.CommentLike):
            pass  # handled below by comment/post sets
        _del(models.Mention,
             or_(models.Mention.post_id.in_(post_ids),
                 models.Mention.comment_id.in_(comment_ids or [-1]),
                 models.Mention.mentioned_id == tid))
        _del(models.CommentLike,
             or_(models.CommentLike.comment_id.in_(
                     comment_ids or [-1]),
                 models.CommentLike.user_id == tid))
        _del(models.PollVote,
             or_(models.PollVote.poll_id.in_(poll_ids or [-1]),
                 models.PollVote.user_id == tid))
        _del(models.PollOption,
             models.PollOption.poll_id.in_(poll_ids or [-1]))
        _del(models.Poll, models.Poll.id.in_(poll_ids or [-1]))
        _del(models.PostMedia,
             models.PostMedia.post_id.in_(post_ids))
        _del(models.SavedCollectionPost,
             models.SavedCollectionPost.post_id.in_(post_ids))
        _del(models.ChallengeWatchEvent,
             or_(models.ChallengeWatchEvent.post_id.in_(post_ids),
                 models.ChallengeWatchEvent.user_id == tid))
        _del(models.Tip,
             or_(models.Tip.post_id.in_(post_ids),
                 models.Tip.from_user_id == tid,
                 models.Tip.to_user_id == tid))
        for model in (models.Like, models.Comment, models.SavedPost,
                      models.PostShare, models.Report,
                      models.Notification, models.PostView):
            _del(model, model.post_id.in_(post_ids))
        # Plain-int references to the deleted posts: nullify.
        db.query(models.ScheduledPost).filter(
            models.ScheduledPost.posted_post_id.in_(post_ids)) \
            .update({"posted_post_id": None},
                    synchronize_session=False)
        db.query(models.ServiceRequest).filter(
            models.ServiceRequest.published_post_id.in_(post_ids)) \
            .update({"published_post_id": None},
                    synchronize_session=False)
        _del(models.Post, models.Post.id.in_(post_ids))
    else:
        _del(models.Mention, models.Mention.mentioned_id == tid)
        _del(models.CommentLike, models.CommentLike.user_id == tid)
        _del(models.PollVote, models.PollVote.user_id == tid)
        _del(models.Tip, or_(models.Tip.from_user_id == tid,
                             models.Tip.to_user_id == tid))
    _del(models.MessageReaction,
         or_(models.MessageReaction.message_id.in_(
                 message_ids or [-1]),
             models.MessageReaction.user_id == tid))
    _del(models.Message, or_(models.Message.sender_id == tid,
                             models.Message.recipient_id == tid))
    if story_ids:
        _del(models.HighlightStory,
             models.HighlightStory.story_id.in_(story_ids))
        _del(models.StoryView,
             models.StoryView.story_id.in_(story_ids))
        db.query(models.Message).filter(
            models.Message.story_id.in_(story_ids)) \
            .update({"story_id": None}, synchronize_session=False)
    # Phase 365: collabs the member owns go whole (members +
    # items of other contributors included) before the sweep
    # deletes the collab_stories row itself.
    _own_collabs = [c.id for c in db.query(
        models.CollabStory).filter_by(owner_id=tid).all()]
    if _own_collabs:
        _item_ids = [s.id for s in db.query(models.Story).filter(
            models.Story.collab_id.in_(_own_collabs)).all()]
        if _item_ids:
            _del(models.HighlightStory,
                 models.HighlightStory.story_id.in_(_item_ids))
            _del(models.StoryView,
                 models.StoryView.story_id.in_(_item_ids))
            _del(models.Story, models.Story.id.in_(_item_ids))
        _del(models.CollabMember,
             models.CollabMember.collab_id.in_(_own_collabs))
    # Plain-int decided_by / created_by pointing at the member.
    for model in (models.VerificationRequest, models.PayoutRequest,
                  models.ServiceRequest):
        db.query(model).filter_by(decided_by=tid).update(
            {"decided_by": None}, synchronize_session=False)
    db.query(models.Announcement).filter_by(created_by=tid).update(
        {"created_by": None}, synchronize_session=False)
    db.query(models.User).filter_by(referrer_id=tid).update(
        {"referrer_id": None}, synchronize_session=False)
    _del(models.Notification, models.Notification.actor_id == tid)

    # Metadata sweep: every remaining row in any table whose FK
    # points at users.telegram_id, children before parents
    # (reversed dependency order), a few passes for self-refs.
    from sqlalchemy import or_ as _or
    for _pass in range(3):
        for table in reversed(models.Base.metadata.sorted_tables):
            if table.name == "users":
                continue
            conds = []
            for col in table.columns:
                for fk in col.foreign_keys:
                    if fk.column.table.name == "users" \
                            and fk.column.name == "telegram_id":
                        conds.append(col == tid)
            if conds:
                db.execute(table.delete().where(_or(*conds)))
    db.delete(target)


class PointsAdjustIn(BaseModel):
    delta: int = Field(ge=-1000000, le=1000000)


class VerifyToggleIn(BaseModel):
    verified: bool


class ProfileEditIn(BaseModel):
    first_name: Optional[str] = Field(default=None, max_length=128)
    bio: Optional[str] = Field(default=None, max_length=1000)


@app.post("/admin/users/{telegram_id}/points")
def admin_adjust_points(telegram_id: int, body: PointsAdjustIn,
                        admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    if body.delta == 0:
        raise HTTPException(400, "Delta must not be zero")
    new_balance = max(0, u.points_balance + body.delta)
    applied = new_balance - u.points_balance
    u.points_balance = new_balance
    if applied:
        db.add(models.PointsLedger(user_id=telegram_id,
                                   amount=applied,
                                   reason="admin_adjust"))
    _audit(db, admin, "points_adjust", target_id=telegram_id,
           detail=f"delta {applied:+d} -> {new_balance}")
    db.commit()
    return {"telegram_id": telegram_id, "points": new_balance,
            "applied": applied}


@app.post("/admin/users/{telegram_id}/verify")
def admin_verify_toggle(telegram_id: int, body: VerifyToggleIn,
                        admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official account is always verified")
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    _set_user_verified(db, admin, u, bool(body.verified))
    db.commit()
    return {"telegram_id": telegram_id,
            "is_verified": _verified(u)}


@app.post("/admin/users/{telegram_id}/profile")
def admin_edit_profile(telegram_id: int, body: ProfileEditIn,
                       admin: models.User = Depends(admin_user),
                       db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    if body.first_name is not None:
        name = body.first_name.strip()
        if not name:
            raise HTTPException(400, "Name cannot be empty")
        if name[:128] != (u.first_name or ""):
            u.first_name = name[:128]
            # Phase 42: mark the name app-managed so the Telegram
            # sync stops overwriting it; the member's 60-day
            # clock starts from this change too.
            u.name_changed_at = datetime.utcnow()
    if body.bio is not None:
        u.bio = body.bio.strip()[:1000]
    _audit(db, admin, "profile_edit", target_id=telegram_id)
    db.commit()
    return {"telegram_id": telegram_id, "first_name": u.first_name,
            "bio": u.bio}


@app.delete("/admin/users/{telegram_id}")
def admin_delete_member(telegram_id: int,
                        admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official account cannot be deleted")
    if telegram_id == admin.telegram_id:
        raise HTTPException(
            400, "You cannot delete your own admin account")
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    _wipe_member(db, u)
    _audit(db, admin, "member_delete", target_id=telegram_id)
    db.commit()
    return {"deleted": telegram_id}


@app.get("/admin/comments")
def admin_comments(admin: models.User = Depends(moderator_user),
                   db: Session = Depends(get_db)):
    rows = db.query(models.Comment) \
        .order_by(models.Comment.id.desc()).limit(50).all()
    out = []
    for cm in rows:
        author = db.get(models.User, cm.user_id)
        out.append({
            "id": cm.id, "post_id": cm.post_id, "text": cm.text,
            "created_at": cm.created_at.isoformat()
            if cm.created_at else None,
            "author_id": cm.user_id,
            "author_name": author.first_name if author else "?",
            "author_photo": author.photo_file_id if author else None,
        })
    return {"comments": out}


@app.post("/admin/comments/{comment_id}/remove")
def admin_comment_remove(comment_id: int,
                         admin: models.User = Depends(moderator_user),
                         db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    cm = db.get(models.Comment, comment_id)
    if cm is None:
        raise HTTPException(404, "Comment not found")
    post = db.get(models.Post, cm.post_id)
    if post is not None and post.comment_count > 0:
        post.comment_count -= 1
    _audit(db, admin, "comment_remove", target_id=cm.user_id,
           detail=f"comment {cm.id} on post {cm.post_id}")
    db.delete(cm)
    db.commit()
    return {"ok": True, "removed": comment_id}


# ---------------------------------------------------------------------------
# Phase 25: the Design gallery (owner: a Design tab in the nav,
# Pinterest-style premium). Posting rule since Phase 34: ONLY the
# admin's own account can post (no acting-as), and the gallery
# shows no poster identity — designs carry the platform identity.
# Members browse, open, like and copy prompts like any post.
# ---------------------------------------------------------------------------

def _design_dict(db, design, user, views=None, liked=None, saved=None,
                  prompt_copies=None, downloads=None):
    if liked is None:
        liked = db.query(models.DesignLike).filter_by(
            design_id=design.id, user_id=user.telegram_id).first() \
            is not None
    if saved is None:
        # Phase 66: the popup rail's 📌 state.
        saved = db.query(models.DesignSave).filter_by(
            design_id=design.id, user_id=user.telegram_id).first() \
            is not None
    if views is None:
        # Phase 31: unique-view count (design_views).
        views = db.query(models.DesignView).filter_by(
            design_id=design.id).count()
    if prompt_copies is None:
        # Phase 223: unique prompt-copy count.
        prompt_copies = db.query(models.DesignPromptCopy).filter_by(
            design_id=design.id).count()
    if downloads is None:
        # Phase 223: unique download count.
        downloads = db.query(models.DesignDownload).filter_by(
            design_id=design.id).count()
    return {"id": design.id, "image_file_id": design.image_file_id,
            "prompt": design.prompt,
            "like_count": design.like_count, "liked": liked,
            "saved": saved,
            "views": views,
            "prompt_copies": prompt_copies,
            "downloads": downloads,
            "author_id": OFFICIAL_ID, "author_name": OFFICIAL_NAME,
            "created_at": design.created_at.isoformat()
            if design.created_at else None}


def _remove_design(db, design):
    db.query(models.DesignLike).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    db.query(models.DesignView).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    # Phase 223: prompt-copy + download rows go with the design.
    db.query(models.DesignPromptCopy).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    db.query(models.DesignDownload).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    # Phase 66: saves and shares of a removed design go with it.
    db.query(models.DesignSave).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    db.query(models.DesignShare).filter_by(
        design_id=design.id).delete(synchronize_session=False)
    db.delete(design)


# Phase 61 (owner: pull-to-refresh must surface NEW results, ordered
# by interest): the member's taste profile is built from the prompts
# of designs they LIKED (weight 2) and OPENED (weight 1). Generic
# filler words carry no taste signal and are dropped.
_INTEREST_STOPWORDS = {
    "the", "and", "for", "with", "this", "that", "from", "into",
    "over", "under", "a", "an", "of", "in", "on", "at", "to", "by",
    "is", "are", "was", "were", "be", "it", "its", "as", "or",
    "style", "design", "image", "photo", "picture", "art", "prompt",
}


def _interest_words(text):
    import re
    return {w for w in re.findall(r"[a-z0-9]{3,}", (text or "").lower())
            if w not in _INTEREST_STOPWORDS}


@app.get("/designs")
def list_designs(cursor: int = 0, limit: int = 20, similar_to: int = 0,
                 shuffle: str = "",
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    limit = max(1, min(limit, 40))
    liked_ids = {l.design_id for l in db.query(models.DesignLike)
                 .filter_by(user_id=user.telegram_id).all()}
    viewed_ids = {v.design_id for v in db.query(models.DesignView)
                  .filter_by(user_id=user.telegram_id).all()}
    seed = db.get(models.Design, similar_to) if similar_to else None
    if seed is not None:
        # Phase 66 (the popup rail's 🔍 "More like this"): rank every
        # OTHER design by prompt-word overlap with the seed design —
        # the Phase 61 taste words, pointed at one design. Offset
        # cursor, same as personalised mode.
        seed_words = _interest_words(seed.prompt)

        def sim_key(d):
            match = len(seed_words & _interest_words(d.prompt))
            return (match, min(d.like_count or 0, 20), d.id)

        ranked = sorted(
            (d for d in db.query(models.Design)
             .order_by(models.Design.id.desc())
             .limit(1000).all()  # Phase 315 bound
             if d.id != seed.id), key=sim_key, reverse=True)
        rows = ranked[cursor:cursor + limit]
        next_cursor = cursor + limit \
            if cursor + limit < len(ranked) else None
    elif not liked_ids and not viewed_ids:
        if shuffle:
            # Phase 116: a shuffled load pages by OFFSET over the
            # shuffled newest-first list — keyset paging cannot
            # shuffle, and the seed keeps one load stable.
            ranked = sorted(
                db.query(models.Design)
                .order_by(models.Design.id.desc())
                .limit(1000).all(),  # Phase 315 bound
                key=lambda d: d.id, reverse=True)
            random.Random(shuffle).shuffle(ranked)
            rows = ranked[cursor:cursor + limit]
            next_cursor = cursor + limit \
                if cursor + limit < len(ranked) else None
        else:
            # No taste signals yet — the exact legacy behaviour:
            # newest first, keyset pagination on the design id.
            q = db.query(models.Design)
            if cursor:
                q = q.filter(models.Design.id < cursor)
            rows = q.order_by(models.Design.id.desc()).limit(limit).all()
            next_cursor = rows[-1].id if len(rows) == limit else None
    else:
        # Personalised order: unseen designs whose prompts match the
        # member's taste rank first; already-seen designs stay in the
        # list but sink, so a refresh surfaces fresh picks. The
        # cursor is an offset into this ranked list.
        weights = {}
        seeds = db.query(models.Design).filter(
            models.Design.id.in_(liked_ids | viewed_ids)).all()
        for d in seeds:
            w = 2 if d.id in liked_ids else 1
            for word in _interest_words(d.prompt):
                weights[word] = weights.get(word, 0) + w

        def rank_key(d):
            # Unseen designs first (a refresh surfaces fresh picks),
            # within each tier by taste match, then popularity, then
            # newest. Seen designs stay listed — they just sink.
            match = sum(weights.get(w, 0)
                        for w in _interest_words(d.prompt))
            unseen = 0 if (d.id in liked_ids or d.id in viewed_ids) \
                else 1
            return (unseen, match, min(d.like_count or 0, 20), d.id)

        ranked = sorted(db.query(models.Design).all(),
                        key=rank_key, reverse=True)
        if shuffle:
            # Phase 116: refresh reshuffles (similar_to is exempt —
            # its ranking is the point there).
            random.Random(shuffle).shuffle(ranked)
        rows = ranked[cursor:cursor + limit]
        next_cursor = cursor + limit \
            if cursor + limit < len(ranked) else None
    # Phase 38: batched view counts + liked set for the whole page.
    counts = {}
    copy_counts = {}
    dl_counts = {}
    liked_set = set()
    saved_set = set()
    if rows:
        ids = [d.id for d in rows]
        counts = {did: n for did, n in db.query(
            models.DesignView.design_id, func.count()).filter(
            models.DesignView.design_id.in_(ids)).group_by(
            models.DesignView.design_id).all()}
        # Phase 223: batched prompt-copy + download counts, same
        # grouped-query shape as the view counts above.
        copy_counts = {did: n for did, n in db.query(
            models.DesignPromptCopy.design_id, func.count()).filter(
            models.DesignPromptCopy.design_id.in_(ids)).group_by(
            models.DesignPromptCopy.design_id).all()}
        dl_counts = {did: n for did, n in db.query(
            models.DesignDownload.design_id, func.count()).filter(
            models.DesignDownload.design_id.in_(ids)).group_by(
            models.DesignDownload.design_id).all()}
        liked_set = {l.design_id for l in db.query(
            models.DesignLike).filter_by(
            user_id=user.telegram_id).filter(
            models.DesignLike.design_id.in_(ids)).all()}
        saved_set = {s.design_id for s in db.query(
            models.DesignSave).filter_by(
            user_id=user.telegram_id).filter(
            models.DesignSave.design_id.in_(ids)).all()}
    return {"designs": [_design_dict(db, d, user,
                                     views=counts.get(d.id, 0),
                                     prompt_copies=copy_counts.get(d.id, 0),
                                     downloads=dl_counts.get(d.id, 0),
                                     liked=d.id in liked_set,
                                     saved=d.id in saved_set)
                        for d in rows],
            "next_cursor": next_cursor}


@app.post("/designs/upload")
async def upload_design(request: Request,
                        prompt: str = Form(""),
                        file: UploadFile = File(...),
                        x_upload_id: str = Header(default=""),
                        x_init_data: str = Header(default=""),
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    # Phase 34 (owner directive, supersedes the Phase 25 rule):
    # designs are posted ONLY from the admin's own account — no
    # acting-as, not even as Official. The gallery never shows who
    # posted: _design_dict reports only the platform identity, and
    # the Design row stores no uploader at all, so the admin's
    # personal id and name appear nowhere in the Design tab.
    real_id = getattr(user, "_real_id", user.telegram_id)
    if user.telegram_id not in settings.ADMIN_IDS \
            or real_id != user.telegram_id:
        raise HTTPException(
            403, "Designs can be posted only from the admin account")
    # Phase 312 (audit #4/#5): TOTP + freshness like the Admin
    # Panel, and classify BEFORE the upload helper — a video
    # must be refused before the helper schedules its background
    # job that would post it to the feed.
    _require_totp(user.telegram_id)
    _require_admin_fresh(request, x_init_data, user_id=user.telegram_id)
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(400, "Designs must be images only")
    _enforce_rate("upload", f"u{user.telegram_id}")
    _tok = _upload_screen.set(False)
    try:
        kind, file_id = await _telegram_upload_or_400(
            user, file, prompt.strip())
    finally:
        _upload_screen.reset(_tok)
    if kind != "photo":
        raise HTTPException(400, "Designs must be images only")
    design = models.Design(image_file_id=file_id,
                           prompt=prompt.strip()[:10000])
    db.add(design)
    db.commit()
    db.refresh(design)
    body = _design_dict(db, design, user)
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/designs/{design_id}/edit")
async def edit_design(design_id: int,
                      request: Request,
                      prompt: str = Form(None),
                      file: UploadFile = File(None),
                      x_upload_id: Optional[str] = Header(None),
                      x_init_data: str = Header(default=""),
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Phase 46 (owner: designs must be editable as needed).
    The admin — from his own account only, the same Phase 34
    rule as posting — can fix a design's prompt text and/or
    replace its image after posting. Likes and views stay."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    real_id = getattr(user, "_real_id", user.telegram_id)
    if user.telegram_id not in settings.ADMIN_IDS \
            or real_id != user.telegram_id:
        raise HTTPException(
            403, "Designs can be edited only from the admin account")
    # Phase 312 (audit #4/#5): TOTP + freshness; classify a
    # replacement file before the upload helper (see upload).
    _require_totp(user.telegram_id)
    _require_admin_fresh(request, x_init_data, user_id=user.telegram_id)
    if file is not None and tgupload.classify(
            file.content_type or "", file.filename or "") != "photo":
        raise HTTPException(400, "Designs must be images only")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    if prompt is None and file is None:
        raise HTTPException(400, "Nothing to change")
    if file is not None:
        _enforce_rate("upload", f"u{user.telegram_id}")
        _tok = _upload_screen.set(False)
        try:
            kind, file_id = await _telegram_upload_or_400(
                user, file, (prompt or design.prompt or "")[:10000])
        finally:
            _upload_screen.reset(_tok)
        if kind != "photo":
            raise HTTPException(400, "Designs must be images only")
        design.image_file_id = file_id
    if prompt is not None:
        design.prompt = prompt.strip()[:10000]
    _audit(db, user, "design_edit", detail=f"design {design_id}")
    db.commit()
    db.refresh(design)
    body = _design_dict(db, design, user)
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/designs/{design_id}/like")
def like_design(design_id: int,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    _enforce_rate("design_like", f"u{user.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    existing = db.query(models.DesignLike).filter_by(
        design_id=design_id, user_id=user.telegram_id).first()
    if existing:
        db.delete(existing)
        design.like_count = max(0, design.like_count - 1)
        liked = False
    else:
        db.add(models.DesignLike(design_id=design_id,
                                 user_id=user.telegram_id))
        design.like_count += 1
        liked = True
    db.commit()
    return {"liked": liked, "like_count": design.like_count}


@app.post("/designs/{design_id}/view")
def view_design(design_id: int,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Phase 31: record a UNIQUE design view — fired when a member
    opens the detail sheet. One row per (design, viewer)."""
    _enforce_rate("view", f"u{user.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    counted = _record_view(db, models.DesignView, design.id,
                           user.telegram_id)
    return {"views": db.query(models.DesignView).filter_by(
        design_id=design.id).count(), "counted": counted}


@app.post("/designs/{design_id}/copy-prompt")
def copy_design_prompt(design_id: int,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 223: record a UNIQUE prompt copy — fired when a member
    taps Copy Prompt in the detail sheet. One row per (design,
    member); the sheet's count is unique members, never raw taps."""
    _enforce_rate("design_copy", f"u{user.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    counted = _record_view(db, models.DesignPromptCopy, design.id,
                           user.telegram_id)
    return {"prompt_copies": db.query(models.DesignPromptCopy)
            .filter_by(design_id=design.id).count(),
            "counted": counted}


@app.post("/designs/{design_id}/download")
def download_design(design_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    """Phase 223: record a UNIQUE download — fired when the sheet's
    Download actually starts (Telegram downloadFile confirmed, or
    the anchor fallback). The open-in-browser fallback is NOT
    counted: it cannot be observed from the client."""
    _enforce_rate("design_download", f"u{user.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    counted = _record_view(db, models.DesignDownload, design.id,
                           user.telegram_id)
    return {"downloads": db.query(models.DesignDownload)
            .filter_by(design_id=design.id).count(),
            "counted": counted}


@app.post("/designs/{design_id}/save")
def toggle_design_save(design_id: int,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 66: the 📌 button of the long-press popup — save /
    unsave a design. Saved designs appear in the Saved view."""
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    row = db.query(models.DesignSave).filter_by(
        design_id=design_id, user_id=user.telegram_id).first()
    if row is not None:
        db.delete(row)
        saved = False
    else:
        db.add(models.DesignSave(design_id=design_id,
                                 user_id=user.telegram_id))
        saved = True
    db.commit()
    return {"saved": saved, "design_id": design_id}


@app.get("/me/design-saved")
def my_design_saved(limit: int = 50, offset: int = 0,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    limit, offset = _page395(limit, offset, 50, 100)
    rows = db.query(models.Design).join(
        models.DesignSave,
        models.DesignSave.design_id == models.Design.id) \
        .filter(models.DesignSave.user_id == user.telegram_id) \
        .order_by(models.DesignSave.id.desc()).offset(offset) \
        .limit(limit + 1).all()
    return {"designs": [_design_dict(db, d, user, saved=True)
                        for d in rows[:limit]],
            "has_more": len(rows) > limit,
            "next_offset": offset + limit}


@app.post("/designs/{design_id}/share")
async def share_design(design_id: int, body: ShareIn,
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    """Phase 66: the 📤 button of the long-press popup — send a
    design to another member in-app (their Shared view + a bot
    notification), mirroring the post share."""
    _enforce_rate("share", f"u{user.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    if body.to_user_id == user.telegram_id:
        raise HTTPException(400, "You cannot share to yourself")
    target = db.get(models.User, body.to_user_id)
    if target is None:
        raise HTTPException(404, "User not found")
    if _blocked_by(db, body.to_user_id, user.telegram_id) \
            or _blocked_by(db, user.telegram_id, body.to_user_id):
        raise HTTPException(403, "This member is not available")
    db.add(models.DesignShare(design_id=design.id,
                              from_user_id=user.telegram_id,
                              to_user_id=body.to_user_id))
    db.commit()
    snippet = (design.prompt or "")[:80]
    await notify.notify_user(
        db, body.to_user_id, "share",
        f"\U0001F3A8 {user.first_name} shared a design with you in "
        f"Nexora Social{f': {snippet}' if snippet else ''}")
    notify.record(db, body.to_user_id, "share",
                  actor_id=user.telegram_id,
                  text=f"{user.first_name} shared a design with you")
    return {"ok": True, "design_id": design.id,
            "to_user_id": body.to_user_id}


@app.get("/me/design-shared")
def my_design_shared(user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    shares = db.query(models.DesignShare).filter_by(
        to_user_id=user.telegram_id) \
        .order_by(models.DesignShare.id.desc()).limit(50).all()
    out = []
    for s in shares:
        d = db.get(models.Design, s.design_id)
        if d is None:
            continue
        sender = db.get(models.User, s.from_user_id)
        dd = _design_dict(db, d, user)
        dd["shared_by_id"] = s.from_user_id
        dd["shared_by_name"] = sender.first_name if sender else ""
        dd["shared_at"] = s.created_at.isoformat() \
            if s.created_at else None
        out.append(dd)
    return {"designs": out}


@app.delete("/designs/{design_id}")
def delete_design(design_id: int,
                  request: Request,
                  x_init_data: str = Header(default=""),
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    # Phase 184 (audit L19): delete uses the same admin-own rule
    # as upload/edit (Phase 34) — the admin's own account, no
    # act-as. The old rule needed the Official identity, so the
    # admin had to act-as Official (or use /admin/designs/{id}).
    real_id = getattr(user, "_real_id", user.telegram_id)
    if user.telegram_id not in settings.ADMIN_IDS \
            or real_id != user.telegram_id:
        raise HTTPException(
            403, "Designs can be removed only from the admin account")
    # Phase 312 (audit #4): TOTP + freshness like the Admin Panel.
    _require_totp(user.telegram_id)
    _require_admin_fresh(request, x_init_data, user_id=user.telegram_id)
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    _remove_design(db, design)
    db.commit()
    return {"ok": True, "removed": design_id}


@app.delete("/admin/designs/{design_id}")
def admin_delete_design(design_id: int,
                        admin: models.User = Depends(moderator_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    design = db.get(models.Design, design_id)
    if design is None:
        raise HTTPException(404, "Design not found")
    _remove_design(db, design)
    _audit(db, admin, "design_remove", detail=f"design {design_id}")
    db.commit()
    return {"ok": True, "removed": design_id}


# ---------------------------------------------------------------------------
# Phase 28: session revocation, audit-log view, member data rights
# (security §5/§10/§11/§13/§14)
# ---------------------------------------------------------------------------

@app.post("/admin/users/{telegram_id}/revoke-sessions")
def admin_revoke_sessions(telegram_id: int,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    """Invalidate every initData issued to this member so far (a
    leaked login string dies immediately) without banning them:
    reopening the app issues fresh initData and they are back in."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    u = db.get(models.User, telegram_id)
    if u is None:
        raise HTTPException(404, "Member not found")
    u.auth_revoked_at = datetime.utcnow()
    _audit(db, admin, "sessions_revoke", target_id=telegram_id)
    db.commit()
    return {"ok": True, "telegram_id": telegram_id}


def _parse_audit_date(value, name):
    """Parse an audit-log ?from=/?to= value (YYYY-MM-DD or full
    ISO). A bare date means the start of that day; the ?to= side
    adds a day and compares with <, so the whole day is included.
    A timezone-aware value is treated as UTC and made naive (the
    log stores naive UTC datetimes)."""
    raw = (value or "").strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, f"Invalid {name} date")
    if dt.tzinfo is not None:
        dt = dt.replace(tzinfo=None)
    return dt


@app.get("/admin/audit-log")
def admin_audit_log(action: str = "", actor: str = "",
                    from_: str = Query(default="", alias="from"),
                    to: str = "",
                    limit: int = 100, offset: int = 0,
                    admin: models.User = Depends(admin_user),
                    db: Session = Depends(get_db)):
    """Phase 142: the audit log filters by action (exact), actor
    (a Telegram id, or a username/first-name substring) and date
    range (inclusive), with limit/offset paging. All filters
    combine (AND). Invalid dates are a 400."""
    q = db.query(models.AdminAuditLog) \
        .order_by(models.AdminAuditLog.id.desc())
    if action:
        q = q.filter(models.AdminAuditLog.action == action)
    if actor:
        actor = actor.strip()
        if actor.isdigit():
            q = q.filter(models.AdminAuditLog.admin_id == int(actor))
        else:
            like = _like_pattern(actor)
            sub = db.query(models.User.telegram_id).filter(or_(
                models.User.username.ilike(like, escape="\\"),
                models.User.first_name.ilike(like, escape="\\")))
            q = q.filter(models.AdminAuditLog.admin_id.in_(sub))
    if from_:
        start = _parse_audit_date(from_, "from")
        q = q.filter(models.AdminAuditLog.created_at >= start)
    if to:
        end = _parse_audit_date(to, "to")
        if "T" not in to:
            end = end + timedelta(days=1)
            q = q.filter(models.AdminAuditLog.created_at < end)
        else:
            q = q.filter(models.AdminAuditLog.created_at <= end)
    total = q.count()
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    rows = q.offset(offset).limit(limit).all()
    nxt = offset + len(rows) if offset + len(rows) < total else None
    return {"entries": [{
        "id": r.id, "admin_id": r.admin_id, "action": r.action,
        "target_id": r.target_id, "detail": r.detail,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows], "total": total, "next_offset": nxt}


class BannedWordIn(BaseModel):
    """Phase 142: one word for the banned-word list."""
    word: str = Field(default="", max_length=64)


@app.get("/admin/banned-words")
def admin_banned_words(admin: models.User = Depends(admin_user),
                       db: Session = Depends(get_db)):
    """Phase 142: the admin-managed banned-word list, newest
    first. Admin only."""
    rows = db.query(models.BannedWord) \
        .order_by(models.BannedWord.id.desc()).all()
    return {"words": [{
        "id": r.id, "word": r.word, "added_by": r.added_by,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]}


@app.post("/admin/banned-words")
def admin_banned_word_add(body: BannedWordIn,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    """Phase 142: ban one word (lowercased, stripped). The add
    is audit-logged; a duplicate is a 400."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    word = (body.word or "").strip().lower()
    if not word:
        raise HTTPException(400, "A word is required")
    if len(word) > 64:
        raise HTTPException(400, "Word is too long")
    if db.query(models.BannedWord).filter_by(word=word).first():
        raise HTTPException(400, "That word is already banned")
    row = models.BannedWord(word=word, added_by=admin.telegram_id)
    db.add(row)
    _audit(db, admin, "banned_word_add", detail=f"word {word}")
    db.commit()
    db.refresh(row)
    return {"id": row.id, "word": row.word, "added_by": row.added_by,
            "created_at": row.created_at.isoformat()
            if row.created_at else None}


@app.delete("/admin/banned-words/{word_id}")
def admin_banned_word_remove(word_id: int,
                             admin: models.User = Depends(admin_user),
                             db: Session = Depends(get_db)):
    """Phase 142: unban one word (audit-logged)."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    row = db.get(models.BannedWord, word_id)
    if row is None:
        raise HTTPException(404, "Word not found")
    _audit(db, admin, "banned_word_remove", detail=f"word {row.word}")
    db.delete(row)
    db.commit()
    return {"ok": True, "removed": word_id}


# ---------------------------------------------------------------------------
# Phase 128: Security Log — persistent security events for the Admin
# Panel (screening rejections, rate-limit hits, rejected logins,
# denied admin routes, server errors, self-deletions).
# ---------------------------------------------------------------------------

@app.get("/admin/security-log")
def admin_security_log(kind: str = "", limit: int = 100,
                       admin: models.User = Depends(admin_user),
                       db: Session = Depends(get_db)):
    """Newest first; ?kind= filters to one of the seven kinds."""
    if kind and kind not in _SECURITY_KINDS:
        raise HTTPException(400, "Unknown security kind")
    q = db.query(models.SecurityEvent) \
        .order_by(models.SecurityEvent.id.desc())
    if kind:
        q = q.filter(models.SecurityEvent.kind == kind)
    rows = q.limit(max(1, min(limit, 200))).all()
    return {"entries": [{
        "id": r.id, "kind": r.kind, "actor_id": r.actor_id,
        "target_id": r.target_id, "detail": r.detail,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    } for r in rows]}


# ---------------------------------------------------------------------------
# Phase 130: System Health — one admin-only snapshot: live version,
# commit, uptime, database size, row counts for the key tables, and
# recent server errors (reusing the Phase 128 security_events table).
# ---------------------------------------------------------------------------
_HEALTH_TABLES = [
    ("users", models.User),
    ("posts", models.Post),
    ("designs", models.Design),
    ("comments", models.Comment),
    ("likes", models.Like),
    ("points_ledger", models.PointsLedger),
    ("messages", models.Message),
    ("security_events", models.SecurityEvent),
    ("payout_requests", models.PayoutRequest),
]


def _health_db_size_bytes():
    """Database size in bytes. Postgres: pg_database_size. SQLite:
    the size of the DATABASE_URL file. Anything else: None."""
    if engine.dialect.name == "postgresql":
        try:
            with engine.connect() as conn:
                return int(conn.execute(
                    text("SELECT pg_database_size(current_database())"))
                    .scalar())
        except Exception:
            return None
    url = settings.DATABASE_URL
    if url.startswith("sqlite:///"):
        try:
            return os.path.getsize(url[len("sqlite:///"):])
        except OSError:
            return None
    return None


def _health_version():
    """Live asset version: the first ?v=NN in the deployed
    webapp/index.html on disk (the served shell IS that file)."""
    try:
        html = (Path(__file__).resolve().parent.parent
                / "webapp" / "index.html").read_text()
    except OSError:
        return None
    m = re.search(r"\?v=(\d+)", html)
    return int(m.group(1)) if m else None


@app.get("/admin/health")
def admin_health(admin: models.User = Depends(admin_user),
                 db: Session = Depends(get_db)):
    """System Health card: version, commit, uptime, DB size, row
    counts, server errors in the last 24h + the last 5 of them."""
    commit = os.environ.get("RENDER_GIT_COMMIT") or None
    if commit:
        commit = commit[:7]
    since = datetime.utcnow() - timedelta(hours=24)
    tables = {}
    for name, model in _HEALTH_TABLES:
        tables[name] = db.query(model).count()
    errors = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "server_error",
                models.SecurityEvent.created_at >= since) \
        .count()
    recent = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "server_error") \
        .order_by(models.SecurityEvent.id.desc()).limit(5).all()
    # Phase 236: upload failures the client reported (network
    # deaths the server never sees) — same 24 h window.
    up_failures = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "upload_fail",
                models.SecurityEvent.created_at >= since) \
        .count()
    recent_up = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "upload_fail") \
        .order_by(models.SecurityEvent.id.desc()).limit(5).all()
    # Phase 345: server-side attempt evidence (received/done/
    # failed) beside the client-reported failures.
    up_attempts = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "upload_attempt",
                models.SecurityEvent.created_at >= since) \
        .count()
    recent_attempts = db.query(models.SecurityEvent) \
        .filter(models.SecurityEvent.kind == "upload_attempt") \
        .order_by(models.SecurityEvent.id.desc()).limit(5).all()
    return {
        "version": _health_version(),
        "commit": commit,
        "uptime_seconds": int(time.time() - _STARTED_AT),
        # Phase 357: p95 API latency over the last 500 requests.
        "p95_ms": _p95_ms(),
        "latency_samples": len(_HTTP_DURATIONS),
        "db_size_bytes": _health_db_size_bytes(),
        # Phase 191 (pool leak): live pool gauges — a future wedge
        # shows here as checkedout climbing toward size + overflow
        # before requests start timing out.
        "pool": pool_status(),
        "tables": tables,
        # Phase 183 (audit M18): screening must never be
        # silently off — the Admin Panel shows this warning
        # whenever the Gemini key is absent.
        "screening_active": moderation.active(),
        "screening_warning": (
            None if moderation.active() else
            "Media screening is OFF — GEMINI_API_KEY is not set; "
            "photos are posted without safety checks"),
        "errors_24h": errors,
        "recent_errors": [{
            "id": e.id, "detail": e.detail,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        } for e in recent],
        "upload_failures_24h": up_failures,
        "recent_upload_failures": [{
            "id": e.id, "detail": e.detail,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        } for e in recent_up],
        "upload_attempts_24h": up_attempts,
        "recent_upload_attempts": [{
            "id": e.id, "detail": e.detail,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        } for e in recent_attempts],
    }


# ---------------------------------------------------------------------------
# Phase 119: Control Panel — admin design list, maintenance toggle,
# app-wide announcement banner (admin-only writes, public read).
# ---------------------------------------------------------------------------

@app.get("/admin/designs")
def admin_designs(limit: int = 30,
                  admin: models.User = Depends(admin_user),
                  db: Session = Depends(get_db)):
    """Control Panel → Content: the design gallery for the admin —
    newest first, with prompts and like counts, so a design can be
    reviewed and removed from the panel. Removing still goes
    through DELETE /admin/designs/{id}."""
    rows = db.query(models.Design).order_by(models.Design.id.desc()) \
        .limit(max(1, min(limit, 50))).all()
    return {"designs": [{
        "id": d.id, "prompt": d.prompt, "like_count": d.like_count,
        "image_file_id": d.image_file_id,
        "created_at": d.created_at.isoformat() if d.created_at else None,
    } for d in rows]}


@app.get("/admin/designs/health")
async def admin_designs_health(admin: models.User = Depends(admin_user),
                               db: Session = Depends(get_db)):
    """Phase 189: which Design gallery images can Telegram still
    serve? Every design's image_file_id is checked with getFile —
    a dead file_id 404s there, so the gallery card can never
    render it (the client retries 3x, then shows tap-to-retry).
    Read-only, admin-only; capped at 100 newest designs so one
    call cannot fan out unboundedly. Without a live bot token it
    answers 503, like /media."""
    if not settings.BOT_TOKEN:
        raise HTTPException(503, "Media unavailable until the bot is live")
    rows = db.query(models.Design).order_by(
        models.Design.id.desc()).limit(100).all()
    api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}"

    async def _check(d):
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                info = await client.get(f"{api}/getFile",
                                        params={"file_id": d.image_file_id})
        except httpx.HTTPError:
            return {"id": d.id, "ok": False, "error": "upstream error"}
        if info.status_code != 200:
            return {"id": d.id, "ok": False,
                    "error": "getFile %s" % info.status_code}
        try:
            path = info.json()["result"]["file_path"]
        except (ValueError, KeyError, TypeError, AttributeError):
            return {"id": d.id, "ok": False, "error": "bad getFile body"}
        return {"id": d.id, "ok": True, "file_path": path}

    results = await asyncio.gather(*(_check(d) for d in rows))
    return {"designs": results, "checked": len(results),
            "dead": [r["id"] for r in results if not r["ok"]]}


class MaintenanceIn(BaseModel):
    on: bool


@app.get("/admin/maintenance")
def admin_maintenance_state(admin: models.User = Depends(admin_user),
                            db: Session = Depends(get_db)):
    """Control Panel → Site controls: is the site in maintenance?
    env_locked means the MAINTENANCE_MODE env var is "1" — the
    panel toggle cannot switch that off."""
    return {"maintenance": settings.MAINTENANCE_MODE == "1"
            or _maintenance_on_db(),
            "env_locked": settings.MAINTENANCE_MODE == "1"}


@app.post("/admin/maintenance")
def admin_maintenance_set(body: MaintenanceIn,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    """Flip the runtime maintenance flag (app_settings row
    "maintenance"). The env flag still wins when set; the
    middleware exempts this route, so the panel can always switch
    the site back on."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    row = db.get(models.AppSetting, "maintenance")
    if row is None:
        row = models.AppSetting(key="maintenance", value="")
        db.add(row)
    row.value = "1" if body.on else "0"
    _audit(db, admin, "maintenance_on" if body.on else "maintenance_off")
    db.commit()
    # Phase 354: the toggle updates the middleware cache itself,
    # so the flip takes effect on the very next request despite
    # the 20 s cache.
    _maintenance_cache_set(body.on)
    return {"maintenance": settings.MAINTENANCE_MODE == "1"
            or _maintenance_on_db(),
            "env_locked": settings.MAINTENANCE_MODE == "1"}


class BannerAnnouncementIn(BaseModel):
    text: str = Field(default="", max_length=256)
    title: str = Field(default="", max_length=80)
    link: str = Field(default="", max_length=256)
    on: bool = True
    clear_image: bool = False
    # Phase 327: when present (even empty), this is the full
    # banner list (max 5); absent = legacy single-banner save.
    banners: Optional[list] = None


def _nb_get(db, key):
    row = db.get(models.AppSetting, key)
    return (row.value if row is not None else "") or ""


def _nb_set(db, key, value):
    row = db.get(models.AppSetting, key)
    if row is None:
        row = models.AppSetting(key=key, value="")
        db.add(row)
    row.value = value


def _nb_clean(b):
    return {"title": (b.get("title") or "").strip()[:80],
            "text": (b.get("text") or "").strip()[:256],
            "link": (b.get("link") or "").strip()[:256],
            "image": (b.get("image") or "").strip()[:256]}


def _nb_banners(db):
    """Phase 327 banner list. Falls back to the legacy single
    banner keys, so the live Welcome banner is banner 1."""
    raw = _nb_get(db, "nb_banners")
    if raw:
        try:
            items = json.loads(raw)
        except ValueError:
            items = []
        out = [_nb_clean(b) for b in items if isinstance(b, dict)]
        out = [b for b in out
               if b["title"] or b["text"] or b["image"]][:5]
        # Legacy nb_img stays authoritative for banner 1's image
        # (pre-327 upload path wrote only that key).
        img = _nb_get(db, "nb_img")
        if img and (not out or out[0]["image"] != img):
            if out:
                out[0]["image"] = img
            else:
                out = [_nb_clean({"image": img})]
        return out
    legacy = _nb_clean({"title": _nb_get(db, "nb_title"),
                        "text": _nb_get(db, "announcement"),
                        "link": _nb_get(db, "nb_link"),
                        "image": _nb_get(db, "nb_img")})
    return [legacy] if (legacy["title"] or legacy["text"]
                        or legacy["image"]) else []


def _nb_store(db, banners):
    banners = [_nb_clean(b) for b in banners]
    banners = [b for b in banners
               if b["title"] or b["text"] or b["image"]][:5]
    _nb_set(db, "nb_banners", json.dumps(banners))
    first = banners[0] if banners else _nb_clean({})
    _nb_set(db, "announcement", first["text"])
    _nb_set(db, "nb_title", first["title"])
    _nb_set(db, "nb_link", first["link"])
    _nb_set(db, "nb_img", first["image"])
    return banners


def _banner_dict(db):
    banners = _nb_banners(db)
    on = _nb_get(db, "nb_on") != "0"
    first = banners[0] if banners else _nb_clean({})
    return {"text": first["text"] if on else "",
            "title": first["title"], "link": first["link"],
            "image": first["image"], "on": on,
            "banners": banners,
            "version": _nb_get(db, "nb_ver") or "0"}


@app.get("/announcement")
def public_announcement(db: Session = Depends(get_db)):
    """Phase 323/327 notice banners: up to 5 admin-set
    title/text/image/link banners in the strip above the Feed
    composer (carousel when 2+). Public read; only admin_user
    (TOTP) can write below."""
    return _banner_dict(db)


@app.post("/admin/announcement")
def admin_announcement_set(body: BannerAnnouncementIn,
                           admin: models.User = Depends(admin_user),
                           db: Session = Depends(get_db)):
    """Set/clear the Feed notice banners (admin only)."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if body.banners is not None:
        if len(body.banners) > 5:
            raise HTTPException(400, "At most 5 banners")
        items = []
        for b in body.banners:
            if not isinstance(b, dict):
                raise HTTPException(400, "Bad banner")
            item = _nb_clean(b)
            if item["link"] and not item["link"].startswith("https://"):
                raise HTTPException(
                    400, "Banner link must start with https://")
            items.append(item)
        banners = _nb_store(db, items)
    else:
        text = (body.text or "").strip()
        title = (body.title or "").strip()
        link = (body.link or "").strip()
        if link and not link.startswith("https://"):
            raise HTTPException(400, "Banner link must start with https://")
        banners = _nb_banners(db)
        first = banners[0] if banners else _nb_clean({})
        # Phase 324: image-only banner is valid; only an explicit
        # clear removes the image, empty title/text no longer does.
        image = "" if body.clear_image else first["image"]
        first = {"title": title, "text": text, "link": link,
                 "image": image}
        rest = banners[1:] if banners else []
        banners = _nb_store(db, [first] + rest)
    _nb_set(db, "nb_on", "1" if body.on else "0")
    # New version on every save: dismissed members see the new one.
    _nb_set(db, "nb_ver", str(int(datetime.utcnow().timestamp())))
    _audit(db, admin,
           "announcement_set" if banners else "announcement_cleared",
           detail=(banners[0]["title"] + " "
                   + banners[0]["text"])[:200] if banners else "")
    db.commit()
    return _banner_dict(db)


@app.post("/admin/banner-image")
async def admin_banner_image(file: UploadFile = File(...),
                             slot: int = Form(0),
                             admin: models.User = Depends(admin_user),
                             db: Session = Depends(get_db)):
    """Phase 323/327: banner image upload (admin only, screened).
    slot picks which of the 5 banners gets the image."""
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(400, "Banner image must be an image")
    if not 0 <= slot <= 4:
        raise HTTPException(400, "Banner slot must be 1 to 5")
    _enforce_rate("upload", f"u{admin.telegram_id}")
    _tok = _upload_screen.set(False)
    try:
        kind, file_id = await _telegram_upload_or_400(admin, file, "")
    finally:
        _upload_screen.reset(_tok)
    if kind != "photo":
        raise HTTPException(400, "Banner image must be an image")
    banners = _nb_banners(db)
    while len(banners) <= slot:
        banners.append(_nb_clean({}))
    banners[slot]["image"] = file_id
    _nb_store(db, banners)
    _nb_set(db, "nb_ver", str(int(datetime.utcnow().timestamp())))
    _audit(db, admin, "banner_image_set", detail="slot %d" % (slot + 1))
    db.commit()
    return _banner_dict(db)


# ---------------------------------------------------------------------------
# Phase 120: Verify by Username — the Control Panel section where
# the admin grants or removes the blue tick for one person by
# @username. Lookup is exact and case-insensitive, @ optional.
# ---------------------------------------------------------------------------

def _normalize_username(raw) -> str:
    """Strip whitespace and one leading @, lowercase for lookup."""
    name = (raw or "").strip()
    if name.startswith("@"):
        name = name[1:]
    return name.strip().lower()


def _verified(user) -> bool:
    """Effective blue tick (Phase 259): the flag AND, for a timed
    grant, an unexpired verified_until. NULL means permanent
    (earned tick, lifetime grant, official account, admin)."""
    if user is None or not user.is_verified:
        return False
    until = user.verified_until
    return until is None or until > datetime.utcnow()


def _add_months(dt, months):
    """Add calendar months with the stdlib only (no dateutil on
    the server): 31 Jan + 1 month = 28 Feb (29 in a leap year),
    never an overflow error."""
    month = dt.month - 1 + months
    year = dt.year + month // 12
    month = month % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


# Phase 259: admin-grant durations (owner-decided Dec 7). The key
# is what the client sends; the label is what the member is told.
_VBU_DURATIONS = {
    "7d": ("7 days", lambda now: now + timedelta(days=7)),
    "15d": ("15 days", lambda now: now + timedelta(days=15)),
    "30d": ("30 days", lambda now: now + timedelta(days=30)),
    "2mo": ("2 months", lambda now: _add_months(now, 2)),
    "3mo": ("3 months", lambda now: _add_months(now, 3)),
    "6mo": ("6 months", lambda now: _add_months(now, 6)),
    "1y": ("1 year", lambda now: _add_months(now, 12)),
    "lifetime": ("Lifetime", lambda now: None),
}


def _vbu_until(duration, now=None):
    """Resolve a duration key to its expiry (None = lifetime).
    Raises ValueError on an unknown key — the endpoint turns it
    into a 400, so a forged value can never grant a tick."""
    if duration not in _VBU_DURATIONS:
        raise ValueError(f"Unknown duration: {duration!r}")
    return _VBU_DURATIONS[duration][1](now or datetime.utcnow())


def _set_user_verified(db, admin, user, verified, until=None):
    """Shared grant/revoke core: flip the flag, audit the action.
    Used by the member toggle and by Verify by Username alike.
    Phase 259: a timed grant also sets verified_until; a revoke
    or a lifetime grant clears it (NULL = permanent)."""
    user.is_verified = bool(verified)
    user.verified_until = until if verified else None
    _audit(db, admin, "verify_grant" if verified else "verify_revoke",
           target_id=user.telegram_id)


def _vbu_card(db, u):
    """Verify-by-Username card shape (Phase 120, reused by the Phase
    253 name search): photo, name, tick status, followers, posts."""
    return {
        "telegram_id": u.telegram_id, "first_name": u.first_name,
        "username": u.username, "photo_file_id": u.photo_file_id,
        "is_verified": _verified(u),
        "verified_until": (u.verified_until.isoformat()
                           if u.verified_until else None),
        "followers": _followers_count(db, u.telegram_id),
        "posts": db.query(models.Post).filter_by(
            user_id=u.telegram_id, is_deleted=False).filter(
            models.Post.type != "repost").count(),
    }


@app.get("/admin/users/by-username/{username}")
def admin_user_by_username(username: str,
                           admin: models.User = Depends(admin_user),
                           db: Session = Depends(get_db)):
    """Control Panel -> Verify by Username: exact (case-insensitive)
    lookup for the user card — name, photo, tick status, followers,
    posts. 404 when nobody has that username."""
    name = _normalize_username(username)
    if not name:
        raise HTTPException(400, "Username cannot be empty")
    u = db.query(models.User).filter(
        func.lower(models.User.username) == name).first()
    if u is None:
        raise HTTPException(404, "No member with that username")
    return _vbu_card(db, u)


class VerifyByUsernameIn(BaseModel):
    # Phase 372: name search (Phase 253) can return members with
    # no @username; the card's telegram_id is the reliable key.
    # username stays for old clients.
    username: str = Field(default="", max_length=64)
    telegram_id: int | None = None
    action: str = Field(max_length=16)
    # Phase 259: time-limited grant duration (7d/15d/30d/2mo/3mo/
    # 6mo/1y/lifetime). Old clients send nothing and get 30d.
    duration: str = Field(default="30d", max_length=16)


@app.post("/admin/verify-by-username")
async def admin_verify_by_username(body: VerifyByUsernameIn,
                                   admin: models.User = Depends(admin_user),
                                   db: Session = Depends(get_db)):
    """Control Panel -> Verify by Username: grant or remove the blue
    tick for one person by @username. A grant/revoke that changes
    nothing is a harmless no-op (changed: False) — no audit row, no
    notification. The official account (@nexora) can never change
    through here. A real change notifies the member, like the
    verification-approval grant does. Phase 259: a grant takes a duration (7d/15d/30d/2mo/3mo/6mo/1y/lifetime, default 30d); the tick expires automatically when it ends, and an earned (permanent) tick is never downgraded to a timed one."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    if body.action not in ("grant", "revoke"):
        raise HTTPException(400, "Action must be 'grant' or 'revoke'")
    # Phase 372: prefer the searched card's telegram_id (works
    # for members without a username); fall back to @username.
    u = None
    if body.telegram_id:
        u = db.get(models.User, body.telegram_id)
    else:
        name = _normalize_username(body.username)
        if not name:
            raise HTTPException(400, "Username cannot be empty")
        u = db.query(models.User).filter(
            func.lower(models.User.username) == name).first()
    if u is None:
        raise HTTPException(404, "No member with that username")
    if u.telegram_id == OFFICIAL_ID:
        raise HTTPException(400, "The official account is always verified")
    verified = body.action == "grant"
    until = None
    label = None
    if verified:
        try:
            until = _vbu_until(body.duration)
        except ValueError:
            raise HTTPException(
                400, "Duration must be 7d, 15d, 30d, 2mo, 3mo, 6mo, "
                     "1y or lifetime")
        label = _VBU_DURATIONS[body.duration][0]
    # Phase 259: the no-op compares EFFECTIVE status, so a grant
    # to a member whose timed tick already expired re-grants,
    # while a grant to a member whose tick is permanent (earned
    # / lifetime) never downgrades it to a timed one. To change
    # the duration of a live timed tick, remove it first, then
    # grant again.
    if _verified(u) == verified:
        return {"telegram_id": u.telegram_id, "username": u.username,
                "first_name": u.first_name,
                "is_verified": _verified(u),
                "verified_until": (u.verified_until.isoformat()
                                   if u.verified_until else None),
                "changed": False}
    _set_user_verified(db, admin, u, verified, until=until)
    db.commit()
    if verified:
        if label == "Lifetime":
            text = ("The admin gave you the blue tick — it now shows "
                    "on your profile \u2713")
        else:
            text = ("The admin gave you the blue tick for " + label +
                    " — it now shows on your profile \u2713")
    else:
        text = "The admin removed the blue tick from your profile."
    notify.record(db, u.telegram_id, "verification",
                  actor_id=None, text=text)
    await notify.notify_user(db, u.telegram_id,
                             "verification", "\U0001f6e1\ufe0f Nexora Social\n" + text)
    return {"telegram_id": u.telegram_id, "username": u.username,
            "first_name": u.first_name,
            "is_verified": _verified(u),
            "verified_until": (u.verified_until.isoformat()
                               if u.verified_until else None),
            "changed": True}


def _export_payload(db: Session, user: models.User) -> dict:
    """Everything the platform holds about the caller (§11),
    shared by the download and send-to-Telegram routes."""
    me = db.get(models.User, user.telegram_id)
    posts = db.query(models.Post).filter_by(
        user_id=user.telegram_id).order_by(models.Post.id).all()
    ledger = db.query(models.PointsLedger).filter_by(
        user_id=user.telegram_id).order_by(
        models.PointsLedger.id).all()
    comments = db.query(models.Comment).filter_by(
        user_id=user.telegram_id).order_by(models.Comment.id).all()
    payload = {
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "profile": {
            "telegram_id": me.telegram_id, "username": me.username,
            "first_name": me.first_name, "bio": me.bio,
            "points_balance": me.points_balance,
            "is_verified": _verified(me),
            "country": me.country, "language_code": me.language_code,
            # Phase 366: the member's own personal information
            # belongs in their own export (nobody else's).
            "phone": getattr(me, "phone", None),
            "email": getattr(me, "email", None),
            "profession": getattr(me, "profession", None),
            "location": getattr(me, "location", None),
            "website": getattr(me, "website", None),
            "social_links": getattr(me, "social_links", None),
            "interests": getattr(me, "interests", None),
            "date_of_birth": getattr(me, "date_of_birth", None),
            "created_at": me.created_at.isoformat()
            if me.created_at else None,
        },
        "posts": [{
            "id": p.id, "type": p.type, "caption": p.caption,
            "media_file_id": p.media_file_id,
            "like_count": p.like_count,
            "comment_count": p.comment_count,
            "is_deleted": bool(p.is_deleted),
            "created_at": p.created_at.isoformat()
            if p.created_at else None,
        } for p in posts],
        "comments": [{
            "id": cm.id, "post_id": cm.post_id, "text": cm.text,
            "created_at": cm.created_at.isoformat()
            if cm.created_at else None,
        } for cm in comments],
        "points_ledger": [{
            "id": e.id, "amount": e.amount, "reason": e.reason,
            "ref_id": e.ref_id,
            "created_at": e.created_at.isoformat()
            if e.created_at else None,
        } for e in ledger],
        "following": [f.following_id for f in db.query(
            models.Follow).filter_by(follower_id=user.telegram_id)],
        "followers": [f.follower_id for f in db.query(
            models.Follow).filter_by(following_id=user.telegram_id)],
    }
    return payload


@app.get("/me/export")
def my_export(user: models.User = Depends(current_user),
              db: Session = Depends(get_db)):
    """The member's copy of their own data, as a JSON download."""
    _enforce_rate("export", f"u{user.telegram_id}")
    return JSONResponse(
        content=_export_payload(db, user),
        headers={"Content-Disposition":
                 "attachment; filename=nexora-export.json"})


@app.post("/me/export/send")
async def my_export_send(user: models.User = Depends(current_user),
                         db: Session = Depends(get_db)):
    """Phase 100 (owner: "Data Control থেকে ডাটা এক্সপোর্ট হয়না"):
    the export endpoints existed since Phase 28 but the app never
    had a single export button — this route plus the Download
    button in the new Data Control card are the member-facing fix.
    Sending the file through the bot chat is the reliable route on
    phones, where a WebView blob download can silently fail."""
    _enforce_rate("export", f"u{user.telegram_id}")
    data = json.dumps(_export_payload(db, user), ensure_ascii=False,
                      indent=1).encode("utf-8")
    sent = await notify.send_document(
        user.telegram_id, "nexora-export.json", data,
        caption="🗂️ Your Nexora data export — profile, posts, "
                "comments, points history and follow lists.")
    return {"sent": bool(sent)}


# --------------------------------------------------------- Phase 107 --
# Full-site backup + restore (owner: "Admin আইডিতে ... পুরো সাইটের
# এটুজেড ডাটা ডাউনলোডও আপলোড করে রাখা যাবে"). Admin-only. The
# backup is every row of every table, IDs preserved, so a restore
# brings back the same users (names, bios, points), posts, comments,
# likes, follows, designs and messages — A to Z. Media bytes live
# on Telegram's servers (PRD §7); the backup keeps the file_ids,
# so photos/videos come back through those references.
_BACKUP_TABLES = [
    ("users", models.User),
    ("posts", models.Post),
    ("designs", models.Design),
    ("likes", models.Like),
    ("comments", models.Comment),
    ("follows", models.Follow),
    ("referrals", models.Referral),
    ("points_ledger", models.PointsLedger),
    ("reports", models.Report),
    ("notifications_log", models.NotificationLog),
    ("saved_posts", models.SavedPost),
    ("saved_collections", models.SavedCollection),
    ("saved_collection_posts", models.SavedCollectionPost),
    ("post_shares", models.PostShare),
    ("daily_claims", models.DailyClaim),
    # Phase 180 (audit M24): durable follow records for follow3.
    ("task_follow_events", models.TaskFollowEvent),
    ("user_activity", models.UserActivity),
    ("ad_events", models.AdEvent),
    ("app_settings", models.AppSetting),
    ("notifications", models.Notification),
    ("verification_requests", models.VerificationRequest),
    ("design_likes", models.DesignLike),
    ("admin_audit_logs", models.AdminAuditLog),
    ("user_blocks", models.UserBlock),
    ("mutes", models.Mute),
    ("post_views", models.PostView),
    ("design_views", models.DesignView),
    ("design_saves", models.DesignSave),
    ("design_shares", models.DesignShare),
    # Phase 223: design stat events — unique prompt copies/downloads.
    ("design_prompt_copies", models.DesignPromptCopy),
    ("design_downloads", models.DesignDownload),
    ("messages", models.Message),
    ("stories", models.Story),
    ("story_views", models.StoryView),
    # Phase 123: creator tools — drafts, comment likes, polls.
    ("drafts", models.Draft),
    ("comment_likes", models.CommentLike),
    ("polls", models.Poll),
    ("poll_options", models.PollOption),
    ("poll_votes", models.PollVote),
    # Phase 127: crypto payout requests.
    ("payout_requests", models.PayoutRequest),
    # Phase 128: persistent security log.
    ("security_events", models.SecurityEvent),
    # Phase 131: broadcast history.
    ("broadcasts", models.Broadcast),
    # Phase 133: Stars tips.
    ("tips", models.Tip),
    # Phase 135: scheduled posts.
    ("scheduled_posts", models.ScheduledPost),
    # Phase 136: private-account follow requests.
    ("follow_requests", models.FollowRequest),
    # Phase 138: DM message reactions.
    ("message_reactions", models.MessageReaction),
    # Phase 140: hashtag follows.
    ("hashtag_follows", models.HashtagFollow),
    # Phase 142: banned-word list.
    ("banned_words", models.BannedWord),
    # Phase 151: blood requests.
    ("blood_requests", models.BloodRequest),
    # Phase 158: skill swap entries.
    ("skill_entries", models.SkillEntry),
    # Phase 170: @mentions.
    ("mentions", models.Mention),
    ("post_media", models.PostMedia),
    # Phase 172: story highlights.
    ("story_highlights", models.StoryHighlight),
    ("highlight_stories", models.HighlightStory),
    # Phase 199: member portfolios + work samples.
    ("portfolios", models.Portfolio),
    ("portfolio_items", models.PortfolioItem),
    # Phase 203: museum_items is RETAINED but unused — the
    # Museum was removed Nov 28, 2026, but _restore_backup
    # rejects backups with unknown tables, so dropping this
    # entry would make every backup since ?v=201
    # unrestorable (Phase 169 precedent: via_inbox).
    ("museum_items", models.MuseumItem),
    ("game_plane_scores", models.GamePlaneScore),
    # Phase 230: personal habit tracker — habits + daily ticks.
    ("habits", models.Habit),
    ("habit_ticks", models.HabitTick),
    # Phase 258: Services marketplace bookings.
    ("service_requests", models.ServiceRequest),
    # Phase 260: Weekly Challenge — completions + 20s watch events.
    ("challenge_completions", models.ChallengeCompletion),
    ("challenge_watch_events", models.ChallengeWatchEvent),
    # Phase 269: 90-day check-in challenge — day rows + USD ledger.
    ("challenge90_days", models.Challenge90Day),
    ("challenge90_ledger", models.Challenge90Ledger),
    # Phase 286: admin announcements + per-member read rows.
    ("announcements", models.Announcement),
    ("announcement_reads", models.AnnouncementRead),
    # Phase 295: onboarding section-guide drip state.
    ("onboarding_drips", models.OnboardingDrip),
    # Phase 308: profile-view rows (who viewed whose profile).
    ("profile_views", models.ProfileView),
    # Phase 365: collaborative stories + members.
    ("collab_stories", models.CollabStory),
    ("collab_members", models.CollabMember),
    ("job_queue", models.JobQueue),
    ("idempotency_keys", models.IdempotencyKey),
    ("botixa_profiles", models.BotixaProfile),
    ("botixa_matches", models.BotixaMatch),
    ("code_uploads402", models.CodeUpload402),
]
_BACKUP_MODELS = {name: m for name, m in _BACKUP_TABLES}
_BACKUP_MAX_BYTES = 50 * 1024 * 1024


def _row_to_dict(row):
    out = {}
    for c in row.__table__.columns:
        v = getattr(row, c.name)
        if isinstance(v, datetime):
            v = v.isoformat()
        out[c.name] = v
    return out


def _backup_fernet():
    """Phase 164 (M2): Fernet cipher for backup payloads, keyed by
    the owner-held BACKUP_ENCRYPTION_KEY env var. None when the key
    is absent or malformed — backups then stay plaintext (loudly)."""
    key = getattr(settings, "BACKUP_ENCRYPTION_KEY", "") or ""
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode())
    except Exception:
        sec_log.warning("BACKUP_ENCRYPTION_KEY is set but not a valid "
                        "Fernet key — backups stay unencrypted")
        return None


def _backup_pack(payload: dict, prefix="nexora-full-backup"):
    """Phase 164 (M2): serialize a backup payload; encrypt it when a
    key is configured. Returns (bytes, filename, encrypted)."""
    data = json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")
    cipher = _backup_fernet()
    stamp = datetime.utcnow().strftime("%Y-%m-%d")
    if cipher is None:
        # Phase 317: fail closed — a configured-but-malformed key
        # must never silently produce a plaintext backup.
        if getattr(settings, "BACKUP_ENCRYPTION_KEY", ""):
            raise HTTPException(
                500, "Backup encryption key is invalid — "
                     "refusing to write a plaintext backup")
        return data, prefix + "-" + stamp + ".json", False
    return cipher.encrypt(data), prefix + "-" + stamp + ".json.enc", True


def _backup_unpack(raw):
    """Phase 164 (M2) + Phase 181 (audit M7): Fernet tokens start
    with the version byte 0x80 (base64 'gAAAAA') and are
    decrypted; anything else is plaintext JSON — accepted ONLY
    when no key is configured (backups are plaintext then, and
    pre-164 plaintext backups exist). When a key IS configured,
    restores are encrypted-only: a plaintext payload has no
    authenticity check and is rejected with 400. Raises 400 on
    bad input."""
    if isinstance(raw, str):
        raw = raw.encode()
    if raw[:6] == b"gAAAAA":
        cipher = _backup_fernet()
        if cipher is None:
            raise HTTPException(
                400, "This backup is encrypted — set "
                     "BACKUP_ENCRYPTION_KEY on the server to restore it")
        try:
            raw = cipher.decrypt(raw)
        except Exception:
            raise HTTPException(400, "Could not decrypt this backup — "
                                     "wrong key?")
    elif _backup_fernet() is not None:
        # Phase 181 (audit M7): encrypted-only while a key is
        # configured — see the docstring.
        raise HTTPException(
            400, "Encrypted backup required — this server has "
                 "BACKUP_ENCRYPTION_KEY configured")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(400, "Backup must be a JSON object")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Backup must be a JSON object")
    return payload


def _backup_payload(db: Session) -> dict:
    tables = {}
    for name, model in _BACKUP_TABLES:
        pk = list(model.__table__.primary_key.columns)[0].name
        rows = db.query(model).order_by(getattr(model, pk)).all()
        tables[name] = [_row_to_dict(r) for r in rows]
    return {
        "format": "nexora-backup",
        "version": 1,
        "exported_at": datetime.utcnow().isoformat() + "Z",
        "tables": tables,
    }


def _restore_order_rows(model, rows):
    """Order one table's rows so intra-table (self-referential) FK
    references resolve before insert. Phase 193: the backup is
    PK-ordered, but a self-reference can point UP that order — a
    member whose referrer sorts after him (Niloy 5177124392 names
    referrer 6398367372) — and Postgres enforces the FK per row
    inside the single executemany INSERT, so the whole restore
    400d. Topologically sort each table's rows by its own
    self-referential FKs (any column whose FK target is the same
    table), so a row lands only after the rows it names. Returns
    (ordered_rows, deferred): deferred is a list of
    (pk_value, {self-ref column: original value}) for rows in a
    true cycle — they go in with the self-referencing FK
    temporarily NULL and are UPDATEed to their real values after
    the insert, so no data is ever dropped or skipped."""
    table = model.__table__
    pk = list(table.primary_key.columns)[0].name
    self_refs = []
    for col in table.columns:
        for fk in col.foreign_keys:
            if fk.column.table is table:
                self_refs.append((col.name, fk.column.name))
    if not self_refs or len(rows) < 2:
        return rows, []
    by_target = {}
    for i, row in enumerate(rows):
        for _local, target in self_refs:
            by_target.setdefault((target, row.get(target)), []).append(i)
    n = len(rows)
    deps = [set() for _ in range(n)]
    dependents = [[] for _ in range(n)]
    for i, row in enumerate(rows):
        for local, target in self_refs:
            val = row.get(local)
            if val is None:
                continue
            for j in by_target.get((target, val), []):
                if j != i and j not in deps[i]:
                    deps[i].add(j)
                    dependents[j].append(i)
    ready = [i for i in range(n) if not deps[i]]
    heapq.heapify(ready)
    order = []
    remaining = set(range(n))
    while ready:
        i = heapq.heappop(ready)
        order.append(i)
        remaining.discard(i)
        for k in dependents[i]:
            deps[k].discard(i)
            if not deps[k] and k in remaining:
                heapq.heappush(ready, k)
    ordered = [rows[i] for i in order]
    deferred = []
    for i in sorted(remaining):
        row = rows[i]
        original = {local: row[local] for local, _t in self_refs
                    if row.get(local) is not None}
        if not original:
            ordered.append(row)
            continue
        for local in original:
            if not table.columns[local].nullable:
                raise HTTPException(
                    400, f"Table {model.__tablename__}: backup has a "
                         "circular self-reference that cannot be restored")
        nulled = dict(row)
        for local in original:
            nulled[local] = None
        ordered.append(nulled)
        deferred.append((row[pk], original))
    return ordered, deferred


def _restore_backup(db: Session, payload: dict) -> dict:
    """Validate, then wipe + re-insert every table in one
    transaction. Raises HTTPException on any bad input; the caller
    rolls back on failure, so a bad file never half-restores."""
    if not isinstance(payload, dict):
        raise HTTPException(400, "Backup must be a JSON object")
    if payload.get("format") != "nexora-backup":
        raise HTTPException(400, "Not a Nexora backup file")
    if payload.get("version") != 1:
        raise HTTPException(400, "Unsupported backup version")
    tables = payload.get("tables")
    if not isinstance(tables, dict):
        raise HTTPException(400, "Backup has no tables")
    unknown = set(tables) - set(_BACKUP_MODELS)
    if unknown:
        raise HTTPException(
            400, "Unknown tables in backup: " + ", ".join(sorted(unknown)))
    # Validate every row before touching the database.
    cleaned = {}
    for name, rows in tables.items():
        model = _BACKUP_MODELS[name]
        cols = {c.name: c for c in model.__table__.columns}
        pk = list(model.__table__.primary_key.columns)[0].name
        if not isinstance(rows, list):
            raise HTTPException(400, f"Table {name} must be a list")
        out_rows = []
        for r in rows:
            if not isinstance(r, dict) or pk not in r:
                raise HTTPException(
                    400, f"Table {name}: every row needs its id ({pk})")
            extra = set(r) - set(cols)
            if extra:
                raise HTTPException(
                    400, "Table " + name + ": unknown columns "
                         + ", ".join(sorted(extra)))
            row = {}
            for k, v in r.items():
                col = cols[k]
                if col.type.python_type is datetime and isinstance(v, str):
                    dt = datetime.fromisoformat(
                        v[:-1] + "+00:00") if v.endswith("Z") \
                        else datetime.fromisoformat(v)
                    row[k] = dt.replace(tzinfo=None)
                else:
                    row[k] = v
            out_rows.append(row)
        cleaned[name] = out_rows
    counts = {}
    # Delete children first, then parents.
    for name, model in reversed(_BACKUP_TABLES):
        db.query(model).delete()
    # Insert parents first (users before everything that references
    # them). Within a table, rows are ordered so self-referential
    # FKs resolve: the backup is PK-ordered, but a self-reference
    # can point UP that order (a member whose referrer sorts after
    # him), and Postgres enforces the FK per row inside the single
    # executemany INSERT — Phase 193. Cyclic rows go in with the
    # self-referencing FK NULL and are UPDATEed back afterwards.
    for name, model in _BACKUP_TABLES:
        rows = cleaned.get(name, [])
        if rows:
            ordered, deferred = _restore_order_rows(model, rows)
            db.execute(model.__table__.insert(), ordered)
            if deferred:
                pk = list(model.__table__.primary_key.columns)[0].name
                for pk_val, fk_vals in deferred:
                    db.execute(
                        model.__table__.update()
                        .where(getattr(model, pk) == pk_val)
                        .values(**fk_vals))
        counts[name] = len(rows)
    # Postgres sequences sit behind explicit ids — move them past
    # the restored max, or the next insert collides. (SQLite tracks
    # the max itself, so this runs on Postgres only.)
    if db.bind.dialect.name == "postgresql":
        for name, model in _BACKUP_TABLES:
            pk = list(model.__table__.primary_key.columns)[0]
            if pk.type.python_type is int:
                db.execute(text(
                    "SELECT setval(pg_get_serial_sequence("
                    f"'{model.__tablename__}', '{pk.name}'), "
                    f"GREATEST(COALESCE((SELECT MAX({pk.name}) "
                    f"FROM {model.__tablename__}), 0), 1))"))
    return counts


@app.get("/admin/backup")
def admin_backup(request: Request,
                 x_init_data: str = Header(default=""),
                 admin: models.User = Depends(admin_user),
                 db: Session = Depends(get_db)):
    """Admin-only full-site backup download (Phase 107; Phase 164:
    encrypted with BACKUP_ENCRYPTION_KEY when configured).
    Phase 181 (audit H11): a full-DB download needs fresh 5-minute
    step-up, like the TOTP setup GET — the 24 h window alone is not
    enough for the whole database. Other admin GETs stay on the
    24 h window (documented residual)."""
    _require_admin_fresh(request, x_init_data, force=True,
                         user_id=admin.telegram_id)
    _enforce_rate("backup", f"a{admin.telegram_id}")
    payload = _backup_payload(db)
    total = sum(len(v) for v in payload["tables"].values())
    data, fname, encrypted = _backup_pack(payload)
    _audit(db, admin, "backup_download",
           detail=f"{total} rows across {len(payload['tables'])} tables"
                  + (" (encrypted)" if encrypted else " (plaintext — no key)"))
    db.commit()
    if encrypted:
        return Response(content=data, media_type="application/octet-stream",
                        headers={"Content-Disposition":
                                 f"attachment; filename={fname}"})
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f"attachment; filename={fname}"})


@app.post("/admin/backup/send")
async def admin_backup_send(admin: models.User = Depends(admin_user),
                            db: Session = Depends(get_db)):
    """Send the full backup to the admin's bot chat (Phase 107) —
    the reliable route on phones, same as the Phase 100 export.
    Phase 164: encrypted with BACKUP_ENCRYPTION_KEY when configured."""
    _enforce_rate("backup", f"a{admin.telegram_id}")
    payload = _backup_payload(db)
    data, fname, encrypted = _backup_pack(payload)
    if not encrypted:
        sec_log.warning("backup sent UNENCRYPTED to admin %s — set "
                        "BACKUP_ENCRYPTION_KEY", admin.telegram_id)
    sent = await notify.send_document(
        admin.telegram_id, fname, data,
        caption="💾 Nexora full-site backup — every user, post, "
                "comment, like, follow, design and message. Keep "
                "this file safe: anyone holding it holds the whole "
                "database." + (" 🔐 Encrypted — keep your key safe."
                               if encrypted else ""))
    if sent:
        # Phase 132: a backup sent to Telegram counts as a backup
        # taken — the backup-status endpoint reads the audit log.
        _audit(db, admin, "backup_send",
               detail=f"{len(data)} bytes"
                      + (" (encrypted)" if encrypted else ""))
        db.commit()
    return {"sent": bool(sent)}


class RestoreIn(BaseModel):
    confirm: str
    backup: Optional[dict] = None
    # Phase 164: an encrypted backup file's raw text (a Fernet token).
    backup_encrypted: Optional[str] = None


@app.post("/admin/restore")
def admin_restore(body: RestoreIn,
                  x_act_as: str = Header(default=""),
                  admin: models.User = Depends(admin_user),
                  db: Session = Depends(get_db)):
    """Restore the whole site from a backup file (Phase 107).
    Guarded: admin-only, never while acting as another account,
    typed RESTORE, format/version/column validation up front, one
    transaction (a bad file rolls back clean), audit-logged.
    Phase 164: accepts encrypted backups too (decrypted server-side
    with BACKUP_ENCRYPTION_KEY)."""
    if x_act_as:
        raise HTTPException(
            400, "Switch back to your own account to restore")
    if body.confirm != "RESTORE":
        raise HTTPException(400, "Type RESTORE to confirm the restore")
    # Phase 181 (audit M7): the budget runs FIRST — before any
    # size check, decrypt or unpack — so repeated huge payloads
    # cannot burn CPU unthrottled. (The cheap confirm / act-as
    # guards above it stay first: a mistyped confirmation is
    # not a restore attempt.)
    _enforce_rate("restore", f"a{admin.telegram_id}")
    if body.backup_encrypted:
        if len(body.backup_encrypted) > _BACKUP_MAX_BYTES:
            raise HTTPException(413, "Backup file is too large (max 50 MB)")
        payload = _backup_unpack(body.backup_encrypted)
    elif body.backup is not None:
        # Phase 181 (audit M7): encrypted-only when a key is
        # configured — _backup_unpack enforces the same rule for
        # the string path. Without a key, plaintext is the only
        # format backups come in, so it stays accepted.
        if _backup_fernet() is not None:
            raise HTTPException(
                400, "Encrypted backup required — this server has "
                     "BACKUP_ENCRYPTION_KEY configured")
        if len(json.dumps(body.backup, ensure_ascii=False)) > _BACKUP_MAX_BYTES:
            raise HTTPException(413, "Backup file is too large (max 50 MB)")
        payload = body.backup
    else:
        raise HTTPException(400, "Pick a backup file first")
    try:
        counts = _restore_backup(db, payload)
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(400, "Restore failed — nothing was changed")
    total = sum(counts.values())
    if body.backup is not None:
        # Phase 181 (audit M7): plaintext restores happen only
        # when no key is configured — loud, and on the audit row.
        sec_log.warning(
            "plaintext backup restored by admin %s — no "
            "BACKUP_ENCRYPTION_KEY configured", admin.telegram_id)
    _audit(db, admin, "backup_restore",
           detail=f"{total} rows across {len(counts)} tables"
                  + (" (plaintext — no key configured)"
                     if body.backup is not None else ""))
    db.commit()
    return {"restored": counts}


@app.get("/admin/backup-status")
def admin_backup_status(admin: models.User = Depends(admin_user),
                        db: Session = Depends(get_db)):
    """Phase 132: when was the last backup / restore? Derived from
    the audit log — the newest backup_download / backup_send /
    auto_backup_send entry (kind download, send or auto) and the
    newest backup_restore entry. Phase 181 (audit M8): a working
    daily auto-backup counts as a backup, so the panel stops
    warning ">7 days — take one now" when only auto-backups ran.
    Each is null when no such entry exists yet. No new table."""
    last_backup = db.query(models.AdminAuditLog) \
        .filter(models.AdminAuditLog.action.in_(
            ("backup_download", "backup_send",
             "auto_backup_send"))) \
        .order_by(models.AdminAuditLog.id.desc()).first()
    last_restore = db.query(models.AdminAuditLog) \
        .filter(models.AdminAuditLog.action == "backup_restore") \
        .order_by(models.AdminAuditLog.id.desc()).first()
    return {
        "last_backup_at": last_backup.created_at.isoformat()
            if last_backup and last_backup.created_at else None,
        "last_backup_kind": (
            "download" if last_backup.action == "backup_download"
            else "auto" if last_backup.action == "auto_backup_send"
            else "send") if last_backup else None,
        "last_restore_at": last_restore.created_at.isoformat()
            if last_restore and last_restore.created_at else None,
        "last_auto_backup_at": (
            _auto_backup_last_run(db).isoformat()
            if _auto_backup_last_run(db) else None),
        # Phase 184 (audit L6): a backup taken while the key is
        # absent/malformed is PLAINTEXT — the Admin Panel shows
        # this flag as a warning card (the download audit log
        # already said so, but the admin could not see it).
        # Backup behaviour itself is unchanged.
        "plaintext_warning": _backup_fernet() is None,
    }


class AutoBackupIn(BaseModel):
    enabled: bool


@app.get("/admin/auto-backup")
def admin_auto_backup_status(admin: models.User = Depends(admin_user),
                             db: Session = Depends(get_db)):
    """Phase 141: auto-backup status — enabled, last successful
    auto send, next due time. Admin-only."""
    last = _auto_backup_last_run(db)
    enabled = _auto_backup_enabled(db)
    nxt = _auto_backup_next_due(db) if enabled else None
    return {
        "enabled": enabled,
        "last_auto_backup_at": last.isoformat() if last else None,
        "next_due_at": nxt.isoformat() if nxt else None,
    }


@app.post("/admin/auto-backup")
def admin_auto_backup_set(body: AutoBackupIn,
                          admin: models.User = Depends(admin_user),
                          db: Session = Depends(get_db)):
    """Phase 141: flip the daily auto-backup on/off (admin-only).
    The setting lives in app_settings, so it rides the normal
    backup and survives restarts."""
    _enforce_rate("admin_mutation", f"a{admin.telegram_id}")
    _set_app_setting(db, "auto_backup_enabled",
                     "1" if body.enabled else "0")
    _audit(db, admin,
           "auto_backup_enabled" if body.enabled
           else "auto_backup_disabled")
    db.commit()
    return admin_auto_backup_status(admin, db)


class DeleteAccountIn(BaseModel):
    confirm: str


@app.post("/me/delete-account")
def my_delete_account(body: DeleteAccountIn,
                      x_act_as: str = Header(default=""),
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    """Permanent self-service account deletion (§5/§11): the same
    complete wipe the admin delete performs. Guarded three ways: an
    explicit typed confirmation, never while acting as another
    account, and never for the official account."""
    if x_act_as:
        raise HTTPException(
            400, "Switch back to your own account to delete it")
    if user.telegram_id == OFFICIAL_ID:
        raise HTTPException(
            400, "The official account cannot be deleted")
    if body.confirm != "DELETE":
        raise HTTPException(
            400, "Type DELETE to confirm account deletion")
    target = db.get(models.User, user.telegram_id)
    _wipe_member(db, target)
    db.commit()
    sec_log.warning("member self-deleted account %s",
                    user.telegram_id)
    log_security_event(db, "account_delete",
                       actor_id=user.telegram_id,
                       detail=f"Member {user.telegram_id} deleted "
                              "their account")
    return {"ok": True, "deleted": user.telegram_id}


def _media_allowlist_ct(ct):
    """Phase 280 (audit L1): /media Content-Type allowlist (defense in
    depth). The proxy copied Telegram's upstream content-type verbatim;
    a scriptable type served from the app origin could execute in the
    Mini App WebView. Only image/*, video/* and audio/* pass through
    (Phase 351: audio/* so DM voice notes play as audio instead of
    depending on browser sniffing of an octet-stream attachment;
    audio is not scriptable); anything else answers
    application/octet-stream (served with Content-Disposition:
    attachment by the callers). Parameters (e.g. charset) are
    stripped — they carry nothing for images."""
    if ct:
        base = ct.split(";", 1)[0].strip().lower()
        if base.startswith("image/") or base.startswith("video/") \
                or base.startswith("audio/"):
            return base
    return "application/octet-stream"


@app.get("/media/{file_id}")
async def media_proxy(file_id: str, request: Request):
    """Stream a Telegram-hosted file to the Mini App. The bot token is used
    only in server-side requests and never appears in a client-visible URL.
    Phase 164 (P1): access needs a user-bound 1-hour token AND the
    file must be visible to that member (same rules as the feed) —
    a bare file_id, or another member's token, answers 404. Needs a
    live token, so this path is verified at deploy time; without a
    token it answers 503.

    The upstream response is opened HERE (not inside an `async with` that
    exits before the body streams — that closed-client bug silently broke
    every posted image) and its lifetime is tied to the body generator.
    Range requests are forwarded so video seeking works in reels.

    Phase 191 (pool leak): the DB session is short-lived (auth +
    visibility only) — the stream below holds no connection. The
    old code held one for the whole download + stream and wedged
    the 15-connection pool (Nov 26 outage)."""
    if not settings.BOT_TOKEN:
        raise HTTPException(503, "Media unavailable until the bot is live")
    # Phase 164 (P1): the token is bound to one member and one hour,
    # and it honours revocation — a leaked token dies with the session.
    # Phase 229 (audit #19): the token never rides in the URL
    # (a token in the URL would land in Render access logs). It
    # arrives as an X-Media-Token header (fetch callers) or the
    # nx_mt cookie /auth sets (img/video/audio tags cannot send
    # headers). Phase 249: the one-deploy query-param fallback
    # is gone — a token in the URL is ignored, not accepted.
    _mt = (request.headers.get("x-media-token")
           or request.cookies.get("nx_mt") or "")
    checked = _media_token_ok(_mt)
    if checked is None:
        raise HTTPException(401, "Media token missing or expired")
    viewer_id, issued_at = checked
    # Phase 191 (pool leak): the DB session lives ONLY for the auth
    # + visibility checks below. The old code took Depends(get_db),
    # and FastAPI closes a yield-dependency only after the
    # StreamingResponse finishes — so every /media request held a
    # pool connection for the whole Telegram download + client
    # stream (up to 90s). A gallery page fires ~10 concurrent
    # /media requests and wedged the 15-connection pool (Nov 26
    # outage — the TimeoutError surfaced at the db.get below,
    # waiting on checkout). The stream further down holds NO
    # database connection now. Identity binding is unchanged
    # (set_rls_context_for + apply_rls_context, cleared in the
    # finally) so the Phase 186 pins on this function still hold.
    set_rls_context_for(viewer_id)
    try:
        with short_session() as db:
            apply_rls_context(db)
            viewer = db.get(models.User, viewer_id)
            if viewer is None or viewer.is_banned:
                raise HTTPException(401, "Media token missing or expired")
            if viewer.auth_revoked_at is not None:
                revoked_ts = int(viewer.auth_revoked_at.replace(
                    tzinfo=timezone.utc).timestamp())
                if issued_at < revoked_ts:
                    raise HTTPException(401, "Media token missing or expired")
            # Phase 164 (H2): /media was unthrottled — one token holder could
            # hammer the Telegram proxy without limit.
            _enforce_rate("media", f"u{viewer_id}")
            # Phase 164 (P1): the file's owner/visibility decides — a token
            # alone never opens another member's private media.
            if not _media_visible(db, viewer_id, file_id):
                raise HTTPException(404, "File not found")
    finally:
        clear_rls_context()
    # Phase 340: serve a cached thumbnail without re-downloading
    # the original from Telegram or re-encoding it.
    _cw = None
    if not request.headers.get("range"):
        try:
            _cw = int(request.query_params.get("w", "") or 0)
        except (TypeError, ValueError):
            _cw = None
        if _cw is not None and not 240 <= _cw <= 1440:
            _cw = None
    if _cw is not None and (file_id, _cw) in _THUMB_CACHE:
        _hit = _THUMB_CACHE.pop((file_id, _cw))
        _THUMB_CACHE[(file_id, _cw)] = _hit  # refresh recency
        return Response(content=_hit, media_type="image/jpeg",
                        headers={"cache-control":
                                 "private, max-age=3600, immutable"})
    api = f"https://api.telegram.org/bot{settings.BOT_TOKEN}"
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            info = await client.get(f"{api}/getFile",
                                    params={"file_id": file_id})
            if info.status_code != 200:
                raise HTTPException(404, "File not found")
            # Phase 181 (audit M6): the extraction sits INSIDE
            # the try — a 200 with malformed JSON / ok:false / a
            # missing result is a 404, not a 500 via KeyError /
            # JSONDecodeError.
            file_path = info.json()["result"]["file_path"]
        except HTTPException:
            raise
        except (ValueError, KeyError, TypeError, AttributeError):
            raise HTTPException(404, "File not found")
        except httpx.HTTPError:
            raise HTTPException(404, "File not found")
    fwd = {}
    if request.headers.get("range"):
        fwd["Range"] = request.headers["range"]
    stream_client = httpx.AsyncClient(timeout=60)
    # Telegram file downloads live at /file/bot<token>/<file_path> — the
    # /file/ segment comes BEFORE /bot<token>. Building it as
    # /bot<token>/file/... (the phase-16 bug) makes Telegram answer 404
    # for every file, which is why posted photos never displayed.
    file_url = f"https://api.telegram.org/file/bot{settings.BOT_TOKEN}/{file_path}"
    req = stream_client.build_request("GET", file_url, headers=fwd)
    # Phase 181 (audit M6): a transport failure BEFORE headers
    # is a clean 502, not a bare 500 from the generic handler.
    # No retry, no resume — the client re-requests if it wants.
    try:
        resp = await stream_client.send(req, stream=True)
    except httpx.HTTPError:
        await stream_client.aclose()
        raise HTTPException(
            502, "Media upstream unavailable — please try again")
    if resp.status_code not in (200, 206):
        await resp.aclose()
        await stream_client.aclose()
        raise HTTPException(404, "File not found")

    # Phase 202 (owner: Design page loads slowly — the grid fetched
    # ~20 full-resolution Telegram files at once through this proxy):
    # Phase 340: ?w up to 1440; feed asks 1080 at quality 88 so
    # the copy never looks worse (owner condition), tap = original.
    # ?w=<240..1440> asks for a downscaled JPEG thumbnail instead of
    # the original. The gallery grid uses it; the detail sheet and
    # downloads keep the full-size stream. Range requests (video
    # seeking) ignore w. A thumb is built only when the upstream
    # file is small enough to buffer (<= 20 MB) and decodes as an
    # image; anything else answers the original bytes. The browser
    # cache (private, 1h, immutable, as before) makes repeat visits
    # free either way.
    thumb_w = None
    if not request.headers.get("range"):
        try:
            thumb_w = int(request.query_params.get("w", "") or 0)
        except (TypeError, ValueError):
            thumb_w = None
        if thumb_w is not None and not 240 <= thumb_w <= 1440:
            thumb_w = None
    if thumb_w is not None:
        try:
            _clen = resp.headers.get("content-length")
            _too_large = _clen is not None and int(_clen) > 20_000_000
        except (TypeError, ValueError):
            _too_large = False
        if not _too_large:
            _orig_ct = resp.headers.get("content-type")
            _data = b""
            _thumb = None
            try:
                _data = await resp.aread()
                if len(_data) <= 20_000_000:
                    from io import BytesIO as _BytesIO
                    from PIL import Image as _Image
                    _im = _Image.open(_BytesIO(_data))
                    _im.load()
                    if _im.width > thumb_w:
                        _im.thumbnail((thumb_w, 1 << 30), _Image.LANCZOS)
                    _out = _BytesIO()
                    _im.convert("RGB").save(
                        _out, "JPEG",
                        quality=88 if thumb_w >= 1080 else 78)
                    _thumb = _out.getvalue()
            except Exception:
                _thumb = None
            finally:
                await resp.aclose()
                await stream_client.aclose()
            if _thumb is not None:
                _THUMB_CACHE[(file_id, thumb_w)] = _thumb
                _THUMB_CACHE_BYTES[0] += len(_thumb)
                while (_THUMB_CACHE_BYTES[0] > 48_000_000
                       and len(_THUMB_CACHE) > 1):
                    _old = next(iter(_THUMB_CACHE))
                    _THUMB_CACHE_BYTES[0] -= len(
                        _THUMB_CACHE.pop(_old))
                return Response(content=_thumb, media_type="image/jpeg",
                                headers={"cache-control":
                                         "private, max-age=3600, "
                                         "immutable"})
            if _data:
                # Phase 280 (audit L1): allowlist the fallback type too.
                _fb_ct = _media_allowlist_ct(_orig_ct)
                _fb_headers = {"cache-control":
                               "private, max-age=3600, immutable"}
                if _fb_ct == "application/octet-stream":
                    _fb_headers["content-disposition"] = "attachment"
                return Response(
                    content=_data,
                    media_type=_fb_ct,
                    headers=_fb_headers)
            raise HTTPException(
                502, "Media upstream unavailable — please try again")

    async def body():
        try:
            async for chunk in resp.aiter_bytes():
                yield chunk
        except httpx.HTTPError:
            # Phase 181 (audit M6): a mid-stream failure cannot
            # change the status (headers + 200/206 already sent),
            # so the stream ends cleanly here instead of aborting
            # the connection — the client sees a short body, not
            # a reset. No retry, no resume.
            return
        finally:
            await resp.aclose()
            await stream_client.aclose()

    headers = {}
    for key in ("content-type", "content-length", "content-range",
                "accept-ranges"):
        if resp.headers.get(key):
            headers[key] = resp.headers[key]
    # Phase 111 (owner: Design page loads slowly): /media never sent
    # a Cache-Control, so every Design visit re-downloaded every
    # image from Telegram through this proxy. A file_id's bytes never
    # change, and the signed token bounds access to 1 hour
    # (Phase 164), so a private 1-hour cache is safe: repeat visits
    # serve from the browser cache instead of re-fetching.
    headers["cache-control"] = "private, max-age=3600, immutable"
    # Phase 280 (audit L1): allowlist the proxied Content-Type —
    # upstream claims nothing scriptable into the WebView.
    _stream_ct = _media_allowlist_ct(resp.headers.get("content-type"))
    headers["content-type"] = _stream_ct
    if _stream_ct == "application/octet-stream":
        headers["content-disposition"] = "attachment"
    return StreamingResponse(body(), status_code=resp.status_code,
                             headers=headers,
                             media_type=_stream_ct)


if WEBAPP_DIR.exists():
    app.mount("/webapp", StaticFiles(directory=WEBAPP_DIR, html=True), name="webapp")


# ---------------------------------------------------------------------------
# Phase 36: Messages + Stories (owner: a Facebook-style messenger
# in the top corner of the header — a conversation list, chat
# threads, and a stories strip where members post 24-hour photo
# stories). Text messages are rows in the DB (no media, so the
# fragile upload path is never involved); stories are photos on
# Telegram's servers, exactly like feed photos.
# ---------------------------------------------------------------------------

STORY_TTL = timedelta(hours=24)


def _brief_user(u):
    return {"telegram_id": u.telegram_id, "first_name": u.first_name,
            "username": u.username, "verified": _verified(u),
            "photo_file_id": u.photo_file_id}


# Phase 138: the six DM reaction emojis — one reaction per
# member per message; tapping your own emoji again removes it.
DM_REACTIONS = ("❤️", "👍", "😂", "😮", "😢", "🔥")


def _thread_reactions(db, message_ids, me_id):
    """{message_id: {"reactions": {emoji: count}, "my_reaction": ...}}
    for one thread — a single query, not one per bubble."""
    out = {mid: {"reactions": {}, "my_reaction": None}
           for mid in message_ids}
    if not message_ids:
        return out
    rows = db.query(models.MessageReaction).filter(
        models.MessageReaction.message_id.in_(message_ids)).all()
    for r in rows:
        d = out[r.message_id]
        d["reactions"][r.emoji] = d["reactions"].get(r.emoji, 0) + 1
        if r.user_id == me_id:
            d["my_reaction"] = r.emoji
    return out


def _message_dict(m, me_id, reactions=None, stories=None):
    d = {"id": m.id, "mine": m.sender_id == me_id, "text": m.text,
         "media_file_id": m.media_file_id,
         "media_type": m.media_type,
         "media_duration": m.media_duration,
         "story_id": m.story_id,
         "created_at": m.created_at.isoformat() if m.created_at
         else None,
         "read": m.read_at is not None}
    if m.story_id is not None and stories is not None:
        # A deleted/expired story still gets a preview with
        # live False, so the reply never dangles.
        d["story"] = stories.get(m.story_id) or {"id": m.story_id,
                                                 "live": False}
    if reactions is not None:
        d["reactions"] = reactions["reactions"]
        d["my_reaction"] = reactions["my_reaction"]
    return d


@app.get("/messages/unread")
def messages_unread(user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    # Phase 183 (audit L11): unread from a blocked sender
    # does not count — the conversation list already hides
    # those threads, so the badge must not inflate after a
    # block.
    hidden = _block_related_ids(db, user.telegram_id)
    q = db.query(models.Message).filter_by(
        recipient_id=user.telegram_id).filter(
        models.Message.read_at.is_(None))
    if hidden:
        q = q.filter(~models.Message.sender_id.in_(hidden))
    return {"count": q.count()}


@app.get("/messages")
def conversations(limit: int = 0, offset: int = 0,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    me = user.telegram_id
    hidden = _block_related_ids(db, me)
    rows = db.query(models.Message).filter(
        or_(models.Message.sender_id == me,
            models.Message.recipient_id == me)
    ).order_by(models.Message.id.desc()).limit(1000).all()
    convs = {}
    order = []
    # Phase 315: batch the per-conversation user lookups.
    _others = {(m.recipient_id if m.sender_id == me
                else m.sender_id) for m in rows}
    _users = {u.telegram_id: u for u in db.query(models.User)
              .filter(models.User.telegram_id.in_(
                  _others or [-1])).all()}
    for m in rows:
        other = m.recipient_id if m.sender_id == me else m.sender_id
        if other in hidden:
            continue
        c = convs.get(other)
        if c is None:
            u = _users.get(other)
            if u is None:
                continue
            c = {"user": _brief_user(u), "last": _message_dict(m, me),
                 "unread": 0}
            convs[other] = c
            order.append(other)
        if m.recipient_id == me and m.read_at is None:
            c["unread"] += 1
    _all = [convs[o] for o in order]
    if limit:
        _cl, _co = _page395(limit, offset, 50, 200)
        return {"conversations": _all[_co:_co + _cl],
                "has_more": len(_all) > _co + _cl,
                "next_offset": _co + _cl}
    return {"conversations": _all, "has_more": False,
            "next_offset": len(_all)}


@app.get("/messages/{uid}")
def message_thread(uid: int, before_id: int = 0,
                   after_id: int = 0,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    me = user.telegram_id
    other = db.get(models.User, uid)
    if other is None or uid in _block_related_ids(db, me):
        raise HTTPException(404, "User not found")
    # Phase 183 (audit L12): cursor pagination — before_id
    # pages backwards through older messages (newest-first
    # pages of 200). No cursor returns the last 200,
    # exactly as before. The conversation list keeps its
    # 1000-row scan with a documented cap (PRD Phase 183):
    # one thread's history is what members actually scroll,
    # and the scan is bounded.
    q = db.query(models.Message).filter(
        or_((models.Message.sender_id == me) &
            (models.Message.recipient_id == uid),
            (models.Message.sender_id == uid) &
            (models.Message.recipient_id == me)))
    # Phase 315 (audit perf): delta poll — after_id returns only
    # newer messages plus lightweight state (reactions/seen) for
    # the last 50, instead of refetching/rebuilding 200 bubbles
    # every 8 seconds.
    if after_id:
        rows = q.filter(models.Message.id > after_id).order_by(
            models.Message.id.asc()).limit(200).all()
        db.query(models.Message).filter_by(
            sender_id=uid, recipient_id=me).filter(
            models.Message.read_at.is_(None)).update(
            {"read_at": datetime.utcnow()})
        db.commit()
        react = _thread_reactions(db, [m.id for m in rows], me)
        previews = _story_previews(
            db, [m.story_id for m in rows
                 if m.story_id is not None])
        tail = q.filter(models.Message.id <= after_id).order_by(
            models.Message.id.desc()).limit(50).all()
        treact = _thread_reactions(db, [m.id for m in tail], me)
        updates = []
        for m in tail:
            r = treact.get(m.id) or {}
            updates.append({
                "id": m.id, "mine": m.sender_id == me,
                "read": m.read_at is not None,
                "created_at": m.created_at.isoformat()
                if m.created_at else None,
                "reactions": r.get("reactions", {}),
                "my_reaction": r.get("my_reaction")})
        return {"user": _brief_user(other),
                "messages": [_message_dict(
                    m, me, react.get(m.id), previews)
                    for m in rows],
                "updates": updates, "next_cursor": None}
    if before_id:
        q = q.filter(models.Message.id < before_id)
    rows = q.order_by(models.Message.id.desc()).limit(200).all()
    rows.reverse()
    db.query(models.Message).filter_by(
        sender_id=uid, recipient_id=me).filter(
        models.Message.read_at.is_(None)).update(
        {"read_at": datetime.utcnow()})
    db.commit()
    react = _thread_reactions(db, [m.id for m in rows], me)
    previews = _story_previews(
        db, [m.story_id for m in rows if m.story_id is not None])
    return {"user": _brief_user(other),
            "messages": [_message_dict(m, me, react.get(m.id), previews)
                         for m in rows],
            # Phase 183 (audit L12): the oldest id on this
            # page (rows are ascending after the reverse),
            # or None when this is the whole history.
            "next_cursor": rows[0].id if len(rows) == 200 else None}


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=2000)
    media_file_id: Optional[str] = None
    media_type: Optional[str] = None
    media_duration: Optional[int] = None


@app.post("/messages/{uid}")
async def send_message(uid: int, body: MessageIn,
                       x_upload_id: Optional[str] = Header(None),
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    # Phase 183 (audit L10): the JSON text-DM path replays on
    # X-Upload-Id, exactly like the upload endpoints — a
    # retry / double-tap with the same id returns the first
    # message instead of posting twice. (async since Phase
    # 183: the DM bot push below awaits notify_user.)
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    me = user.telegram_id
    if uid == me:
        raise HTTPException(400, "You can't message yourself")
    other = db.get(models.User, uid)
    if other is None:
        raise HTTPException(404, "User not found")
    if uid in _block_related_ids(db, me):
        raise HTTPException(403, "You can't message this user")
    text = (body.text or "").strip()
    media_file_id = (body.media_file_id or "").strip() or None
    media_type = (body.media_type or "").strip() or None
    if not text and not media_file_id:
        raise HTTPException(400, "Message is empty")
    # Phase 183 (audit M18): the rate check runs BEFORE any
    # screening, so Gemini screening calls are throttled
    # (the upload paths already rate-limit first).
    _enforce_rate("message", f"u{me}")
    secs = None
    if media_file_id:
        # Phase 173: DMs carry photos and voice notes. A video
        # file_id is refused before anything is fetched or
        # screened. Audio is NOT Gemini-screened (Vision cannot
        # hear it) — report + block are the backstop.
        if media_type is None:
            media_type = "photo"
        if media_type == "voice":
            # Phase 183 (audit H15/H16): the file_id is
            # fetched and verified server-side, and the
            # duration is the SERVER-probed one — the
            # client-sent media_duration is ignored.
            secs = _verify_voice_file_id(media_file_id)
        elif media_type == "photo":
            if moderation.active():
                verdict = _screen_file_id("photo", media_file_id)
                if verdict != "clean":
                    log_security_event(db, "screen_reject",
                                       actor_id=me, detail=
                                       f"DM photo screened out ({verdict})")
                    raise HTTPException(
                        400, moderation.block_message("photo", verdict))
        else:
            raise HTTPException(
                400, "DMs support photos and voice only")
    m = models.Message(sender_id=me, recipient_id=uid, text=text,
                       media_file_id=media_file_id,
                       media_type=media_type if media_file_id else None,
                       media_duration=secs)
    db.add(m)
    db.commit()
    db.refresh(m)
    # Phase 183 (audit H17): a DM is a bot push too, not just
    # an in-app row — a recipient with the app closed gets a
    # Telegram ping. notify_user enforces the "messages"
    # toggle and the 20/h cap; the push text names only the
    # KIND of message, never its content.
    push_text = (f"{user.first_name} sent you a voice message"
                 if media_type == "voice" and media_file_id else
                 f"{user.first_name} sent you a photo"
                 if media_file_id else
                 f"{user.first_name} sent you a message")
    notify.record(db, uid, "message", actor_id=me, text=push_text)
    await notify.notify_user(
        db, uid, "message", "💬 " + push_text)
    body = _message_dict(m, me, {"reactions": {}, "my_reaction": None})
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/messages/{uid}/upload")
async def upload_dm_photo(uid: int, request: Request,
                          file: UploadFile = File(...),
                          text: str = Form(""),
                          x_upload_id: Optional[str] = Header(None),
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Phase 138: a photo in a DM, through the same in-app upload
    path as stories and posts (_telegram_upload_or_400 — the
    photo is screened inline by Phase 81 before it is sent on).
    Videos are refused up front: the helper would otherwise
    schedule its background video job, which posts to the feed."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    me = user.telegram_id
    if uid == me:
        raise HTTPException(400, "You can't message yourself")
    other = db.get(models.User, uid)
    if other is None:
        raise HTTPException(404, "User not found")
    if uid in _block_related_ids(db, me):
        raise HTTPException(403, "You can't message this user")
    kind = tgupload.classify(file.content_type or "",
                             file.filename or "")
    if kind != "photo":
        raise HTTPException(400, "DMs support photos only")
    _enforce_rate("upload", f"u{me}")
    kind, file_id = await _telegram_upload_or_400(user, file)
    if kind != "photo":
        raise HTTPException(400, "DMs support photos only")
    m = models.Message(sender_id=me, recipient_id=uid,
                       text=(text or "").strip()[:2000],
                       media_file_id=file_id, media_type="photo")
    db.add(m)
    db.commit()
    db.refresh(m)
    notify.record(db, uid, "message", actor_id=me,
                  text=f"{user.first_name} sent you a photo")
    # Phase 183 (audit H17): photo DMs get the bot push too.
    await notify.notify_user(
        db, uid, "message",
        f"💬 {user.first_name} sent you a photo")
    body = _message_dict(m, me, {"reactions": {}, "my_reaction": None})
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.post("/messages/{uid}/upload-voice")
async def upload_dm_voice(uid: int, request: Request,
                          file: UploadFile = File(...),
                          duration: str = Form(""),
                          x_upload_id: Optional[str] = Header(None),
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    """Phase 173: a voice note in a DM. The recording is transcoded
    to OGG Opus and sent with sendVoice, so the file lives on
    Telegram like every other DM media. The 120 s / 5 MB caps keep
    a single note cheap; the client enforces 120 s too."""
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    me = user.telegram_id
    if uid == me:
        raise HTTPException(400, "You can't message yourself")
    other = db.get(models.User, uid)
    if other is None:
        raise HTTPException(404, "User not found")
    if uid in _block_related_ids(db, me):
        raise HTTPException(403, "You can't message this user")
    # Phase 183 (audit H16): the client-sent `duration` form
    # field is IGNORED — the cap is enforced on the
    # server-probed duration after the bytes arrive (below).
    # A missing or lying value can no longer smuggle in a
    # note longer than 120 s. The field stays accepted so
    # older clients keep working.
    ctype = (file.content_type or "").lower()
    name = (file.filename or "").lower()
    if not (ctype.startswith("audio/") or name.endswith(
            (".webm", ".ogg", ".m4a", ".mp3", ".wav"))):
        raise HTTPException(400, "That is not an audio recording")
    _enforce_rate("upload", f"u{me}")
    chunks, total = [], 0
    while True:
        chunk = await file.read(256 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > 5 * 1024 * 1024:
            raise HTTPException(
                400, "Voice message is too large (max 5 MB)")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(400, "Empty recording")
    # Phase 183 (audit H16): probe the uploaded bytes BEFORE
    # sending them on — a low-bitrate file under 5 MB can be
    # far longer than 120 s, and the bytes cap alone cannot
    # catch it. Unprobeable audio is refused rather than
    # stored with a guessed duration.
    _dur = _probe_audio_duration(data)
    if _dur is None or _dur <= 0:
        raise HTTPException(
            400, "That recording could not be checked — "
                 "please try again")
    if _dur > _VOICE_MAX_SECONDS:
        raise HTTPException(
            400, "Voice messages are 1–120 seconds")
    secs = max(1, int(round(_dur)))
    file_id = await _send_voice_to_telegram(user, data, ctype, name)
    m = models.Message(sender_id=me, recipient_id=uid, text="",
                       media_file_id=file_id, media_type="voice",
                       media_duration=secs)
    db.add(m)
    db.commit()
    db.refresh(m)
    notify.record(db, uid, "message", actor_id=me,
                  text=f"{user.first_name} sent you a voice message")
    # Phase 183 (audit H17): voice DMs get the bot push too.
    await notify.notify_user(
        db, uid, "message",
        f"💬 {user.first_name} sent you a voice message")
    body = _message_dict(m, me, {"reactions": {}, "my_reaction": None})
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


class ReactIn(BaseModel):
    emoji: str = ""


@app.post("/dm/messages/{message_id}/react")
def react_message(message_id: int, body: ReactIn,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Phase 138: one emoji reaction per member per DM message.
    The same emoji again removes it; a different emoji replaces
    it. Only the two people in the thread may react."""
    _enforce_rate("dm_react", f"u{user.telegram_id}")
    m = db.get(models.Message, message_id)
    if m is None:
        raise HTTPException(404, "Message not found")
    me = user.telegram_id
    if me not in (m.sender_id, m.recipient_id):
        raise HTTPException(403, "Not your message")
    other = m.recipient_id if m.sender_id == me else m.sender_id
    if other in _block_related_ids(db, me):
        raise HTTPException(403, "You can't message this user")
    emoji = (body.emoji or "").strip()
    if emoji not in DM_REACTIONS:
        raise HTTPException(400, "Unknown reaction")
    existing = db.query(models.MessageReaction).filter_by(
        message_id=m.id, user_id=me).first()
    if existing and existing.emoji == emoji:
        db.delete(existing)
        reacted, mine = False, None
    elif existing:
        existing.emoji = emoji
        reacted, mine = True, emoji
    else:
        db.add(models.MessageReaction(message_id=m.id, user_id=me,
                                      emoji=emoji))
        reacted, mine = True, emoji
    db.commit()
    counts = {}
    for r in db.query(models.MessageReaction).filter_by(
            message_id=m.id).all():
        counts[r.emoji] = counts.get(r.emoji, 0) + 1
    return {"message_id": m.id, "reacted": reacted, "emoji": mine,
            "reactions": counts, "my_reaction": mine}


def _story_previews(db, story_ids):
    """{story_id: preview} for DM story replies — one query for
    the whole thread. A deleted/expired story is simply absent
    here, and _message_dict falls back to a live-False stub."""
    out = {}
    ids = [i for i in dict.fromkeys(story_ids) if i is not None]
    if not ids:
        return out
    cutoff = datetime.utcnow() - STORY_TTL
    for s in db.query(models.Story).filter(
            models.Story.id.in_(ids)).all():
        u = db.get(models.User, s.user_id)
        out[s.id] = {"id": s.id, "media_file_id": s.media_file_id,
                     "author": u.first_name if u else "",
                     "created_at": s.created_at.isoformat()
                     if s.created_at else None,
                     "live": s.created_at > cutoff}
    return out


def _story_dict(db, s, viewer_id):
    views = db.query(models.StoryView).filter_by(story_id=s.id).count()
    viewed = db.query(models.StoryView).filter_by(
        story_id=s.id, viewer_id=viewer_id).first() is not None
    return {"id": s.id, "media_file_id": s.media_file_id,
            "created_at": s.created_at.isoformat() if s.created_at
            else None,
            "views": views, "viewed": viewed,
            # Phase 139: the viewer count is the owner's alone.
            "viewer_count": views if s.user_id == viewer_id else None,
            "mine": s.user_id == viewer_id,
            # Phase 365: collab items carry kind + contributor.
            "media_kind": getattr(s, "media_kind", None) or "photo",
            "collab_id": getattr(s, "collab_id", None),
            "contributor": _brief_user(db.get(models.User, s.user_id))
            if db.get(models.User, s.user_id) else None}


@app.post("/stories/upload")
async def upload_story(request: Request,
                       file: UploadFile = File(...),
                       x_upload_id: Optional[str] = Header(None),
                       user: models.User = Depends(current_user),
                       db: Session = Depends(get_db)):
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    # Phase 312 (audit #5): classify BEFORE the upload helper —
    # a video refused after the helper would already have its
    # background job scheduled and would post to the feed.
    if tgupload.classify(file.content_type or "",
                         file.filename or "") != "photo":
        raise HTTPException(400, "Stories must be photos")
    _enforce_rate("upload", f"u{user.telegram_id}")
    kind, file_id = await _telegram_upload_or_400(user, file)
    if kind != "photo":
        raise HTTPException(400, "Stories must be photos")
    s = models.Story(user_id=user.telegram_id, media_file_id=file_id)
    db.add(s)
    db.commit()
    db.refresh(s)
    body = _story_dict(db, s, user.telegram_id)
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    return body


@app.get("/stories/mine")
def my_stories(user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    """Phase 172: the member's own stories, active AND expired,
    newest first — the highlight picker source."""
    rows = db.query(models.Story).filter_by(
        user_id=user.telegram_id).order_by(
            models.Story.id.desc()).limit(100).all()
    cutoff = datetime.utcnow() - STORY_TTL
    out = []
    for s in rows:
        d = _story_dict(db, s, user.telegram_id)
        d["expired"] = bool(
            s.created_at is not None and s.created_at <= cutoff)
        out.append(d)
    return {"stories": out}


@app.get("/stories")
def list_stories(user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    # Phase 179 (audit M4): 240/h per member — the strip loads
    # once per Messages view, far below this.
    _enforce_rate("stories", f"u{user.telegram_id}")
    me = user.telegram_id
    cutoff = datetime.utcnow() - STORY_TTL
    author_ids = {me, OFFICIAL_ID}
    author_ids.update(f.following_id for f in
                      db.query(models.Follow).filter_by(
                          follower_id=me).all())
    author_ids -= _block_related_ids(db, me)
    # Phase 174: muted members' stories do not show either.
    author_ids -= _muted_ids(db, me)
    rows = db.query(models.Story).filter(
        models.Story.created_at > cutoff,
        models.Story.user_id.in_(author_ids),
        # Phase 365: collab items live in their collab group.
        models.Story.collab_id.is_(None)
    ).order_by(models.Story.id.asc()).all()
    groups = {}
    for s in rows:
        groups.setdefault(s.user_id, []).append(s)
    out = []
    for uid_, ss in groups.items():
        u = db.get(models.User, uid_)
        if u is None:
            continue
        dicts = [_story_dict(db, s, me) for s in ss]
        out.append({"author": _brief_user(u), "stories": dicts,
                    "has_unviewed": any(
                        not d["viewed"] and not d["mine"]
                        for d in dicts)})
    out.sort(key=lambda g: (g["author"]["telegram_id"] != me,
                            not g["has_unviewed"],
                            -g["stories"][-1]["id"]))
    # Phase 365: live collabs ride along for the strip.
    collabs = _list_collabs(db, me)
    return {"groups": out, "collabs": collabs}


@app.post("/stories/{sid}/view")
def view_story(sid: int, user: models.User = Depends(current_user),
               db: Session = Depends(get_db)):
    s = db.get(models.Story, sid)
    if s is None or s.created_at <= datetime.utcnow() - STORY_TTL:
        raise HTTPException(404, "Story not found")
    # Phase 179 (audit H6): a story is only view-countable when
    # its author is visible to the viewer — blocked either way
    # or muted -> 404 (the story does not exist for that viewer),
    # private-and-not-followed -> 403, matching reply_story /
    # list_stories. Checked BEFORE the rate limit and before any
    # StoryView row is written, so a refused viewer never lands
    # in the owner's viewer list. Own stories pass untouched.
    if s.user_id != user.telegram_id:
        if (_blocked_by(db, s.user_id, user.telegram_id)
                or _blocked_by(db, user.telegram_id, s.user_id)
                or _muted_by(db, user.telegram_id, s.user_id)):
            raise HTTPException(404, "Story not found")
        if getattr(s, "collab_id", None):
            # Phase 365: collab visibility decides, not the
            # contributor's own audience alone.
            collab = db.get(models.CollabStory, s.collab_id)
            if not _collab_visible(db, user.telegram_id, collab):
                raise HTTPException(404, "Story not found")
        elif not _can_see_posts(db, user.telegram_id, s.user_id):
            raise HTTPException(403, "This account is private")
    _enforce_rate("view", f"u{user.telegram_id}")
    counted = False
    if s.user_id != user.telegram_id:
        exists = db.query(models.StoryView).filter_by(
            story_id=sid, viewer_id=user.telegram_id).first()
        if exists is None:
            db.add(models.StoryView(
                story_id=sid, viewer_id=user.telegram_id))
            db.commit()
            counted = True
    views = db.query(models.StoryView).filter_by(story_id=sid).count()
    return {"views": views, "counted": counted}


@app.delete("/stories/{sid}")
def delete_story(sid: int, request: Request,
                 x_init_data: str = Header(default=""),
                 user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    s = db.get(models.Story, sid)
    if s is None:
        raise HTTPException(404, "Story not found")
    real_id = getattr(user, "_real_id", user.telegram_id)
    admin_own = user.telegram_id in settings.ADMIN_IDS \
        and real_id == user.telegram_id
    collab_own = False
    if getattr(s, "collab_id", None):
        _c = db.get(models.CollabStory, s.collab_id)
        collab_own = _c is not None \
            and _c.owner_id == user.telegram_id
    if s.user_id != user.telegram_id and not admin_own \
            and not collab_own:
        raise HTTPException(403, "Not your story")
    if s.user_id != user.telegram_id and not collab_own:
        # Phase 312 (audit #4): admin deleting another member's
        # story needs TOTP + freshness.
        _require_totp(user.telegram_id)
        _require_admin_fresh(request, x_init_data,
                             user_id=user.telegram_id)
    db.query(models.StoryView).filter_by(story_id=sid).delete()
    # Phase 172: a deleted story leaves every highlight it was in.
    db.query(models.HighlightStory).filter_by(story_id=sid).delete()
    db.delete(s)
    db.commit()
    return {"ok": True}


@app.get("/stories/{sid}/viewers")
def story_viewers(sid: int, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    """Phase 139: who viewed a story — the owner only, newest
    first. A view row exists only for a live story, so an expired
    or deleted story is a 404 here."""
    s = db.get(models.Story, sid)
    if s is None or s.created_at <= datetime.utcnow() - STORY_TTL:
        raise HTTPException(404, "Story not found")
    if s.user_id != user.telegram_id:
        raise HTTPException(403, "Only the story owner sees viewers")
    rows = db.query(models.StoryView).filter_by(
        story_id=sid).order_by(models.StoryView.id.desc()) \
        .limit(500).all()  # Phase 315 bound
    out = []
    for v in rows:
        u = db.get(models.User, v.viewer_id)
        if u is None:
            continue
        out.append({"user": _brief_user(u),
                    "viewed_at": v.created_at.isoformat()
                    if v.created_at else None})
    return {"story_id": sid, "viewers": out}


class StoryReplyIn(BaseModel):
    text: str = Field(default="", max_length=2000)


@app.post("/stories/{sid}/reply")
async def reply_story(sid: int, body: StoryReplyIn,
                user: models.User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Phase 139: a text reply to a story lands as a DM to the
    story owner, carrying story_id so the thread can show the
    story preview. Text only — no photo replies in this phase."""
    s = db.get(models.Story, sid)
    if s is None or s.created_at <= datetime.utcnow() - STORY_TTL:
        raise HTTPException(404, "Story not found")
    me = user.telegram_id
    if s.user_id == me:
        raise HTTPException(400, "You can't reply to your own story")
    if s.user_id in _block_related_ids(db, me):
        raise HTTPException(403, "You can't message this user")
    if not _can_see_posts(db, me, s.user_id):
        raise HTTPException(403, "This account is private")
    text = (body.text or "").strip()
    if not text:
        raise HTTPException(400, "Reply is empty")
    _enforce_rate("message", f"u{me}")
    m = models.Message(sender_id=me, recipient_id=s.user_id,
                       text=text, story_id=sid)
    db.add(m)
    db.commit()
    db.refresh(m)
    notify.record(db, s.user_id, "message", actor_id=me,
                  text=f"{user.first_name} replied to your story")
    # Phase 183 (audit H17): story replies are DMs — the
    # author gets a bot push too, under the "messages"
    # toggle + 20/h cap.
    await notify.notify_user(
        db, s.user_id, "message",
        f"💬 {user.first_name} replied to your story")
    previews = _story_previews(db, [sid])
    return _message_dict(m, me, {"reactions": {}, "my_reaction": None},
                         previews)



# ---------------------------------------------------------------------------
# Phase 365: Collaborative Stories — owner starts a story, invites
# friends, joined contributors add photo/video items to the SAME
# story; viewers see every item with its contributor's name.
# Expires 24h after creation (STORY_TTL), like stories. Privacy:
# members/invitees always see it; everyone else only through the
# owner's audience (private owner = followers only), and never
# across a block/mute with the owner or an item's contributor.
# ---------------------------------------------------------------------------
class CollabIn(BaseModel):
    title: str = Field(default="", max_length=80)
    invite_ids: list = Field(default_factory=list)


class CollabJoinIn(BaseModel):
    accept: bool = True


class CollabInviteIn(BaseModel):
    user_id: int = 0


def _collab_live(collab):
    return collab is not None and collab.created_at is not None \
        and collab.created_at > datetime.utcnow() - STORY_TTL


def _collab_member(db, cid, uid):
    return db.query(models.CollabMember).filter_by(
        collab_id=cid, user_id=uid).first()


def _collab_visible(db, viewer_id, collab):
    """May viewer see this (live) collab at all?"""
    if not _collab_live(collab):
        return False
    if viewer_id == collab.owner_id:
        return True
    if collab.owner_id in _block_related_ids(db, viewer_id):
        return False
    if _muted_by(db, viewer_id, collab.owner_id):
        return False
    m = _collab_member(db, collab.id, viewer_id)
    if m is not None and m.status in ("invited", "joined"):
        return True
    return _can_see_posts(db, viewer_id, collab.owner_id)


def _collab_out(db, collab, viewer_id):
    members = db.query(models.CollabMember).filter_by(
        collab_id=collab.id).order_by(
            models.CollabMember.id.asc()).all()
    my = next((m for m in members if m.user_id == viewer_id), None)
    blocked = _block_related_ids(db, viewer_id)
    muted = _muted_ids(db, viewer_id)
    items = []
    for s in db.query(models.Story).filter_by(
            collab_id=collab.id).order_by(
                models.Story.id.asc()).all():
        # A blocked/muted contributor's items never show; a
        # private contributor's items show only to their
        # followers and to joined members.
        if s.user_id != viewer_id and (
                s.user_id in blocked or s.user_id in muted):
            continue
        if not _can_see_posts(db, viewer_id, s.user_id) and not (
                my is not None and my.status == "joined"):
            continue
        items.append(_story_dict(db, s, viewer_id))
    owner = db.get(models.User, collab.owner_id)
    return {"id": collab.id, "title": collab.title or "",
            "owner": _brief_user(owner) if owner else None,
            "created_at": collab.created_at.isoformat()
            if collab.created_at else None,
            "mine": collab.owner_id == viewer_id,
            "my_status": my.status if my else None,
            "can_add": bool(my is not None
                            and my.status == "joined"),
            "members": [{"user": _brief_user(db.get(
                models.User, m.user_id)), "status": m.status}
                for m in members
                if db.get(models.User, m.user_id) is not None],
            "stories": items,
            "has_unviewed": any(not d["viewed"] and not d["mine"]
                                for d in items)}


def _collab_invite_one(db, collab, owner, uid):
    """Invite uid if eligible; returns True when a row was made."""
    if not uid or uid == owner.telegram_id or uid == OFFICIAL_ID:
        return False
    target = db.get(models.User, uid)
    if target is None or getattr(target, "is_banned", False):
        return False
    if uid in _block_related_ids(db, owner.telegram_id):
        return False
    if _collab_member(db, collab.id, uid) is not None:
        return False
    db.add(models.CollabMember(collab_id=collab.id, user_id=uid,
                               status="invited"))
    db.commit()
    notify.record(db, uid, "collab_story",
                  actor_id=owner.telegram_id,
                  text=f"{owner.first_name} invited you to a "
                       "collaborative story")
    return True


@app.post("/stories/collab")
async def create_collab(body: CollabIn,
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    _enforce_rate("stories", f"u{user.telegram_id}")
    collab = models.CollabStory(
        owner_id=user.telegram_id,
        title=(body.title or "").strip()[:80])
    db.add(collab)
    db.commit()
    db.refresh(collab)
    db.add(models.CollabMember(collab_id=collab.id,
                               user_id=user.telegram_id,
                               status="joined"))
    db.commit()
    invited = []
    for raw in (body.invite_ids or [])[:20]:
        try:
            uid = int(raw)
        except (TypeError, ValueError):
            continue
        if _collab_invite_one(db, collab, user, uid):
            invited.append(uid)
    for uid in invited:
        await notify.notify_user(
            db, uid, "collab_story",
            f"👥 {user.first_name} invited you to a "
            "collaborative story — open Nexora to join")
    return _collab_out(db, collab, user.telegram_id)


@app.get("/stories/collab")
def list_collabs(user: models.User = Depends(current_user),
                 db: Session = Depends(get_db)):
    _enforce_rate("stories", f"u{user.telegram_id}")
    return {"collabs": _list_collabs(db, user.telegram_id)}


def _list_collabs(db, me):
    cutoff = datetime.utcnow() - STORY_TTL
    author_ids = {me, OFFICIAL_ID}
    author_ids.update(f.following_id for f in
                      db.query(models.Follow).filter_by(
                          follower_id=me).all())
    author_ids -= _block_related_ids(db, me)
    author_ids -= _muted_ids(db, me)
    mine_ids = {m.collab_id for m in db.query(
        models.CollabMember).filter_by(user_id=me).all()
        if m.status in ("invited", "joined")}
    rows = db.query(models.CollabStory).filter(
        models.CollabStory.created_at > cutoff).order_by(
            models.CollabStory.id.desc()).limit(100).all()
    out = []
    for collab in rows:
        if collab.owner_id not in author_ids \
                and collab.id not in mine_ids:
            continue
        if not _collab_visible(db, me, collab):
            continue
        out.append(_collab_out(db, collab, me))
    out.sort(key=lambda c: (not c["has_unviewed"], -c["id"]))
    return out


@app.post("/stories/collab/{cid}/join")
async def join_collab(cid: int, body: CollabJoinIn,
                      user: models.User = Depends(current_user),
                      db: Session = Depends(get_db)):
    collab = db.get(models.CollabStory, cid)
    if not _collab_live(collab):
        raise HTTPException(404, "Story not found")
    m = _collab_member(db, cid, user.telegram_id)
    if m is None or m.status == "declined":
        raise HTTPException(403, "You were not invited to this story")
    if collab.owner_id in _block_related_ids(db, user.telegram_id):
        raise HTTPException(404, "Story not found")
    if body.accept:
        if m.status != "joined":
            m.status = "joined"
            db.commit()
            notify.record(db, collab.owner_id, "collab_story",
                          actor_id=user.telegram_id,
                          text=f"{user.first_name} joined your "
                               "collaborative story")
    else:
        m.status = "declined"
        db.commit()
    return _collab_out(db, collab, user.telegram_id)


@app.post("/stories/collab/{cid}/invite")
async def invite_collab(cid: int, body: CollabInviteIn,
                        user: models.User = Depends(current_user),
                        db: Session = Depends(get_db)):
    collab = db.get(models.CollabStory, cid)
    if not _collab_live(collab):
        raise HTTPException(404, "Story not found")
    if collab.owner_id != user.telegram_id:
        raise HTTPException(403, "Only the story owner can invite")
    if not _collab_invite_one(db, collab, user, int(body.user_id or 0)):
        raise HTTPException(400, "That member cannot be invited")
    await notify.notify_user(
        db, int(body.user_id), "collab_story",
        f"👥 {user.first_name} invited you to a "
        "collaborative story — open Nexora to join")
    return _collab_out(db, collab, user.telegram_id)


@app.post("/stories/collab/{cid}/upload")
async def upload_collab_item(cid: int, request: Request,
                             file: UploadFile = File(...),
                             x_upload_id: Optional[str] = Header(None),
                             user: models.User = Depends(current_user),
                             db: Session = Depends(get_db)):
    hit = _dedupe_get(user.telegram_id, x_upload_id)
    if hit:
        return JSONResponse(status_code=hit[0], content=hit[1])
    collab = db.get(models.CollabStory, cid)
    if not _collab_live(collab):
        raise HTTPException(404, "Story not found")
    m = _collab_member(db, cid, user.telegram_id)
    if m is None or m.status != "joined":
        raise HTTPException(
            403, "Join this story first to add your moment")
    if collab.owner_id in _block_related_ids(db, user.telegram_id):
        raise HTTPException(404, "Story not found")
    kind = tgupload.classify(file.content_type or "",
                             file.filename or "")
    if kind not in ("photo", "video"):
        raise HTTPException(
            400, "Collaborative stories take photos and videos")
    _enforce_rate("upload", f"u{user.telegram_id}")
    kind2, payload = await _telegram_upload_or_400(user, file)
    if kind2 == "video":
        src, fname, ctype = payload
        staged = await _finish_video_post(
            user.telegram_id, user.telegram_id, src, "",
            stage_only=True, filename=fname, content_type=ctype)
        file_id = staged["file_id"]
    else:
        file_id = payload
    s = models.Story(user_id=user.telegram_id,
                     media_file_id=file_id, collab_id=cid,
                     media_kind=kind2)
    db.add(s)
    db.commit()
    db.refresh(s)
    body = _story_dict(db, s, user.telegram_id)
    _dedupe_put(user.telegram_id, x_upload_id, 200, body)
    for other in db.query(models.CollabMember).filter_by(
            collab_id=cid, status="joined").all():
        if other.user_id != user.telegram_id:
            notify.record(
                db, other.user_id, "collab_story",
                actor_id=user.telegram_id,
                text=f"{user.first_name} added to the "
                     "collaborative story")
    return body


@app.delete("/stories/collab/{cid}")
def delete_collab(cid: int,
                  user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    collab = db.get(models.CollabStory, cid)
    if collab is None:
        raise HTTPException(404, "Story not found")
    if collab.owner_id != user.telegram_id:
        raise HTTPException(403, "Only the story owner can delete it")
    item_ids = [s.id for s in db.query(models.Story).filter_by(
        collab_id=cid).all()]
    if item_ids:
        db.query(models.StoryView).filter(
            models.StoryView.story_id.in_(item_ids)).delete(
                synchronize_session=False)
        db.query(models.HighlightStory).filter(
            models.HighlightStory.story_id.in_(item_ids)).delete(
                synchronize_session=False)
        db.query(models.Story).filter_by(collab_id=cid).delete(
            synchronize_session=False)
    db.query(models.CollabMember).filter_by(collab_id=cid).delete(
        synchronize_session=False)
    db.delete(collab)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Phase 172: Story Highlights — a member pins their own stories
# (active AND expired) into named collections on their profile.
# Stories are never copied and never deleted for expiry; a highlight
# replays the originals in position order. Private-account + block
# rules reuse Phase 136; only the owner manages a highlight.
# ---------------------------------------------------------------------------
class HighlightIn(BaseModel):
    title: str = Field(default="", max_length=50)
    story_ids: list = Field(default_factory=list)


def _highlight_visible(db, viewer_id, owner_id):
    if _blocked_by(db, owner_id, viewer_id) or _blocked_by(
            db, viewer_id, owner_id):
        return False
    # Phase 179 (audit M2): a muted member's highlight circles
    # disappear for the muter — highlights are a story view
    # (PRD Phase 174). Own highlights pass: nobody mutes self.
    if _muted_by(db, viewer_id, owner_id):
        return False
    return _can_see_posts(db, viewer_id, owner_id)


def _highlight_out(db, h, viewer_id):
    rows = db.query(models.HighlightStory).filter_by(
        highlight_id=h.id).order_by(
            models.HighlightStory.position.asc()).all()
    cover = None
    if rows:
        first = db.get(models.Story, rows[0].story_id)
        if first is not None:
            cover = first.media_file_id
    return {"id": h.id, "user_id": h.user_id, "title": h.title,
            "story_count": len(rows), "cover_media_file_id": cover,
            "created_at": h.created_at.isoformat() if h.created_at
            else None}


def _highlight_story_ids(body):
    ids = []
    for sid in (body.story_ids or []):
        try:
            sid = int(sid)
        except (TypeError, ValueError):
            continue
        if sid not in ids:
            ids.append(sid)
    return ids


@app.post("/highlights")
def create_highlight(body: HighlightIn,
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("highlights", f"u{user.telegram_id}")
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "A highlight needs a title")
    ids = _highlight_story_ids(body)
    if not ids:
        raise HTTPException(400, "Pick at least one story")
    if len(ids) > 50:
        raise HTTPException(400, "At most 50 stories per highlight")
    if db.query(models.StoryHighlight).filter_by(
            user_id=user.telegram_id).count() >= 20:
        raise HTTPException(400, "At most 20 highlights")
    found = db.query(models.Story).filter(
        models.Story.id.in_(ids),
        models.Story.user_id == user.telegram_id).all()
    if len({s.id for s in found}) != len(ids):
        raise HTTPException(400, "Only your own stories can be added")
    h = models.StoryHighlight(user_id=user.telegram_id, title=title)
    db.add(h)
    db.flush()
    for pos, sid in enumerate(ids):
        db.add(models.HighlightStory(
            highlight_id=h.id, story_id=sid, position=pos))
    db.commit()
    db.refresh(h)
    return _highlight_out(db, h, user.telegram_id)


@app.get("/highlights/user/{user_id}")
def list_highlights(user_id: int,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    # Phase 179 (audit M4): "highlight_read" budget — circles
    # load once per profile open.
    _enforce_rate("highlight_read", f"u{user.telegram_id}")
    if not _highlight_visible(db, user.telegram_id, user_id):
        return {"highlights": []}
    rows = db.query(models.StoryHighlight).filter_by(
        user_id=user_id).order_by(
            models.StoryHighlight.id.asc()).all()
    return {"highlights": [_highlight_out(db, h, user.telegram_id)
                           for h in rows]}


@app.get("/highlights/{hid}")
def get_highlight(hid: int, user: models.User = Depends(current_user),
                  db: Session = Depends(get_db)):
    # Phase 179 (audit M4): "highlight_read" budget (see
    # list_highlights) — one replay load per tap.
    _enforce_rate("highlight_read", f"u{user.telegram_id}")
    h = db.get(models.StoryHighlight, hid)
    if h is None:
        raise HTTPException(404, "Highlight not found")
    if not _highlight_visible(db, user.telegram_id, h.user_id):
        raise HTTPException(404, "Highlight not found")
    rows = db.query(models.HighlightStory).filter_by(
        highlight_id=h.id).order_by(
            models.HighlightStory.position.asc()).all()
    cutoff = datetime.utcnow() - STORY_TTL
    stories = []
    for row in rows:
        s = db.get(models.Story, row.story_id)
        if s is None:
            continue
        d = _story_dict(db, s, user.telegram_id)
        d["expired"] = bool(
            s.created_at is not None and s.created_at <= cutoff)
        stories.append(d)
    owner = db.get(models.User, h.user_id)
    return {"highlight": _highlight_out(db, h, user.telegram_id),
            "owner": _brief_user(owner) if owner else None,
            "stories": stories}


@app.post("/highlights/{hid}/rename")
def rename_highlight(hid: int, body: HighlightIn,
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("highlights", f"u{user.telegram_id}")
    h = db.get(models.StoryHighlight, hid)
    if h is None:
        raise HTTPException(404, "Highlight not found")
    if h.user_id != user.telegram_id:
        raise HTTPException(403, "Not your highlight")
    title = (body.title or "").strip()
    if not title:
        raise HTTPException(400, "A highlight needs a title")
    h.title = title
    db.commit()
    return _highlight_out(db, h, user.telegram_id)


@app.delete("/highlights/{hid}")
def delete_highlight(hid: int, request: Request,
                     x_init_data: str = Header(default=""),
                     user: models.User = Depends(current_user),
                     db: Session = Depends(get_db)):
    _enforce_rate("highlights", f"u{user.telegram_id}")
    h = db.get(models.StoryHighlight, hid)
    if h is None:
        raise HTTPException(404, "Highlight not found")
    real_id = getattr(user, "_real_id", user.telegram_id)
    admin_own = user.telegram_id in settings.ADMIN_IDS \
        and real_id == user.telegram_id
    if h.user_id != user.telegram_id and not admin_own:
        raise HTTPException(403, "Not your highlight")
    if h.user_id != user.telegram_id:
        # Phase 312 (audit #4): admin deleting another member's
        # highlight needs TOTP + freshness.
        _require_totp(user.telegram_id)
        _require_admin_fresh(request, x_init_data,
                             user_id=user.telegram_id)
    db.query(models.HighlightStory).filter_by(
        highlight_id=h.id).delete()
    db.delete(h)
    db.commit()
    return {"ok": True}


@app.post("/highlights/{hid}/stories")
def add_highlight_stories(hid: int, body: HighlightIn,
                          user: models.User = Depends(current_user),
                          db: Session = Depends(get_db)):
    _enforce_rate("highlights", f"u{user.telegram_id}")
    h = db.get(models.StoryHighlight, hid)
    if h is None:
        raise HTTPException(404, "Highlight not found")
    if h.user_id != user.telegram_id:
        raise HTTPException(403, "Not your highlight")
    ids = _highlight_story_ids(body)
    if not ids:
        raise HTTPException(400, "Pick at least one story")
    existing = db.query(models.HighlightStory).filter_by(
        highlight_id=h.id).all()
    have = {r.story_id for r in existing}
    if len(have) + len([s for s in ids if s not in have]) > 50:
        raise HTTPException(400, "At most 50 stories per highlight")
    found = db.query(models.Story).filter(
        models.Story.id.in_(ids),
        models.Story.user_id == user.telegram_id).all()
    if len({s.id for s in found}) != len(ids):
        raise HTTPException(400, "Only your own stories can be added")
    pos = max([r.position for r in existing], default=-1) + 1
    for sid in ids:
        if sid in have:
            continue
        db.add(models.HighlightStory(
            highlight_id=h.id, story_id=sid, position=pos))
        pos += 1
    db.commit()
    return _highlight_out(db, h, user.telegram_id)


@app.delete("/highlights/{hid}/stories/{sid}")
def remove_highlight_story(hid: int, sid: int,
                           user: models.User = Depends(current_user),
                           db: Session = Depends(get_db)):
    _enforce_rate("highlights", f"u{user.telegram_id}")
    h = db.get(models.StoryHighlight, hid)
    if h is None:
        raise HTTPException(404, "Highlight not found")
    if h.user_id != user.telegram_id:
        raise HTTPException(403, "Not your highlight")
    db.query(models.HighlightStory).filter_by(
        highlight_id=h.id, story_id=sid).delete()
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Phase 69: Nexa, the 3D AI assistant. She appears only when a member
# opens the sidebar and taps her card. Chat brain = Google Gemini
# when GEMINI_API_KEY is set (text-only since Phase 183); without a
# key she answers from a built-in Nexora guide brain. The key never
# leaves the server.
# ---------------------------------------------------------------------------
# Phase 183 (audit M15): _b64/_wave went with the TTS helper —
# Nexa is TEXT-ONLY. _io stays (used by the design renderer).
import io as _io


class AssistantChatIn(BaseModel):
    message: str = Field(default="", max_length=500)
    history: list = Field(default_factory=list)


_NEXA_SYSTEM = (
    "You are Nexa, the cute 3D AI assistant girl inside Nexora "
    "Social, a social app that runs as a Telegram Mini App "
    "(bot @NexoraSocial_bot). You chat with members like a "
    "friendly companion, and you are the app's guide — you know "
    "everything below about how Nexora Social works. "
    "NAVIGATION: the bottom tabs are Feed, Videos, Design, "
    "Games, Tasks, Ranks and Profile. A floating glass button "
    "opens the sidebar, which holds Search, Messages, "
    "Notifications, Saved, Shared with me, the Admin Panel "
    "(owner only — it has a Site Backup card to download the "
    "whole site's data as one file, or restore it from a backup "
    "file by typing RESTORE) and Nexa herself — that is where members "
    "find you. Every main page can be refreshed by pulling "
    "down from the top. "
    "FEED: Explore shows everyone, Following shows people you "
    "follow. Like with the heart (likes give no points), "
    "comment, save, or open the menu for Share, Copy link, "
    "Download, View profile, Follow, Not interested or Report; "
    "your own posts also have Edit and Delete there. Tap Repost "
    "to share a post to your own feed, and Reply under any "
    "comment to answer it directly. Views "
    "count once per person. A little way down the Explore "
    "feed, a Suggested for you card suggests people to "
    "follow — tap Follow on anyone there, or tap their "
    "photo or name to open their profile first; the cross "
    "hides the card for now. "
    "TRENDING: the sidebar has a Trending page — the hottest "
    "posts of the last 7 days, ranked by recent likes, comments "
    "and views, with the top hashtags on top; tap a hashtag to "
    "see every post with that tag. "
    "CREATOR TOOLS: pin one of your own posts from its menu "
    "and it shows first on your profile with a 📌 badge; save "
    "an unfinished post as a draft from the composer and finish "
    "it later from My drafts in your profile extras; like any "
    "comment with the little heart under it; and add a poll to "
    "a post from the composer — members vote once, and the "
    "results show live as percentages. "
    "POSTING: write from the Feed composer, or send a photo or "
    "video directly to @NexoraSocial_bot in chat with a "
    "caption and it becomes your post — the most reliable way "
    "to post videos. A post earns 10 points. "
    "VIDEOS: the Videos tab is full-screen reels — swipe to "
    "move, tap to pause, the speaker button toggles sound; "
    "liking, commenting and the menu work like the Feed. "
    "DESIGN: a gallery of designs with their prompts. Tap a "
    "design to read its prompt and copy it; HOLD a design for "
    "Similar, WhatsApp, Share and Save. Pull down to refresh — "
    "designs are ordered by your taste. Only the admin adds "
    "designs. "
    "POINTS: daily tasks on the Tasks page — check-in 20 "
    "points, the follow task 10, the comment task 5, the react "
    "task 10, each once a day, press Claim; the ad task is paused ""while no ad provider is live. The "
    "balance and history are in Settings, under From your "
    "profile. A referral earns 20 points when the friend makes "
    "their first post. "
    "REFERRALS: your invite link is in Settings, under From "
    "your profile. A "
    "referral is qualified when the friend joins AND makes a "
    "first post. "
    "MONETIZATION: Settings shows 6 targets — 500 "
    "followers, 12 qualified referrals, 25 posts, an account "
    "14 days old, 5000 lifetime points, and a 30-day check-in "
    "streak (one missed day resets it). Once unlocked, the member "
    "can request a crypto payout from Settings. "
    "PAYOUT: once monetization is unlocked, save your crypto "
    "wallet (TON, Gram or USDT) in the Payout wallet section "
    "of Settings, then request a payout in points — one "
    "request at a "
    "time. The admin reviews it, sets the crypto amount, pays it "
    "manually in crypto and records the transaction; the points "
    "leave your balance when the request is approved. Never quote "
    "a points-to-money rate — the admin sets the amount. "
    "TIPS: tap Tip on any post (in the menu on reels) or profile to tip "
    "its creator with Telegram Stars (10, 50, 100, 250 or a "
    "custom amount up to 10000). The invoice arrives in the "
    "member's Telegram chat with the bot — the payment happens "
    "there, not inside the app. Stars land in the bot's balance; "
    "creators are paid out through the crypto payout flow. "
    "VERIFICATION: the blue badge. Members with at least 1000 "
    "followers can apply from Settings, under From your "
    "profile; the admin "
    "approves applications. "
    "MESSAGES AND STORIES: the message button opens chats and "
    "stories; members can message anyone from their profile. "
    "Stories are photos that live for 24 hours, seen by "
    "followers and the official account. "
    "APP PIN: a 4-digit PIN set from Settings → App PIN locks "
    "the app — every later open asks for the PIN first; a "
    "forgotten PIN is cleared after a fresh Telegram sign-in "
    "check. "
    "GAMES: open the Games page and pull the lamp cord to "
    "light the room, then play 7 games — Archery, "
    "Forest Drive, Runner Rush, Island Plane Landing, "
    "Highway Drive, Nexora Hole and BOTIXA (arena fighting, "
    "swallow the city and grow biggest in 90 seconds) "
    "(Highway Drive is Future EV 2040: white holographic "
    "cockpit, solar canopy highway, pod traffic) "
    "(Archery: drag to aim past the drifting bars at the SUCCESS "
    "target; solo is a level climb — score the quota in 10 "
    "arrows to advance, each level has a new sky and gets "
    "harder with faster bars, a smaller moving target and "
    "wind; your level and total are saved, so a solo run "
    "resumes where you left it, and the New run button "
    "starts over; also two players on one phone, or invite a "
    "friend with a challenge message). Games give "
    "no points, they are just for fun. "
    "PROFILE: the round camera badges change your photo and "
    "cover. A bio can be up to 500 characters. Your name can "
    "change once every 60 days; the @username belongs to "
    "Telegram and cannot be changed here. Profiles show "
    "followers and following counts. "
    "THEME COLOURS: in Settings, the Theme section lets you "
    "pick a colour shade — one shade can "
    "recolour the whole app, or you can assign different "
    "shades to the background, the cards and the accent "
    "buttons. Text colours adjust automatically so they "
    "never blend into the background. Your theme is saved "
    "on your own account only — changing yours never "
    "changes anyone else's app, and theirs never changes "
    "yours. "
    "SEARCH: from the sidebar or the search button — type and "
    "press Enter. Usernames are shown so members with the "
    "same name can be told apart. "
    "SAVED AND SHARED: in the sidebar Library — posts and "
    "designs you saved, and things others shared with you. "
    "SAFETY: from any profile you can block or mute a member "
    "and you will stop seeing each other; report bad posts "
    "from their menu. The official account Nexora Social "
    "(@nexora, verified) is followed by everyone and cannot "
    "be unfollowed or blocked. "
    "ACCOUNT: Settings has a Data Control section — there "
    "you can download a copy of your main data (profile, posts, ""comments, points history and follow lists) as a "
    "JSON file, or have the bot send that file to your Telegram "
    "chat (best on phones). Deleting your account is asked "
    "there too, by typing DELETE. Under it sits the After "
    "Rain Effect card: turning it on covers your own Me "
    "screen with gentle raindrops on glass — it is only a "
    "decoration, only on that screen, and only you see it. "
    "Log out is in the sidebar. "
    "YOU: you live in the sidebar; members chat with you by text. "
    "RULES: always reply in English. Keep answers short and friendly: "
    "1-3 sentences of plain text, no markdown and no lists; "
    "for how-to questions, give the key steps inside those "
    "sentences. Never promise earnings, money, prizes or "
    "dates. If something is not covered above, say you are "
    "not sure and point to the closest page."
)


def _nexa_fallback(text):
    """Built-in guide brain (no API key): friendly, English-only,
    and honest that full AI chat needs the owner's Gemini key."""
    t = text.lower()

    def has(*words):
        return any(w in t for w in words)

    if has("hi", "hello", "hey", "salam", "হাই", "হ্যালো", "সালাম",
           "আসসালামু"):
        return ("Hi! I'm Nexa, your AI friend inside Nexora Social. "
                "Ask me about posts, points, tasks or designs!")
    if has("নাম", "name", "কে তুমি", "who are you"):
        return ("I'm Nexa! I live inside Nexora Social — you will "
                "find me whenever you open the sidebar.")
    if has("point", "পয়েন্ট", "স্টার", "star"):
        return ("You earn points from daily tasks: 20 for check-in, "
                "10 for the follow task and 5 for the comment task. "
                "Open the Tasks page and claim yours!")
    if has("verif", "ব্যাজ", "badge", "ভেরিফাই", "নীল টিক"):
        return ("The blue badge needs at least 1000 followers — "
                "apply from Settings and the admin approves it.")
    if has("story", "স্টোরি"):
        return ("Stories are photos that live 24 hours — post one "
                "from the Messages page and your followers will see it.")
    if has("profile", "প্রোফাইল", "cover", "কভার", "bio",
           "বায়ো", "নাম বদল", "change name", "ছবি বদল"):
        return ("Tap the camera badges on your profile to change "
                "your photo and cover; a bio can be 500 characters, "
                "and your name can change once every 60 days.")
    if has("block", "ব্লক", "mute", "মিউট"):
        return ("Open their profile and tap Block — from then on "
                "you will not see each other at all.")
    if has("post", "পোস্ট", "upload", "আপলোড", "ভিডিও", "video",
           "ছবি", "photo"):
        return ("Posting is easy: write from the Feed, or send a "
                "photo or video straight to @NexoraSocial_bot in chat "
                "and it becomes your feed post!")
    if has("design", "ডিজাইন"):
        return ("The Design tab is full of pretty designs with their "
                "prompts — hold any design to save, share or find "
                "similar ones!")
    if has("money", "টাকা", "withdraw", "monet", "মনিটাইজ",
           "আয়", "income", "earn"):
        return ("Monetization unlocks at 6 targets: 500 followers, "
                "12 qualified referrals, 25 posts, 14 days old, "
                "5000 points and a 30-day check-in streak. Track "
                "your progress in Settings!")
    if has("pin", "পিন", "lock", "লক"):
        return ("Set a 4-digit PIN in Settings → App PIN — every "
                "later app open then asks for it first. Forgot it? "
                "Tap Forgot PIN on the lock screen and your Telegram "
                "identity clears it.")
    if has("game", "গেম", "খেল"):
        return ("The Games page has 7 games — Archery, Forest Drive, "
                "Runner Rush, Island Plane Landing, Highway Drive "
                "Nexora Hole and BOTIXA! "
                "Pull the lamp "
                "cord to light the room first.")
    if has("suggest", "who to follow", "কাকে ফলো", "সাজেস্ট",
           "follow করব", "new people"):
        return ("Scroll a little way down the Feed and the Suggested "
                "for you card shows people to follow — just tap "
                "Follow on anyone there!")
    if has("refer", "রেফার", "invite", "বন্ধু"):
        return ("Share your referral link from Settings — when a "
                "friend joins and makes their first post, you earn "
                "20 points!")
    if has("thank", "ধন্যবাদ", "শুকরিয়া"):
        return ("You're welcome! I'm right here if you need "
                "anything else.")
    if has("bye", "বিদায়", "যাই"):
        return ("Bye! Come back soon — open the sidebar and I'll "
                "be here.")
    if has("সাহায্য", "help", "হেল্প"):
        return ("I can help with posts, points, tasks, referrals, "
                "designs, games and monetization — just type a "
                "topic!")
    return ("Good question! I'm still learning — ask me about "
            "posts, points, tasks, designs or monetization and "
            "I'll do my best.")


# Google retires/renames Gemini models quickly (checked live
# 2026-11-03: 2.0-flash gone, 2.5-flash closed to new keys,
# 3.8-flash intermittently 503) — try in order, first win works.
_NEXA_CHAT_MODELS = ("gemini-3-flash-preview", "gemini-3.8-flash",
                     "gemini-flash-latest")
# Phase 183 (audit M15): the TTS models are gone with the
# voice routes — Nexa is TEXT-ONLY.


# Phase 183 (audit M17): ONE overall budget for the whole
# Gemini chain — 25 s across all models and retries, not
# 20 s per attempt (up to ~120 s of "thinking…" while a
# server worker sits blocked). The client aborts at 30 s.
_NEXA_CHAT_BUDGET_SECONDS = 25


_GEMINI_BREAKER = {"fails": 0, "open_until": 0.0}


def _gemini_chat(message, history):
    key = settings.GEMINI_API_KEY
    if not key:
        return None
    # Phase 357: circuit breaker — after 5 straight failures the
    # chain rests 60 s instead of every Nexa message eating the
    # full 25 s budget against a down provider.
    if time.monotonic() < _GEMINI_BREAKER["open_until"]:
        return None
    deadline = time.monotonic() + _NEXA_CHAT_BUDGET_SECONDS
    contents = []
    for h in (history or [])[-6:]:
        if not isinstance(h, dict):
            continue
        # Phase 183 (audit L14): only "user" and "nexa"
        # roles are accepted — anything else (a
        # client-claimed "model" / "system" / "assistant"
        # turn) is dropped, never trusted as model output.
        if h.get("role") not in ("user", "nexa"):
            continue
        txt = str(h.get("text", ""))[:500].strip()
        if txt:
            contents.append({
                "role": "model" if h.get("role") == "nexa" else "user",
                "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": message}]})
    # Phase 72 (owner: she answers too slowly): the flash models
    # spent 300+ tokens "thinking" before every short reply.
    # thinkingBudget 0 turns that off (verified live: full answer,
    # zero thought tokens). If a model ever rejects the field with
    # a 400, the same model is retried once without it.
    gen = {"maxOutputTokens": 1500, "temperature": 0.7,
           "thinkingConfig": {"thinkingBudget": 0}}
    body = {
        "system_instruction": {"parts": [{"text": _NEXA_SYSTEM}]},
        "contents": contents,
        "generationConfig": gen,
    }
    for model in _NEXA_CHAT_MODELS:
        for attempt in (gen, {"maxOutputTokens": 1500,
                              "temperature": 0.7}):
            # The budget is shared across every attempt: a
            # slow model eats the time the next one would use.
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            body["generationConfig"] = attempt
            try:
                r = httpx.post(
                    "https://generativelanguage.googleapis.com/"
                    "v1beta/"
                    f"models/{model}:generateContent",
                    headers={"x-goog-api-key": key}, json=body,
                    timeout=min(20, left))
            except Exception:
                break
            if r.status_code == 400 and attempt is gen:
                continue
            if r.status_code != 200:
                break
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                out = "".join(p.get("text", "")
                              for p in parts).strip()
            except Exception:
                break
            if out:
                _GEMINI_BREAKER["fails"] = 0
                return out[:900]
            break
    _GEMINI_BREAKER["fails"] += 1
    if _GEMINI_BREAKER["fails"] >= 5:
        _GEMINI_BREAKER["open_until"] = time.monotonic() + 60
        _GEMINI_BREAKER["fails"] = 0
    return None


# Phase 183 (audit M15): the Gemini TTS helper is REMOVED with the
# voice routes — Nexa is TEXT-ONLY (owner order). Any
# authed caller could previously get TTS from these routes.



# --- Phase 78: Nearby — an opt-in live map of members around you --
# A member appears ONLY while sharing is on and their fix is fresh
# (<= 10 min, i.e. their app is open). To see others you must share
# yourself. Mutual follows get the exact spot; everyone else is
# shown fuzzed by a stable 50-100 m offset (same all day, so the
# dot does not jump) — close enough to meet, never a stranger's
# doorstep. Blocked pairs never see each other.

class LocationIn(BaseModel):
    lat: float
    lon: float
    share: bool = True


def _haversine_m(lat1, lon1, lat2, lon2):
    from math import asin, cos, radians, sin, sqrt
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = (sin(dlat / 2) ** 2
         + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2)
    return 6371000 * 2 * asin(sqrt(a))


def _bearing_deg(lat1, lon1, lat2, lon2):
    from math import atan2, cos, degrees, radians, sin
    dlon = radians(lon2 - lon1)
    x = sin(dlon) * cos(radians(lat2))
    y = (cos(radians(lat1)) * sin(radians(lat2))
         - sin(radians(lat1)) * cos(radians(lat2)) * cos(dlon))
    return (degrees(atan2(x, y)) + 360) % 360


def _fuzz(lat, lon, tid):
    """A stable 50-100 m offset for one member — the SAME
    offset every day. Phase 182 (audit L20): the seed used
    to rotate daily ("nx-fuzz:{tid}:{date}"), so averaging
    positions across days converged toward the true spot.
    The seed is now derived from the MEMBER id only, so the
    displayed position is constant over time. One-time
    effect: everyone's fuzzed position shifts once when
    this lands. Mutual-exact location is unchanged."""
    import hashlib
    from math import cos, pi, radians, sin
    seed = int(hashlib.sha256(
        f"nx-fuzz:{tid}".encode()
    ).hexdigest()[:8], 16)
    ang = (seed % 360) * pi / 180.0
    dist = 50 + (seed >> 9) % 51
    dlat = dist * cos(ang) / 111320.0
    dlon = dist * sin(ang) / (111320.0 * max(0.2, cos(radians(lat))))
    return lat + dlat, lon + dlon


@app.post("/me/location")
def update_location(body: LocationIn,
                    user: models.User = Depends(current_user),
                    db: Session = Depends(get_db)):
    _enforce_rate("location", f"u{user.telegram_id}")
    if not body.share:
        user.share_location = False
        user.lat = None
        user.lon = None
        user.loc_at = None
        db.commit()
        return {"ok": True, "sharing": False}
    if not (-90 <= body.lat <= 90 and -180 <= body.lon <= 180):
        raise HTTPException(400, "Invalid coordinates")
    user.share_location = True
    user.lat = body.lat
    user.lon = body.lon
    user.loc_at = datetime.utcnow()
    db.commit()
    return {"ok": True, "sharing": True}


@app.get("/me/nearby")
def nearby(user: models.User = Depends(current_user),
           db: Session = Depends(get_db)):
    fresh = datetime.utcnow() - timedelta(minutes=10)
    if (not user.share_location or user.lat is None or user.lon is None
            or user.loc_at is None or user.loc_at < fresh):
        return {"sharing": False, "people": []}
    blocked = _block_related_ids(db, user.telegram_id)
    muted = _muted_ids(db, user.telegram_id)
    rows = (db.query(models.User)
            .filter(models.User.share_location.is_(True),
                    models.User.loc_at >= fresh,
                    models.User.telegram_id != user.telegram_id,
                    models.User.is_banned.is_(False))
            .limit(500).all())  # Phase 315 bound
    i_follow = {f.following_id for f in db.query(models.Follow)
                .filter_by(follower_id=user.telegram_id).all()}
    follows_me = {f.follower_id for f in db.query(models.Follow)
                  .filter_by(following_id=user.telegram_id).all()}
    people = []
    for u in rows:
        if u.telegram_id in blocked or u.lat is None or u.lon is None:
            continue
        # Phase 182 (audit L15/L16): muted members never show
        # on the viewer's map, and a private member shows
        # only to their followers (same rule as posts).
        if u.telegram_id in muted:
            continue
        if not _can_see_posts(db, user.telegram_id, u.telegram_id):
            continue
        if _haversine_m(user.lat, user.lon, u.lat, u.lon) > 500:
            continue
        mutual = (u.telegram_id in i_follow
                  and u.telegram_id in follows_me)
        dlat, dlon = ((u.lat, u.lon) if mutual
                      else _fuzz(u.lat, u.lon, u.telegram_id))
        people.append({
            "id": u.telegram_id,
            "name": u.first_name or "Member",
            "username": u.username or "",
            "verified": _verified(u),
            "photo_file_id": u.photo_file_id,
            "lat": round(dlat, 6), "lon": round(dlon, 6),
            "distance_m": int(round(
                _haversine_m(user.lat, user.lon, dlat, dlon))),
            "bearing": int(round(
                _bearing_deg(user.lat, user.lon, dlat, dlon))),
            "mutual": mutual,
        })
    people.sort(key=lambda q: q["distance_m"])
    return {"sharing": True,
            "me": {"lat": user.lat, "lon": user.lon},
            "people": people}


@app.get("/assistant/status")
def assistant_status(user: models.User = Depends(current_user)):
    return {"name": "Nexa", "ai": bool(settings.GEMINI_API_KEY)}


@app.post("/assistant/chat")
def assistant_chat(body: AssistantChatIn,
                   user: models.User = Depends(current_user),
                   db: Session = Depends(get_db)):
    _enforce_rate("assistant_chat", f"u{user.telegram_id}")
    msg = (body.message or "").strip()
    if not msg:
        raise HTTPException(400, "Say something first")
    # Phase 183 (audit L14): Nexa prompts go through the same
    # banned-word list as posts and comments — a banned word
    # is refused with the standard message, the word never
    # echoed. Replies need no output check (prompt-side only).
    if banned_word_in(db, msg):
        raise HTTPException(400, BANNED_WORD_MESSAGE)
    # Phase 183 (audit M16): "ai" is True ONLY when the reply
    # actually came from Gemini. The old code returned
    # bool(GEMINI_API_KEY) even for the canned fallback, so
    # the client showed "AI mode · Gemini" for a non-AI answer.
    ai_reply = _gemini_chat(msg, body.history)
    reply = ai_reply if ai_reply is not None else _nexa_fallback(msg)
    return {"reply": reply, "ai": ai_reply is not None}


# Phase 183 (audit M15): /assistant/reply and
# /assistant/speak are REMOVED entirely — Nexa is TEXT-ONLY
# (owner order, Phase 75). The client never called them
# (it uses only /assistant/chat); the routes now answer 404.
# Routes 183 -> 181 (Phase 183); 181 -> 183 (Phase 184: L9
# follow-list routes).
