import secrets
import time

import httpx

with httpx.Client(base_url="http://127.0.0.1:8000/api/v1/", timeout=30) as api:
    account = {
        "username": "demo_" + secrets.token_hex(5),
        "password": secrets.token_urlsafe(20),
        "workspace": "Workshop",
    }
    token = (
        api.post("auth/register", json=account)
        .raise_for_status()
        .json()["access_token"]
    )
    api.headers["Authorization"] = "Bearer " + token
    job = (
        api.post("jobs", json={"idea": "Connect mentors with new hires"})
        .raise_for_status()
        .json()
    )
    for _ in range(60):
        state = api.get("jobs/" + job["id"]).raise_for_status().json()
        if state["status"] == "completed":
            print(state["result"])
            break
        if state["status"] == "failed":
            raise SystemExit("Generation failed. Check server settings.")
        time.sleep(0.5)
    else:
        raise SystemExit("Timed out")
