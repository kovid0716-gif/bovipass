// Клиент API и типы ответов сервера.

const TOKEN_KEY = "bovipass.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(method: string, url: string, body?: unknown, isForm = false): Promise<T> {
  const headers: Record<string, string> = {};
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  const res = await fetch(url, {
    method,
    headers,
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });
  if (res.status === 401 && token) {
    tokenStore.clear();
    window.dispatchEvent(new Event("bovipass:logout"));
  }
  if (!res.ok) {
    let msg = `Ошибка ${res.status}`;
    try {
      const data = await res.json();
      if (typeof data.detail === "string") msg = data.detail;
      else if (Array.isArray(data.detail)) msg = data.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* пустое тело */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T,>(url: string, params?: Record<string, string | number | boolean | undefined | null>) => {
    const qs = params
      ? "?" +
        Object.entries(params)
          .filter(([, v]) => v !== undefined && v !== null && v !== "" && v !== false)
          .map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`)
          .join("&")
      : "";
    return request<T>("GET", url + qs);
  },
  post: <T,>(url: string, body?: unknown) => request<T>("POST", url, body ?? {}),
  upload: <T,>(url: string, form: FormData) => request<T>("POST", url, form, true),
};

// ------------------------------------------------------------------ типы

export type Role = "zootech" | "vet" | "operator" | "manager";

export interface Meta {
  user: { id: number; login: string; full_name: string; role: Role; role_label: string };
  view: string[];
  edit: string[];
  admin: string[];
  groups: { name: string; category: string }[];
  bulls: { id: number; code: string; name: string; breed: string }[];
  ref_date: string;
  demo_ref_date: boolean;
  ai_enabled: boolean;
}

export interface AnimalShort {
  id: number;
  inv_no: number | null;
  inj: string | null;
  name: string | null;
  sex?: string;
  birth_date?: string | null;
  status?: string;
  status_label?: string;
  group?: string | null;
}

export interface State {
  code: string;
  label: string;
  dim?: number;
  expected_calving?: string;
}

export interface Gap {
  code: string;
  severity: "critical" | "major" | "minor";
  text: string;
  section: string;
}

export interface AnimalRow extends AnimalShort {
  breed: string | null;
  state: State;
  lactations: number;
  last_milk_kg: number | null;
  last_scc: number | null;
  completeness: number;
  complete: boolean;
  gaps: number;
  withdrawal_until: string | null;
}

export interface Bull {
  id: number;
  code: string;
  name: string;
  breed: string | null;
  supplier?: string | null;
  country?: string | null;
}

export interface TimelineEvent {
  date: string;
  type: string;
  title: string;
  details: string;
  section: string;
  alert?: boolean;
  link_animal_id?: number | null;
}

export interface Lactation {
  no: number;
  calving_date: string;
  tests: { date: string; dim: number | null; milk_kg: number | null; fat_pct: number | null; protein_pct: number | null; scc: number | null }[];
  yield_to_date_kg: number | null;
  complete_305: boolean;
  peak_kg: number | null;
  avg_fat: number | null;
  avg_protein: number | null;
}

export interface Passport {
  ref_date: string;
  sections: string[];
  animal: AnimalShort & {
    sex_label: string;
    breed: string | null;
    age_days: number | null;
    group: string | null;
    group_category: string | null;
    origin: string | null;
    origin_country_no: string | null;
    arrival_date: string | null;
    exit_date: string | null;
    note: string | null;
    source: string;
    state: State;
  };
  completeness: { score: number; complete: boolean; gaps: Gap[] };
  withdrawal: { drug: string; until: string; treated: string }[];
  signals: { code: string; level: string; text: string; date: string }[];
  inv_reuse: { animal_id: number; from: string | null; to: string | null }[];
  timeline: TimelineEvent[];
  origin?: {
    dam: AnimalShort | null;
    sire: Bull | null;
    sire_raw: string | null;
    maternal_grandsire: Bull | null;
    maternal_granddam: AnimalShort | null;
    offspring: AnimalShort[];
  };
  inseminations?: {
    id: number; date: string; bull: Bull | null; bull_raw: string | null; sexed: boolean; technician: string | null;
    heat: string | null; preg_check_date: string | null; preg_result: string | null;
  }[];
  calvings?: {
    date: string; lactation_no: number | null; ease: string | null; calf_sex: string | null; calf_weight: number | null;
    calf_inv: number | null; calf_id: number | null; twins: boolean; calf_died: boolean; retained_placenta: boolean;
  }[];
  lactations?: Lactation[];
  treatments?: {
    date: string; diagnosis: string; group: string | null; diagnosis_raw: string | null; drug: string | null; dose: string | null;
    route: string | null; course_days: number | null; withdrawal_days: number; withdrawal_until: string | null; vet: string | null;
    match_method: string | null; match_confidence: number | null;
  }[];
  health_status?: { kind: string; title: string; date: string; result: string | null; is_test: boolean; batch: string | null; drug: string | null }[];
  procedures?: { date: string; title: string; kind: string; result: string | null; batch: string | null; drug: string | null; is_test: boolean }[];
  movements?: { date: string; from: string | null; to: string | null; reason: string | null }[];
  disposals?: { date: string; kind: string; reason: string | null; live_weight: number | null; act_no: string | null }[];
  issues?: { id: number; severity: string; code: string; message: string; sheet: string; row: number | null }[];
  audit?: { ts: string; user: string | null; role: string | null; action: string; summary: string }[];
}
