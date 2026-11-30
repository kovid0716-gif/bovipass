// Паспорт животного.
// Откуда цифры: GET /api/animals/{id} → backend/app/services/passport.py, функция build_passport().
//  • «Полнота истории» (кольцо) — analytics.completeness: 100 минус штрафы за пробелы
//    (критично −25, важно −10, мелочь −3); сами пробелы перечислены под кольцом.
//  • «Молоко не сдавать до» — treatments.withdrawal_until, если дата отсчёта попадает в период ожидания.
//  • Сигналы по удою — analytics.milk_signals: SCC последней дойки > 200 тыс./мл, либо удой ниже 75 %
//    прошлой дойки и одновременно ниже 75 % медианы стада для той же лактации и того же дня доения.
//  • «Удои по лактациям» — milk_tests между соседними отёлами (calvings). «Надоено» — метод интервалов
//    между контрольными дойками (ICAR TIM): площадь под линией суточного удоя до 305-го дня.
//  • «Состояние» — analytics.physiological_state по отёлам, осеменениям, результатам УЗИ и группе.
//  • Вкладка «Подбор быка» — GET /api/animals/{id}/bull-advice (genetics.advise), формулы — в Genetics.tsx.
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Legend } from "recharts";
import { api, type AnimalShort, type Bull, type Passport as P } from "../api";
import { useAuth } from "../auth";
import EventForm, { EVENT_LABELS } from "../components/EventForm";
import BullAdvisor from "../components/BullAdvisor";
import { IcBack, IcDoc, IcSpark } from "../components/icons";
import { Badge, Card, CowIcon, EarTag, ErrorBox, Ring, Spinner, Tabs, useLoad } from "../components/ui";
import { fmtAge, fmtDate, fmtNum, mrz, SEVERITY, STATE_TONE } from "../format";

const TYPE_COLOR: Record<string, string> = {
  birth: "#1d8a5a", arrival: "#1d8a5a", insemination: "#0b78c2", calving: "#6b4fbb", treatment: "#c23048",
  test: "#00a6e2", vaccination: "#00a6e2", movement: "#8a99ad", disposal: "#10233f",
};
const LACT_COLORS = ["#0b78c2", "#6b4fbb", "#1d8a5a", "#e0a12b", "#c23048", "#8193aa"];

type TabKey = "timeline" | "origin" | "repro" | "milk" | "health" | "moves" | "audit" | "bulls";

function AnimalLink({ a }: { a: AnimalShort | null | undefined }) {
  if (!a) return <span className="faint">не указано</span>;
  return <Link to={`/animals/${a.id}`}>{a.name ? `${a.name}, ` : ""}инв. № {a.inv_no}</Link>;
}
function BullName({ b, raw }: { b: Bull | null | undefined; raw?: string | null }) {
  if (!b) return <span className="faint">{raw || "не указан"}</span>;
  return <span>{b.name} <span className="mono small muted">{b.code}</span></span>;
}

function Stamp({ status, label }: { status: string; label: string }) {
  const tone = status === "active" ? "" : "grey";
  return <div className={`stamp ${tone}`}>{label}</div>;
}

export default function Passport() {
  const { id } = useParams();
  const nav = useNavigate();
  const { can, sees, meta } = useAuth();
  const { data: p, error, loading, reload } = useLoad(() => api.get<P>(`/api/animals/${id}`), [id]);
  const [tab, setTab] = useState<TabKey>("timeline");
  const [form, setForm] = useState<string | null>(null);
  const [toast, setToast] = useState("");
  const [ai, setAi] = useState<{ text: string; engine: string; note: string; usage_id?: number } | null>(null);
  const [aiRated, setAiRated] = useState<"useful" | "not_useful" | null>(null);
  const rateAi = async (useful: boolean) => {
    if (!ai?.usage_id) return;
    await api.post(`/api/usage/${ai.usage_id}/feedback`, { useful });
    setAiRated(useful ? "useful" : "not_useful");
  };
  const [aiBusy, setAiBusy] = useState(false);

  if (loading && !p) return <Spinner />;
  if (error || !p) return <ErrorBox error={error} />;
  const a = p.animal;
  const active = a.status === "active" || a.status === "unknown";
  const kinds = ["insemination", "preg_check", "calving", "milk_test", "treatment", "procedure", "movement", "disposal"]
    .filter((k) => can(k))
    .filter((k) => a.sex === "F" || !["insemination", "preg_check", "calving", "milk_test"].includes(k));

  const runAi = async () => {
    setAiBusy(true);
    try {
      setAiRated(null);
      setAi(await api.post(`/api/animals/${a.id}/ai-summary`));
    } catch (e) {
      setAi({ text: e instanceof Error ? e.message : String(e), engine: "error", note: "" });
    } finally {
      setAiBusy(false);
    }
  };

  const tabs: { key: TabKey; label: string; count?: number; tone?: string }[] = [
    { key: "timeline", label: "Вся история", count: p.timeline.length },
  ];
  if (p.origin) tabs.push({ key: "origin", label: "Происхождение", count: p.origin.offspring.length });
  if (p.inseminations || p.calvings) tabs.push({ key: "repro", label: "Воспроизводство", count: (p.inseminations?.length ?? 0) + (p.calvings?.length ?? 0) });
  if (p.lactations) tabs.push({ key: "milk", label: "Удои по лактациям", count: p.lactations.length });
  if (p.treatments) tabs.push({ key: "health", label: "Здоровье", count: p.treatments.length, tone: p.health_status?.some((h) => h.result === "positive") ? "red" : "" });
  if (p.movements) tabs.push({ key: "moves", label: "Перемещения и выбытие", count: p.movements.length });
  if (p.inseminations && a.sex === "F" && active && (a.age_days ?? 0) > 300) tabs.push({ key: "bulls", label: "Подбор быка" });
  if (p.audit) tabs.push({ key: "audit", label: "Журнал изменений", count: p.audit.length });

  const gapsMain = p.completeness.gaps.filter((g) => g.severity !== "minor");
  const positive = (p.health_status ?? []).filter((h) => h.result === "positive");

  return (
    <>
      <div className="row between no-print" style={{ marginBottom: 12 }}>
        <button className="btn ghost sm" onClick={() => nav(-1)}><IcBack size={16} />Назад</button>
        <div className="row wrap">
          <button className="btn" onClick={runAi} disabled={aiBusy}><IcSpark size={16} />{aiBusy ? "Готовим сводку…" : "AI-сводка"}</button>
          {sees("health") && <Link className="btn" to={`/animals/${a.id}/certificate`}><IcDoc size={16} />Выписка для ветконтроля и продажи</Link>}
          {active && kinds.length > 0 && (
            <select className="btn primary" value="" onChange={(e) => e.target.value && setForm(e.target.value)} aria-label="Внести событие">
              <option value="">+ Внести событие</option>
              {kinds.map((k) => <option key={k} value={k}>{EVENT_LABELS[k]}</option>)}
            </select>
          )}
        </div>
      </div>

      {toast && <div className="alert green" style={{ marginBottom: 12 }}>✓ {toast}</div>}

      <section className="card passport" style={{ marginBottom: 16 }}>
        <div className="passport-top">
          <div className={`cow-tile ${a.sex === "M" ? "bull" : ""} ${active ? "" : "out"}`}><CowIcon size={84} /></div>
          <div>
            <div className="passport-kicker">Цифровой паспорт животного</div>
            <h1>{a.name || "Без клички"}<span className="inv">, инв. № {a.inv_no ?? "—"}</span></h1>
            <EarTag inj={a.inj} size="lg" />
            <div className="facts">
              <div><div className="k">Порода</div><div className="v">{a.breed ?? "—"}</div></div>
              <div><div className="k">Пол</div><div className="v">{a.sex_label}</div></div>
              <div><div className="k">Дата рождения</div><div className="v">{fmtDate(a.birth_date)} <span className="muted small">({fmtAge(a.age_days)})</span></div></div>
              <div><div className="k">Происхождение</div><div className="v">{a.origin ?? "—"}</div></div>
              <div><div className="k">Группа</div><div className="v">{a.group ?? "—"}</div></div>
              <div><div className="k">Состояние</div><div className="v"><Badge tone={STATE_TONE[a.state.code]}>{a.state.label}</Badge></div></div>
              <div><div className="k">{a.exit_date ? "Выбытие" : a.arrival_date ? "Поступление" : "Отец"}</div>
                <div className="v">{a.exit_date ? fmtDate(a.exit_date) : a.arrival_date ? fmtDate(a.arrival_date) : <BullName b={p.origin?.sire} raw={p.origin?.sire_raw} />}</div></div>
            </div>
          </div>
          <div className="stack" style={{ alignItems: "center", gap: 14 }}>
            <Stamp status={a.status ?? ""} label={a.status_label ?? ""} />
          </div>
        </div>
        <div className="mrz" aria-hidden>{mrz(a.inj, a.inv_no, a.birth_date, a.sex)}</div>
      </section>

      <div className="stack" style={{ gap: 10, marginBottom: 16 }}>
        {p.withdrawal.map((w, i) => (
          <div key={i} className="alert red"><b>Молоко не сдавать до {fmtDate(w.until)}</b> — лечение {fmtDate(w.treated)}{sees("health") ? ` (${w.drug})` : ""}. Молоко сдаивать отдельно.</div>
        ))}
        {positive.map((h) => (
          <div key={h.kind} className="alert red"><b>Положительный результат: {h.title}</b> от {fmtDate(h.date)} — требуется решение ветврача.</div>
        ))}
        {p.signals.map((s) => <div key={s.code} className="alert amber">{s.text} <span className="small">(контрольная дойка {fmtDate(s.date)})</span></div>)}
        {p.inv_reuse.length > 0 && (
          <div className="alert blue">
            Инв. № {a.inv_no} носили и другие животные:{" "}
            {p.inv_reuse.map((r, i) => <span key={r.animal_id}>{i > 0 && ", "}<Link to={`/animals/${r.animal_id}`}>{fmtDate(r.from)}–{fmtDate(r.to)}</Link></span>)}
            . События привязаны по дате, истории не смешиваются.
          </div>
        )}
        {a.source === "reconstructed" && <div className="alert amber">Животного нет в реестре: карточка восстановлена по журналу отёлов и актам выбытия.</div>}
      </div>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr) 320px", alignItems: "start" }}>
        <div className="card card-pad">
          <Tabs tabs={tabs} value={tab} onChange={setTab} />
          {tab === "timeline" && <Timeline p={p} />}
          {tab === "origin" && p.origin && <Origin p={p} />}
          {tab === "repro" && <Repro p={p} />}
          {tab === "milk" && <Milk p={p} />}
          {tab === "health" && <Health p={p} />}
          {tab === "moves" && <Moves p={p} />}
          {tab === "audit" && <AuditTab p={p} />}
          {tab === "bulls" && <BullAdvisor animalId={a.id} />}
        </div>

        <div className="stack" style={{ gap: 16 }}>
          <Card title="Полнота истории">
            <div className="row" style={{ gap: 16, alignItems: "center" }}>
              <Ring value={p.completeness.score} />
              <div className="small">
                {p.completeness.complete
                  ? <span style={{ color: "var(--green)", fontWeight: 650 }}>История полная</span>
                  : <span style={{ color: "var(--amber)", fontWeight: 650 }}>Есть пробелы: {gapsMain.length}</span>}
                <div className="muted">Проверяются все службы: реестр, происхождение, удои, осеменения, ветеринария.</div>
              </div>
            </div>
            {p.completeness.gaps.length > 0 && (
              <ul style={{ margin: "14px 0 0", paddingLeft: 0, listStyle: "none" }} className="stack">
                {p.completeness.gaps.map((g, i) => (
                  <li key={i} className="row" style={{ alignItems: "flex-start", gap: 8 }}>
                    <Badge tone={SEVERITY[g.severity].tone}>{SEVERITY[g.severity].label}</Badge>
                    <span className="small">{g.text}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
          {ai && (
            <Card title={ai.engine === "claude" ? "AI-сводка" : "Сводка по правилам"} subtitle={ai.note}>
              <div style={{ whiteSpace: "pre-wrap" }} className="small">{ai.text}</div>
              {ai.usage_id && (
                <div className="row" style={{ marginTop: 14, gap: 8, borderTop: "1px solid var(--line-2)", paddingTop: 12 }}>
                  {aiRated ? (
                    <span className="small muted">Спасибо, оценка учтена: {aiRated === "useful" ? "полезно" : "не полезно"}.</span>
                  ) : (
                    <>
                      <span className="small muted grow">Сводка помогла?</span>
                      <button className="btn sm" onClick={() => rateAi(true)}>Полезно</button>
                      <button className="btn sm" onClick={() => rateAi(false)}>Не полезно</button>
                    </>
                  )}
                </div>
              )}
            </Card>
          )}
          {p.issues && p.issues.length > 0 && (
            <Card title="Замечания переноса данных">
              <div className="stack" style={{ gap: 8 }}>
                {p.issues.map((i) => (
                  <div key={i.id} className="small">
                    <Badge tone={SEVERITY[i.severity]?.tone}>{SEVERITY[i.severity]?.label}</Badge>{" "}
                    {i.message} <span className="faint">({i.sheet}{i.row ? `, стр. ${i.row}` : ""})</span>
                  </div>
                ))}
              </div>
            </Card>
          )}
          <div className="small faint">Данные на {fmtDate(p.ref_date)} · роль «{meta?.user.role_label}» видит разделы: {p.sections.length}</div>
        </div>
      </div>

      {form && (
        <EventForm kind={form} passport={p} onClose={() => setForm(null)}
          onSaved={(s) => { setForm(null); setToast(s); reload(); setTimeout(() => setToast(""), 5000); }} />
      )}
    </>
  );
}

function Timeline({ p }: { p: P }) {
  const [filter, setFilter] = useState("");
  const types = Array.from(new Set(p.timeline.map((e) => e.section)));
  const LABEL: Record<string, string> = { identity: "Учёт", reproduction: "Осеменения", calvings: "Отёлы", health: "Ветеринария", movements: "Перемещения", disposal: "Выбытие" };
  const items = p.timeline.filter((e) => !filter || e.section === filter);
  return (
    <>
      <div className="row wrap" style={{ marginBottom: 12, gap: 6 }}>
        <button className={`btn sm ${filter === "" ? "primary" : ""}`} onClick={() => setFilter("")}>Все</button>
        {types.map((t) => <button key={t} className={`btn sm ${filter === t ? "primary" : ""}`} onClick={() => setFilter(t)}>{LABEL[t] ?? t}</button>)}
      </div>
      {items.length === 0 ? <div className="empty">Событий нет</div> : (
        <ul className="timeline">
          {items.map((e, i) => (
            <li key={i}>
              <div className="d">{fmtDate(e.date)}</div>
              <div className="rail"><span className="dot" style={{ background: e.alert ? "var(--red)" : TYPE_COLOR[e.type] ?? "#8a99ad" }} /></div>
              <div className="body">
                <b style={{ color: e.alert ? "var(--red)" : undefined }}>{e.title}</b>
                <div className="small muted">{e.details}{e.link_animal_id && <> · <Link to={`/animals/${e.link_animal_id}`}>паспорт телёнка</Link></>}</div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Origin({ p }: { p: P }) {
  const o = p.origin!;
  const a = p.animal;
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="pedigree">
        <div className="ped-node self"><div className="k">Животное</div><b>{a.name || "без клички"}</b><div className="small mono">{a.inj ?? "нет ИНЖ"}</div></div>
        <div className="stack">
          <div className={`ped-node ${o.dam ? "" : "empty"}`}><div className="k">Мать</div><AnimalLink a={o.dam} />{o.dam && <div className="small mono muted">{o.dam.inj}</div>}</div>
          <div className={`ped-node ${o.sire ? "" : "empty"}`}><div className="k">Отец</div><BullName b={o.sire} raw={o.sire_raw} />{o.sire && <div className="small muted">{o.sire.supplier}, {o.sire.country}</div>}</div>
        </div>
        <div className="stack">
          <div className={`ped-node ${o.maternal_granddam ? "" : "empty"}`}><div className="k">Бабушка по матери</div><AnimalLink a={o.maternal_granddam} /></div>
          <div className={`ped-node ${o.maternal_grandsire ? "" : "empty"}`}><div className="k">Дед по матери</div><BullName b={o.maternal_grandsire} /></div>
        </div>
      </div>
      {a.origin_country_no && <div className="small">Номер в стране происхождения: <span className="mono">{a.origin_country_no}</span></div>}
      <div>
        <h3 style={{ marginBottom: 8 }}>Потомство ({o.offspring.length})</h3>
        {o.offspring.length === 0 ? <div className="muted small">Нет зарегистрированного потомства</div> : (
          <table className="t">
            <thead><tr><th>Дата рождения</th><th>Инв. №</th><th>ИНЖ</th><th>Пол</th><th>Статус</th></tr></thead>
            <tbody>
              {o.offspring.map((c) => (
                <tr key={c.id}>
                  <td>{fmtDate(c.birth_date)}</td><td><Link to={`/animals/${c.id}`}>{c.inv_no ?? "—"}</Link> {c.name}</td>
                  <td className="mono small">{c.inj ?? "—"}</td><td>{c.sex === "F" ? "тёлочка" : c.sex === "M" ? "бычок" : "—"}</td><td>{c.status_label}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function Repro({ p }: { p: P }) {
  return (
    <div className="stack" style={{ gap: 20 }}>
      {p.calvings && (
        <div>
          <h3 style={{ marginBottom: 8 }}>Отёлы</h3>
          {p.calvings.length === 0 ? <div className="muted small">Отёлов не было</div> : (
            <div className="table-wrap"><table className="t">
              <thead><tr><th>Дата</th><th className="num">Лакт.</th><th>Ход</th><th>Телёнок</th><th className="num">Вес, кг</th><th>Отметки</th></tr></thead>
              <tbody>{p.calvings.map((c, i) => (
                <tr key={i}>
                  <td>{fmtDate(c.date)}</td><td className="num">{c.lactation_no}</td><td>{c.ease ?? "—"}</td>
                  <td>{c.calf_sex === "F" ? "тёлочка" : c.calf_sex === "M" ? "бычок" : "—"} {c.calf_id ? <Link to={`/animals/${c.calf_id}`}>инв. № {c.calf_inv}</Link> : c.calf_inv ? `инв. № ${c.calf_inv}` : ""}</td>
                  <td className="num">{c.calf_weight ?? "—"}</td>
                  <td className="row" style={{ gap: 4 }}>
                    {c.twins && <Badge tone="blue">двойня</Badge>}{c.calf_died && <Badge tone="red">не выжил</Badge>}{c.retained_placenta && <Badge tone="amber">задерж. последа</Badge>}
                  </td>
                </tr>))}
              </tbody>
            </table></div>
          )}
        </div>
      )}
      {p.inseminations && (
        <div>
          <h3 style={{ marginBottom: 8 }}>Осеменения</h3>
          {p.inseminations.length === 0 ? <div className="muted small">Осеменений не было</div> : (
            <div className="table-wrap"><table className="t">
              <thead><tr><th>Дата</th><th>Бык</th><th>Техник</th><th>Охота</th><th>УЗИ</th><th>Результат</th></tr></thead>
              <tbody>{p.inseminations.map((x) => (
                <tr key={x.id}>
                  <td>{fmtDate(x.date)}</td><td><BullName b={x.bull} raw={x.bull_raw} />{x.sexed && <> <Badge tone="violet">сексир.</Badge></>}</td>
                  <td>{x.technician}</td><td>{x.heat}</td><td>{fmtDate(x.preg_check_date)}</td>
                  <td>{x.preg_result === "pregnant" ? <Badge tone="green">стельная</Badge> : x.preg_result === "open" ? <Badge>яловая</Badge> : <Badge tone="amber">нет данных</Badge>}</td>
                </tr>))}
              </tbody>
            </table></div>
          )}
        </div>
      )}
    </div>
  );
}

function Milk({ p }: { p: P }) {
  const lacs = p.lactations ?? [];
  if (lacs.length === 0) return <div className="empty">Лактаций нет</div>;
  const series = [...lacs].reverse().map((l) => ({
    no: l.no,
    data: l.tests.filter((t) => t.dim !== null && t.milk_kg !== null).map((t) => ({ dim: t.dim as number, milk: t.milk_kg as number })),
  }));

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div style={{ height: 260 }}>
        <ResponsiveContainer>
          <LineChart margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
            <CartesianGrid stroke="#eaf0f6" vertical={false} />
            <XAxis dataKey="dim" type="number" domain={[0, 330]} ticks={[0, 30, 60, 90, 120, 150, 180, 210, 240, 270, 305]} allowDuplicatedCategory={false} tick={{ fontSize: 11, fill: "#5d6f87" }} label={{ value: "дни лактации", position: "insideBottomRight", offset: -2, fontSize: 11, fill: "#8a99ad" }} />
            <YAxis tick={{ fontSize: 11, fill: "#5d6f87" }} />
            <Tooltip labelFormatter={(d) => `День лактации ${d}`} formatter={(v, n) => [`${v} кг`, n]} />
            <Legend />
            {series.map((l, i) => (
              <Line isAnimationActive={false} key={l.no} data={l.data} dataKey="milk" name={`лактация ${l.no}`} stroke={LACT_COLORS[i % LACT_COLORS.length]} strokeWidth={2} dot={{ r: 3 }} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="table-wrap"><table className="t">
        <thead><tr><th>Лактация</th><th>Отёл</th><th className="num">Надоено, кг</th><th className="num">Пик, кг</th><th className="num">Жир, %</th><th className="num">Белок, %</th><th className="num">Доек</th></tr></thead>
        <tbody>{lacs.map((l) => (
          <tr key={l.no}>
            <td><b>{l.no}</b></td><td>{fmtDate(l.calving_date)}</td>
            <td className="num">{fmtNum(l.yield_to_date_kg)} {l.yield_to_date_kg !== null && <span className="small faint">{l.complete_305 ? "за 305 дн." : "на сегодня"}</span>}</td>
            <td className="num">{fmtNum(l.peak_kg, 1)}</td><td className="num">{fmtNum(l.avg_fat, 2)}</td><td className="num">{fmtNum(l.avg_protein, 2)}</td><td className="num">{l.tests.length}</td>
          </tr>))}
        </tbody>
      </table></div>
      <div className="small faint">Надой считается методом интервалов между контрольными дойками (Test Interval Method, ICAR). Это оценка по ежемесячным замерам, а не данные доильного зала.</div>
      <details>
        <summary className="small" style={{ cursor: "pointer" }}>Все контрольные дойки</summary>
        <table className="t" style={{ marginTop: 8 }}>
          <thead><tr><th>Дата</th><th className="num">Лакт.</th><th className="num">DIM</th><th className="num">Удой</th><th className="num">Жир</th><th className="num">Белок</th><th className="num">SCC</th></tr></thead>
          <tbody>{lacs.flatMap((l) => [...l.tests].reverse().map((t) => (
            <tr key={l.no + t.date}><td>{fmtDate(t.date)}</td><td className="num">{l.no}</td><td className="num">{t.dim}</td><td className="num">{fmtNum(t.milk_kg, 1)}</td>
              <td className="num">{fmtNum(t.fat_pct, 2)}</td><td className="num">{fmtNum(t.protein_pct, 2)}</td>
              <td className="num" style={{ color: (t.scc ?? 0) > 200 ? "var(--red)" : undefined }}>{fmtNum(t.scc)}</td></tr>)))}
          </tbody>
        </table>
      </details>
    </div>
  );
}

function Health({ p }: { p: P }) {
  const [showAll, setShowAll] = useState(false);
  const procs = showAll ? p.procedures ?? [] : (p.procedures ?? []).slice(0, 12);
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div>
        <h3 style={{ marginBottom: 8 }}>Последние исследования и вакцинации</h3>
        <div className="grid g3">
          {(p.health_status ?? []).map((h) => (
            <div key={h.kind} className="ped-node" style={h.result === "positive" ? { borderColor: "var(--red)", background: "var(--red-50)" } : undefined}>
              <div className="k">{h.is_test ? "исследование" : "вакцинация"}</div>
              <b className="small">{h.title}</b>
              <div className="small">{fmtDate(h.date)} {h.result && <Badge tone={h.result === "positive" ? "red" : "green"}>{h.result === "positive" ? "положительно" : "отрицательно"}</Badge>}</div>
            </div>
          ))}
          {(p.health_status ?? []).length === 0 && <div className="muted small">Нет данных о ветмероприятиях</div>}
        </div>
      </div>
      <div>
        <h3 style={{ marginBottom: 8 }}>Лечение</h3>
        {(p.treatments ?? []).length === 0 ? <div className="muted small">Не болела</div> : (
          <div className="table-wrap"><table className="t">
            <thead><tr><th>Дата</th><th>Диагноз</th><th>Препарат</th><th className="num">Курс</th><th>Молоко не сдавать до</th><th>Ветврач</th></tr></thead>
            <tbody>{p.treatments!.map((t, i) => (
              <tr key={i}>
                <td>{fmtDate(t.date)}</td>
                <td>{t.diagnosis}{t.diagnosis_raw && t.diagnosis_raw !== t.diagnosis && <div className="small faint">в журнале: «{t.diagnosis_raw}»</div>}
                  {t.match_method === "evidence" && <div><Badge tone="violet" title="Запись указывала только кличку — животное определено по свидетельствам других служб">сопоставлено по кличке · {Math.round((t.match_confidence ?? 0) * 100)}%</Badge></div>}
                </td>
                <td>{t.drug}<div className="small faint">{t.dose} {t.route}</div></td>
                <td className="num">{t.course_days} дн.</td>
                <td>{t.withdrawal_until ? fmtDate(t.withdrawal_until) : <span className="faint">—</span>}</td>
                <td>{t.vet}</td>
              </tr>))}
            </tbody>
          </table></div>
        )}
      </div>
      <div>
        <h3 style={{ marginBottom: 8 }}>Все ветмероприятия ({p.procedures?.length ?? 0})</h3>
        <table className="t">
          <thead><tr><th>Дата</th><th>Мероприятие</th><th>Препарат / метод</th><th>Серия</th><th>Результат</th></tr></thead>
          <tbody>{procs.map((x, i) => (
            <tr key={i}><td>{fmtDate(x.date)}</td><td>{x.title}</td><td className="small">{x.drug}</td><td className="mono small">{x.batch}</td>
              <td>{x.result ? <Badge tone={x.result === "positive" ? "red" : "green"}>{x.result === "positive" ? "положит." : "отриц."}</Badge> : <span className="faint">—</span>}</td></tr>))}
          </tbody>
        </table>
        {(p.procedures?.length ?? 0) > 12 && <button className="btn sm" style={{ marginTop: 8 }} onClick={() => setShowAll(!showAll)}>{showAll ? "Свернуть" : "Показать все"}</button>}
      </div>
    </div>
  );
}

function Moves({ p }: { p: P }) {
  return (
    <div className="stack" style={{ gap: 20 }}>
      {p.disposals && p.disposals.length > 0 && (
        <div className="alert blue">
          {p.disposals.map((d, i) => <div key={i}><b>{d.kind}</b> {fmtDate(d.date)} · {d.reason} · {d.live_weight ? `${d.live_weight} кг · ` : ""}акт № {d.act_no ?? "—"}</div>)}
        </div>
      )}
      <table className="t">
        <thead><tr><th>Дата</th><th>Откуда</th><th>Куда</th><th>Основание</th></tr></thead>
        <tbody>{(p.movements ?? []).map((m, i) => (
          <tr key={i}><td>{fmtDate(m.date)}</td><td>{m.from ?? "—"}</td><td><b>{m.to ?? "—"}</b></td><td>{m.reason ?? "—"}</td></tr>))}
        </tbody>
      </table>
    </div>
  );
}

function AuditTab({ p }: { p: P }) {
  return (p.audit ?? []).length === 0 ? (
    <div className="empty">Изменений в системе пока не было: история перенесена из таблиц служб (источник указан в замечаниях переноса).</div>
  ) : (
    <table className="t">
      <thead><tr><th>Когда</th><th>Кто внёс</th><th>Что внёс</th></tr></thead>
      <tbody>{p.audit!.map((x, i) => (
        <tr key={i}><td className="nowrap">{x.ts.replace("T", " ")}</td><td>{x.user}<div className="small faint">{x.role}</div></td><td>{x.summary}</td></tr>))}
      </tbody>
    </table>
  );
}

