import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import { CowIcon, Spinner, useLoad } from "../components/ui";
import { fmtDate } from "../format";

interface V { valid: boolean; issued: string; inj: string; breed: string | null; birth_date: string | null; sex: string; status: string; origin: string | null }

export default function Verify() {
  const [p] = useSearchParams();
  const { data, error, loading } = useLoad(
    () => api.get<V>("/api/public/verify", { inj: p.get("inj"), issued: p.get("issued"), sig: p.get("sig") }), [p.toString()]);
  return (
    <div className="center" style={{ minHeight: "100vh" }}>
      <div className="card card-pad stack" style={{ width: "min(460px, 100%)" }}>
        <div className="row"><CowIcon size={40} /><div><b>BoviPass</b><div className="small muted">проверка выписки из паспорта КРС</div></div></div>
        {loading ? <Spinner /> : error || !data ? (
          <div className="alert red">Выписка не найдена или подпись неверна. Документ мог быть изменён.</div>
        ) : (
          <>
            <div className="alert green"><b>Выписка подлинная.</b> Выдана {fmtDate(data.issued)}.</div>
            <table className="t"><tbody>
              <tr><td className="muted">ИНЖ</td><td className="mono"><b>{data.inj}</b></td></tr>
              <tr><td className="muted">Порода</td><td>{data.breed ?? "—"}</td></tr>
              <tr><td className="muted">Дата рождения</td><td>{fmtDate(data.birth_date)}</td></tr>
              <tr><td className="muted">Происхождение</td><td>{data.origin ?? "—"}</td></tr>
            </tbody></table>
            <div className="small muted">Подробные сведения о здоровье приведены в самой выписке. Эта страница подтверждает, что выписку сформировала система комплекса и что ИНЖ в ней не изменён.</div>
          </>
        )}
      </div>
    </div>
  );
}
