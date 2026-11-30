// Картина по стаду.
// Откуда цифры: GET /api/herd/overview → backend/app/services/analytics.py, функция overview().
// Считаются только животные «в стаде» (animals.status = 'active') на дату отсчёта ref_date.
//  • «голов в стаде» — количество строк animals со status = 'active'; разбивка по категориям —
//    по animals.group и справочнику групп GROUPS (backend/app/etl/normalize.py).
//  • «Молоко не сдавать» — коровы, у которых есть лечение (treatments) с
//    date ≤ ref_date ≤ withdrawal_until, где withdrawal_until = дата + курс − 1 + дни ожидания.
//  • «Близкородственные осеменения за год» — из GET /api/genetics/audit: осеменения (inseminations)
//    за последние 365 дней, где инбридинг будущего телёнка ≥ 6,25 % (services/genetics.py).
//  • «Неполная история» — животные, у которых есть пробел уровня «критично» или «важно»
//    (analytics.completeness: реестр, родители, контрольные дойки, УЗИ, исследования, замечания переноса).
//  • «Записи ждут сверки» — строки match_reviews со status = 'pending'.
//  • Таблица групп: «Удой» — среднее milk_tests.milk_kg по последней контрольной дойке каждой коровы,
//    если дойка не старше 45 дней; «SCC↑» — коровы, у которых последний SCC > 200 тыс./мл.
//  • «Состояние поголовья» — analytics.physiological_state по отёлам, осеменениям, УЗИ и группе.
//  • График удоя — среднее milk_tests.milk_kg и число коров на каждую дату контрольной дойки (18 последних).
//  • «Заболевания за 12 месяцев» — treatments за 365 дней, сгруппированные по DIAGNOSIS_GROUP.
import { useNavigate } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { useAuth } from "../auth";
import { IcDoc, IcMerge, IcMilk, IcShield } from "../components/icons";
import { Card, ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtDate, fmtNum } from "../format";

interface GroupRow {
  group: string; category: string; count: number; females: number; incomplete: number; withdrawal: number;
  avg_milk: number | null; scc_high: number; states: Record<string, number>;
}
interface Overview {
  ref_date: string; active: number; incomplete: number; milk_withdrawal: number; pending_reviews: number; open_issues: number;
  groups: GroupRow[]; states: Record<string, number>; gap_types: Record<string, number>; gap_labels: Record<string, string>;
  trend: { date: string; cows: number; avg_milk: number }[];
  disposals_last_year: Record<string, number>; diagnoses_last_year: Record<string, number>;
}

const STATE_COLORS: Record<string, string> = {
  "дойная, стельная": "#2e7d4f",
  "дойная, осеменена": "#1c6fb8",
  "дойная, не осеменена": "#e0a12b",
  "сухостойная (стельная)": "#6b4fbb",
  "сухостойная, не стельная": "#c23048",
  "нетель (стельная)": "#5fb98c",
  "тёлка осеменена, ждёт УЗИ": "#6fb6e3",
  "ремонтная тёлка": "#a9b8ca",
  "телёнок / молодняк": "#d3dce7",
  "бычок": "#8193aa",
};

export default function Dashboard() {
  const nav = useNavigate();
  const { meta } = useAuth();
  const { data, error, loading } = useLoad(() => api.get<Overview>("/api/herd/overview"), []);
  const { data: genetics } = useLoad(() => api.get<{ recent_risky: unknown[] }>("/api/genetics/audit"), []);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const totalStates = Object.values(data.states).reduce((a, b) => a + b, 0);
  const categories = data.groups.reduce<Record<string, number>>((acc, g) => ((acc[g.category] = (acc[g.category] ?? 0) + g.count), acc), {});

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Картина по стаду</h1>
          <p>Состояние на {fmtDate(data.ref_date)}. Нажмите на группу или сигнал, чтобы открыть список животных.</p>
        </div>
      </div>

      <section className="card herd-hero">
        <div className="lead">
          <div className="big">{fmtNum(data.active)}</div>
          <p>голов в стаде, из них в дойном стаде {fmtNum(categories["Дойное стадо"] ?? 0)}</p>
          <div className="split">
            {Object.entries(categories).filter(([k]) => k !== "Дойное стадо").map(([k, v]) => <div key={k}><b>{v}</b>{k.toLowerCase()}</div>)}
          </div>
        </div>
        <div className="signals">
          <button className="signal" onClick={() => nav("/tasks")}>
            <span className="ic" style={{ background: "var(--stamp-50)", color: "var(--stamp)" }}><IcMilk size={20} /></span>
            <span><span className="t1">Молоко не сдавать</span><br /><span className="t2">коровы в периоде ожидания после лечения</span></span>
            <b style={{ color: data.milk_withdrawal ? "var(--stamp)" : undefined }}>{fmtNum(data.milk_withdrawal)}</b>
          </button>
          {meta?.user.role !== "operator" && genetics && (
            <button className="signal" onClick={() => nav("/genetics")}>
              <span className="ic" style={{ background: "var(--tag-50)", color: "var(--tag-dark)" }}><IcShield size={20} /></span>
              <span><span className="t1">Близкородственные осеменения за год</span><br /><span className="t2">корову осеменили семенем её отца или деда</span></span>
              <b style={{ color: "var(--tag-dark)" }}>{fmtNum(genetics.recent_risky.length)}</b>
            </button>
          )}
          <button className="signal" onClick={() => nav("/animals?incomplete=1")}>
            <span className="ic" style={{ background: "var(--amber-50)", color: "var(--amber)" }}><IcDoc size={20} /></span>
            <span><span className="t1">Неполная история</span><br /><span className="t2">животные в стаде с важными пробелами</span></span>
            <b>{fmtNum(data.incomplete)}</b>
          </button>
          {meta?.user.role !== "operator" && (
            <button className="signal" onClick={() => nav("/reviews")}>
              <span className="ic" style={{ background: "var(--violet-50)", color: "var(--violet)" }}><IcMerge size={20} /></span>
              <span><span className="t1">Записи ждут сверки</span><br /><span className="t2">ветжурнал: корова указана только кличкой</span></span>
              <b>{fmtNum(data.pending_reviews)}</b>
            </button>
          )}
        </div>
      </section>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.6fr) minmax(0, 1fr)", marginBottom: 16 }}>
        <Card title="Группы" subtitle="Численность, состояние и проблемы по каждой группе. Нажмите на строку, чтобы открыть список." pad={false}>
          <div className="table-wrap">
            <table className="t">
              <thead>
                <tr><th>Группа</th><th className="num">Голов</th><th>Состояние</th><th className="num">Удой, кг</th>
                  <th className="num" title="Соматические клетки > 200 тыс./мл">SCC↑</th><th className="num">Неполн.</th><th className="num">Не сдавать</th></tr>
              </thead>
              <tbody>
                {data.groups.map((g) => (
                  <tr key={g.group} className="click" onClick={() => nav(`/animals?group=${encodeURIComponent(g.group)}`)}>
                    <td><b>{g.group}</b><div className="small faint">{g.category}</div></td>
                    <td className="num"><b>{g.count}</b></td>
                    <td style={{ minWidth: 160 }}>
                      <div className="stackbar" title={Object.entries(g.states).map(([k, v]) => `${k}: ${v}`).join("\n")}>
                        {Object.entries(g.states).map(([k, v]) => (
                          <i key={k} style={{ width: `${(v / g.count) * 100}%`, background: STATE_COLORS[k] ?? "#ccc" }} />
                        ))}
                      </div>
                    </td>
                    <td className="num">{fmtNum(g.avg_milk, 1)}</td>
                    <td className="num">{g.scc_high || <span className="faint">0</span>}</td>
                    <td className="num">{g.incomplete ? <span className="badge amber">{g.incomplete}</span> : <span className="faint">0</span>}</td>
                    <td className="num">{g.withdrawal ? <span className="badge red">{g.withdrawal}</span> : <span className="faint">0</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <div className="stack" style={{ gap: 16 }}>
          <Card title="Состояние поголовья">
            <div className="stackbar" style={{ height: 16, marginBottom: 12 }}>
              {Object.entries(data.states).map(([k, v]) => (
                <i key={k} title={`${k}: ${v}`} style={{ width: `${(v / totalStates) * 100}%`, background: STATE_COLORS[k] ?? "#ccc" }} />
              ))}
            </div>
            <div className="stack" style={{ gap: 6 }}>
              {Object.entries(data.states).map(([k, v]) => (
                <div key={k} className="row between small">
                  <span className="row" style={{ gap: 8 }}>
                    <i style={{ width: 10, height: 10, borderRadius: 3, background: STATE_COLORS[k] ?? "#ccc", display: "inline-block" }} />{k}
                  </span>
                  <b className="mono">{v}</b>
                </div>
              ))}
            </div>
          </Card>
          <Card title="Где история неполная" subtitle="Животные в стаде с критичными и важными пробелами">
            {Object.keys(data.gap_types).length === 0 ? (
              <div className="alert green">У всех животных в стаде история полная.</div>
            ) : (
              <div className="stack" style={{ gap: 6 }}>
                {Object.entries(data.gap_types).map(([k, v]) => (
                  <div key={k} className="row between small">
                    <span>{data.gap_labels[k] ?? k.replace(/^issue_/, "Замечание переноса: ")}</span><b className="mono">{v}</b>
                  </div>
                ))}
                <button className="btn sm" style={{ alignSelf: "flex-start", marginTop: 6 }} onClick={() => nav("/animals?incomplete=1")}>
                  Открыть список
                </button>
              </div>
            )}
          </Card>
        </div>
      </div>

      <div className="grid g2">
        <Card title="Средний удой на контрольную дойку" subtitle="Последние 18 контрольных дней, кг/сут · число коров">
          <div style={{ height: 240 }}>
            <ResponsiveContainer>
              <LineChart data={data.trend} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
                <CartesianGrid stroke="#eaf0f6" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d: string) => d.slice(5, 7) + "." + d.slice(2, 4)} tick={{ fontSize: 11, fill: "#5d6f87" }} />
                <YAxis yAxisId="m" tick={{ fontSize: 11, fill: "#5d6f87" }} domain={["auto", "auto"]} />
                <YAxis yAxisId="c" orientation="right" tick={{ fontSize: 11, fill: "#8a99ad" }} />
                <Tooltip labelFormatter={(d) => fmtDate(String(d))} formatter={(v, n) => [v, n === "avg_milk" ? "удой, кг" : "коров"]} />
                <Line isAnimationActive={false} yAxisId="m" dataKey="avg_milk" stroke="#13294b" strokeWidth={2.5} dot={false} />
                <Line isAnimationActive={false} yAxisId="c" dataKey="cows" stroke="#a9b8ca" strokeWidth={1.5} dot={false} strokeDasharray="4 3" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Заболевания за 12 месяцев" subtitle="Случаи лечения по группам диагнозов">
          <div style={{ height: 240 }}>
            <ResponsiveContainer>
              <BarChart data={Object.entries(data.diagnoses_last_year).map(([k, v]) => ({ k, v }))} layout="vertical"
                margin={{ top: 4, right: 16, bottom: 0, left: 40 }}>
                <CartesianGrid stroke="#eaf0f6" horizontal={false} />
                <XAxis type="number" tick={{ fontSize: 11, fill: "#5d6f87" }} />
                <YAxis type="category" dataKey="k" width={130} tick={{ fontSize: 12, fill: "#2b3f5c" }} />
                <Tooltip formatter={(v) => [v, "случаев"]} />
                <Bar isAnimationActive={false} dataKey="v" fill="#1c6fb8" radius={[0, 4, 4, 0]} barSize={18} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </>
  );
}
