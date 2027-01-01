"""Phase 394 optional Upstash Redis cache (REST via httpx).

Ready, NOT active until owner sets UPSTASH_REDIS_REST_URL
+ UPSTASH_REDIS_REST_TOKEN (or REDIS_URL is ignored: no
redis package). Bounded in-memory TTL fallback, circuit
breaker after failures. Public keys only (nx394: prefix);
never cache feed/personalized/private data.
"""
import asyncio
import json
import os
import time

_mem = {}
_MAX = 256
_PREFIX = "nx394:"
_fail_until = 0.0
_fails = 0


def _cfg():
    return (os.environ.get("UPSTASH_REDIS_REST_URL", "").rstrip("/"),
            os.environ.get("UPSTASH_REDIS_REST_TOKEN", ""))


def _rest(cmd):
    global _fail_until, _fails
    url, tok = _cfg()
    if not url or not tok or time.time() < _fail_until:
        return None
    try:
        import httpx
        r = httpx.post(url, json=cmd, timeout=2.0,
                       headers={"Authorization": "Bearer " + tok})
        r.raise_for_status()
        _fails = 0
        return r.json().get("result")
    except Exception:
        _fails += 1
        if _fails >= 3:
            _fail_until = time.time() + 60
            _fails = 0
        return None


def cache_get(key):
    if not key.startswith(_PREFIX):
        return None
    v = _rest(["GET", key])
    if v:
        try:
            return json.loads(v)
        except Exception:
            return None
    hit = _mem.get(key)
    if hit and hit[0] > time.time():
        return hit[1]
    _mem.pop(key, None)
    return None


def cache_set(key, value, ttl=60):
    if not key.startswith(_PREFIX):
        return False
    _rest(["SET", key, json.dumps(value), "EX", str(int(ttl))])
    if len(_mem) >= _MAX:
        _mem.pop(next(iter(_mem)), None)
    _mem[key] = (time.time() + ttl, value)
    return True


def cache_del(key):
    _mem.pop(key, None)
    _rest(["DEL", key])


async def cache_get_async(key):
    return await asyncio.to_thread(cache_get, key)


async def cache_set_async(key, value, ttl=60):
    return await asyncio.to_thread(cache_set, key, value, ttl)


async def cache_del_async(key):
    return await asyncio.to_thread(cache_del, key)
