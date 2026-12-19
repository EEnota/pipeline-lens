"""Portable backup. Restore only into an empty database from your own backup."""

from .storage import tx
import argparse, json, os


def backup(path):
    with tx() as q:
        if os.getenv("DATABASE_URL"):
            q("LOCK TABLE runs,reviews IN SHARE MODE")
        else:
            q("BEGIN")
        data = {
            "version": 1,
            "runs": q("SELECT * FROM runs").fetchall(),
            "reviews": q("SELECT * FROM reviews").fetchall(),
        }
    with open(path, "x", encoding="utf8") as fp:
        json.dump(data, fp, ensure_ascii=False)


def restore(path):
    with open(path, encoding="utf8") as fp:
        data = json.load(fp)
    if data["version"] != 1:
        raise ValueError("Неизвестная версия")
    with tx() as q:
        if q("SELECT count(*) FROM runs").fetchone()[0]:
            raise ValueError("Используйте пустую базу")
        for row in data["runs"]:
            if json.loads(row[4])["id"] != row[0]:
                raise ValueError("Повреждённая копия")
            q("INSERT INTO runs VALUES (?,?,?,?,?)", *row)
        for row in data["reviews"]:
            q("INSERT INTO reviews VALUES (?,?,?,?)", *row)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("action", choices=["backup", "restore"])
    p.add_argument("path")
    args = p.parse_args(argv)
    (backup if args.action == "backup" else restore)(args.path)


if __name__ == "__main__":
    main()
