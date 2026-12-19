"""Simultaneous clients on a loopback test instance, using one disposable run."""

import asyncio, time, os, json, statistics, math
from pathlib import Path
from urllib.parse import urlparse
import httpx

URL = os.getenv("LENS_URL", "http://127.0.0.1:18187")
assert urlparse(URL).hostname in ("127.0.0.1", "localhost")


async def run():
    async with httpx.AsyncClient(base_url=URL, timeout=45, trust_env=False) as c:
        d = (await c.post("/api/demo")).raise_for_status().json()
        path = "/api/runs/" + d["id"]

        async def request(i):
            start = time.perf_counter()
            response = await c.get(path)
            data = response.raise_for_status().json()
            assert (
                data["id"] == d["id"]
                and data["count"] == 22
                and len(data["events"]) == 22
            )
            return round((time.perf_counter() - start) * 1000, 1)

        try:
            results = await asyncio.gather(
                *(request(i) for i in range(100)), return_exceptions=True
            )
        finally:
            (await c.delete(path)).raise_for_status()
        times = sorted(x for x in results if isinstance(x, float))
        meta = dict(
            operation="GET /api/runs/{id}",
            clients=100,
            successes=len(times),
            errors=[type(x).__name__ for x in results if isinstance(x, Exception)],
            median_ms=statistics.median(times),
            p95_ms=times[math.ceil(0.95 * len(times)) - 1],
        )
        print(meta)
        Path(os.getenv("LOAD_REPORT", "evidence/concurrency.json")).write_text(
            json.dumps({**meta, "ms": times}, indent=2)
        )
        assert len(times) == 100


asyncio.run(run())
