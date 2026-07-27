from fastapi import FastAPI
from fastapi.responses import FileResponse
import random
import string
from redis_bucket import allow_request, get_stats, get_users, get_recent_log

app = FastAPI()

@app.get("/request/{user_id}")
def make_request(user_id: str):
    if allow_request(user_id):
        return {"status": "allowed"}
    else:
        return {"status": "blocked"}

@app.get("/stats")
def stats():
    return get_stats()

@app.get("/users")
def users():
    return get_users()

@app.get("/recent")
def recent():
    return get_recent_log()

@app.post("/fire")
def fire_test_traffic():
    # simulate a burst of traffic from a handful of random users
    sample_users = [f"user_{c}" for c in "ABCDE"]
    results = []
    for _ in range(30):
        user_id = random.choice(sample_users)
        status = "allowed" if allow_request(user_id) else "blocked"
        results.append({"user": user_id, "status": status})
    return {"fired": len(results), "results": results}

@app.get("/dashboard")
def dashboard():
    return FileResponse("dashboard.html")