"""Generate small three-stage CSV fixtures and verify a hand-labelled expectation."""

from pathlib import Path
from lens.core import read, compare
import json

base = "id,value\n01,10\n"
cases = [
    ("empty", "01,", {"empty": 1}),
    ("lost", "", {"lost": 1}),
    ("dup", "01,10\n01,20", {"dup": 1}),
    ("new", "01,10\n02,20", {"new": 1}),
    ("format", '01,"10,00"', {"format": 1}),
    ("change", "01,11", {"change": 1}),
    ("type", "01,N/A", {"type": 1}),
    ("clean", "01,10", {}),
    ("second_key", "02,10", {"lost": 1, "new": 1}),
    ("zero", "01,0", {"change": 1}),
    ("leading_zero", "1,10", {"lost": 1, "new": 1}),
    ("drop", "id\n01", {"drop": 1}),
    ("add", "id,value,extra\n01,10,yes", {"add": 1}),
    ("return", "", {"lost": 1, "new": 1}),
    ("filled", "01,", {"empty": 1, "filled": 1}),
    ("count", "01,10\n01,20", {"dup": 1, "count": 1}),
    ("late_dup", "01,10", {"dup": 1}),
]
for name, middle, wanted in cases:
    folder = Path(__file__).parent / "cases" / name
    folder.mkdir(parents=True, exist_ok=True)
    middle = middle if middle.startswith("id") else "id,value\n" + middle
    last = base if name in ["return", "filled", "count"] else middle
    if name == "late_dup":
        last = base + "01,20"
    frames = []
    for stage, data in enumerate([base, middle, last], 1):
        (folder / f"{stage}.csv").write_bytes(data.encode())
        frames.append(read("file.csv", data.encode()))
    actual = compare(frames, ["1", "2", "3"], "id")["totals"]
    assert actual == wanted, (name, actual, wanted)
    (folder / "expected.json").write_text(json.dumps(wanted))
print("Verified:", len(cases))
