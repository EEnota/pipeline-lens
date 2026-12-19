import os, json, time
from datetime import date, timedelta
from pathlib import Path
import pytest, httpx, openpyxl, io
from fastapi.testclient import TestClient
from lens import monitor, storage, rotation, ai, backup, core
from lens.api import app


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("LENS_MODEL_URL", raising=False)
    monkeypatch.setenv("LENS_DB", str(tmp_path / "sample.db"))


@pytest.fixture
def c():
    with TestClient(app) as client:
        yield client


def test_rotate(tmp_path):
    other = tmp_path / "other.bak"
    other.touch()
    today = date(2026, 1, 1)
    assert not rotation.healthy(tmp_path)
    for i in range(10):
        day = today + timedelta(days=i)
        first = rotation.rotate(tmp_path, day)
        stat = first.stat()
        assert rotation.rotate(tmp_path, day).stat() == stat
    copies = rotation.copies(tmp_path)
    assert len(copies) == 7 and copies[0].name == "lens-2026-01-04.bak"
    assert other.exists() and rotation.healthy(tmp_path)
    os.utime(copies[-1], (0, 0))
    assert not rotation.healthy(tmp_path)


def test_failed_backup(tmp_path, monkeypatch):
    monkeypatch.setattr(rotation, "backup", lambda p: p.write_text("{}"))
    with pytest.raises(ValueError):
        rotation.rotate(tmp_path, date.today())
    assert not rotation.copies(tmp_path)


@pytest.mark.parametrize("problem", ["version", "bad_id", "duplicate"])
def test_bad_restore(problem, c, tmp_path):
    d = c.post("/api/demo").json()
    dest = tmp_path / "a.bak"
    backup.backup(dest)
    v = json.loads(dest.read_text())
    if problem == "version":
        v["version"] = 0
    if problem == "bad_id":
        v["runs"][0][0] = "broken"
    if problem == "duplicate":
        v["runs"] *= 2
    dest.write_text(json.dumps(v))
    storage.delete(d["id"])
    import sqlite3

    with pytest.raises((ValueError, sqlite3.IntegrityError)):
        backup.restore(dest)
    assert not storage.listing()


def test_monitor():
    m = monitor.Monitor()
    assert m.report()["ai_p95_ms"] is None
    for i in range(501):
        m.request(200, i)
    m.call("valid", 5001, 18)
    m.request(500, 1)
    m.call("invalid", 1)
    d = m.report()
    assert len(m.latencies) == 500 and d["ai"]["tokens"] == 18 and d["p95_ms"] == 475
    assert len(d["alerts"]) == 3


def test_timeout(monkeypatch):
    monkeypatch.setenv("LENS_MODEL_URL", "http://localhost")

    def unavailable(*a, **kw):
        raise httpx.ReadTimeout("busy")

    monkeypatch.setattr(ai.httpx, "post", unavailable)
    assert ai.ask("diagnose", {}, 3) is None


def test_no_identifiers(c, monkeypatch):
    d = c.post("/api/demo").json()
    monkeypatch.setenv("LENS_MODEL_URL", "http://localhost")
    payloads = []

    def post(*a, **kw):
        payloads.append(kw["json"]["messages"][1]["content"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "usage": {"total_tokens": 10},
                "choices": [{"message": {"content": "0"}}],
            },
        )

    monkeypatch.setattr(ai.httpx, "post", post)
    assert c.post("/api/runs/" + d["id"] + "/0/advice").json()["model"]
    assert len(payloads) == 3
    for item in payloads:
        assert set(json.loads(item)) == {"event", "counts", "target_stage", "logs"}
    stats = c.get("/api/metrics").json()
    assert stats["ai"]["tokens"] >= 30 and d["id"] not in str(stats)


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/api/health",
        "/api/metrics",
        "/api/runs",
        "/app.js",
        "/app.css",
        "/mark.svg",
    ],
)
def test_headers(c, path):
    r = c.get(path)
    assert r.status_code == 200 and r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]


@pytest.mark.parametrize("path", ["/api/demo", "/api/profile", "/api/analyze"])
def test_cross_origin(c, path):
    assert c.post(path, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403


@pytest.mark.parametrize("path", ["/api/health", "/api/runs", "/api/metrics"])
def test_host(c, path):
    assert c.get(path, headers={"host": "untrusted.invalid"}).status_code == 400


def test_size(c):
    assert (
        c.post("/api/demo", headers={"Content-Length": "53000000"}).status_code == 413
    )


def test_large_file():
    with pytest.raises(ValueError):
        core.read("large.csv", b"0" * (16 * 1024**2 + 1))


def test_sheet_limit():
    f = io.BytesIO()
    book = openpyxl.Workbook()
    book.active.append(list(range(65)))
    book.save(f)
    with pytest.raises(ValueError):
        core.read("lots.xlsx", f.getvalue())


def test_unsupported():
    with pytest.raises(ValueError):
        core.read("file.txt", b"a")


@pytest.mark.parametrize("status", ["confirmed", "dismissed", "open"])
def test_review_idempotence(c, status):
    uid = c.post("/api/demo").json()["id"]
    path = "/api/runs/" + uid
    data = {"status": status, "note": "Проверка"}
    first = c.put(path + "/1", json=data).json()
    assert c.put(path + "/1", json=data).json() == first
    assert c.get(path).json()["events"][1]["status"] == status
    assert c.get(path).json()["events"][0]["note"] == ""
    c.delete(path)
    assert storage.run_count() == 0


def test_backup_cli(c, tmp_path):
    d = c.post("/api/demo").json()
    path = str(tmp_path / "day.bak")
    backup.main(["backup", path])
    storage.delete(d["id"])
    backup.main(["restore", path])
    assert storage.get(d["id"]) == d


@pytest.mark.parametrize("bad", [False, True])
def test_daemon(tmp_path, monkeypatch, bad):
    def stop(delay):
        assert delay == 300
        raise InterruptedError()

    if bad:

        def failed(*args):
            raise OSError()

        monkeypatch.setattr(rotation, "backup", failed)
    with pytest.raises(InterruptedError):
        rotation.main(tmp_path, [], stop)
    with pytest.raises(SystemExit) as exc:
        rotation.main(tmp_path, ["check"])
    assert exc.value.code == int(bad)


def test_internal_failure(c, monkeypatch):
    def failed():
        raise RuntimeError("Test failure")

    monkeypatch.setattr(storage, "listing", failed)
    with pytest.raises(RuntimeError):
        c.get("/api/runs")
    assert c.get("/api/metrics").json()["http"]["5xx"] > 0


def test_workbook_size(monkeypatch):
    class Oversize:
        file_size = 64000001

    monkeypatch.setattr(core.zipfile.ZipFile, "infolist", lambda self: [Oversize()])
    out = io.BytesIO()
    with core.zipfile.ZipFile(out, "w"):
        pass
    with pytest.raises(ValueError, match="Большая книга"):
        core.read("example.xlsx", out.getvalue())
