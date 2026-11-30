import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, type AnimalShort, type Role } from "../api";
import { useAuth } from "../auth";
import { fmtDate } from "../format";
import { IcHerd, IcList, IcLog, IcMerge, IcQuality, IcSearch, IcShield, IcTasks, IcUpload } from "./icons";
import { EarTag } from "./ui";

function Search() {
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<(AnimalShort & { status_label: string })[]>([]);
  const [open, setOpen] = useState(false);
  const [sel, setSel] = useState(0);
  const ref = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (q.trim().length < 2) {
      setItems([]);
      return;
    }
    const t = setTimeout(() => {
      api.get<(AnimalShort & { status_label: string })[]>("/api/animals/lookup", { q: q.trim() }).then((r) => {
        setItems(r);
        setSel(0);
        setOpen(true);
      }).catch(() => setItems([]));
    }, 180);
    return () => clearTimeout(t);
  }, [q]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const tag = document.activeElement?.tagName;
      if (e.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        e.preventDefault();
        ref.current?.focus();
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const go = (id: number) => {
    setOpen(false);
    setQ("");
    nav(`/animals/${id}`);
  };

  return (
    <div className="search">
      <span className="ico"><IcSearch size={17} /></span>
      <input
        ref={ref}
        value={q}
        placeholder="Найти по инв. №, ИНЖ или кличке  ( / )"
        aria-label="Поиск животного"
        onChange={(e) => setQ(e.target.value)}
        onFocus={() => items.length && setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setSel((s) => Math.min(s + 1, items.length - 1));
          if (e.key === "ArrowUp") setSel((s) => Math.max(s - 1, 0));
          if (e.key === "Enter" && items[sel]) go(items[sel].id);
          if (e.key === "Escape") setOpen(false);
        }}
      />
      {open && q.length >= 2 && (
        <div className="drop">
          {items.length === 0 && <div className="empty small">Ничего не найдено</div>}
          {items.map((a, i) => (
            <button key={a.id} className={i === sel ? "on" : ""} onMouseDown={() => go(a.id)}>
              <b style={{ width: 52 }}>{a.inv_no}</b>
              <span className="grow">{a.name || <span className="faint">без клички</span>}</span>
              <EarTag inj={a.inj} />
              <span className="badge">{a.group || a.status_label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// Переключатель ролей демо-стенда (вместо входа по логину и паролю — так жюри удобнее).
const ROLES: { role: Role; label: string }[] = [
  { role: "manager", label: "Руководитель" },
  { role: "zootech", label: "Зоотехник" },
  { role: "vet", label: "Ветврач" },
  { role: "operator", label: "Оператор" },
];
// Разделы, которых нет у оператора: при переключении на него уводим на главную
const OPERATOR_HIDDEN = ["/genetics", "/reviews", "/quality", "/audit", "/import"];

function RoleSwitcher() {
  const { meta, switchRole } = useAuth();
  const nav = useNavigate();
  const loc = useLocation();
  const [busy, setBusy] = useState(false);
  const change = async (role: Role) => {
    if (role === meta?.user.role) return;
    setBusy(true);
    await switchRole(role).finally(() => setBusy(false));
    const hidden = role === "operator" ? OPERATOR_HIDDEN : role === "manager" ? [] : ["/import"];
    if (hidden.some((p) => loc.pathname.startsWith(p))) nav("/");
  };
  return (
    <div className="role-switch" role="radiogroup" aria-label="Роль пользователя">
      <span className="small muted">Смотреть как:</span>
      {ROLES.map((r) => (
        <button key={r.role} role="radio" aria-checked={meta?.user.role === r.role} disabled={busy}
          className={meta?.user.role === r.role ? "on" : ""} onClick={() => change(r.role)}>
          {r.label}
        </button>
      ))}
    </div>
  );
}

export default function Layout() {
  const { meta, logout, admin, demo } = useAuth();
  const [pending, setPending] = useState(0);
  useEffect(() => {
    api.get<{ counts: Record<string, number> }>("/api/reviews", { status: "pending" })
      .then((r) => setPending(r.counts.pending ?? 0)).catch(() => undefined);
  }, [meta?.user.role]);
  if (!meta) return null;
  const role = meta.user.role;
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <svg width="36" height="36" viewBox="0 0 32 32" aria-hidden><rect width="32" height="32" rx="9" fill="#f2b705" /><path d="M8 11c0-2 1-4 3-4l1 3h8l1-3c2 0 3 2 3 4l-2 2v6c0 3-2 6-6 6s-6-3-6-6v-6z" fill="#13294b" /><circle cx="13" cy="17" r="1.4" fill="#f2b705" /><circle cx="19" cy="17" r="1.4" fill="#f2b705" /></svg>
          <div><b>BoviPass</b><small>цифровой паспорт КРС</small></div>
        </div>
        <nav className="nav" aria-label="Разделы">
          <div className="nav-caption">Стадо</div>
          <NavLink to="/" end><IcHerd />Картина по стаду</NavLink>
          <NavLink to="/animals"><IcList />Животные</NavLink>
          <NavLink to="/tasks"><IcTasks />Работы на сегодня</NavLink>
          {role !== "operator" && <NavLink to="/genetics" className="shield"><IcShield />Генетический щит</NavLink>}
          {role !== "operator" && (
            <>
              <div className="nav-caption">Порядок в данных</div>
              <NavLink to="/reviews"><IcMerge />Сверка записей{pending > 0 && <span className="count">{pending}</span>}</NavLink>
              <NavLink to="/quality"><IcQuality />Перенос и качество</NavLink>
              <NavLink to="/audit"><IcLog />Журнал изменений</NavLink>
            </>
          )}
          {admin("import") && <NavLink to="/import"><IcUpload />Загрузка данных</NavLink>}
        </nav>
        <div className="who">
          <b>{meta.user.full_name}</b>
          <span style={{ color: "#8ea3c2" }}>{meta.user.role_label}</span>
          <div style={{ marginTop: 10 }}>
            {!demo && <button className="btn sm" onClick={logout}>Выйти</button>}
          </div>
        </div>
      </aside>
      <div className="main">
        {meta.demo_ref_date && (
          <div className="demo-banner">
            <b>Демо-режим.</b> Данные заказчика заканчиваются {fmtDate(meta.ref_date)}, поэтому сроки и календарь работ считаются на эту дату.
          </div>
        )}
        <header className="topbar">
          <Search />
          <div className="grow" />
          {demo ? <RoleSwitcher /> : <span className="role-chip"><i>{meta.user.role_label[0]}</i>{meta.user.role_label}</span>}
        </header>
        {/* key: при смене роли страница загружается заново с правами новой роли */}
        <main className="content" key={meta.user.role}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
