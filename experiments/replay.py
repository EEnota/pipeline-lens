"""Measure the optional application model against the immutable demo events."""

import json, os, httpx, time
from pathlib import Path

client = httpx.Client(
    base_url=os.environ.get("LENS_URL", "http://127.0.0.1:18182"), timeout=120
)
assert client.get("/api/health").json()["ai"]
names = ["source", "staging", "mart"]
files = [("files", (f"{n}.csv", Path(f"examples/{n}.csv").read_bytes())) for n in names]
profile = (
    client.post("/api/profile", files=files, data={"use_ai": "true"})
    .raise_for_status()
    .json()
)
run = client.post("/api/demo").raise_for_status().json()
observations = []
path = "/api/runs/" + run["id"]
for e in run["events"]:
    t = time.perf_counter()
    a = client.post(path + "/" + str(e["id"]) + "/advice").raise_for_status().json()
    observations.append(
        dict(
            id=e["id"],
            kind=e["kind"],
            milliseconds=round(1000 * (time.perf_counter() - t)),
            **a,
        )
    )
    Path("evidence/replay.json").write_text(
        json.dumps(
            dict(profile=profile, results=observations), ensure_ascii=False, indent=2
        )
    )
client.delete(path).raise_for_status()
print(
    "Accepted diagnosis / matching category:",
    sum(x["model"] for x in observations),
    sum(x["summary_model"] for x in observations),
)
