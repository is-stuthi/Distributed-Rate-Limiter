import redis
import time
import os
import json

REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

CAPACITY = int(os.environ.get("RATE_LIMIT_CAPACITY", 5))
REFILL_RATE = float(os.environ.get("RATE_LIMIT_REFILL_RATE", 1))

LUA_SCRIPT = """
local key = KEYS[1]
local capacity = tonumber(ARGV[1])
local refill_rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])

local data = redis.call("HMGET", key, "tokens", "last_check")
local tokens = tonumber(data[1])
local last_check = tonumber(data[2])

if tokens == nil then
    tokens = capacity
    last_check = now
end

local elapsed = now - last_check
tokens = math.min(capacity, tokens + elapsed * refill_rate)

local allowed = 0
if tokens >= 1 then
    tokens = tokens - 1
    allowed = 1
end

redis.call("HSET", key, "tokens", tokens, "last_check", now)

return {allowed, tokens}
"""

script = r.register_script(LUA_SCRIPT)

def allow_request(user_id: str) -> bool:
    key = f"bucket:{user_id}"
    now = time.time()
    result = script(keys=[key], args=[CAPACITY, REFILL_RATE, now])
    allowed = (result[0] == 1)
    tokens_left = round(float(result[1]), 2)

    # global stats
    if allowed:
        r.incr("stats:allowed")
    else:
        r.incr("stats:blocked")

    # per-user latest status (for the table)
    r.hset(f"user:{user_id}", mapping={
        "tokens_left": tokens_left,
        "last_status": "allowed" if allowed else "blocked",
        "last_seen": now
    })
    r.sadd("known_users", user_id)  # keep a set of all users we've seen

    # recent activity log (newest first, capped at 25 entries)
    log_entry = json.dumps({
        "user": user_id,
        "status": "allowed" if allowed else "blocked",
        "time": now
    })
    r.lpush("recent_log", log_entry)
    r.ltrim("recent_log", 0, 24)  # keep only latest 25

    return allowed

def get_stats():
    allowed = int(r.get("stats:allowed") or 0)
    blocked = int(r.get("stats:blocked") or 0)
    return {"allowed": allowed, "blocked": blocked}

def get_users():
    users = r.smembers("known_users")
    result = []
    for u in users:
        data = r.hgetall(f"user:{u}")
        if data:
            result.append({
                "user_id": u,
                "tokens_left": data.get("tokens_left"),
                "last_status": data.get("last_status")
            })
    return result

def get_recent_log():
    entries = r.lrange("recent_log", 0, 24)
    return [json.loads(e) for e in entries]