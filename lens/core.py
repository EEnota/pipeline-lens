"""Ordered, key-preserving comparison. Positions are logical records, header = 1."""

import csv, io, re, zipfile
from collections import Counter, defaultdict
from decimal import Decimal
import polars as pl
from openpyxl import load_workbook

RULES = {
    "lost": (
        "Пропала запись",
        3,
        "Фильтр мог исключить заказ",
        "Сверьте условие WHERE и интервал выгрузки.",
    ),
    "new": (
        "Новая запись",
        1,
        "Позднее поступление данных",
        "Проверьте время обновления и источник ключа.",
    ),
    "dup": (
        "Дубликат ключа",
        3,
        "Соединение с несколькими строками",
        "Сверьте кратность ключа справа от JOIN.",
    ),
    "count": (
        "Изменение кратности",
        2,
        "Изменился уровень агрегации",
        "Сопоставьте ключи GROUP BY.",
    ),
    "empty": (
        "Поле опустело",
        3,
        "Связь со справочником могла потеряться",
        "Проверьте ключ и тип соединения со справочником.",
    ),
    "filled": (
        "Поле заполнено",
        1,
        "Обогащение из справочника",
        "Уточните правила заполнения пропусков.",
    ),
    "format": (
        "Формат числа",
        1,
        "Разные десятичные разделители",
        "Сверьте локаль и числовой контракт.",
    ),
    "change": (
        "Изменилось значение",
        2,
        "Возможен пересчёт или замена",
        "Сравните выражение преобразования и исходное поле.",
    ),
    "drop": (
        "Исчез столбец",
        3,
        "Изменился список полей",
        "Сверьте SELECT и схему приёмника.",
    ),
    "add": (
        "Добавлен столбец",
        1,
        "Возможно расширение схемы",
        "Проверьте версию контракта данных.",
    ),
    "type": (
        "Смена типа записи",
        2,
        "Изменилось представление числа",
        "Сверьте правила приведения типов.",
    ),
}
NUMBER = re.compile(r"[+-]?\d+(?:[.,]\d+)?")


def classify(a, b):
    if a == b:
        return None
    if not b.strip():
        return "empty" if a.strip() else "change"
    if not a.strip():
        return "filled"
    if bool(NUMBER.fullmatch(a)) != bool(NUMBER.fullmatch(b)):
        return "type"
    if NUMBER.fullmatch(a) and Decimal(a.replace(",", ".")) == Decimal(
        b.replace(",", ".")
    ):
        return "format"
    return "change"


def read(name, raw):
    if len(raw) > 16 * 1024**2:
        raise ValueError("Файл больше 16 МБ")
    try:
        if name.lower().endswith(".xlsx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                if sum(f.file_size for f in z.infolist()) > 64000000:
                    raise ValueError("Большая книга")
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False)
            sheet = book.worksheets[0]
            if (sheet.max_column or 0) > 64:
                raise ValueError("Слишком много полей")

            def records():
                for row in sheet.rows:
                    if any(c.data_type == "f" for c in row):
                        raise ValueError("Сохраните формулы как значения")
                    yield ["" if c.value is None else str(c.value) for c in row]

            rows = records()
        elif name.lower().endswith(".csv"):
            stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
            first = stream.readline()
            stream.seek(0)
            sep = max(
                ",;\t", key=lambda s: len(next(csv.reader([first], delimiter=s), []))
            )
            rows = csv.reader(stream, delimiter=sep, strict=True)
        else:
            raise ValueError("Нужен CSV или XLSX")
        cols = [x.strip() for x in next(rows, [])]
        if (
            not cols
            or not all(cols)
            or len(cols) != len(set(cols))
            or len(cols) > 64
            or max(map(len, cols)) > 100
        ):
            raise ValueError("Проверьте заголовок и повторы имён (до 64 полей)")
        data = []
        for n, row in enumerate(rows, 2):
            if len(row) != len(cols):
                raise ValueError(f"Число полей в записи {n}")
            if (
                n > 200001
                or n * len(cols) > 3000000
                or any(len(x) > 4096 or "\0" in x for x in row)
            ):
                raise ValueError("Превышен лимит размера или встретился нулевой байт")
            data.append(row)
        return (
            pl.DataFrame(data, schema={c: pl.String for c in cols}, orient="row")
            if data
            else pl.DataFrame(schema={c: pl.String for c in cols})
        )
    except Exception as exc:
        msg = (
            str(exc)
            if type(exc) == ValueError
            else "Проверьте формат, кавычки и кодировку UTF-8"
        )
        raise ValueError(f"{name} — {msg}") from exc


def profile(frames):
    candidates = []
    for col in frames[0].columns:
        if all(col in f.columns for f in frames):
            total = sum(f.height for f in frames)
            unique = sum(f[col].n_unique() for f in frames)
            blank = sum(f[col].str.strip_chars().eq("").sum() for f in frames)
            candidates.append(
                dict(
                    name=col, unique=round(unique / max(1, total) * 100, 2), blank=blank
                )
            )
    if not candidates:
        raise ValueError("У файлов нет общего столбца")
    return sorted(
        candidates,
        key=lambda x: (
            x["blank"] > 0,
            not x["name"].lower().endswith("id"),
            -x["unique"],
        ),
    )


def compare(frames, names, key, selected=None):
    if not 2 <= len(frames) <= 6 or len(frames) != len(names):
        raise ValueError("Нужно от двух до шести этапов")
    indices = []
    for name, f in zip(names, frames):
        if key not in f.columns:
            raise ValueError(f"{name} — нет ключа {key}")
        idx = defaultdict(list)
        for n, value in enumerate(f[key]):
            if not value.strip():
                raise ValueError(f"{name} — пустой ключ в записи {n + 2}")
            idx[value].append(n)
        indices.append(idx)
    events = []
    totals = Counter()
    edges = [0] * len(frames)
    affected = set()

    def record(t, kind, k=None, field=None):
        totals[kind] += 1
        edges[t] += 1
        if k is not None:
            affected.add(k)
        if len(events) >= 500:
            return
        label, level, hypothesis, check = RULES[kind]
        trace = []
        for idx, f in zip(indices, frames):
            ids = idx.get(k, [])
            vals = (
                [dict(n=i + 2, v=f[field][i] if field else k) for i in ids[:10]]
                if not field or field in f.columns
                else []
            )
            trace.append(
                dict(
                    count=len(ids),
                    values=vals,
                    absent=field is not None and field not in f.columns,
                )
            )
        events.append(
            dict(
                id=len(events),
                kind=kind,
                label=label,
                level=level,
                key=k,
                field=field,
                step=t,
                trace=trace,
                hypothesis=hypothesis,
                check=check,
                status="open",
                note="",
            )
        )

    for k, ids in indices[0].items():
        if len(ids) > 1:
            record(0, "dup", k)
    for t in range(1, len(frames)):
        left, right = frames[t - 1 : t + 1]
        a, b = indices[t - 1 : t + 1]
        columns = [
            c
            for c in dict.fromkeys(left.columns + right.columns)
            if c != key and (selected is None or c in selected)
        ]
        pairs = []
        for c in columns:
            if c not in right.columns:
                record(t, "drop", field=c)
            elif c not in left.columns:
                record(t, "add", field=c)
            else:
                pairs.append((c, left[c].to_list(), right[c].to_list()))
        for k in dict.fromkeys([*a, *b]):
            old = a.get(k, [])
            new = b.get(k, [])
            if not new:
                record(t, "lost", k)
            elif not old:
                record(t, "new", k)
                if len(new) > 1:
                    record(t, "dup", k)
            elif len(new) != len(old):
                record(t, "dup" if len(old) == 1 else "count", k)
            elif len(new) == 1:
                for c, x, y in pairs:
                    kind = classify(x[old[0]], y[new[0]])
                    if kind:
                        record(t, kind, k, c)
    return dict(
        key=key,
        fields=selected,
        stages=[
            dict(name=n, rows=f.height, unique=len(idx), events=e)
            for n, f, idx, e in zip(names, frames, indices, edges)
        ],
        totals=dict(totals),
        count=sum(edges),
        affected=len(affected),
        events=events,
    )
