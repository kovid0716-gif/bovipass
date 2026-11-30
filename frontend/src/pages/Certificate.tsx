import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import QRCode from "qrcode";
import { api, type Passport } from "../api";
import { ErrorBox, Spinner, useLoad } from "../components/ui";
import { fmtAge, fmtDate } from "../format";

interface Cert {
  issued: string; ref_date: string; animal: Passport["animal"]; origin: Passport["origin"];
  health_status: NonNullable<Passport["health_status"]>; vaccinations_last_year: NonNullable<Passport["procedures"]>;
  tests_last_year: NonNullable<Passport["procedures"]>; treatments_last_year: NonNullable<Passport["treatments"]>;
  withdrawal: Passport["withdrawal"]; completeness: Passport["completeness"]; verify: { inj: string; issued: string; sig: string } | null; issued_by: string;
}

export default function Certificate() {
  const { id } = useParams();
  const { data: c, error, loading } = useLoad(() => api.get<Cert>(`/api/animals/${id}/certificate`), [id]);
  const [qr, setQr] = useState("");
  const verifyUrl = c?.verify ? `${window.location.origin}/verify?inj=${c.verify.inj}&issued=${c.verify.issued}&sig=${c.verify.sig}` : "";
  useEffect(() => {
    if (verifyUrl) QRCode.toDataURL(verifyUrl, { margin: 1, width: 132 }).then(setQr);
  }, [verifyUrl]);
  if (loading) return <Spinner />;
  if (error || !c) return <ErrorBox error={error} />;
  const a = c.animal;
  const positive = c.health_status.filter((h) => h.result === "positive");
  return (
    <>
      <div className="row between no-print" style={{ marginBottom: 14 }}>
        <Link to={`/animals/${a.id}`} className="btn ghost sm">← К паспорту</Link>
        <button className="btn primary" onClick={() => window.print()}>Печать / сохранить в PDF</button>
      </div>
      <div className="doc">
        <div className="row between" style={{ alignItems: "flex-start" }}>
          <div>
            <div className="passport-kicker">Выписка из цифрового паспорта КРС</div>
            <h1 style={{ margin: "6px 0 4px" }}>{a.name || "Без клички"}, инв. № {a.inv_no}</h1>
            <div className="mono">ИНЖ {a.inj ?? "не присвоен"}</div>
            <div className="small muted" style={{ marginTop: 6 }}>Сформирована {fmtDate(c.issued)} по данным на {fmtDate(c.ref_date)} · {c.issued_by}</div>
          </div>
          {qr && <div style={{ textAlign: "center" }}><img src={qr} alt="QR-код для проверки выписки" width={132} height={132} /><div className="small faint">проверка подлинности</div></div>}
        </div>

        <h3 style={{ marginTop: 18 }}>1. Идентификация и происхождение</h3>
        <table><tbody>
          <tr><th>Порода</th><td>{a.breed ?? "—"}</td><th>Пол</th><td>{a.sex_label}</td></tr>
          <tr><th>Дата рождения</th><td>{fmtDate(a.birth_date)} ({fmtAge(a.age_days)})</td><th>Происхождение</th><td>{a.origin ?? "—"}</td></tr>
          <tr><th>Мать</th><td>{c.origin?.dam ? `инв. № ${c.origin.dam.inv_no}, ИНЖ ${c.origin.dam.inj ?? "—"}` : "—"}</td>
            <th>Отец</th><td>{c.origin?.sire ? `${c.origin.sire.name}, ${c.origin.sire.code}` : c.origin?.sire_raw ?? "—"}</td></tr>
          <tr><th>№ в стране происхождения</th><td>{a.origin_country_no ?? "—"}</td><th>Статус</th><td>{a.status_label}{a.group ? `, ${a.group}` : ""}</td></tr>
        </tbody></table>

        <h3>2. Диагностические исследования за 12 месяцев</h3>
        {positive.length > 0 && <div className="alert red" style={{ margin: "6px 0" }}>Есть положительный результат: {positive.map((p) => `${p.title} (${fmtDate(p.date)})`).join(", ")}</div>}
        <table><thead><tr><th>Дата</th><th>Исследование</th><th>Метод</th><th>Результат</th></tr></thead>
          <tbody>{c.tests_last_year.length ? c.tests_last_year.map((t, i) => (
            <tr key={i}><td>{fmtDate(t.date)}</td><td>{t.title}</td><td>{t.drug}</td><td><b>{t.result === "positive" ? "положительно" : "отрицательно"}</b></td></tr>
          )) : <tr><td colSpan={4}>Нет исследований за период</td></tr>}</tbody></table>

        <h3>3. Вакцинации за 12 месяцев</h3>
        <table><thead><tr><th>Дата</th><th>Вакцинация</th><th>Препарат</th><th>Серия</th></tr></thead>
          <tbody>{c.vaccinations_last_year.length ? c.vaccinations_last_year.map((t, i) => (
            <tr key={i}><td>{fmtDate(t.date)}</td><td>{t.title}</td><td>{t.drug}</td><td>{t.batch}</td></tr>
          )) : <tr><td colSpan={4}>Нет вакцинаций за период</td></tr>}</tbody></table>

        <h3>4. Лечение за 12 месяцев</h3>
        <table><thead><tr><th>Дата</th><th>Диагноз</th><th>Препарат</th><th>Ожидание по молоку до</th></tr></thead>
          <tbody>{c.treatments_last_year.length ? c.treatments_last_year.map((t, i) => (
            <tr key={i}><td>{fmtDate(t.date)}</td><td>{t.diagnosis}</td><td>{t.drug}</td><td>{fmtDate(t.withdrawal_until)}</td></tr>
          )) : <tr><td colSpan={4}>Не болела</td></tr>}</tbody></table>
        {c.withdrawal.length > 0 && <div className="alert red">На дату выписки действует ожидание по молоку до {fmtDate(c.withdrawal[0].until)}.</div>}

        <div className="small muted" style={{ marginTop: 18, borderTop: "1px solid var(--line)", paddingTop: 10 }}>
          Полнота истории в паспорте: {c.completeness.score}/100{c.completeness.complete ? "" : ` (есть пробелы: ${c.completeness.gaps.filter((g) => g.severity !== "minor").map((g) => g.text).join("; ")})`}.
          Выписка носит информационный характер и не заменяет ветеринарные сопроводительные документы установленной формы.
        </div>
      </div>
    </>
  );
}
