"""Runs on a disposable Compose stack. Restore into a unique empty PostgreSQL database."""

import subprocess, json, os, time
from pathlib import Path
import httpx


def dc(*args, script=None):
    return subprocess.run(
        ["docker", "compose", *args],
        input=script,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()


url = os.getenv("LENS_URL", "http://127.0.0.1:18187")
with httpx.Client(base_url=url, timeout=60) as client:
    assert client.get("/api/health").json()["db"] == "PostgreSQL"
    uid = client.post("/api/demo").raise_for_status().json()["id"]
    path = "/api/runs/" + uid
    try:
        before = (
            client.put(
                path + "/0",
                json=dict(status="confirmed", note="Контроль восстановления"),
            )
            .raise_for_status()
            .json()
        )
        assert int(dc("exec", "-T", "app", "id", "-u")) != 0
        code = """
import os,uuid,tempfile,json
from pathlib import Path
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from lens import storage,backup
from lens.rotation import healthy,ROOT
assert healthy(ROOT)
dsn=os.environ['DATABASE_URL']
name='verify_'+uuid.uuid4().hex
key='KEY'
expected=storage.get(key)
with tempfile.TemporaryDirectory() as tmp,psycopg.connect(dsn,autocommit=True) as db:
 file=Path(tmp)/'copy.bak'
 backup.backup(file)
 db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
 try:
  os.environ['DATABASE_URL']=make_conninfo(dsn,dbname=name)
  backup.restore(file)
  assert storage.get(key)==expected
  try:backup.restore(file)
  except ValueError:pass
  else:raise AssertionError('restore overwrote data')
  print(json.dumps(dict(restore_equal=True,refused_overwrite=True,daily_snapshot=True)))
 finally:
  db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
"""
        report = json.loads(
            dc(
                "exec",
                "-T",
                "backup",
                "python",
                "-",
                script=code.replace("'KEY'", repr(uid)),
            )
        )
        dc("restart", "app")
        for _ in range(60):
            try:
                if client.get(path).raise_for_status().json() == before:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("restart failed")
        report.update(non_root=True, restart_equal=True)
        print(report)
        Path("evidence/recovery.json").write_text(json.dumps(report, indent=2))
    finally:
        client.delete(path).raise_for_status()
