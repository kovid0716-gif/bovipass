// Форматирование значений для интерфейса.

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

export function fmtNum(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined) return "—";
  return v.toLocaleString("ru-RU", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtAge(days: number | null | undefined): string {
  if (days === null || days === undefined) return "—";
  if (days < 60) return `${days} дн.`;
  const months = Math.floor(days / 30.44);
  if (months < 24) return `${months} мес.`;
  const y = Math.floor(months / 12);
  const m = months % 12;
  return m ? `${y} г. ${m} мес.` : `${y} ${y < 5 ? "г." : "л."}`;
}

export function animalTitle(a: { name?: string | null; inv_no?: number | null }): string {
  return a.name ? `${a.name} · инв. № ${a.inv_no ?? "—"}` : `Инв. № ${a.inv_no ?? "—"}`;
}

export const SEVERITY: Record<string, { label: string; tone: string }> = {
  critical: { label: "критично", tone: "red" },
  major: { label: "важно", tone: "amber" },
  minor: { label: "мелочь", tone: "" },
  error: { label: "ошибка", tone: "red" },
  warning: { label: "предупреждение", tone: "amber" },
  info: { label: "сведения", tone: "blue" },
};

export const STATE_TONE: Record<string, string> = {
  milking_pregnant: "green",
  heifer_pregnant: "green",
  dry: "violet",
  dry_open: "amber",
  milking_inseminated: "blue",
  heifer_inseminated: "blue",
  milking_open: "amber",
  heifer_open: "",
  calf: "",
  bull_calf: "",
  out: "",
};

export const ROLE_LABEL: Record<string, string> = {
  zootech: "Зоотехник",
  vet: "Ветврач",
  operator: "Оператор",
  manager: "Руководитель",
};

export function scoreColor(score: number): string {
  if (score >= 90) return "var(--green)";
  if (score >= 70) return "var(--amber)";
  return "var(--red)";
}

/** Строка в стиле машиночитаемой зоны паспорта. */
export function mrz(inj: string | null, inv: number | null, birth: string | null | undefined, sex: string | undefined): string {
  const pad = (s: string, n: number) => (s + "<".repeat(n)).slice(0, n);
  const b = birth ? birth.replace(/-/g, "").slice(2) : "<<<<<<";
  return `KZ<${pad(inj ?? "", 12)}<${pad(String(inv ?? ""), 6)}<${b}<${sex ?? "<"}<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<<`;
}
