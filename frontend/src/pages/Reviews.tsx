// Сверка записей ветжурнала.
// Откуда цифры: GET /api/reviews → таблица match_reviews (создаётся в etl/loader.py при загрузке).
//  • Вероятность кандидата — softmax по сумме баллов его свидетельств (etl/matching.py, EvidenceMatcher):
//    перевод в госпиталь в тот же день +3; отёл в характерный для диагноза срок +2,5; лактация +1 и т.д.
//    В знаменатель входит гипотеза «ни один не подходит» (балл 1,0).
//  • Автопринятие: вероятность ≥ 80 % и сумма баллов ≥ 2; остальное ждёт решения специалиста.
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { Badge, ErrorBox, Spinner, Tabs, useLoad } from "../components/ui";
import { fmtDate } from "../format";

interface Cand { animal_id: number; score: number; probability: number; reasons: string[]; inv_no: number; inj: string | null; name: string; group: string | null; status_label: string }
interface Review {
  id: number; status: string; raw_ref: string; sheet: string; row: number; confidence: number; suggested_animal_id: number | null;
  record: { date: string; diagnosis: string; drug: string; vet: string; animal_id: number | null } | null; candidates: Cand[];
}

export default function Reviews() {
  const [status, setStatus] = useState("pending");
  const { data, error, loading, reload } = useLoad(
    () => api.get<{ counts: Record<string, number>; items: Review[]; can_resolve: boolean }>("/api/reviews", { status }), [status]);
  const [busy, setBusy] = useState<number | null>(null);
  const [err, setErr] = useState("");

  const resolve = async (id: number, animal_id: number | null) => {
    setBusy(id);
    setErr("");
    try {
      await api.post(`/api/reviews/${id}`, { animal_id });
      reload();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Сверка записей ветжурнала</h1>
          <p>В бумажном ветжурнале часть коров записана только кличкой, а одна кличка встречается у нескольких коров (до 24 раз). Система подбирает кандидатов по данным других служб и объясняет выбор. Окончательное решение принимает специалист.</p>
        </div>
      </div>
      <Tabs value={status} onChange={setStatus} tabs={[
        { key: "pending", label: "Ждут решения", count: data?.counts.pending, tone: "violet" },
        { key: "auto", label: "Приняты автоматически", count: data?.counts.auto },
        { key: "confirmed", label: "Подтверждены", count: data?.counts.confirmed },
        { key: "rejected", label: "Отклонены", count: data?.counts.rejected },
      ]} />
      {status === "auto" && <div className="alert blue" style={{ marginBottom: 12 }}>Автоматически принимаются записи, где вероятность ≥ 80 % и есть подтверждающие свидетельства. Насколько это надёжно, система проверяет сама на записях с известным номером: результаты на странице <Link to="/quality">«Перенос и качество»</Link>.</div>}
      {err && <div className="alert red" style={{ marginBottom: 12 }}>{err}</div>}
      {loading && !data ? <Spinner /> : error ? <ErrorBox error={error} /> : (
        <div className="stack" style={{ gap: 14 }}>
          {data!.items.length === 0 && <div className="card empty">Здесь пусто</div>}
          {data!.items.map((r) => (
            <section key={r.id} className="card">
              <div className="card-head">
                <div>
                  <h2>«{r.raw_ref}» · {r.record?.diagnosis} · {fmtDate(r.record?.date)}</h2>
                  <p>{r.record?.drug} · ветврач {r.record?.vet} · {r.sheet}, строка {r.row}</p>
                </div>
                <Badge tone={r.confidence >= 0.8 ? "green" : r.confidence >= 0.5 ? "amber" : "red"}>уверенность {Math.round(r.confidence * 100)}%</Badge>
              </div>
              <div className="card-pad">
                <div className="grid g3">
                  {r.candidates.map((c) => {
                    const chosen = r.record?.animal_id === c.animal_id;
                    return (
                      <div key={c.animal_id} className={`cand ${c.animal_id === r.suggested_animal_id ? "best" : ""}`}>
                        <div className="row between">
                          <Link to={`/animals/${c.animal_id}`}><b>{c.name}, инв. № {c.inv_no}</b></Link>
                          <Badge tone="blue">{Math.round(c.probability * 100)}%</Badge>
                        </div>
                        <div className="small muted mono">{c.inj ?? "нет ИНЖ"} · {c.group ?? c.status_label}</div>
                        <ul>{c.reasons.length ? c.reasons.map((x, i) => <li key={i}>{x}</li>) : <li>нет дополнительных свидетельств</li>}</ul>
                        {data!.can_resolve && (status === "pending" || status === "auto") && (
                          <button className={`btn sm ${chosen ? "primary" : ""}`} disabled={busy === r.id} onClick={() => resolve(r.id, c.animal_id)}>
                            {chosen ? "✓ Подтвердить" : "Это она"}
                          </button>
                        )}
                        {chosen && status !== "pending" && status !== "auto" && <Badge tone="green">выбрана</Badge>}
                      </div>
                    );
                  })}
                </div>
                {data!.can_resolve && (status === "pending" || status === "auto") && (
                  <button className="btn sm danger" style={{ marginTop: 12 }} disabled={busy === r.id} onClick={() => resolve(r.id, null)}>Ни одна не подходит</button>
                )}
              </div>
            </section>
          ))}
        </div>
      )}
    </>
  );
}
