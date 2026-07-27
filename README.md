# Distributed Rate Limiter

Many simple rate limiter implementations work perfectly on a single server — but break the moment an application is deployed across multiple instances.

## The problem this solves

A basic rate limiter keeps a counter in memory: "has this user made too many requests?" That works fine on one server. But real APIs typically run behind a load balancer across multiple server instances for redundancy and scale. The moment there's more than one server, an in-memory counter breaks silently: a user gets blocked on Server A, then gets routed to Server B, which has no idea they were already rate-limited, and lets them through. The limit is enforced in name only.

The goal of this project was to build and validate a rate limiter that stays correct across multiple API instances — not just talk about the concept. Instead of storing state inside each server, this project stores it in **Redis**, one shared, fast data store that every server instance reads from and writes to. Redis was a natural fit here because it's fast enough to check on every request without adding noticeable latency, and it supports running small scripts atomically — which turned out to matter a lot (see below). It doesn't matter which server a request lands on; both are checking the same source of truth, so the limit actually holds.

I also didn't just assume it worked — I load-tested it, found a real concurrency bug in my own logic, and fixed it. That story is below.

## How it works

- Each user gets a **token bucket**: a set number of tokens (`CAPACITY`) that refill over time at a fixed rate (`REFILL_RATE` tokens/sec).
- Every request costs 1 token. If a user has no tokens left, the request is blocked.
- Bucket state (`tokens`, `last_check`) is stored in Redis, keyed per user, so any server instance can read/update it.
- I chose token bucket specifically because it allows short bursts of traffic (useful for real usage patterns) while still enforcing a long-term average rate — unlike a fixed window counter, which can allow double the limit right at a window boundary.

## A real bug I found and fixed

Early on, I load-tested the limiter by firing 50 concurrent requests at it (capacity = 5). Instead of blocking 45 of them, it allowed 28. This was a **race condition**: reading the current token count and writing the updated count back were two separate Redis calls. Since multiple requests could execute this read-then-write sequence at nearly the same instant, several requests observed the same "5 tokens available" state before any of them had written their update back — so far more requests got through than the limit allowed.

**Fix:** rewrote the read-check-update-write logic as a single script executed atomically inside Redis, so no two requests can interleave mid-operation — Redis guarantees the whole script runs as one uninterruptible step.

## Results

Using a bucket capacity of 5:

- **Sequential requests:** first 5 requests allowed, all subsequent requests correctly blocked.
- **Concurrent test, before fix (50 simultaneous requests):** 28 allowed, 22 blocked — the race condition let far more through than it should have.
- **Concurrent test, after atomic Lua fix (50 simultaneous requests):** 5 allowed, 45 blocked — correct, matches the configured capacity exactly.
- **Automated test suite:** 4/4 tests passing, covering capacity enforcement, user isolation, and token refill over time.

![Load test result showing 5 allowed, 45 blocked](screenshots/load-test-result.png)

## Architecture

```
                         +--------------------+
                         |   (Load Balancer)  |
                         +--------------------+
                             /            \
                            /              \
                 +----------------+   +----------------+
                 |  FastAPI #1    |   |  FastAPI #2    |
                 |  (port 8000)   |   |  (port 8001)   |
                 +----------------+   +----------------+
                            \              /
                             \            /
                          +------------------+
                          |      Redis       |
                          |  (shared state)  |
                          +------------------+
```

Both server instances are stateless on their own — neither holds any rate-limit data itself. All of it lives in Redis, so it doesn't matter which server a request lands on.

## Running it

**With Docker (recommended — starts Redis + both server instances):**
```bash
docker compose up --build
```
- Server 1: http://localhost:8000
- Server 2: http://localhost:8001

![Docker Compose starting Redis and both server instances](screenshots/docker-compose-up.png)

**Locally (without Docker):**
```bash
python -m venv venv
venv\Scripts\activate       # on Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
docker run -d --name redis-limiter -p 6379:6379 redis
uvicorn main:app --reload
```

## Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/request/{user_id}` | GET | Check/consume a token for a user |
| `/stats` | GET | Cumulative allowed/blocked counts |
| `/users` | GET | Current token count + status per user |
| `/recent` | GET | Last 25 requests, newest first |
| `/fire` | POST | Fires 30 test requests across sample users |
| `/dashboard` | GET | Live dashboard UI |

## Live dashboard

Visit `/dashboard` on either server to see a live-updating view of the system:
- Cumulative allowed/blocked counts and a live ratio bar
- A "Fire Test Traffic" button to generate live load on demand, useful for demoing without a separate script
- A per-user table of current token counts and last status
- A scrolling feed of the most recent individual requests

![Live dashboard showing allowed/blocked counts, user table, and activity log](screenshots/dashboard.png)

## Configuration

Rate limit behavior is configurable via environment variables (with sensible defaults):

| Variable | Default | Description |
|---|---|---|
| `RATE_LIMIT_CAPACITY` | 5 | Max tokens (burst size) per user |
| `RATE_LIMIT_REFILL_RATE` | 1 | Tokens refilled per second |
| `REDIS_HOST` | localhost | Redis host to connect to |

Set these in `docker-compose.yml` or your shell environment.

## Load testing

`load_test.py` fires 50 concurrent requests using Python threads to simulate real traffic and verify the limiter holds up under load:
```bash
python load_test.py
```

## Automated tests

`test_bucket.py` covers the core guarantees of the system using pytest:
- A fresh user's first request is allowed
- Exactly `CAPACITY` requests succeed before blocking kicks in
- Different users are rate-limited independently of each other
- Tokens correctly refill over time, un-blocking a previously blocked user

Requires Redis running locally on port 6379:
```bash
pytest test_bucket.py -v
```
All 4 tests pass.

## Tech stack

- **FastAPI** — web framework / API layer
- **Redis** — shared state store across instances, with atomic scripting to prevent race conditions
- **Docker Compose** — multi-container orchestration (Redis + 2 API instances)

## What I'd add next

- Distributed load test across many concurrent clients (not just threads on one machine)
- Sliding-window rate limiting as an alternative algorithm, selectable via config
- API key based auth instead of raw user_id in the URL
- Prometheus/Grafana metrics for observability