import requests
import threading
import time

URL = "http://127.0.0.1:8000/request/testuser"
NUM_REQUESTS = 50

results = {"allowed": 0, "blocked": 0}
lock = threading.Lock()

def fire_request():
    response = requests.get(URL)
    status = response.json()["status"]
    with lock:
        results[status] += 1

start = time.time()
threads = [threading.Thread(target=fire_request) for _ in range(NUM_REQUESTS)]

for t in threads:
    t.start()
for t in threads:
    t.join()

elapsed = time.time() - start

print(f"Fired {NUM_REQUESTS} requests in {elapsed:.3f} seconds")
print(f"Allowed: {results['allowed']}")
print(f"Blocked: {results['blocked']}")