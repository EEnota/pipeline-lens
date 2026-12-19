"""Model ranks closed alternatives. No file names, raw values, notes or identifiers."""

import os, json, httpx, time
from .monitor import monitor
from .core import RULES

PROMPTS = {
    "key": "Choose a stable key. Prefer id-like fields with few duplicates and no blanks. Return the zero-based candidate index.",
    "diagnose": "Choose the first investigation check for the observed transition. 0: event-specific transformation, 1: snapshot time window, 2: business key identity.",
    "verify": "Can this evidence alone prove a root cause? 0: insufficient facts, 1: proved.",
    "summary": "Read event. Return exactly one category number. lost or new -> 0. drop or add -> 1. empty, filled, type, change or format -> 2. dup or count -> 3. Example: event=dup, answer=3.",
}


def ask(task, payload, n):
    url = os.getenv("LENS_MODEL_URL")
    if not url:
        return None
    start = time.perf_counter()
    result = "invalid"
    tokens = None
    try:
        r = httpx.post(
            url,
            headers={"Authorization": "Bearer " + os.getenv("LENS_TOKEN", "local")},
            json={
                "model": os.getenv("LENS_MODEL", "local"),
                "messages": [
                    {
                        "role": "system",
                        "content": PROMPTS[task] + " Output only one digit.",
                    },
                    {"role": "user", "content": json.dumps(payload)},
                ],
                "temperature": 0,
                "max_tokens": 5,
            },
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        tokens = (data.get("usage") or {}).get("total_tokens")
        answer = data["choices"][0]["message"]["content"].strip()
        if answer in [str(i) for i in range(n)]:
            result = "valid"
            return int(answer)
    except httpx.HTTPError:
        result = "unavailable"
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
    ):
        pass
    finally:
        monitor.call(result, (time.perf_counter() - start) * 1000, tokens)
    return None


def suggest(candidates):
    rows = [
        dict(
            is_id=c["name"].lower().endswith("id"), unique=c["unique"], blank=c["blank"]
        )
        for c in candidates[:10]
    ]
    i = ask("key", rows, len(rows))
    if i is None or rows[i]["blank"]:
        return None
    if (
        any(
            x["is_id"] and not x["blank"] and x["unique"] >= rows[i]["unique"]
            for x in rows
        )
        and not rows[i]["is_id"]
    ):
        return None
    return candidates[i]["name"]


def advise(e):
    payload = {
        "event": e["kind"],
        "counts": [t["count"] for t in e["trace"]],
        "target_stage": e["step"],
        "logs": False,
    }
    choice = ask("diagnose", payload, 3)
    verify = ask("verify", payload, 2)
    summary = ask("summary", payload, 4)
    opts = [
        (e["hypothesis"], RULES[e["kind"]][3]),
        (
            "Снимки могли охватывать разные периоды",
            "Сопоставьте время и границы выгрузок.",
        ),
        (
            "Ключ может обозначать разные сущности",
            "Сверьте состав бизнес-ключа на всех этапах.",
        ),
    ]
    category = {"lost": 0, "new": 0, "drop": 1, "add": 1, "dup": 3, "count": 3}.get(
        e["kind"], 2
    )
    ok = choice is not None and verify == 0
    hyp, check = opts[choice if ok else 0]
    return dict(
        model=ok,
        hypothesis=hyp,
        check=check,
        verified=verify == 0,
        summary_model=summary == category,
        summary=[
            "Наличие записей",
            "Контракт схемы",
            "Значения полей",
            "Кратность ключей",
        ][category]
        + " · "
        + e["label"].lower()
        + ". Причина не установлена.",
    )
