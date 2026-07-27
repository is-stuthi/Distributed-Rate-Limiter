import time
import redis
from redis_bucket import allow_request, CAPACITY, r

def setup_function():
    """Runs before every test — wipe Redis so tests don't interfere with each other."""
    r.flushall()

def test_first_request_is_allowed():
    result = allow_request("test_user_1")
    assert result == True

def test_capacity_limit_enforced():
    user = "test_user_2"
    results = [allow_request(user) for _ in range(CAPACITY + 3)]
    # first CAPACITY requests should be allowed, the rest blocked
    assert results[:CAPACITY] == [True] * CAPACITY
    assert results[CAPACITY:] == [False] * 3

def test_different_users_are_independent():
    user_a_result = allow_request("test_user_a")
    # user_a might have used their tokens in other tests, so drain fully
    for _ in range(CAPACITY):
        allow_request("test_user_a")

    # user_b should still be totally fresh
    user_b_result = allow_request("test_user_b")
    assert user_b_result == True

def test_tokens_refill_over_time():
    user = "test_user_refill"
    # drain the bucket completely
    for _ in range(CAPACITY):
        allow_request(user)

    # should be blocked immediately after draining
    assert allow_request(user) == False

    # wait long enough for at least 1 token to refill
    time.sleep(1.5)

    assert allow_request(user) == True