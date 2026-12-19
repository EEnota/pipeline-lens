"""Process-level counters. No payloads, notes, identifiers or path parameters."""

from collections import Counter, deque
from math import ceil
from threading import Lock
from time import monotonic


class Monitor:
    def __init__(self):
        self.lock = Lock()
        self.created = monotonic()
        self.http = Counter()
        self.model = Counter()
        self.latencies = deque(maxlen=500)
        self.inference = deque(maxlen=500)

    def request(self, status, ms):
        with self.lock:
            self.http[f"{status // 100}xx"] += 1
            self.latencies.append(ms)

    def call(self, result, ms, tokens=None):
        with self.lock:
            self.model[result] += 1
            if type(tokens) is int and tokens >= 0:
                self.model["tokens"] += tokens
                self.model["metered"] += 1
            self.inference.append(ms)

    def report(self):
        def p95(seq):
            return round(sorted(seq)[ceil(0.95 * len(seq)) - 1], 1) if seq else None

        with self.lock:
            alerts = []
            if self.http["5xx"]:
                alerts.append("Обнаружены серверные ошибки")
            if self.model["invalid"] + self.model["unavailable"]:
                alerts.append("Есть ответы ИИ, заменённые правилами")
            if (p95(self.inference) or 0) > 5000:
                alerts.append("Ответ ИИ дольше 5 секунд")
            return dict(
                uptime_s=int(monotonic() - self.created),
                http=dict(self.http),
                p95_ms=p95(self.latencies),
                ai=dict(self.model),
                ai_p95_ms=p95(self.inference),
                alerts=alerts,
            )


monitor = Monitor()
