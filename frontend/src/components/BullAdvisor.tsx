import { Link } from "react-router-dom";
import { api } from "../api";
import type { BullStat } from "../pages/Genetics";
import { IcShield } from "./icons";
import { Badge, ErrorBox, Spinner, useLoad } from "./ui";

export interface AdviceRow extends BullStat {
  inbreeding: number;
  level: "ok" | "warn" | "block";
  score: number;
  reasons: string[];
}
export interface Advice { cow_id: number; bulls: AdviceRow[]; thresholds: { warn: number; block: number } }

const LEVEL = {
  ok: { tone: "green", label: "можно" },
  warn: { tone: "amber", label: "родство" },
  block: { tone: "red", label: "близкое родство" },
} as const;

export function useAdvice(animalId: number) {
  return useLoad(() => api.get<Advice>(`/api/animals/${animalId}/bull-advice`), [animalId]);
}

/** Рейтинг быков для коровы. В режиме выбора (onSelect) используется в форме осеменения. */
export default function BullAdvisor({ animalId, selected, onSelect, compact }: {
  animalId: number; selected?: number | null; onSelect?: (b: AdviceRow) => void; compact?: boolean;
}) {
  const { data, error, loading } = useAdvice(animalId);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const blocked = data.bulls.filter((b) => b.level !== "ok");
  const shown = compact ? data.bulls.slice(0, 4).concat(data.bulls.slice(4).filter((b) => b.level !== "ok" || b.id === selected)) : data.bulls;

  return (
    <div className="stack" style={{ gap: 10 }}>
      {!compact && (
        <div className="alert blue">
          <IcShield size={18} />
          <div>
            Быки отсортированы так: сначала без родства с этой коровой, затем по фактической оплодотворяемости на комплексе
            и удою дочерей. {blocked.length > 0
              ? <>Для этой коровы {blocked.length === 1 ? "один бык опасен" : `${blocked.length} быка опасны`}: телёнок родится инбредным.</>
              : "Родственных быков для этой коровы нет."}{" "}
            <Link to="/genetics">Подробнее о Генетическом щите</Link>
          </div>
        </div>
      )}
      {shown.map((b, i) => {
        const lv = LEVEL[b.level];
        const Tag = onSelect ? "button" : "div";
        return (
          <Tag key={b.id} type={onSelect ? "button" : undefined}
            className={`bull-row ${b.level !== "ok" ? b.level : ""} ${selected === b.id ? "on" : ""}`}
            onClick={onSelect ? () => onSelect(b) : undefined}
            style={onSelect ? undefined : { cursor: "default" }}>
            <div>
              <div className="row" style={{ gap: 8 }}>
                {b.level === "ok" && i < 3 && !b.beef && <Badge tone="blue">{i + 1}-й выбор</Badge>}
                <b>{b.name}</b><span className="small faint">{b.code}</span>
                {b.beef && <Badge tone="amber">мясная порода</Badge>}
              </div>
              {b.reasons.length > 0 && <ul>{b.reasons.slice(0, compact ? 2 : 4).map((r, j) => <li key={j}>{r}</li>)}</ul>}
            </div>
            <div style={{ textAlign: "right" }}>
              <Badge tone={lv.tone}>{lv.label}</Badge>
              {b.inbreeding > 0 && <div className="small" style={{ marginTop: 4, color: "var(--stamp)", fontWeight: 600 }}>инбридинг {(b.inbreeding * 100).toFixed(1)}%</div>}
            </div>
          </Tag>
        );
      })}
    </div>
  );
}
