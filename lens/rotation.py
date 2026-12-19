"""One verified snapshot per UTC day. Only files managed by this service are pruned."""

from datetime import datetime, timezone
from pathlib import Path
import logging, time, sys, os, json
from .backup import backup

ROOT = Path("/home/lens/backups")


def copies(root):
    return sorted(root.glob("lens-????-??-??.bak"))


def rotate(root, day):
    target = root / f"lens-{day.isoformat()}.bak"
    if not target.exists():
        temp = target.with_suffix(".partial")
        temp.unlink(missing_ok=True)
        backup(temp)
        data = json.loads(temp.read_text())
        if data.get("version") != 1 or not all(
            isinstance(data.get(k), list) for k in ("runs", "reviews")
        ):
            raise ValueError("Backup incomplete")
        temp.replace(target)
        logging.info("Snapshot complete: %s", target.name)
    for old in copies(root)[:-7]:
        old.unlink()
    return target


def healthy(root):
    files = copies(root)
    return bool(
        files
        and files[-1].stat().st_size > 0
        and time.time() - files[-1].stat().st_mtime < 26 * 3600
    )


def main(root, argv, wait=time.sleep):
    logging.basicConfig(level=logging.INFO)
    if argv == ["check"]:
        sys.exit(0 if healthy(root) else 1)
    while True:
        try:
            rotate(root, datetime.now(timezone.utc).date())
        except Exception:
            logging.error("Snapshot failed, retry in 5 minutes")
        wait(300)


if __name__ == "__main__":
    os.umask(0o077)
    main(ROOT, sys.argv[1:])
