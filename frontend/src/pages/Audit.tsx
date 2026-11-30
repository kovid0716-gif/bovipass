// Журнал изменений и использование AI-сводки.
// Откуда цифры:
//  • Журнал — GET /api/audit → таблица audit_log; строку пишет каждый ввод данных (services/events.py).
//  • «Использование AI-сводки» — GET /api/usage/ai → таблица usage_events (services/usage.py):
//    одно открытие сводки = одна строка; «Доля полезно» = оценки «полезно» / все оценённые открытия.
import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, Card, ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtNum, ROLE_LABEL } from "../format";

interface Row { ts: string; user: string | null; role: string | null; action: string; entity: string; animal_id: number | null; summary: string }
interface Counts { opens: number; useful: number; not_useful: number }
interface AiStats {
  total_opens: number; opens_last_days: number; days: number; distinct_users: number; rated: number; useful_share: number | null;
  by_engine: Record<string, number>; by_role: Record<string, Counts>; by_user: ({ user: string; role: string | null } & Counts)[];
}

function AiUsage() {
  const { data, error, loading } = useLoad(() => api.get<AiStats>("/api/usage/ai", { days: 30 }), []);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  return (
    <Card title="Использование AI-сводки" subtitle="Кто открывает сводку паспорта и считает ли её полезной. Это метрика пилота: по ней решаем, оставлять ли функцию.">
      {data.total_opens === 0 ? (
        <div className="muted small">Сводку ещё никто не открывал. Кнопка «AI-сводка» есть в паспорте каждого животного.</div>
      ) : (
        <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.6fr)" }}>
          <div className="stack" style={{ gap: 8 }}>
            <div className="row between"><span>Открытий всего</span><b>{fmtNum(data.total_opens)}</b></div>
            <div className="row between"><span>За {data.days} дней</span><b>{fmtNum(data.opens_last_days)}</b></div>
            <div className="row between"><span>Разных пользователей</span><b>{fmtNum(data.distinct_users)}</b></div>
            <div className="row between"><span>Оценено</span><b>{fmtNum(data.rated)}</b></div>
            <div className="row between"><span>Доля «полезно»</span>
              <b style={{ color: "var(--pasture)" }}>{data.useful_share === null ? "—" : `${Math.round(data.useful_share * 100)}%`}</b></div>
            <div className="row wrap small" style={{ gap: 6 }}>
              {Object.entries(data.by_engine).map(([k, v]) => <Badge key={k} tone={k === "claude" ? "violet" : ""}>{k === "claude" ? "языковая модель" : "по правилам"}: {v}</Badge>)}
            </div>
          </div>
          <table className="t">
            <thead><tr><th>Пользователь</th><th className="num">Открытий</th><th className="num">Полезно</th><th className="num">Не полезно</th></tr></thead>
            <tbody>{data.by_user.map((u, i) => (
              <tr key={i}><td>{u.user}<div className="small faint">{u.role ? ROLE_LABEL[u.role] : ""}</div></td>
                <td className="num">{u.opens}</td><td className="num">{u.useful}</td><td className="num">{u.not_useful}</td></tr>))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export default function Audit() {
  const { data, error, loading } = useLoad(() => api.get<Row[]>("/api/audit", { limit: 200 }), []);
  return (
    <>
      <div className="page-head"><div><h1>Журнал изменений</h1><p>Кто, когда и что внёс. Записи журнала не редактируются.</p></div></div>
      <div className="stack" style={{ gap: 18 }}>
        <AiUsage />
        <Card pad={false} title="Изменения данных">
          {loading ? <Spinner /> : error || !data ? <div className="card-pad"><ErrorBox error={error} /></div> : data.length === 0 ? <div className="empty">Изменений пока не было</div> : (
            <table className="t">
              <thead><tr><th>Когда</th><th>Кто</th><th>Что</th><th>Животное</th></tr></thead>
              <tbody>{data.map((r, i) => (
                <tr key={i}>
                  <td className="nowrap">{r.ts.replace("T", " ")}</td>
                  <td>{r.user ?? "система"}<div className="small faint">{r.role ? ROLE_LABEL[r.role] : r.action}</div></td>
                  <td>{r.summary}</td>
                  <td>{r.animal_id ? <Link to={`/animals/${r.animal_id}`}>открыть</Link> : "—"}</td>
                </tr>))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
