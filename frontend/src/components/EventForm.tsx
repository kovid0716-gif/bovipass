import { useState, type ReactNode } from "react";
import { api, type Passport } from "../api";
import { useAuth } from "../auth";
import { fmtDate } from "../format";
import BullAdvisor, { type AdviceRow } from "./BullAdvisor";
import { Modal } from "./ui";

export const EVENT_LABELS: Record<string, string> = {
  insemination: "Осеменение",
  preg_check: "Результат УЗИ",
  calving: "Отёл",
  milk_test: "Контрольная дойка",
  treatment: "Лечение",
  procedure: "Вакцинация / исследование",
  movement: "Перевод в группу",
  disposal: "Выбытие",
};

type Values = Record<string, string | boolean>;

function F({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      {label}
      {children}
      {hint && <span className="small faint" style={{ fontWeight: 400 }}>{hint}</span>}
    </label>
  );
}

export default function EventForm({ kind, passport, onClose, onSaved }: {
  kind: string; passport: Passport; onClose: () => void; onSaved: (summary: string) => void;
}) {
  const { meta } = useAuth();
  const today = meta?.demo_ref_date ? meta.ref_date : new Date().toISOString().slice(0, 10);
  const pendingIns = (passport.inseminations ?? []).filter((i) => !i.preg_result);
  const [v, setV] = useState<Values>({ date: today, check_date: today, insemination_id: String(pendingIns[0]?.id ?? "") });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [pickedBull, setPickedBull] = useState<AdviceRow | null>(null);
  const set = (k: string) => (e: { target: { value: string; type?: string; checked?: boolean } }) =>
    setV({ ...v, [k]: e.target.type === "checkbox" ? !!e.target.checked : e.target.value });
  const txt = (k: string, props: Record<string, unknown> = {}) => <input value={String(v[k] ?? "")} onChange={set(k)} {...props} />;
  const num = (k: string, props: Record<string, unknown> = {}) => <input type="number" value={String(v[k] ?? "")} onChange={set(k)} {...props} />;
  const chk = (k: string, label: string) => (
    <label className="check"><input type="checkbox" checked={!!v[k]} onChange={set(k)} />{label}</label>
  );

  const toBody = (): Record<string, unknown> => {
    const out: Record<string, unknown> = {};
    for (const [k, val] of Object.entries(v)) {
      if (val === "" || val === undefined) continue;
      out[k] = val;
    }
    for (const k of ["bull_id", "calf_inv", "insemination_id", "course_days", "milk_withdrawal_days"]) if (k in out) out[k] = Number(out[k]);
    for (const k of ["calf_weight", "milk_kg", "fat_pct", "protein_pct", "scc", "live_weight"]) if (k in out) out[k] = Number(out[k]);
    if (kind !== "preg_check") delete out.check_date;
    if (kind !== "preg_check") delete out.insemination_id;
    return out;
  };

  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await api.post<{ summary: string }>(`/api/animals/${passport.animal.id}/events/${kind}`, toBody());
      onSaved(r.summary);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const dateField = <F label="Дата">{txt("date", { type: "date", max: today, required: true })}</F>;
  let body: ReactNode = null;
  switch (kind) {
    case "insemination":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Как выявили готовность">
            <select value={String(v.heat_detection ?? "")} onChange={set("heat_detection")}>
              <option value="">—</option><option>наблюдение</option><option>синхронизация</option>
            </select>
          </F>
          <F label="Техник">{txt("technician", { placeholder: meta?.user.full_name })}</F>
          {chk("sexed_semen", "Сексированное семя")}
          <div style={{ gridColumn: "1 / -1" }} className="stack">
            <div className="row between"><b className="small">Бык: выберите из рекомендаций Генетического щита</b>
              {pickedBull && <span className="small muted">выбран: {pickedBull.name}</span>}</div>
            <BullAdvisor animalId={passport.animal.id} compact selected={pickedBull?.id ?? null}
              onSelect={(b) => { setPickedBull(b); setV({ ...v, bull_id: String(b.id), confirm_inbreeding: false }); }} />
            {pickedBull && pickedBull.level === "block" && (
              <div className="alert red">
                <div>
                  <b>{pickedBull.name} — близкий родственник этой коровы.</b> Телёнок родится с инбридингом {(pickedBull.inbreeding * 100).toFixed(1)}%.
                  <div style={{ marginTop: 6 }}>{chk("confirm_inbreeding", "Понимаю риск и подтверждаю осеменение этим быком")}</div>
                </div>
              </div>
            )}
          </div>
        </div>
      );
      break;
    case "preg_check":
      body = pendingIns.length === 0 ? <div className="alert blue">Нет осеменений без результата УЗИ.</div> : (
        <div className="grid g2">
          <F label="Осеменение">
            <select value={String(v.insemination_id)} onChange={set("insemination_id")}>
              {pendingIns.map((i) => <option key={i.id} value={i.id}>{fmtDate(i.date)} · {i.bull?.name ?? i.bull_raw ?? "бык не указан"}</option>)}
            </select>
          </F>
          <F label="Дата УЗИ">{txt("check_date", { type: "date", max: today })}</F>
          <F label="Результат">
            <select value={String(v.result ?? "")} onChange={set("result")}>
              <option value="">— выберите —</option><option value="pregnant">Стельная</option><option value="open">Яловая</option>
            </select>
          </F>
        </div>
      );
      break;
    case "calving":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Ход отёла">
            <select value={String(v.ease ?? "easy")} onChange={set("ease")}>
              <option value="easy">лёгкий</option><option value="assisted">с помощью</option><option value="difficult">тяжёлый</option>
            </select>
          </F>
          <F label="Пол телёнка">
            <select value={String(v.calf_sex ?? "")} onChange={set("calf_sex")}>
              <option value="">—</option><option value="F">тёлочка</option><option value="M">бычок</option>
            </select>
          </F>
          <F label="Вес телёнка, кг">{num("calf_weight", { min: 10, max: 80 })}</F>
          <F label="Инв. № телёнка" hint="Телёнок будет зарегистрирован автоматически: мать, дата рождения, группа «Профилакторий»">{num("calf_inv", { min: 1 })}</F>
          <F label="ИНЖ телёнка (если уже есть бирка)">{txt("calf_inj", { placeholder: "KZT#########" })}</F>
          <div className="stack" style={{ gap: 6 }}>
            {chk("twins", "Двойня")}{chk("calf_died", "Телёнок не выжил")}{chk("retained_placenta", "Задержание последа")}
          </div>
        </div>
      );
      break;
    case "milk_test":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Удой за сутки, кг">{num("milk_kg", { step: 0.1, min: 0, max: 90, required: true })}</F>
          <F label="Жир, %">{num("fat_pct", { step: 0.01 })}</F>
          <F label="Белок, %">{num("protein_pct", { step: 0.01 })}</F>
          <F label="Соматические клетки, тыс./мл">{num("scc")}</F>
        </div>
      );
      break;
    case "treatment":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Диагноз">{txt("diagnosis", { list: "diag", required: true })}</F>
          <datalist id="diag">
            {["Мастит клинический", "Эндометрит", "Задержание последа", "Кетоз", "Гипокальциемия", "Пододерматит", "Ламинит", "Язва подошвы", "Болезнь Мортелларо", "Хромота"].map((d) => <option key={d} value={d} />)}
          </datalist>
          <F label="Препарат">{txt("drug", { required: true })}</F>
          <F label="Доза">{txt("dose")}</F>
          <F label="Способ введения">{txt("route", { placeholder: "в/м, интрацистернально…" })}</F>
          <F label="Курс, дней">{num("course_days", { min: 1, max: 60, placeholder: "1" })}</F>
          <F label="Ожидание по молоку, дней" hint="Срок появится в листе «молоко не сдавать» у оператора доения">{num("milk_withdrawal_days", { min: 0, max: 60, placeholder: "0" })}</F>
        </div>
      );
      break;
    case "procedure":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Мероприятие">
            <select value={String(v.kind ?? "")} onChange={set("kind")}>
              <option value="">— выберите —</option>
              <option value="tb">Туберкулинизация</option><option value="brucellosis">Исследование на бруцеллёз</option>
              <option value="leukosis">Исследование на лейкоз</option><option value="fmd">Вакцинация против ящура</option>
              <option value="anthrax">Вакцинация против сибирской язвы</option><option value="resp">Вакцинация против ИРТ, ВД, ПГ-3</option>
            </select>
          </F>
          <F label="Препарат / метод">{txt("drug")}</F>
          <F label="Серия">{txt("batch")}</F>
          {["tb", "brucellosis", "leukosis"].includes(String(v.kind)) && (
            <F label="Результат">
              <select value={String(v.result ?? "")} onChange={set("result")}>
                <option value="">—</option><option value="negative">отрицательно</option><option value="positive">положительно</option>
              </select>
            </F>
          )}
        </div>
      );
      break;
    case "movement":
      body = (
        <div className="grid g2">
          {dateField}
          <F label={`В группу (сейчас: ${passport.animal.group ?? "—"})`}>
            <select value={String(v.to_group ?? "")} onChange={set("to_group")}>
              <option value="">— выберите —</option>
              {meta?.groups.filter((g) => g.name !== passport.animal.group).map((g) => <option key={g.name}>{g.name}</option>)}
            </select>
          </F>
          <F label="Основание">
            <input list="reasons" value={String(v.reason ?? "")} onChange={set("reason")} />
            <datalist id="reasons">{["по удою", "перед отёлом", "отёл", "запуск", "стельность", "лечение", "после лечения"].map((r) => <option key={r} value={r} />)}</datalist>
          </F>
        </div>
      );
      break;
    case "disposal":
      body = (
        <div className="grid g2">
          {dateField}
          <F label="Вид выбытия">
            <select value={String(v.kind ?? "")} onChange={set("kind")}>
              <option value="">— выберите —</option><option value="sale">Продажа</option><option value="sale_breeding">Продажа на племя</option>
              <option value="cull">Выбраковка (продажа)</option><option value="forced_cull">Вынужденная выбраковка</option><option value="death">Гибель</option>
            </select>
          </F>
          <F label="Причина">{txt("reason", { required: true })}</F>
          <F label="Живой вес, кг">{num("live_weight")}</F>
          <F label="№ акта">{txt("act_no")}</F>
          <div className="alert amber" style={{ gridColumn: "1 / -1" }}>После выбытия новые события в паспорт не вносятся. История сохраняется.</div>
        </div>
      );
      break;
  }

  return (
    <Modal title={`${EVENT_LABELS[kind]}, инв. № ${passport.animal.inv_no}`} onClose={onClose} wide={kind === "insemination"}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); submit(); }}>
        {body}
        {error && <div className="alert red">{error}</div>}
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="button" className="btn" onClick={onClose}>Отмена</button>
          <button className="btn primary" disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
        </div>
        <div className="small faint">Запись попадёт в журнал изменений: {meta?.user.full_name}, {meta?.user.role_label.toLowerCase()}.</div>
      </form>
    </Modal>
  );
}
