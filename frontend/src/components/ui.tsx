import { useEffect, useState, type ReactNode } from "react";
import { scoreColor } from "../format";

export function Spinner() {
  return (
    <div className="center">
      <div className="spinner" aria-label="Загрузка" />
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  return <div className="alert red">{error instanceof Error ? error.message : String(error)}</div>;
}

/** ИНЖ в виде ушной бирки — главный идентификатор животного. */
export function EarTag({ inj, size }: { inj: string | null | undefined; size?: "lg" }) {
  if (!inj) return <span className={`eartag none ${size ?? ""}`} title="ИНЖ не указан">нет ИНЖ</span>;
  return <span className={`eartag ${size ?? ""}`} title="ИНЖ — номер ушной бирки">{inj}</span>;
}

export function Badge({ tone = "", children, title }: { tone?: string; children: ReactNode; title?: string }) {
  return (
    <span className={`badge ${tone}`} title={title}>
      {children}
    </span>
  );
}

export function Card({ title, subtitle, actions, children, pad = true }: {
  title?: ReactNode; subtitle?: ReactNode; actions?: ReactNode; children: ReactNode; pad?: boolean;
}) {
  return (
    <section className="card">
      {(title || actions) && (
        <div className="card-head">
          <div>
            {title && <h2>{title}</h2>}
            {subtitle && <p>{subtitle}</p>}
          </div>
          {actions && <div className="row">{actions}</div>}
        </div>
      )}
      <div className={pad ? "card-pad" : ""}>{children}</div>
    </section>
  );
}

export function Stat({ value, label, color, onClick }: { value: ReactNode; label: string; color: string; onClick?: () => void }) {
  return (
    <div className={`card stat ${onClick ? "link" : ""}`} onClick={onClick} role={onClick ? "button" : undefined}>
      <div className="accent" style={{ background: color }} />
      <div className="v">{value}</div>
      <div className="l">{label}</div>
    </div>
  );
}

export function Meter({ value }: { value: number }) {
  return (
    <div className="row" style={{ gap: 8 }}>
      <div className="meter grow">
        <i style={{ width: `${value}%`, background: scoreColor(value) }} />
      </div>
      <span className="small mono" style={{ width: 28, textAlign: "right" }}>{value}</span>
    </div>
  );
}

export function Ring({ value, size = 76 }: { value: number; size?: number }) {
  const r = size / 2 - 6;
  const c = 2 * Math.PI * r;
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`Полнота истории ${value} из 100`}>
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--line-2)" strokeWidth="7" />
      <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={scoreColor(value)} strokeWidth="7" strokeLinecap="round"
        strokeDasharray={`${(c * value) / 100} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="52%" textAnchor="middle" dominantBaseline="middle" fontSize="20" fontWeight="780" fill="var(--ink)">{value}</text>
    </svg>
  );
}

export function Modal({ title, onClose, children, wide }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-modal="true" aria-label={title} style={wide ? { width: "min(900px,100%)" } : undefined}>
        <div className="card-head">
          <h2>{title}</h2>
          <button className="btn ghost sm" onClick={onClose} aria-label="Закрыть">✕</button>
        </div>
        <div className="card-pad">{children}</div>
      </div>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: {
  tabs: { key: T; label: string; count?: number; tone?: string }[]; value: T; onChange: (k: T) => void;
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.key} role="tab" aria-selected={value === t.key} className={value === t.key ? "on" : ""} onClick={() => onChange(t.key)}>
          {t.label}
          {t.count !== undefined && t.count > 0 && <span className={`badge ${t.tone ?? ""}`}>{t.count}</span>}
        </button>
      ))}
    </div>
  );
}

/** Загрузка данных с повторным запросом при изменении зависимостей. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[]): { data: T | null; error: unknown; loading: boolean; reload: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [loading, setLoading] = useState(true);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setLoading(true);
    fn()
      .then((d) => alive && (setData(d), setError(null)))
      .catch((e) => alive && setError(e))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return { data, error, loading, reload: () => setTick((t) => t + 1) };
}

export function CowIcon({ size = 64 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden>
      <path d="M14 22c-4-1-7-4-7-8 4 0 8 2 10 5zM50 22c4-1 7-4 7-8-4 0-8 2-10 5z" fill="#dde6f1" />
      <path d="M18 18h28c3 0 5 3 5 6v14c0 9-8 18-19 18s-19-9-19-18V24c0-3 2-6 5-6z" fill="#fff" />
      <path d="M36 18h10c3 0 5 3 5 6v12c-6 0-11-6-15-18z" fill="#10233f" />
      <circle cx="25" cy="30" r="2.6" fill="#10233f" />
      <circle cx="39" cy="30" r="2.6" fill="#fff" />
      <ellipse cx="32" cy="45" rx="11" ry="7" fill="#bfe3f6" />
      <circle cx="28" cy="45" r="1.8" fill="#10233f" />
      <circle cx="36" cy="45" r="1.8" fill="#10233f" />
      <rect x="49" y="25" width="8" height="10" rx="2" fill="#f5b700" />
    </svg>
  );
}
