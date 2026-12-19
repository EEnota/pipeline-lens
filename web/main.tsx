import { Monitor, Pilot } from "./tools";
import React, { useState as state, useEffect as effect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  Database,
  Workflow,
  Table2,
  ArrowRight,
  Plus,
  Download,
  History,
  ScanLine,
  ChevronDown,
  ChevronRight,
  Search,
  SlidersHorizontal,
  FileSpreadsheet,
  X,
  Trash2,
  Sparkles,
  Check,
  AlertTriangle,
  Info,
  ArrowUp,
  ArrowDown,
  FileDown,
  Printer,
  RotateCcw,
  CircleAlert,
  CircleCheck,
  BookOpen,
  ClipboardList,
  Copy,
} from "lucide-react";
import "./style.css";
type Stage = { name: string; rows: number; unique: number; events: number };
type Trace = {
  count: number;
  absent: boolean;
  values: { n: number; v: string }[];
};
type Issue = {
  id: number;
  kind: string;
  label: string;
  level: number;
  key: string | null;
  field: string | null;
  step: number;
  trace: Trace[];
  hypothesis: string;
  check: string;
  status: string;
  note: string;
};
type Run = {
  title: string;
  id: string;
  key: string;
  count: number;
  affected: number;
  created: string;
  events: Issue[];
  stages: Stage[];
  totals: Record<string, number>;
};
type Profile = {
  candidates: { name: string; unique: number; blank: number }[];
  fields: string[];
  suggestion: string | null;
};
type Advice = {
  model: boolean;
  hypothesis: string;
  check: string;
  summary: string;
  summary_model: boolean;
};
const status: Record<string, string> = {
  open: "Открыто",
  confirmed: "Подтверждено",
  dismissed: "Отклонено",
};
const number = (n: number) => n.toLocaleString("ru-RU"),
  date = (s: string) =>
    new Date(s).toLocaleString("ru-RU", {
      dateStyle: "short",
      timeStyle: "short",
    });
async function api(url: string, method = "GET", body?: FormData | object) {
  const r = await fetch("/api/" + url, {
    method,
    headers:
      body && !(body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {},
    body: body instanceof FormData ? body : JSON.stringify(body),
  });
  if (!r.ok) {
    const msg = await r.json().catch(() => ({}));
    throw Error(
      typeof msg.detail === "string"
        ? msg.detail
        : "Проверьте параметры запроса",
    );
  }
  return r.json();
}
function value(t: Trace, field: string | null) {
  if (t.absent) return "Нет столбца";
  if (!field) return String(t.count) + " стр.";
  if (!t.count) return "Нет строки";
  return (
    t.values.map((x) => (x.v.trim() ? x.v : "Пусто")).join(" / ") +
    (t.count > 10 ? " …" : "")
  );
}
function csv(r: Run) {
  const q = (s: unknown) => {
    let v = String(s ?? "");
    return (
      '"' + (/^[\s]*[=+@-]/.test(v) ? "'" : "") + v.replaceAll('"', '""') + '"'
    );
  };
  const rows = [
    [
      "Событие",
      r.key,
      "Поле",
      "Этап",
      "Статус",
      "Заметка",
      ...r.stages.map((s) => s.name),
    ],
    ...r.events.map((e) => [
      e.label,
      e.key,
      e.field,
      r.stages[e.step].name,
      status[e.status],
      e.note,
      ...e.trace.map((t) => value(t, e.field)),
    ]),
  ];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob(
      ["\ufeff" + rows.map((row) => row.map(q).join(";")).join("\r\n")],
      { type: "text/csv;charset=utf-8" },
    ),
  );
  a.download = "pipeline-" + r.id.slice(0, 8) + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function Dialog({
  close,
  title,
  children,
}: {
  close: () => void;
  title: string;
  children: React.ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  effect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="flex between">
        <h2>{title}</h2>
        <button aria-label="Закрыть" onClick={close}>
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
function Upload({ done, ai }: { done: (r: Run) => void; ai: boolean }) {
  const [files, set] = state<File[]>([]),
    [title, name] = state(""),
    [p, profile] = state<Profile>(),
    [key, choose] = state(""),
    [cols, select] = state<string[]>([]),
    [error, fail] = state(""),
    [busy, wait] = state(false),
    [use, enable] = state(false);
  function change(f: File[]) {
    set(f);
    profile(undefined);
    fail("");
  }
  function move(i: number, j: number) {
    const copy = [...files];
    copy.splice(j, 0, ...copy.splice(i, 1));
    change(copy);
  }
  async function submit() {
    wait(true);
    fail("");
    try {
      const form = new FormData();
      files.forEach((f) => form.append("files", f));
      form.append("use_ai", String(use));
      if (p) {
        form.append("key", key);
        form.append("title", title.trim() || files[0].name.slice(0, 80));
        form.append("fields", JSON.stringify(cols.filter((x) => x !== key)));
        done(await api("analyze", "POST", form));
      } else {
        const x: Profile = await api("profile", "POST", form);
        profile(x);
        choose(x.suggestion || x.candidates[0].name);
        select(x.fields);
      }
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <fieldset disabled={busy}>
      <p>
        Добавьте 2–6 снимков одной выборки в порядке обработки. До 16 МБ каждый
        и 50 МБ суммарно. Для XLSX читается первый лист.
      </p>
      <input
        placeholder="Название проверки"
        aria-label="Название проверки"
        maxLength={100}
        value={title}
        onChange={(e) => name(e.target.value)}
      />
      <label className="drop">
        <FileSpreadsheet /> Добавить CSV или XLSX
        <input
          type="file"
          multiple
          accept=".csv,.xlsx"
          onChange={(e) => {
            change([...files, ...Array.from(e.target.files || [])]);
            e.target.value = "";
          }}
        />
      </label>
      {files.map((f, i) => (
        <div key={i} className="flex file">
          <b>
            {i + 1}. {f.name}
          </b>
          <button
            aria-label="Вверх"
            disabled={!i}
            onClick={() => move(i, i - 1)}
          >
            <ArrowUp />
          </button>
          <button
            aria-label="Вниз"
            disabled={i === files.length - 1}
            onClick={() => move(i, i + 1)}
          >
            <ArrowDown />
          </button>
          <button
            aria-label="Убрать"
            onClick={() => change(files.filter((_, k) => k !== i))}
          >
            <X />
          </button>
        </div>
      ))}
      {ai && !p && (
        <label>
          <input type="checkbox" checked={use} onChange={() => enable(!use)} />{" "}
          Предложить ключ с ИИ по статистике полей
        </label>
      )}
      {p && (
        <>
          <p>
            Общий ключ{" "}
            {p.suggestion ? "· рекомендация ИИ: " + p.suggestion : ""}
          </p>
          <select
            aria-label="Общий ключ"
            value={key}
            onChange={(e) => choose(e.target.value)}
          >
            {p.candidates.map((c) => (
              <option key={c.name} disabled={!!c.blank} value={c.name}>
                {c.name} · уникальность {c.unique}% · пропусков {c.blank}
              </option>
            ))}
          </select>
          <p>Какие поля сравнивать</p>
          <div className="flex wrap">
            {p.fields
              .filter((c) => c !== key)
              .map((c) => (
                <label key={c}>
                  <input
                    type="checkbox"
                    checked={cols.includes(c)}
                    onChange={() =>
                      select(
                        cols.includes(c)
                          ? cols.filter((x) => x !== c)
                          : [...cols, c],
                      )
                    }
                  />
                  {c}
                </label>
              ))}
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      <button
        className="primary full"
        disabled={files.length < 2 || files.length > 6 || busy}
        onClick={submit}
      >
        {busy ? "Обработка…" : p ? "Сравнить снимки" : "Проверить структуру"}
        <ArrowRight />
      </button>
    </fieldset>
  );
}
function MapView({
  r,
  step,
  filter,
}: {
  r: Run;
  step: number;
  filter: (s: number) => void;
}) {
  return (
    <section className="map">
      <div className="flex between">
        <h2>
          <Workflow /> Карта пайплайна
        </h2>
        <small>
          Ключ <code>{r.key}</code>
        </small>
      </div>
      <div className="flow">
        {r.stages.map((s, i) => {
          const Icon =
            i === 0 ? Database : i === r.stages.length - 1 ? Table2 : Layers;
          const delta = i ? s.rows - r.stages[i - 1].rows : 0;
          return (
            <React.Fragment key={i}>
              {i > 0 && (
                <div className="edge">
                  <span>
                    {delta > 0 ? "+" : ""}
                    {number(delta)} стр.
                  </span>
                  <i />
                  <ChevronRight />
                </div>
              )}
              <button
                className={"stage " + (step === i ? "active" : "")}
                aria-pressed={step === i}
                onClick={() => filter(step === i ? -1 : i)}
              >
                <span
                  className={
                    "cube c" + (i === 0 ? 0 : i === r.stages.length - 1 ? 2 : 1)
                  }
                >
                  <Icon />
                </span>
                <div>
                  <b>{s.name}</b>
                  <small>{number(s.rows)} строк</small>
                </div>
                <span className={"pill " + (s.events ? "amber" : "green")}>
                  {s.events ? (
                    <>
                      <CircleAlert />
                      {s.events}
                    </>
                  ) : (
                    <CircleCheck />
                  )}
                </span>
              </button>
            </React.Fragment>
          );
        })}
      </div>
    </section>
  );
}
function Detail({
  e,
  r,
  save,
  ai,
}: {
  e: Issue;
  r: Run;
  save: (s: string, n: string) => void;
  ai: boolean;
}) {
  const [note, set] = state(e.note),
    [choice, choose] = state(e.status),
    [a, setA] = state<Advice>(),
    [busy, wait] = state(false),
    [err, fail] = state("");
  const sql =
    'SELECT "' +
    r.key.replaceAll('"', '""') +
    '", COUNT(*) AS n FROM stage_table GROUP BY 1 HAVING COUNT(*) > 1;';
  return (
    <section className="detail">
      <div className="flex between">
        <h2>Карточка события</h2>
        <span className={"pill " + (e.status === "open" ? "" : "green")}>
          {status[e.status]}
        </span>
      </div>
      <h3>{e.label}</h3>
      <div className="meta">
        {e.key !== null && (
          <code>
            {r.key} = {e.key}
          </code>
        )}{" "}
        {e.field && <code>{e.field}</code>}
      </div>
      <div className="trace">
        {e.trace.map((t, i) => (
          <div key={i} className={i === e.step ? "target" : ""}>
            <small>{r.stages[i].name}</small>
            <b>
              {e.key === null
                ? t.absent
                  ? "Нет поля"
                  : "Есть поле"
                : value(t, e.field)}
            </b>
            <small>
              {t.values.length
                ? "№ " +
                  t.values.map((x) => x.n).join(", ") +
                  (t.count > 10 ? " …" : "")
                : e.key === null
                  ? "Схема"
                  : "—"}
            </small>
          </div>
        ))}
      </div>
      <div className="tip">
        <b>
          <Sparkles />
          {a?.model ? "Гипотеза ИИ" : "Что проверить"}
        </b>
        <p>
          {a?.hypothesis || e.hypothesis}. {a?.check || e.check}
        </p>
        {a && (
          <small>
            {!a.model &&
              "Ответ не прошёл проверку или недоступен. Использованы правила. "}
            {a.summary}
          </small>
        )}
        {ai && (
          <button
            disabled={busy}
            onClick={async () => {
              wait(true);
              try {
                setA(
                  await api("runs/" + r.id + "/" + e.id + "/advice", "POST"),
                );
              } catch {
                fail("Нет ответа");
              } finally {
                wait(false);
              }
            }}
          >
            {busy ? "Проверяем…" : "Спросить ИИ"}
            <ArrowRight />
          </button>
        )}
        {err}
      </div>
      {["dup", "count"].includes(e.kind) && (
        <details>
          <summary className="action">SQL для проверки повторов</summary>
          <p>Замените stage_table именем своей таблицы.</p>
          <code>{sql}</code>
        </details>
      )}
      <details>
        <summary className="action">Записать решение</summary>
        <p>Подтвердите или отклоните гипотезу после проверки источника.</p>
        <select
          aria-label="Решение"
          value={choice}
          onChange={(x) => choose(x.target.value)}
        >
          {Object.entries(status).map(([v, s]) => (
            <option key={v} value={v}>
              {s}
            </option>
          ))}
        </select>
        <textarea
          maxLength={1000}
          aria-label="Заметка"
          value={note}
          onChange={(v) => set(v.target.value)}
          placeholder="Что показала проверка?"
        />
        <button className="primary" onClick={() => save(choice, note)}>
          <Check />
          Сохранить
        </button>
      </details>
      {e.note && <p>Заметка · {e.note}</p>}
    </section>
  );
}
function Board({
  r,
  refresh,
  ai,
}: {
  r: Run;
  refresh: (v: Run) => void;
  ai: boolean;
}) {
  const [search, find] = state(""),
    [step, set] = state(-1),
    [kind, type] = state(""),
    [id, pick] = state(-1),
    [limit, more] = state(40),
    [review, decide] = state(""),
    [err, fail] = state("");
  const events = r.events.filter(
    (e) =>
      (!review || e.status === review) &&
      (step < 0 || step === e.step) &&
      (!kind || kind === e.kind) &&
      [e.key, e.field, e.label]
        .join(" ")
        .toLowerCase()
        .includes(search.toLowerCase()),
  );
  const e = events.find((i) => i.id === id) || events[0];
  function reset() {
    find("");
    set(-1);
    type("");
    decide("");
    pick(-1);
  }
  async function save(s: string, n: string) {
    try {
      refresh(
        await api("runs/" + r.id + "/" + e.id, "PUT", { status: s, note: n }),
      );
      fail("");
    } catch {
      fail("Не удалось записать решение");
    }
  }
  return (
    <>
      <MapView
        r={r}
        step={step}
        filter={(s) => {
          reset();
          set(s);
        }}
      />
      {r.count > 500 && (
        <p role="alert">
          В журнале и экспорте первые 500 из {r.count} событий. Счётчики карты
          учитывают все события. Сузьте выборку для детализации.
        </p>
      )}
      <div className="grid">
        <section className="journal">
          <div className="flex between">
            <h2>
              Журнал событий <em>{events.length}</em>
            </h2>
            <button className="reset" title="Сбросить фильтры" onClick={reset}>
              <RotateCcw />
              Сбросить
            </button>
          </div>
          <div className="tools">
            <label>
              <Search />
              <input
                aria-label="Ключ или поле"
                placeholder="Ключ или поле"
                value={search}
                onChange={(x) => find(x.target.value)}
              />
            </label>
            <select
              aria-label="Тип"
              value={kind}
              onChange={(x) => type(x.target.value)}
            >
              <option value="">Все типы</option>
              {Array.from(new Map(r.events.map((e) => [e.kind, e.label]))).map(
                ([v, k]) => (
                  <option key={v} value={v}>
                    {k}
                  </option>
                ),
              )}
            </select>
            <select
              aria-label="Статус"
              value={review}
              onChange={(x) => decide(x.target.value)}
            >
              <option value="">Все статусы</option>
              {Object.entries(status).map(([v, k]) => (
                <option key={v} value={v}>
                  {k}
                </option>
              ))}
            </select>
          </div>
          {step >= 0 && (
            <button className="pill" onClick={() => set(-1)}>
              {r.stages[step].name}
              <X />
            </button>
          )}
          <div className="list">
            <div className="row head">
              <span>Событие</span>
              <span>Ключ</span>
              <span>Этап</span>
              <span />
            </div>
            {events.slice(0, limit).map((x) => {
              const Icon =
                x.status !== "open"
                  ? CircleCheck
                  : x.level === 3
                    ? CircleAlert
                    : x.level === 2
                      ? AlertTriangle
                      : Info;
              return (
                <button
                  key={x.id}
                  aria-pressed={x === e}
                  className={"row " + (x === e ? "selected" : "")}
                  onClick={() => {
                    pick(x.id);
                    if (innerWidth < 900)
                      document.querySelector(".detail")?.scrollIntoView();
                  }}
                >
                  <span className="flex">
                    <Icon
                      className={"l" + (x.status === "open" ? x.level : 0)}
                    />
                    {x.label}
                  </span>
                  <code>{x.key ?? "—"}</code>
                  <span>{r.stages[x.step].name}</span>
                  <ChevronRight />
                </button>
              );
            })}
            {events.length > limit && (
              <button className="full" onClick={() => more(limit + 40)}>
                Показать ещё
              </button>
            )}
            {!e && (
              <p>
                {r.count
                  ? "По этим фильтрам событий нет"
                  : "Снимки совпадают по выбранным критериям."}
              </p>
            )}
          </div>
        </section>
        {e ? (
          <Detail key={e.id} {...{ r, e, ai, save }} />
        ) : (
          <section>
            <h2>Результат</h2>
            <p>
              {r.count
                ? "Измените фильтры, чтобы увидеть записи."
                : "Проверка завершена. Расхождений нет."}
            </p>
          </section>
        )}
      </div>
      {err && <p role="alert">{err}</p>}
    </>
  );
}
function App() {
  const [pilot, setPilot] = state(false);
  const [r, update] = state<Run>(),
    [history, list] = state<Run[]>([]),
    [modal, show] = state(""),
    [err, fail] = state(""),
    [health, set] = state({ db: "", ai: false });
  async function act(fn: () => Promise<void>) {
    try {
      fail("");
      await fn();
    } catch (e) {
      fail((e as Error).message);
      show("");
    }
  }
  function open(v: Run) {
    update(v);
    show("");
    fail("");
    window.scrollTo(0, 0);
  }
  async function init() {
    set(await api("health"));
    const runs = await api("runs");
    open(
      runs.length ? await api("runs/" + runs[0].id) : await api("demo", "POST"),
    );
  }
  effect(() => {
    act(init);
  }, []);
  return (
    <>
      <header>
        <nav inert={!r && !err}>
          <strong>
            <span>
              <Layers />
            </span>
            Pipeline Lens
          </strong>
          <button className="current" onClick={() => show("")}>
            <ScanLine />
            Проверка
          </button>
          <button
            onClick={() =>
              act(async () => {
                list(await api("runs"));
                show("history");
              })
            }
          >
            <History />
            История
          </button>
          <button onClick={() => show("info")}>
            <BookOpen />
            Справка
          </button>
          <small>
            <i />
            {health.ai ? "ИИ настроен" : "Локальный режим"}
          </small>
          <button className="primary" onClick={() => show("upload")}>
            <Plus />
            Новая проверка
          </button>
        </nav>
      </header>
      <main>
        {err && (
          <p role="alert">
            {err} <button onClick={() => act(init)}>Повторить</button>
          </p>
        )}
        {r ? (
          <>
            {pilot && <Pilot close={() => setPilot(false)} />}
            <div className="heading flex between">
              <div>
                <h1>{r.title}</h1>
                <div className="flex wrap sub">
                  {r.title === "Заказы интернет-магазина" && (
                    <span className="badge">Демо</span>
                  )}
                  {date(r.created)} <i /> {r.stages.length}{" "}
                  {r.stages.length > 4 ? "этапов" : "этапа"} <i /> Затронуто
                  ключей: {number(r.affected)}
                </div>
              </div>
              <button onClick={() => show("export")}>
                <Download />
                Экспорт
                <ChevronDown />
              </button>
            </div>
            <Board key={r.id} r={r} ai={health.ai} refresh={update} />
            <div className="print">
              <h2>Разбор событий · {r.count}</h2>
              {r.events.map((e) => (
                <article key={e.id}>
                  <b>
                    {e.label} · {e.key ?? "Схема"} · {e.field} ·{" "}
                    {status[e.status]}
                  </b>
                  <p>
                    {e.trace
                      .map(
                        (t, i) =>
                          r.stages[i].name +
                          " — " +
                          (e.key === null
                            ? t.absent
                              ? "нет"
                              : "есть"
                            : value(t, e.field)),
                      )
                      .join(" → ")}
                  </p>
                  {e.check} {e.note}
                </article>
              ))}
            </div>
            <footer>
              <button className="reset" onClick={() => show("metrics")}>
                Статистика сервера
              </button>{" "}
              · Pipeline Lens 1.1.2 · {health.db} · Исходные файлы не сохраняются.
              История содержит примеры значений.
            </footer>
          </>
        ) : (
          !err && <p>Загружаем данные…</p>
        )}
        {modal && (
          <Dialog
            close={() => show("")}
            title={
              (
                {
                  upload: "Новая проверка",
                  history: "История проверок",
                  export: "Экспорт результатов",
                  info: "Как читать результаты",
                  metrics: "Работа сервера и ИИ",
                } as Record<string, string>
              )[modal]
            }
          >
            {modal === "upload" && <Upload done={open} ai={health.ai} />}
            {modal === "history" && (
              <>
                <p>Проверки хранятся на сервере до удаления.</p>
                {history.map((x) => (
                  <div key={x.id} className="flex file">
                    <button
                      onClick={() =>
                        act(async () => open(await api("runs/" + x.id)))
                      }
                    >
                      <div>
                        {x.title}
                        <small>
                          {date(x.created)} · Событий: {x.count}
                        </small>
                      </div>
                    </button>
                    <button
                      aria-label="Удалить"
                      onClick={() => {
                        if (confirm("Удалить проверку и все решения?"))
                          act(async () => {
                            await api("runs/" + x.id, "DELETE");
                            list(await api("runs"));
                            if (x.id === r?.id) await init();
                          });
                      }}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </>
            )}
            {modal === "metrics" && <Monitor />}
            {modal === "info" && (
              <>
                <p>
                  Загрузите снимки по порядку. Выберите столбец, обозначающий
                  одну сущность на всех этапах. Отсутствие записи отличается от
                  пустого поля. При дублях сравнивается только кратность.
                </p>
                <p>
                  Нажмите на этап, чтобы отфильтровать события. Красный значок
                  указывает на потерю или повтор, жёлтый — на изменение, синий —
                  на информационное событие. Номер записи учитывает заголовок.
                </p>
                <p>
                  Смена формата числа требует сверки с контрактом. Подсказки —
                  гипотезы. ИИ получает только тип события и счётчики либо
                  статистику полей по вашему запросу.
                </p>
                <button
                  className="primary"
                  onClick={() =>
                    act(async () => open(await api("demo", "POST")))
                  }
                >
                  Открыть демо
                </button>
                <details>
                  <summary>Проверить удобство за 6 заданий</summary>
                  <p>
                    Откроется новый демопример. Для каждого задания таймер
                    измерит время до вашей оценки. Ответы остаются в этой
                    вкладке до закрытия, их можно скачать в конце. Передавать
                    файл можно по собственному желанию. Не обновляйте страницу
                    до завершения.
                  </p>
                  <button
                    onClick={() =>
                      act(async () => {
                        open(await api("demo", "POST"));
                        setPilot(true);
                      })
                    }
                  >
                    Начать задания
                  </button>
                </details>
                <button className="full" onClick={() => show("metrics")}>
                  Работа сервера и ИИ
                </button>
              </>
            )}
            {modal === "export" && r && (
              <>
                <p>
                  Выгружаются все {r.events.length} событий журнала, включая
                  скрытые фильтром. Для PDF выберите «Сохранить как PDF» в окне
                  печати.
                </p>
                <button className="full" onClick={() => csv(r)}>
                  <FileDown />
                  Скачать CSV
                </button>
                <button
                  className="full"
                  onClick={() => {
                    show("");
                    setTimeout(() => window.print(), 150);
                  }}
                >
                  <Printer />
                  Печать / PDF
                </button>
              </>
            )}
          </Dialog>
        )}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
