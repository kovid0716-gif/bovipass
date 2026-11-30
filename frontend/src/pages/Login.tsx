import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { CowIcon } from "../components/ui";

interface Demo { login: string; name: string; role: string; role_label: string; password: string }

const ROLE_HINT: Record<string, string> = {
  zootech: "осеменения, отёлы, перемещения, выбытие",
  vet: "лечение, вакцинации, УЗИ, сверка ветжурнала",
  operator: "контрольные дойки, отёлы, лист «молоко не сдавать»",
  manager: "картина по стаду, перенос данных, контроль",
};

export default function Login() {
  const { login } = useAuth();
  const [form, setForm] = useState({ login: "", password: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState<Demo[]>([]);

  useEffect(() => {
    api.get<Demo[]>("/api/demo-accounts").then(setDemo).catch(() => undefined);
  }, []);

  const submit = async (l = form.login, p = form.password) => {
    setBusy(true);
    setError("");
    try {
      await login(l, p);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Ошибка входа");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login">
      <div className="login-art">
        <svg className="hero-tag" viewBox="0 0 300 380" aria-hidden>
          <path d="M150 8c-28 0-46 18-46 40v28H58c-22 0-38 16-38 38v214c0 34 26 52 54 52h152c28 0 54-18 54-52V114c0-22-16-38-38-38h-46V48c0-22-18-40-46-40z" fill="#f2b705" />
          <path d="M20 330c0 30 26 46 54 46h152c28 0 54-16 54-46" fill="none" stroke="#c99600" strokeWidth="8" />
          <circle cx="150" cy="48" r="17" fill="#13294b" />
          <text x="150" y="168" textAnchor="middle" fontFamily="Golos Text Variable, sans-serif" fontSize="26" fontWeight="700" fill="#13294b">KZ</text>
          <text x="150" y="222" textAnchor="middle" fontFamily="Golos Text Variable, sans-serif" fontSize="40" fontWeight="800" fill="#13294b" letterSpacing="2">T146</text>
          <text x="150" y="272" textAnchor="middle" fontFamily="Golos Text Variable, sans-serif" fontSize="40" fontWeight="800" fill="#13294b" letterSpacing="2">509510</text>
          <text x="150" y="318" textAnchor="middle" fontFamily="Golos Text Variable, sans-serif" fontSize="18" fontWeight="600" fill="#13294b" opacity=".7">инв. № 1001</text>
        </svg>
        <div className="row" style={{ position: "relative" }}><CowIcon size={44} /><b style={{ fontSize: 19 }}>BoviPass</b></div>
        <div style={{ position: "relative" }}>
          <h1 style={{ margin: "0 0 18px" }}>У каждой коровы есть бирка. Теперь у неё есть и паспорт.</h1>
          <p>Реестр, осеменения, отёлы, удои, лечение, вакцинации, перемещения и выбытие из девяти таблиц служб комплекса собраны в одну историю: от рождения до сегодняшнего дня.</p>
        </div>
        <div className="small" style={{ color: "#7f95b5", position: "relative" }}>AI Industry Hackathon by SKO Hub, кейс BoviID</div>
      </div>
      <div className="login-form">
        <div className="stack" style={{ width: "min(420px, 100%)", gap: 18 }}>
          <div>
            <h1>Вход</h1>
            <p className="muted" style={{ margin: "4px 0 0" }}>Каждая роль видит и вносит данные в пределах своей работы.</p>
          </div>
          <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <label className="field">Логин
              <input autoComplete="username" value={form.login} onChange={(e) => setForm({ ...form, login: e.target.value })} required />
            </label>
            <label className="field">Пароль
              <input type="password" autoComplete="current-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
            </label>
            {error && <div className="alert red">{error}</div>}
            <button className="btn primary" disabled={busy}>{busy ? "Входим…" : "Войти"}</button>
          </form>
          {demo.length > 0 && (
            <div className="stack" style={{ gap: 8 }}>
              <div className="small muted">Демо-стенд для жюри: войти одной кнопкой (пароль <span className="mono">{demo[0].password}</span>)</div>
              <div className="role-cards">
                {demo.map((d) => (
                  <button key={d.login} className="role-card" disabled={busy} onClick={() => submit(d.login, d.password)}>
                    <b>{d.role_label}</b>
                    <span className="small muted">{ROLE_HINT[d.role]}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
