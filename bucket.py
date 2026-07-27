import time

class TokenBucket:
    def __init__(self, capacity: int, refill_rate: float):
        """
        capacity: max tokens the bucket can hold (= max requests allowed in a burst)
        refill_rate: tokens added per second (= average allowed rate)
        """
        self.capacity = capacity
        self.tokens = capacity
        self.refill_rate = refill_rate
        self.last_check = time.time()

    def allow_request(self) -> bool:
        now = time.time()
        elapsed = now - self.last_check
        self.last_check = now

        # refill tokens based on time passed
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)

        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


# quick manual test
if __name__ == "__main__":
    bucket = TokenBucket(capacity=5, refill_rate=1)  # 5 tokens max, refills 1/sec
    for i in range(8):
        print(f"Request {i+1}: {'ALLOWED' if bucket.allow_request() else 'BLOCKED'}")