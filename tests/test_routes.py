"""Move one known transition along each of the five edges in a six-stage pipeline."""

import pytest
from lens.core import read, compare

BASE = b"id,v\n001,10\n"
CASES = {
    "lost": (BASE, b"id,v\n"),
    "new": (b"id,v\n", BASE),
    "dup": (BASE, BASE + b"001,20\n"),
    "empty": (BASE, b"id,v\n001,\n"),
    "filled": (b"id,v\n001,\n", BASE),
    "format": (BASE, b'id,v\n001,"10,00"\n'),
    "change": (BASE, b"id,v\n001,12\n"),
    "drop": (BASE, b"id\n001\n"),
    "add": (b"id\n001\n", BASE),
    "type": (BASE, b"id,v\n001,unknown\n"),
    "count": (BASE + b"001,20\n", BASE),
}


@pytest.mark.parametrize("edge", range(1, 6))
@pytest.mark.parametrize("kind", CASES)
def test_transition(kind, edge):
    left, right = CASES[kind]
    frames = [read("a.csv", left)] * edge + [read("b.csv", right)] * (6 - edge)
    report = compare(frames, [str(i) for i in range(6)], "id")
    events = report["events"]
    if kind == "count":
        assert events[0]["kind"] == "dup" and events[0]["step"] == 0
        events = events[1:]
    assert [(x["step"], x["kind"]) for x in events] == [(edge, kind)]
    event = events[0]
    if kind in ("add", "drop"):
        assert [t["absent"] for t in event["trace"]] == [kind == "add"] * edge + [
            kind == "drop"
        ] * (6 - edge)
    else:
        assert event["key"] == "001"
        assert [t["count"] for t in event["trace"]] == [f.height for f in frames]


@pytest.mark.parametrize("kind", CASES)
def test_reverse(kind):
    left, right = CASES[kind]
    pair = [read("left.csv", right), read("right.csv", left)]
    report = compare(pair, ["before", "after"], "id")
    reverse = {
        "lost": "new",
        "new": "lost",
        "add": "drop",
        "drop": "add",
        "dup": "count",
        "count": "dup",
        "empty": "filled",
        "filled": "empty",
    }.get(kind, kind)
    assert report["events"][-1]["kind"] == reverse
    assert report["events"][-1]["step"] == 1
