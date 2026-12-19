"""Run from the root with python -m tests.bench on a disposable installation."""

import io, json, os, time, statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import httpx
from lens.core import read, compare


def sample(step):
    f = io.StringIO()
    f.write("order_id,amount,region\n")
    for i in range(100000):
        if step and i % 1000 == 0:
            continue
        f.write(f"{i},{i % 200},A\n")
    return f.getvalue().encode()


raw = [sample(i) for i in range(3)]
times = []
for _ in range(5):
    t = time.perf_counter()
    frames = [read("x.csv", x) for x in raw]
    r = compare(frames, ["1", "2", "3"], "order_id")
    assert r["totals"] == {"lost": 100}
    times.append(round(time.perf_counter() - t, 3))
    del frames
print(times, flush=True)
url = os.getenv("LENS_URL", "http://127.0.0.1:18182")
with httpx.Client(base_url=url, timeout=60) as client:

    def check(i):
        t = time.perf_counter()
        d = client.post("/api/demo").raise_for_status().json()
        assert d["count"] == 22
        duration = round((time.perf_counter() - t) * 1000)
        client.delete("/api/runs/" + d["id"]).raise_for_status()
        return duration

    with ThreadPoolExecutor(max_workers=8) as pool:
        latency = list(pool.map(check, range(40)))
    result = dict(
        rows=[100000, 99900, 99900],
        seconds=times,
        median=statistics.median(times),
        db=client.get("/api/health").json()["db"],
        workers=8,
        requests_ms=latency,
        p95_ms=sorted(latency)[37],
    )
    print(result)
    Path("evidence/benchmark.json").write_text(json.dumps(result, indent=2))
