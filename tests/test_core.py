from io import BytesIO
import pytest
import openpyxl
from lens.core import read, compare, profile, classify


def f(rows, header="id,v"):
    return read("test.csv", (header + "\n" + rows).encode())


def pair(a, b, fields=None):
    return compare([a, b], ["one", "two"], "id", fields)


@pytest.mark.parametrize(
    "a,b,kind",
    [
        ("", "", None),
        ("a", "a", None),
        ("000", "000", None),
        ("a", "", "empty"),
        ("1", " ", "empty"),
        ("", "0", "filled"),
        (" ", "yes", "filled"),
        ("10", "10.00", "format"),
        ("12.3", "12,3", "format"),
        ("-1", "-1.0", "format"),
        ("001", "1", "format"),
        ("1", "1.1", "change"),
        ("1", "abc", "type"),
        ("null", "-1", "type"),
        ("yes", "no", "change"),
        ("a", "A", "change"),
        (" ", "", "change"),
        ("1e3", "1000", "type"),
        ("∅", "0", "type"),
        ("2026", "2025", "change"),
    ],
)
def test_class(a, b, kind):
    assert classify(a, b) == kind


@pytest.mark.parametrize("sep", [",", ";", "\t"])
@pytest.mark.parametrize(
    "value",
    ["001", "1,2", "два;три", "a\nb", 'цена "опт"', "a\tb", "№42", "🐋", " =A1", ""],
)
def test_parse(sep, value):
    raw = "\ufeffid" + sep + "v\r\n001" + sep + '"' + value.replace('"', '""') + '"\r\n'
    assert read("a.CSV", raw.encode()).row(0) == ("001", value)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff",
        b"a,b\n1",
        b"id,id\na,b",
        b"a,\nx,y",
        b'a,b\n1,"bad',
        b"a,b\n1,2,3",
        b"k\na\x00",
        b"x" * 101,
        b"x\n" + b"a" * 4097,
    ],
)
def test_invalid(raw):
    with pytest.raises(ValueError):
        read("bad.csv", raw)


@pytest.mark.parametrize(
    "rows,expected",
    [
        ("", "lost"),
        ("1,", "empty"),
        ("1,2\n1,3", "dup"),
        ("1,1.00", "format"),
        ("1,a", "type"),
        ("1,2", "change"),
    ],
)
def test_first(rows, expected):
    report = pair(f("1,1"), f(rows))
    assert report["totals"] == {expected: 1}
    assert report["events"][0]["step"] == 1


@pytest.mark.parametrize(
    "n,m",
    [(1, 1), (1, 3), (2, 1), (2, 2), (2, 3), (3, 3), (3, 0), (0, 1), (0, 2), (0, 0)],
)
def test_cardinality(n, m):
    r = pair(f("1,x\n" * n), f("1,y\n" * m))
    assert r["totals"] == {
        k: v
        for k, v in {
            "dup": int(n > 1) + int(n <= 1 < m),
            "lost": int(n > 0 and not m),
            "new": int(m > 0 and not n),
            "change": int(n == m == 1),
            "count": int(n > 1 and m > 0 and m != n),
        }.items()
        if v
    }


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6])
def test_path(n):
    r = compare([f("3,a")] * (n - 1) + [f("3,")], list(map(str, range(n))), "id")
    assert r["events"][0]["step"] == n - 1


@pytest.mark.parametrize("n", [0, 1, 7])
def test_limit(n):
    with pytest.raises(ValueError):
        compare([f("1,a")] * n, ["s"] * n, "id")


def test_schema():
    r = pair(f("1,2"), f("1,2", "id,x"))
    assert r["totals"] == dict(drop=1, add=1)
    assert r["events"][0]["trace"][1]["absent"]


def test_fields():
    assert pair(f("1,2"), f("1,3"), [])["count"] == 0


def test_moved():
    assert pair(f("1,2\n2,3"), f("2,3\n1,2"))["count"] == 0


def test_return():
    assert compare([f("1,a"), f(""), f("1,a")], ["s", "m", "t"], "id")[
        "totals"
    ] == dict(lost=1, new=1)


def test_max():
    r = pair(f("".join(f"{i},a\n" for i in range(610))), f(""))
    assert r["count"] == 610 and len(r["events"]) == 500


def test_duplicates():
    assert len(pair(f("1,x\n" * 12), f(""))["events"][0]["trace"][0]["values"]) == 10


def test_ambiguous():
    assert pair(f("1,a\n1,b"), f("1,x\n1,z"))["totals"] == {"dup": 1}


def test_no_key():
    with pytest.raises(ValueError):
        pair(f("1,a"), f("1,a", "other,v"))


def test_empty_key():
    with pytest.raises(ValueError):
        pair(f("1,a"), f(" ,x"))


def test_no_columns():
    with pytest.raises(ValueError):
        profile([f("1,a"), f("1,a", "x,y")])


def test_suggest():
    assert profile([f("1,\n2,")])[0]["name"] == "id"


@pytest.mark.parametrize("item", ["Привет", 42, "=SUM(1,2)", None])
def test_excel(item):
    book = openpyxl.Workbook()
    book.active.append(["id", "v"])
    book.active.append(["001", item])
    out = BytesIO()
    book.save(out)
    if str(item).startswith("="):
        with pytest.raises(ValueError):
            read("file.xlsx", out.getvalue())
    else:
        assert read("file.xlsx", out.getvalue()).row(0) == ("001", str(item or ""))
