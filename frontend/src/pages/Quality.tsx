// Перенос данных и качество.
// Откуда цифры: GET /api/quality → последняя запись import_runs (поле stats заполняет
// backend/app/etl/loader.py во время загрузки Excel) и таблица data_issues.
//  • «строк прочитано / загружено / отклонено» — суммы stats.sheets[лист].read / loaded / rejected;
//    для каждого листа read = loaded + rejected (это проверяет тест test_every_row_accounted_for).
//  • «значений исправлено автоматически» — сумма всех счётчиков stats.sheets[лист].fixes
//    (дата из текста, формат ИНЖ, справочники пород, групп, быков, диагнозов).
//  • «животных / восстановлено по событиям» — stats.animals и stats.animals_reconstructed
//    (animals.source = 'reconstructed': телята из журнала отёлов, животные из актов выбытия).
//  • «Самопроверка сопоставления» — stats.matching_evaluation: у записей ветжурнала с известным
//    номером номер скрывается, животное ищется по кличке; доля автопринятых и доля верных среди них.
//  • «Журнал замечаний» — строки data_issues с листом и номером строки исходного файла.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Badge, Card, ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtNum, SEVERITY } from "../format";

interface SheetStat { read: number; loaded: number; rejected: number; fixes: Record<string, number> }
interface QualityResp {
  run: null | {
    id: number; filename: string; started_at: string; finished_at: string; status: string;
    stats: { sheets: Record<string, SheetStat>; animals: number; animals_reconstructed: number; issues: Record<string, number>;
      matching_evaluation: { evaluated: number; top1_accuracy: number; auto_accepted_share: number; auto_accepted_precision: number; description: string } };
  };
  summary: { severity: string; code: string; sheet: string; count: number }[];
  total: number;
  items: { id: number; severity: string; code: string; sheet: string; row: number | null; message: string; status: string; animal: { id: number; inv_no: number; name: string | null } | null }[];
}

export default function Quality() {
  const { admin } = useAuth();
  const [f, setF] = useState({ severity: "", code: "", sheet: "", page: 1 });
  const { data, error, loading, reload } = useLoad(() => api.get<QualityResp>("/api/quality", { ...f, size: 40 }), [JSON.stringify(f)]);
  if (loading && !data) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const st = data.run?.stats;
  const sheets = st ? Object.entries(st.sheets) : [];
  const totals = sheets.reduce((acc, [, s]) => ({ read: acc.read + s.read, loaded: acc.loaded + s.loaded, rejected: acc.rejected + s.rejected, fixes: acc.fixes + Object.values(s.fixes).reduce((a, b) => a + b, 0) }), { read: 0, loaded: 0, rejected: 0, fixes: 0 });
  const codes = Array.from(new Set(data.summary.map((s) => s.code)));
  const ev = st?.matching_evaluation;

  const setStatus = async (id: number, status: string) => {
    await api.post(`/api/quality/${id}`, { status });
    reload();
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Перенос данных и качество</h1>
          <p>{data.run ? <>Последняя загрузка: «{data.run.filename}», {data.run.started_at.replace("T", " ")}</> : "Данные ещё не загружались"}</p>
        </div>
        {admin("import") && <Link className="btn primary" to="/import">Загрузить новую выгрузку</Link>}
      </div>
      {st && (
        <>
          <div className="grid g4" style={{ marginBottom: 16 }}>
            <div className="card stat"><div className="accent" style={{ background: "var(--blue)" }} /><div className="v">{fmtNum(totals.read)}</div><div className="l">строк прочитано из 9 таблиц</div></div>
            <div className="card stat"><div className="accent" style={{ background: "var(--green)" }} /><div className="v">{fmtNum(totals.loaded)}</div><div className="l">загружено · отклонено {fmtNum(totals.rejected)}</div></div>
            <div className="card stat"><div className="accent" style={{ background: "var(--amber)" }} /><div className="v">{fmtNum(totals.fixes)}</div><div className="l">значений исправлено автоматически</div></div>
            <div className="card stat"><div className="accent" style={{ background: "var(--violet)" }} /><div className="v">{fmtNum(st.animals)}</div><div className="l">животных · {st.animals_reconstructed} восстановлено по событиям</div></div>
          </div>
          <div className="grid" style={{ gridTemplateColumns: "minmax(0, 1.5fr) minmax(0, 1fr)", marginBottom: 16 }}>
            <Card title="Что сделано с каждой таблицей" pad={false}>
              <div className="table-wrap"><table className="t">
                <thead><tr><th>Таблица</th><th className="num">Строк</th><th className="num">Загружено</th><th>Исправления</th></tr></thead>
                <tbody>{sheets.map(([name, s]) => (
                  <tr key={name}>
                    <td><b>{name}</b></td><td className="num">{fmtNum(s.read)}</td>
                    <td className="num">{fmtNum(s.loaded)}{s.rejected > 0 && <div><Badge tone="red">−{s.rejected}</Badge></div>}</td>
                    <td className="small">{Object.entries(s.fixes).map(([k, v]) => <div key={k}>{k}: <b>{fmtNum(v)}</b></div>)}</td>
                  </tr>))}
                </tbody>
              </table></div>
            </Card>
            <div className="stack" style={{ gap: 16 }}>
              {ev && (
                <Card title="Самопроверка сопоставления" subtitle={ev.description}>
                  <div className="stack" style={{ gap: 8 }}>
                    <div className="row between"><span>Проверено записей</span><b>{fmtNum(ev.evaluated)}</b></div>
                    <div className="row between"><span>Принято автоматически</span><b>{Math.round(ev.auto_accepted_share * 100)}%</b></div>
                    <div className="row between"><span>Точность автоматически принятых</span><b style={{ color: "var(--green)" }}>{(ev.auto_accepted_precision * 100).toFixed(1)}%</b></div>
                    <div className="row between"><span>Лучший кандидат верен (все записи)</span><b>{Math.round(ev.top1_accuracy * 100)}%</b></div>
                    <div className="small muted">Запись, в которой система не уверена, не привязывается к корове молча: она уходит специалисту в «Сверку записей».</div>
                  </div>
                </Card>
              )}
              <Card title="Замечания по важности">
                <div className="row wrap">
                  {Object.entries(st.issues).map(([k, v]) => <Badge key={k} tone={SEVERITY[k]?.tone}>{SEVERITY[k]?.label}: {v}</Badge>)}
                </div>
                <div className="small muted" style={{ marginTop: 10 }}>Каждая проблемная строка исходного файла сохранена вместе с номером листа и строки, чтобы её можно было найти и исправить у источника.</div>
              </Card>
            </div>
          </div>
        </>
      )}
      <Card title={`Журнал замечаний (${fmtNum(data.total)})`} pad={false}
        actions={<>
          <select value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value, page: 1 })} aria-label="Важность">
            <option value="">Любая важность</option><option value="error">Ошибки</option><option value="warning">Предупреждения</option><option value="info">Сведения</option>
          </select>
          <select value={f.code} onChange={(e) => setF({ ...f, code: e.target.value, page: 1 })} aria-label="Тип">
            <option value="">Все типы</option>{codes.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </>}>
        <div className="table-wrap"><table className="t">
          <thead><tr><th>Важность</th><th>Таблица / строка</th><th>Замечание</th><th>Животное</th><th></th></tr></thead>
          <tbody>{data.items.map((i) => (
            <tr key={i.id}>
              <td><Badge tone={SEVERITY[i.severity]?.tone}>{SEVERITY[i.severity]?.label}</Badge></td>
              <td className="small nowrap">{i.sheet}{i.row ? `, стр. ${i.row}` : ""}</td>
              <td>{i.message}<div className="small faint mono">{i.code}</div></td>
              <td>{i.animal ? <Link to={`/animals/${i.animal.id}`}>инв. № {i.animal.inv_no}</Link> : "—"}</td>
              <td>{admin("resolve_quality") && <button className="btn sm" onClick={() => setStatus(i.id, "resolved")}>Исправлено</button>}</td>
            </tr>))}
          </tbody>
        </table></div>
        <div className="row between" style={{ padding: 12 }}>
          <span className="small muted">Страница {f.page}</span>
          <div className="row">
            <button className="btn sm" disabled={f.page <= 1} onClick={() => setF({ ...f, page: f.page - 1 })}>←</button>
            <button className="btn sm" disabled={f.page * 40 >= data.total} onClick={() => setF({ ...f, page: f.page + 1 })}>→</button>
          </div>
        </div>
      </Card>
    </>
  );
}
