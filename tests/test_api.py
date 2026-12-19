import pytest
from fastapi.testclient import TestClient
from lens.api import app
from lens import ai


@pytest.fixture()
def c(monkeypatch, tmp_path):
    monkeypatch.setenv("LENS_DB", str(tmp_path / "test.db"))
    monkeypatch.delenv("LENS_MODEL_URL", raising=False)
    with TestClient(app) as client:
        yield client


def files(*rows):
    return [
        ("files", (f"s{i}.csv", ("id,x\n" + v).encode())) for i, v in enumerate(rows)
    ]


def test_roundtrip(c):
    assert c.get("/api/health").status_code == 200
    doc = c.post("/api/demo").json()
    path = "/api/runs/" + doc["id"]
    assert doc["count"] == 22 and doc["affected"] == 22
    assert c.get(path).json() == doc
    assert any(x["id"] == doc["id"] for x in c.get("/api/runs").json())
    assert (
        c.put(path + "/0", json={"status": "confirmed", "note": "ok"}).json()["events"][
            0
        ]["note"]
        == "ok"
    )
    assert c.put(path + "/0", json={"status": "other"}).status_code == 422
    assert c.put(path + "/-1", json={"status": "open"}).status_code == 404
    assert not c.post(path + "/0/advice").json()["model"]
    assert c.post(path + "/888/advice").status_code == 404
    assert c.delete(path).status_code == 200 and c.get(path).status_code == 404


def test_profile(c):
    assert (
        c.post(
            "/api/profile", files=files("1,a", "1,b"), data={"use_ai": "true"}
        ).json()["candidates"][0]["name"]
        == "id"
    )


def test_analyze(c):
    x = c.post("/api/analyze", files=files("1,a", "1,b"), data={"key": "id"}).json()
    assert x["totals"] == dict(change=1)
    c.delete("/api/runs/" + x["id"])


@pytest.mark.parametrize("fields", ["{}", "[1]", '["not_found"]', "oops"])
def test_bad_fields(c, fields):
    assert (
        c.post(
            "/api/analyze",
            files=files("1,a", "1,b"),
            data={"key": "id", "fields": fields},
        ).status_code
        == 422
    )


def test_one(c):
    assert c.post("/api/profile", files=files("1,a")).status_code == 422


def test_origin(c):
    assert (
        c.get("/api/health", headers={"Origin": "https://example.com"}).status_code
        == 403
    )


@pytest.mark.parametrize("answer", ["", "-1", "0", "1", "10", "x", None])
def test_ai(monkeypatch, answer):
    monkeypatch.setenv("LENS_MODEL_URL", "http://localhost")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": answer}}]}

    monkeypatch.setattr(ai.httpx, "post", lambda *a, **kw: Response())
    assert ai.ask("key", [], 2) == (int(answer) if answer in ["0", "1"] else None)


def test_backup(c, tmp_path, monkeypatch):
    from lens.backup import backup, restore

    monkeypatch.delenv("DATABASE_URL", raising=False)
    doc = c.post("/api/demo").json()
    path = "/api/runs/" + doc["id"]
    after = c.put(path + "/0", json={"status": "dismissed", "note": "Тест"}).json()
    dest = tmp_path / "backup.json"
    backup(dest)
    with pytest.raises(ValueError):
        restore(dest)
    c.delete(path)
    restore(dest)
    assert c.get(path).json() == after


@pytest.mark.parametrize("i,expected", [(1, None), (0, "order_id"), (2, None)])
def test_dominant_identifier(monkeypatch, i, expected):
    monkeypatch.setattr(ai, "ask", lambda *args: i)
    assert (
        ai.suggest(
            [
                dict(name="order_id", unique=99.95, blank=0),
                dict(name="amount", unique=99.93, blank=0),
                dict(name="ref", unique=100, blank=1),
            ]
        )
        == expected
    )
