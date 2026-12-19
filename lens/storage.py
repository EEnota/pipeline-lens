import os, sqlite3, json
from contextlib import contextmanager, closing
import psycopg
from fastapi import HTTPException


from psycopg_pool import ConnectionPool
from contextlib import asynccontextmanager

pool = None


@asynccontextmanager
async def lifespan(app):
    global pool
    url = os.getenv("DATABASE_URL")
    if url:
        pool = ConnectionPool(url, min_size=2, max_size=10, timeout=10, open=True)
    try:
        with tx(schema=True):
            pass
        yield
    finally:
        if pool:
            pool.close()
        pool = None


@contextmanager
def tx(schema=False):
    url = os.getenv("DATABASE_URL")
    if url and pool and pool.conninfo == url:
        manager = pool.connection()
    else:
        connect = (
            psycopg.connect(url)
            if url
            else sqlite3.connect(os.getenv("LENS_DB", "lens.sqlite"), timeout=15)
        )
        manager = closing(connect)
    with manager as db, db.transaction() if url else db:

        def execute(sql, *args):
            return db.execute(sql.replace("?", "%s") if url else sql, args)

        if not schema and url and pool and pool.conninfo == url:
            yield execute
            return
        if url:
            execute("SELECT pg_advisory_xact_lock(182701)")
        execute(
            "CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, title TEXT NOT NULL, created TEXT NOT NULL, total INTEGER, body TEXT NOT NULL)"
        )
        execute(
            "CREATE TABLE IF NOT EXISTS reviews (run TEXT REFERENCES runs(id) ON DELETE CASCADE, idx INTEGER, status TEXT, note TEXT, PRIMARY KEY(run,idx))"
        )
        yield execute


def save(doc):
    with tx() as q:
        q(
            "INSERT INTO runs VALUES (?,?,?,?,?)",
            doc["id"],
            doc["title"],
            doc["created"],
            doc["count"],
            json.dumps(doc, ensure_ascii=False),
        )
    return doc


def run_count():
    with tx() as q:
        return q("SELECT count(*) FROM runs").fetchone()[0]


def listing():
    with tx() as q:
        return [
            dict(zip(["id", "title", "created", "count"], row))
            for row in q(
                "SELECT id,title,created,total FROM runs ORDER BY created DESC"
            ).fetchall()
        ]


def get(uid):
    with tx() as q:
        row = q("SELECT body FROM runs WHERE id=?", uid).fetchone()
        if not row:
            raise HTTPException(404, "Проверка не найдена")
        doc = json.loads(row[0])
        for idx, status, note in q(
            "SELECT idx,status,note FROM reviews WHERE run=?", uid
        ).fetchall():
            doc["events"][idx].update(status=status, note=note)
        return doc


def review(uid, idx, status, note):
    if not 0 <= idx < len(get(uid)["events"]):
        raise HTTPException(404, "Нет события")
    with tx() as q:
        q(
            "INSERT INTO reviews VALUES(?,?,?,?) ON CONFLICT(run,idx) DO UPDATE SET status=excluded.status,note=excluded.note",
            uid,
            idx,
            status,
            note,
        )
    return get(uid)


def delete(uid):
    with tx() as q:
        q("DELETE FROM reviews WHERE run=?", uid)
        q("DELETE FROM runs WHERE id=?", uid)
