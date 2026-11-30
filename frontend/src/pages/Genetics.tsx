// Генетический щит.
// Откуда цифры: GET /api/genetics/audit → backend/app/services/genetics.py, функция audit().
// Инбридинг телёнка для пары «бык × корова» (по Райту): F = Σ (1/2)^(g+1) по всем местам, где бык
// встречается в родословной коровы; g = 1 — отец, 2 — отец матери и т.д. Родословная — animals.sire_id / dam_id.
//  • «близкородственных осеменений» — inseminations с F ≥ 12,5 % за всю историю.
//  • «осеменений N года с опасным родством» — (число с F ≥ 6,25 %) / (все осеменения за год).
//  • «инбредных животных в стаде» — животные в стаде, у которых для пары «их отец × их мать» F ≥ 6,25 %.
//  • Таблица быков (genetics.bull_stats):
//    «С результатом УЗИ» — осеменения быком с заполненным inseminations.preg_result;
//    оплодотворяемость = стельные / с результатом УЗИ;
//    удой дочерей = среднее по дочерям быка (animals.sire_id) их среднего удоя в 1-й лактации
//    (milk_tests с lactation_no = 1 и DIM ≤ 305, не меньше 3 доек на дочь).
import { Link } from "react-router-dom";
import { api } from "../api";
import { IcShield } from "../components/icons";
import { Badge, Card, ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtDate, fmtNum } from "../format";

export interface BullStat {
  id: number; code: string; name: string; breed: string | null; supplier: string | null; country: string | null; beef: boolean;
  inseminations: number; pregnancies: number; conception_rate: number | null; conception_smoothed: number;
  daughters: number; daughters_in_milk: number; daughters_first_lact_milk: number | null;
  herd_conception_rate: number; herd_first_lact_milk: number | null;
}
interface Audit {
  ref_date: string;
  totals: { total: number; warn: number; block: number };
  by_year: { year: number; total: number; warn: number; block: number }[];
  recent_risky: { animal_id: number; inv_no: number; name: string | null; date: string; bull: string; inbreeding: number; path: string; technician: string | null; result: string | null }[];
  inbred_active: { animal_id: number; inv_no: number; name: string | null; group: string | null; birth_date: string | null; inbreeding: number; path: string }[];
  bulls: BullStat[];
}

const pct = (v: number | null | undefined, d = 0) => (v === null || v === undefined ? "—" : `${(v * 100).toFixed(d)}%`);

export default function Genetics() {
  const { data, error, loading } = useLoad(() => api.get<Audit>("/api/genetics/audit"), []);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const maxYear = Math.max(...data.by_year.map((y) => y.block + y.warn), 1);
  const last = data.by_year[data.by_year.length - 1];

  return (
    <>
      <section className="shield-hero">
        <div style={{ color: "#ffd65c" }}><IcShield size={56} /></div>
        <div>
          <h1>Генетический щит</h1>
          <p>
            В журнале осеменений комплекса мы нашли проблему, которой нет в описании кейса: коров осеменяют семенем
            их собственного отца или деда. Телёнок от такой пары рождается с инбридингом 25 % или 12,5 %, а это
            снижение удоя, плодовитости и жизнеспособности. Генетический щит считает родство до осеменения
            и не даёт выбрать такого быка по ошибке.
          </p>
          <div className="nums">
            <div><b>{fmtNum(data.totals.block)}</b><span>близкородственных осеменений за всю историю</span></div>
            {last && <div><b>{pct((last.block + last.warn) / last.total, 1)}</b><span>осеменений {last.year} года с опасным родством</span></div>}
            <div><b>{fmtNum(data.inbred_active.length)}</b><span>инбредных животных сейчас в стаде</span></div>
          </div>
        </div>
      </section>

      <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.4fr)", marginBottom: 18 }}>
        <Card title="Проблема растёт каждый год" subtitle="Осеменения быком, который приходится корове отцом или дедом">
          <div className="yearbars" role="img" aria-label="Близкородственные осеменения по годам">
            {data.by_year.map((y) => (
              <div key={y.year} className="col">
                <b>{y.block + y.warn}</b>
                <div className="bar" style={{ height: `${((y.block + y.warn) / maxYear) * 100}%` }} />
                <span>{y.year}</span>
              </div>
            ))}
          </div>
          <p className="small muted" style={{ marginBottom: 0 }}>
            Причина понятна из данных: собственные тёлки подросли и вошли в случной возраст, а набор из 11 быков не менялся.
            Без учёта родословной риск будет расти дальше.
          </p>
        </Card>

        <Card title="Быки на этом комплексе" subtitle="Фактические результаты по вашим данным, а не по каталогу поставщика" pad={false}>
          <div className="table-wrap">
            <table className="t">
              <thead><tr><th>Бык</th><th className="num">С результатом УЗИ</th><th className="num">Оплодотворяемость</th><th className="num">Удой дочерей, 1-я лакт.</th><th>Порода</th></tr></thead>
              <tbody>
                {data.bulls.map((b) => {
                  const rel = b.conception_rate !== null ? b.conception_rate - b.herd_conception_rate : 0;
                  const yRel = b.daughters_first_lact_milk && b.herd_first_lact_milk ? b.daughters_first_lact_milk - b.herd_first_lact_milk : 0;
                  return (
                    <tr key={b.id}>
                      <td><b>{b.name}</b><div className="small faint">{b.code} · {b.supplier}</div></td>
                      <td className="num">{fmtNum(b.inseminations)}</td>
                      <td className="num" style={{ color: rel > 0.02 ? "var(--pasture)" : rel < -0.02 ? "var(--stamp)" : undefined, fontWeight: 600 }}>{pct(b.conception_rate)}</td>
                      <td className="num" style={{ color: yRel > 1 ? "var(--pasture)" : yRel < -2 ? "var(--stamp)" : undefined, fontWeight: 600 }}>
                        {b.daughters_first_lact_milk ? `${fmtNum(b.daughters_first_lact_milk, 1)} кг` : "—"}
                        <div className="small faint" style={{ fontWeight: 400 }}>{b.daughters_in_milk} дочерей</div>
                      </td>
                      <td>{b.beef ? <Badge tone="amber">мясная</Badge> : <span className="small">{b.breed}</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="small muted" style={{ padding: "10px 20px 16px" }}>
            Средняя оплодотворяемость стада {pct(data.bulls[0]?.herd_conception_rate)}, средний удой дочерей в первой лактации {fmtNum(data.bulls[0]?.herd_first_lact_milk, 1)} кг.
            У мясного быка дочери дают на треть меньше молока, поэтому его семя разумно использовать только на коровах, чьи телята пойдут на откорм.
          </div>
        </Card>
      </div>

      <div className="grid g2">
        <Card title={`Осеменения с опасным родством за 12 месяцев (${data.recent_risky.length})`} subtitle="Их телята родятся инбредными: стоит усилить наблюдение и не оставлять их на ремонт стада" pad={false}>
          <div className="table-wrap" style={{ maxHeight: 420 }}>
            <table className="t">
              <thead><tr><th>Дата</th><th>Корова</th><th>Бык</th><th className="num">Инбридинг</th></tr></thead>
              <tbody>{data.recent_risky.slice(0, 60).map((r, i) => (
                <tr key={i}>
                  <td className="nowrap">{fmtDate(r.date)}</td>
                  <td><Link to={`/animals/${r.animal_id}`}>{r.name ? `${r.name}, ` : ""}инв. № {r.inv_no}</Link></td>
                  <td>{r.bull}<div className="small faint">{r.path} коровы</div></td>
                  <td className="num"><Badge tone="red">{pct(r.inbreeding, 1)}</Badge></td>
                </tr>))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card title={`Инбредные животные в стаде (${data.inbred_active.length})`} subtitle="Не рекомендуется оставлять на ремонт и использовать в воспроизводстве без решения зоотехника" pad={false}>
          <div className="table-wrap" style={{ maxHeight: 420 }}>
            <table className="t">
              <thead><tr><th>Животное</th><th>Группа</th><th>Родилось</th><th className="num">Инбридинг</th></tr></thead>
              <tbody>{data.inbred_active.map((r) => (
                <tr key={r.animal_id}>
                  <td><Link to={`/animals/${r.animal_id}`}>{r.name ? `${r.name}, ` : ""}инв. № {r.inv_no}</Link></td>
                  <td>{r.group}</td><td>{fmtDate(r.birth_date)}</td>
                  <td className="num"><Badge tone={r.inbreeding >= 0.25 ? "red" : "amber"}>{pct(r.inbreeding, 1)}</Badge></td>
                </tr>))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
      <p className="small muted" style={{ marginTop: 16, maxWidth: "80ch" }}>
        Как считается: коэффициент инбридинга телёнка по Райту. Если бык — отец коровы, коэффициент 25 %, если дед по матери — 12,5 %,
        прадед — 6,25 %. Родословная самих быков в данных не ведётся, поэтому оценка нижняя: реальное родство может быть выше.
      </p>
    </>
  );
}
