import os, uuid, time, json, logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Literal
from fastapi import FastAPI, UploadFile, Form, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from . import core, storage, ai
from .monitor import monitor

ROOT = Path(__file__).resolve().parents[1]
app = FastAPI(title="Pipeline Lens", version="1.1.2", lifespan=storage.lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def guard(req: Request, call_next):
    if req.headers.get("sec-fetch-site") == "cross-site" or (
        req.headers.get("origin")
        and req.headers["origin"] != str(req.base_url).rstrip("/")
    ):
        return JSONResponse({"detail": "Только локальный доступ"}, 403)
    if int(req.headers.get("content-length", "0")) > 52000000:
        return JSONResponse({"detail": "Лимит запроса 52 МБ"}, 413)
    start = time.perf_counter()
    try:
        res = await call_next(req)
    except Exception:
        monitor.request(500, (time.perf_counter() - start) * 1000)
        raise
    monitor.request(res.status_code, (time.perf_counter() - start) * 1000)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Cache-Control"] = "no-store"
    if not req.url.path.startswith("/docs"):
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'"
        )
    logging.getLogger("uvicorn.error").info(
        "HTTP %s %.0fms", res.status_code, (time.perf_counter() - start) * 1000
    )
    return res


@app.exception_handler(ValueError)
async def bad(req, exc):
    return JSONResponse({"detail": str(exc)}, 422)


def load(files):
    if not 2 <= len(files) <= 6:
        raise ValueError("Выберите от 2 до 6 файлов")
    return [core.read(f.filename, f.file.read(16 * 1024**2 + 1)) for f in files]


def run(frames, names, key, title, fields=None):
    doc = core.compare(frames, names, key, fields)
    doc.update(
        id=uuid.uuid4().hex, title=title, created=datetime.now(timezone.utc).isoformat()
    )
    return storage.save(doc)


@app.get("/api/health")
def health():
    return dict(
        db="PostgreSQL" if os.getenv("DATABASE_URL") else "SQLite",
        ai=bool(os.getenv("LENS_MODEL_URL")),
        runs=storage.run_count(),
    )


@app.get("/api/metrics")
def metrics():
    return monitor.report()


@app.post("/api/demo")
def demo():
    frames = [
        core.read(n, (ROOT / "examples" / n).read_bytes())
        for n in ("source.csv", "staging.csv", "mart.csv")
    ]
    return run(
        frames,
        ["Источник", "Обработка", "Витрина"],
        "order_id",
        "Заказы интернет-магазина",
    )


@app.post("/api/profile")
def profile(files: list[UploadFile], use_ai: bool = Form(False)):
    frames = load(files)
    c = core.profile(frames)
    return dict(
        candidates=c,
        fields=list(dict.fromkeys(k for f in frames for k in f.columns)),
        suggestion=ai.suggest(c) if use_ai else None,
    )


@app.post("/api/analyze")
def analyze(
    files: list[UploadFile],
    key: str = Form(...),
    title: str = Form("Новая проверка", max_length=100),
    fields: str = Form("null"),
):
    frames = load(files)
    chosen = json.loads(fields)
    if chosen is not None and (
        not isinstance(chosen, list)
        or not all(
            isinstance(x, str) and any(x in f.columns for f in frames) for x in chosen
        )
    ):
        raise ValueError("Проверьте поля")
    return run(frames, [f.filename for f in files], key, title, chosen)


@app.get("/api/runs")
def all_runs():
    return storage.listing()


@app.get("/api/runs/{uid}")
def one(uid: str):
    return storage.get(uid)


@app.delete("/api/runs/{uid}")
def remove(uid: str):
    storage.delete(uid)
    return {"ok": True}


class Decision(BaseModel):
    status: Literal["open", "confirmed", "dismissed"]
    note: str = Field("", max_length=1000)


@app.put("/api/runs/{uid}/{idx}")
def decide(uid: str, idx: int, d: Decision):
    return storage.review(uid, idx, d.status, d.note)


@app.post("/api/runs/{uid}/{idx}/advice")
def advice(uid: str, idx: int):
    events = storage.get(uid)["events"]
    if not 0 <= idx < len(events):
        raise HTTPException(404, "Нет события")
    return ai.advise(events[idx])


app.mount("/", StaticFiles(directory=ROOT / "static", html=True))
