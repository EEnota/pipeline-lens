"""Integration suite. Uses a fresh, disposable database per test session."""

import os, uuid
import pytest, psycopg
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo
from lens.api import app
from lens import storage, backup


@pytest.fixture(scope="module")
def pg():
    dsn = os.getenv("TEST_PG_DSN")
    if not dsn:
        pytest.skip("Start tests with bash scripts/check.sh for the PostgreSQL suite")
    name = "lens_test_" + uuid.uuid4().hex
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            with pytest.MonkeyPatch.context() as mp:
                mp.setenv("DATABASE_URL", make_conninfo(dsn, dbname=name))
                with TestClient(app) as c:
                    yield c
        finally:
            db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def test_backup(pg, tmp_path):
    path = tmp_path / "postgres.bak"
    run = pg.post("/api/demo").json()
    backup.backup(path)
    storage.delete(run["id"])
    backup.restore(path)
    assert storage.get(run["id"]) == run
    storage.delete(run["id"])


@pytest.mark.parametrize(
    "idx,status", [(0, "open"), (4, "dismissed"), (13, "confirmed"), (21, "confirmed")]
)
def test_review(pg, idx, status):
    run = pg.post("/api/demo").json()
    url = "/api/runs/" + run["id"]
    assert pg.get("/api/health").json()["db"] == "PostgreSQL"
    for text in ["Обработка", "Проверка № 2"]:
        assert (
            pg.put(f"{url}/{idx}", json=dict(status=status, note=text)).status_code
            == 200
        )
        e = pg.get(url).json()["events"][idx]
        assert e["status"] == status and e["note"] == text
    pg.delete(url)
    assert pg.get(url).status_code == 404


@pytest.mark.parametrize("key", ["001", "1", "И-7", "A/2", "2147483648"])
def test_exact_key(pg, key):
    files = [("files", ("f.csv", f"id,v\n{key},{x}\n".encode())) for x in ("x", "y")]
    d = pg.post("/api/analyze", files=files, data=dict(key="id")).json()
    assert storage.get(d["id"])["events"][0]["key"] == key
    storage.delete(d["id"])
