// Список животных.
// Откуда цифры: GET /api/animals → backend/app/api/animals.py, функция list_animals().
//  • «Полнота истории» — тот же балл 0–100, что в паспорте (analytics.completeness).
//  • «Удой, кг» и «SCC» — последняя контрольная дойка (milk_tests), если она не старше 45 дней.
//  • «Лакт.» — число отёлов животного (calvings).
//  • «⚠ до …» — действующее ожидание по молоку (treatments.withdrawal_until ≥ дата отсчёта).
//  • «N пробел.» — число пробелов уровня «критично» и «важно».
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, type AnimalRow } from "../api";
import { useAuth } from "../auth";
import { Badge, Card, EarTag, ErrorBox, Meter, Spinner, useLoad } from "../components/ui";
import { fmtDate, fmtNum, STATE_TONE } from "../format";

const STATES = [
  ["", "Любое состояние"], ["milking_pregnant", "Дойная, стельная"], ["milking_inseminated", "Дойная, осеменена"],
  ["milking_open", "Дойная, не осеменена"], ["dry", "Сухостойная"], ["heifer_pregnant", "Нетель"],
  ["heifer_inseminated", "Тёлка осеменена"], ["heifer_open", "Ремонтная тёлка"], ["calf", "Молодняк"], ["bull_calf", "Бычки"],
];

export default function Animals() {
  const nav = useNavigate();
  const { meta, can } = useAuth();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const filters = {
    q: params.get("q") ?? "",
    group: params.get("group") ?? "",
    status: params.get("status") ?? "active",
    state: params.get("state") ?? "",
    incomplete: params.get("incomplete") === "1",
    withdrawal: params.get("withdrawal") === "1",
    sort: params.get("sort") ?? "inv",
    page: Number(params.get("page") ?? 1),
  };
  const set = (patch: Record<string, string | boolean | number>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) {
      if (v === "" || v === false || (k === "status" && v === "active")) next.delete(k);
      else next.set(k, v === true ? "1" : String(v));
    }
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };
  useEffect(() => {
    const t = setTimeout(() => q !== filters.q && set({ q }), 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const { data, error, loading } = useLoad(
    () => api.get<{ total: number; page: number; size: number; items: AnimalRow[] }>("/api/animals", { ...filters, size: 50 }),
    [params.toString()],
  );
  const pages = data ? Math.max(1, Math.ceil(data.total / data.size)) : 1;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Животные</h1>
          <p>{data ? `${fmtNum(data.total)} записей` : "…"} · полнота истории считается по всем службам</p>
        </div>
        {can("animal") && <button className="btn primary" onClick={() => nav("/animals/new")}>+ Поступление животного</button>}
      </div>
      <Card pad={false}>
        <div className="row wrap" style={{ padding: 14, borderBottom: "1px solid var(--line-2)" }}>
          <input placeholder="Инв. №, ИНЖ или кличка" value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 230 }} aria-label="Поиск" />
          <select value={filters.group} onChange={(e) => set({ group: e.target.value })} aria-label="Группа">
            <option value="">Все группы</option>
            {meta?.groups.map((g) => <option key={g.name} value={g.name}>{g.name}</option>)}
          </select>
          <select value={filters.state} onChange={(e) => set({ state: e.target.value })} aria-label="Состояние">
            {STATES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
          <select value={filters.status} onChange={(e) => set({ status: e.target.value })} aria-label="Статус">
            <option value="active">В стаде</option>
            <option value="all">Все, включая выбывших</option>
            <option value="sold">Проданы</option>
            <option value="culled">Выбракованы</option>
            <option value="dead">Пали</option>
            <option value="unknown">Статус не подтверждён</option>
          </select>
          <label className="check"><input type="checkbox" checked={filters.incomplete} onChange={(e) => set({ incomplete: e.target.checked })} />Неполная история</label>
          <label className="check"><input type="checkbox" checked={filters.withdrawal} onChange={(e) => set({ withdrawal: e.target.checked })} />Молоко не сдавать</label>
          <div className="grow" />
          <select value={filters.sort} onChange={(e) => set({ sort: e.target.value })} aria-label="Сортировка">
            <option value="inv">По инв. №</option>
            <option value="completeness">Сначала неполные</option>
            <option value="milk">По удою</option>
            <option value="scc">По соматическим клеткам</option>
          </select>
        </div>
        {loading && !data ? <Spinner /> : error ? <div className="card-pad"><ErrorBox error={error} /></div> : (
          <div className="table-wrap" style={{ opacity: loading ? 0.6 : 1 }}>
            <table className="t">
              <thead>
                <tr>
                  <th>Инв. №</th><th>ИНЖ</th><th>Кличка</th><th>Группа</th><th>Состояние</th>
                  <th className="num">Лакт.</th><th className="num">Удой, кг</th><th className="num">SCC</th>
                  <th style={{ width: 150 }}>Полнота истории</th><th>Отметки</th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((a) => (
                  <tr key={a.id} className="click" onClick={() => nav(`/animals/${a.id}`)}>
                    <td className="mono"><b>{a.inv_no ?? "—"}</b></td>
                    <td><EarTag inj={a.inj} /></td>
                    <td>{a.name ?? <span className="faint">—</span>}<div className="small faint">{a.breed} · {fmtDate(a.birth_date)}</div></td>
                    <td>{a.group ?? <span className="faint">{a.status_label}</span>}</td>
                    <td><Badge tone={STATE_TONE[a.state.code]}>{a.state.label}</Badge></td>
                    <td className="num">{a.lactations || "—"}</td>
                    <td className="num">{fmtNum(a.last_milk_kg, 1)}</td>
                    <td className="num">{a.last_scc ? <span style={{ color: a.last_scc > 200 ? "var(--red)" : undefined }}>{fmtNum(a.last_scc)}</span> : "—"}</td>
                    <td><Meter value={a.completeness} /></td>
                    <td>
                      <div className="row" style={{ gap: 4 }}>
                        {a.withdrawal_until && <Badge tone="red" title="Молоко не сдавать">⚠ до {fmtDate(a.withdrawal_until)}</Badge>}
                        {a.gaps > 0 && <Badge tone="amber">{a.gaps} пробел.</Badge>}
                      </div>
                    </td>
                  </tr>
                ))}
                {data!.items.length === 0 && <tr><td colSpan={10} className="empty">Нет животных по выбранным условиям</td></tr>}
              </tbody>
            </table>
          </div>
        )}
        {data && pages > 1 && (
          <div className="row between" style={{ padding: 12 }}>
            <span className="small muted">Страница {filters.page} из {pages}</span>
            <div className="row">
              <button className="btn sm" disabled={filters.page <= 1} onClick={() => set({ page: filters.page - 1 })}>← Назад</button>
              <button className="btn sm" disabled={filters.page >= pages} onClick={() => set({ page: filters.page + 1 })}>Вперёд →</button>
            </div>
          </div>
        )}
      </Card>
    </>
  );
}
