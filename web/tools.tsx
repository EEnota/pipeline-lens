import React, { useEffect, useState } from "react";
import { Download, X } from "lucide-react";
const tasks = [
  "На каком этапе у заказа 1042 исчез клиент? Проверьте, осталась ли строка.",
  "Сколько раз заказ 2048 встречается на каждом из трёх этапов?",
  "Откройте заказ 3072. Есть ли доказательство, что сумма неверна?",
  "Определите число событий, относящихся к витрине.",
  "Запишите решение по дубликату, затем откройте его повторно через историю.",
  "Выгрузите журнал в CSV и найдите в файле заказ 2048.",
];
function download(data: unknown, name: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
export function Pilot({ close }: { close: () => void }) {
  const [rows, add] = useState<
    { task: string; result: string; seconds: number }[]
  >([]);
  const [start, mark] = useState(() => performance.now());
  const [rating, rate] = useState("");
  const [note, set] = useState("");
  function next(result: string) {
    const now = performance.now();
    add([
      ...rows,
      {
        task: tasks[rows.length],
        result,
        seconds: Math.round((now - start) / 1000),
      },
    ]);
    mark(now);
  }
  return (
    <section className="pilot">
      <div className="flex between">
        <h2 aria-live="polite">
          {rows.length === 6
            ? "Как прошла проверка?"
            : "Задание " + (rows.length + 1) + " из 6"}
        </h2>
        <button onClick={close} aria-label="Завершить сеанс">
          <X />
        </button>
      </div>
      {rows.length < 6 ? (
        <>
          <p>{tasks[rows.length]}</p>
          <div className="flex wrap">
            {["Самостоятельно", "С подсказкой", "Не получилось"].map((x) => (
              <button key={x} onClick={() => next(x)}>
                {x}
              </button>
            ))}
          </div>
        </>
      ) : (
        <>
          <p>
            Самостоятельно выполнено заданий:{" "}
            {rows.filter((x) => x.result === "Самостоятельно").length} из 6.
            Оцените удобство от 1 до 5.
          </p>
          <select
            aria-label="Оценка удобства"
            value={rating}
            onChange={(x) => rate(x.target.value)}
          >
            <option value="">Выберите оценку</option>
            {[1, 2, 3, 4, 5].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <textarea
            placeholder="Где возникли трудности? Не указывайте личные данные."
            aria-label="Комментарий участника"
            value={note}
            onChange={(e) => set(e.target.value)}
          />
          <button
            className="primary"
            disabled={!rating}
            onClick={() =>
              download({ rows, rating: Number(rating), note }, "lens-session")
            }
          >
            <Download />
            Сохранить ответы на компьютер
          </button>
        </>
      )}
    </section>
  );
}
type Stats = {
  http: Record<string, number>;
  ai: Record<string, number>;
  alerts: string[];
  uptime_s: number;
  p95_ms: number | null;
  ai_p95_ms: number | null;
};
export function Monitor() {
  const [data, set] = useState<Stats>(),
    [err, error] = useState(false);
  function load() {
    fetch("/api/metrics")
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((v) => {
        set(v);
        error(false);
      })
      .catch(() => error(true));
  }
  useEffect(() => {
    load();
  }, []);
  if (err) return <button onClick={load}>Повторить запрос</button>;
  if (!data) return <p>Загружаем статистику…</p>;
  const { http, ai } = data;
  return (
    <>
      <p>
        С начала работы сервера прошло {data.uptime_s} с. Задержка p95
        рассчитана по последним 500 обращениям каждого вида.
      </p>
      <dl>
        {[
          ["Успешные запросы", http["2xx"] || 0],
          [
            "Ошибки клиента / сервера",
            (http["4xx"] || 0) + " / " + (http["5xx"] || 0),
          ],
          ["Задержка API", data.p95_ms == null ? "—" : data.p95_ms + " мс"],
          [
            "Задержка ИИ",
            data.ai_p95_ms == null ? "—" : data.ai_p95_ms + " мс",
          ],
          ["Ответы ИИ по формату", ai.valid || 0],
          [
            "Неверный формат / нет связи",
            (ai.invalid || 0) + " / " + (ai.unavailable || 0),
          ],
          [
            "Токены по данным модели",
            ai.metered
              ? ai.tokens + " за " + ai.metered + " запросов"
              : "Нет данных",
          ],
        ].map(([label, v]) => (
          <div key={label} className="flex between file">
            <dt>{label}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
      {data.alerts.map((x) => (
        <p key={x} role="alert">
          {x}
        </p>
      ))}
      <p>
        Приложение хранит только счётчики и время ответа. Статистика
        сбрасывается при перезапуске.
      </p>
      <div className="flex wrap">
        <button onClick={load}>Обновить</button>
        <button onClick={() => download(data, "metrics")}>
          <Download />
          Сохранить JSON
        </button>
      </div>
    </>
  );
}
