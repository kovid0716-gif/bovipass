import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import { Card } from "../components/ui";

export default function NewAnimal() {
  const nav = useNavigate();
  const { meta } = useAuth();
  const [v, setV] = useState<Record<string, string>>({ sex: "F", origin: "покупка, Казахстан", group: "Карантин", breed: "Голштинская" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value });

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const body: Record<string, unknown> = { ...v, inv_no: Number(v.inv_no) };
      for (const k of Object.keys(body)) if (body[k] === "") delete body[k];
      const r = await api.post<{ id: number }>("/api/animals", body);
      nav(`/animals/${r.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <div className="page-head"><div><h1>Поступление животного</h1><p>Покупка или перевод с другой площадки. Паспорт создаётся сразу.</p></div></div>
      <Card>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <div className="grid g3">
            <label className="field">ИНЖ (ушная бирка)<input required placeholder="KZT#########" value={v.inj ?? ""} onChange={set("inj")} /></label>
            <label className="field">Инвентарный №<input required type="number" min={1} value={v.inv_no ?? ""} onChange={set("inv_no")} /></label>
            <label className="field">Кличка<input value={v.name ?? ""} onChange={set("name")} /></label>
            <label className="field">Пол<select value={v.sex} onChange={set("sex")}><option value="F">тёлка / корова</option><option value="M">бычок</option></select></label>
            <label className="field">Порода<input list="breeds" value={v.breed ?? ""} onChange={set("breed")} /></label>
            <datalist id="breeds"><option value="Голштинская" /><option value="Чёрно-пёстрая" /><option value="Помесь ангус × голштин" /></datalist>
            <label className="field">Дата рождения<input required type="date" value={v.birth_date ?? ""} onChange={set("birth_date")} /></label>
            <label className="field">Происхождение<input value={v.origin ?? ""} onChange={set("origin")} /></label>
            <label className="field">№ в стране происхождения<input value={v.origin_country_no ?? ""} onChange={set("origin_country_no")} /></label>
            <label className="field">Дата поступления<input type="date" value={v.arrival_date ?? ""} onChange={set("arrival_date")} /></label>
            <label className="field">Группа<select value={v.group} onChange={set("group")}>{meta?.groups.map((g) => <option key={g.name}>{g.name}</option>)}</select></label>
          </div>
          {error && <div className="alert red">{error}</div>}
          <div className="row"><button className="btn primary" disabled={busy}>Создать паспорт</button><button type="button" className="btn" onClick={() => nav(-1)}>Отмена</button></div>
        </form>
      </Card>
    </>
  );
}
