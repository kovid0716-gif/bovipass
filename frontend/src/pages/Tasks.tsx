// Работы на сегодня.
// Откуда цифры: GET /api/tasks → backend/app/services/analytics.py, функция tasks(); всё на дату отсчёта.
//  • «Молоко не сдавать» — treatments, где date ≤ дата отсчёта ≤ withdrawal_until.
//  • «УЗИ на стельность» — осеменения без результата (preg_result пуст), с которых прошло 28–60 дней.
//  • «Ожидаемые отёлы» — последнее осеменение с результатом «стельная» + 280 дней, в пределах −14…+30 дней.
//  • «Запуск» — ожидаемый отёл − 60 дней, если корова не в сухостое; показываем за 14 дней и при просрочке.
//  • «Не осеменены > 90 дн.» — после последнего отёла прошло больше 90 дней, а осеменений нет.
//  • «Ремонтные тёлки» — старше 480 дней (~16 мес.), осеменений не было.
//  • «Сигналы по удою» — analytics.milk_signals (см. комментарий в Passport.tsx).
// Пороги — константы в начале analytics.py, их нужно согласовать с зоотехником комплекса.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtDate } from "../format";

type Item = Record<string, string | number | boolean | null>;
interface TaskList { key: string; title: string; mine: boolean; items: Item[] }

const COLUMNS: Record<string, { label: string; render: (x: Item) => React.ReactNode }[]> = {
  milk_withdrawal: [
    { label: "Не сдавать до", render: (x) => <b style={{ color: "var(--red)" }}>{fmtDate(String(x.until))}</b> },
    { label: "Осталось", render: (x) => <Badge tone="red">{x.days_left} дн.</Badge> },
    { label: "Препарат", render: (x) => x.drug },
    { label: "Лечение с", render: (x) => fmtDate(String(x.treated)) },
  ],
  preg_check: [
    { label: "Осеменена", render: (x) => fmtDate(String(x.inseminated)) },
    { label: "Дней", render: (x) => <>{x.days} {x.overdue && <Badge tone="amber">пора</Badge>}</> },
  ],
  expected_calving: [
    { label: "Ожидаемый отёл", render: (x) => <b>{fmtDate(String(x.expected))}</b> },
    { label: "", render: (x) => Number(x.days) < 0 ? <Badge tone="red">просрочен на {-Number(x.days)} дн.</Badge> : <Badge tone="blue">через {x.days} дн.</Badge> },
  ],
  dry_off: [
    { label: "Запуск", render: (x) => <b>{fmtDate(String(x.dry_off))}</b> },
    { label: "Отёл", render: (x) => fmtDate(String(x.expected)) },
    { label: "", render: (x) => Number(x.days) < 0 ? <Badge tone="red">просрочен на {-Number(x.days)} дн.</Badge> : <Badge tone="blue">через {x.days} дн.</Badge> },
  ],
  open_cows: [
    { label: "Отёл", render: (x) => fmtDate(String(x.calved)) },
    { label: "Дней без осеменения", render: (x) => <Badge tone="amber">{x.open_days}</Badge> },
  ],
  heifers_to_breed: [{ label: "Возраст", render: (x) => `${x.age_months} мес.` }],
  health_signals: [
    { label: "Сигнал", render: (x) => <span className="small">{x.text}</span> },
    { label: "Дойка", render: (x) => fmtDate(String(x.date)) },
  ],
};

const HINT: Record<string, string> = {
  milk_withdrawal:
    "Срок ожидания после антибиотиков записан в ветжурнале, а доят операторы. Если молоко такой коровы попадёт в общий танк, при приёмке на переработке найдут остатки препаратов. Лист собирается автоматически из записей ветврача.",
  health_signals: "Статистическая модель по кривой лактации стада и порогу соматических клеток. Это повод для осмотра, а не диагноз.",
};

export default function Tasks() {
  const { meta } = useAuth();
  const { data, error, loading } = useLoad(() => api.get<{ ref_date: string; lists: TaskList[] }>("/api/tasks"), []);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  return (
    <>
      <div className="page-head">
        <div>
          <h1>Работы на сегодня</h1>
          <p>На {fmtDate(data.ref_date)} · сначала задачи роли «{meta?.user.role_label}». Списки строятся из паспорта автоматически.</p>
        </div>
        <button className="btn no-print" onClick={() => window.print()}>Печать листов</button>
      </div>
      <div className="stack" style={{ gap: 16 }}>
        {data.lists.map((l) => {
          const cols = COLUMNS[l.key] ?? [];
          const expanded = open[l.key] ?? (l.mine && l.items.length <= 25);
          const shown = expanded ? l.items : l.items.slice(0, 8);
          return (
            <section key={l.key} className="card" style={{ opacity: l.mine ? 1 : 0.85, borderColor: l.key === "milk_withdrawal" && l.items.length ? "#f2c6ce" : undefined }}>
              <div className="card-head">
                <div>
                  <h2>{l.title} <Badge tone={l.items.length ? (l.key === "milk_withdrawal" ? "red" : "blue") : ""}>{l.items.length}</Badge>
                    {!l.mine && <span className="small faint" style={{ fontWeight: 500 }}> · для других ролей</span>}</h2>
                  {HINT[l.key] && <p>{HINT[l.key]}</p>}
                </div>
                {l.items.length > 8 && (
                  <button className="btn sm no-print" onClick={() => setOpen({ ...open, [l.key]: !expanded })}>{expanded ? "Свернуть" : `Показать все ${l.items.length}`}</button>
                )}
              </div>
              {l.items.length === 0 ? <div className="empty small">Нет задач</div> : (
                <div className="table-wrap">
                  <table className="t">
                    <thead><tr><th>Инв. №</th><th>Кличка</th><th>Группа</th>{cols.map((c, i) => <th key={i}>{c.label}</th>)}</tr></thead>
                    <tbody>
                      {shown.map((x, i) => (
                        <tr key={i}>
                          <td className="mono"><Link to={`/animals/${x.animal_id}`}><b>{x.inv_no}</b></Link></td>
                          <td>{x.name ?? <span className="faint">—</span>}</td>
                          <td>{x.group}</td>
                          {cols.map((c, j) => <td key={j}>{c.render(x)}</td>)}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
