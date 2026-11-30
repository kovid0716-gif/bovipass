// Авторизация и права текущего пользователя.
//
// Демо-стенд (DEMO_USERS=1 на сервере): страницы входа нет. Интерфейс сразу входит
// под ролью «Руководитель», а роль меняется переключателем в шапке (switchRole).
// Пилот (DEMO_USERS=0): показывается обычная форма входа по логину и паролю.
// Права (что роль видит и вносит) приходят с сервера в /api/meta и проверяются там же.
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, tokenStore, type Meta, type Role } from "./api";

const DEFAULT_DEMO_ROLE: Role = "manager";

interface AuthState {
  meta: Meta | null;
  loading: boolean;
  /** true — демо-стенд с переключателем ролей, false — вход по паролю. */
  demo: boolean;
  login: (login: string, password: string) => Promise<void>;
  switchRole: (role: Role) => Promise<void>;
  logout: () => void;
  can: (kind: string) => boolean;
  sees: (section: string) => boolean;
  admin: (action: string) => boolean;
}

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [loading, setLoading] = useState(true);
  const [demo, setDemo] = useState(false);

  const loadMeta = useCallback(async () => {
    try {
      setMeta(await api.get<Meta>("/api/meta"));
      return true;
    } catch {
      tokenStore.clear();
      setMeta(null);
      return false;
    }
  }, []);

  const enterDemo = useCallback(async (role: Role) => {
    const { token } = await api.post<{ token: string }>(`/api/auth/demo/${role}`);
    tokenStore.set(token);
    return loadMeta();
  }, [loadMeta]);

  useEffect(() => {
    (async () => {
      // Демо-режим определяем по наличию демо-ролей на сервере
      const accounts = await api.get<unknown[]>("/api/demo-accounts").catch(() => []);
      const isDemo = accounts.length > 0;
      setDemo(isDemo);
      const ok = tokenStore.get() ? await loadMeta() : false;
      if (!ok && isDemo) await enterDemo(DEFAULT_DEMO_ROLE).catch(() => undefined);
      setLoading(false);
    })();
    const onLogout = () => setMeta(null);
    window.addEventListener("bovipass:logout", onLogout);
    return () => window.removeEventListener("bovipass:logout", onLogout);
  }, [loadMeta, enterDemo]);

  const login = async (login: string, password: string) => {
    const { token } = await api.post<{ token: string }>("/api/auth/login", { login, password });
    tokenStore.set(token);
    setLoading(true);
    await loadMeta();
    setLoading(false);
  };

  const switchRole = async (role: Role) => {
    await enterDemo(role);
  };

  const logout = () => {
    tokenStore.clear();
    setMeta(null);
  };

  const value: AuthState = {
    meta,
    loading,
    demo,
    login,
    switchRole,
    logout,
    can: (k) => !!meta?.edit.includes(k),
    sees: (s) => !!meta?.view.includes(s),
    admin: (a) => !!meta?.admin.includes(a),
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const v = useContext(Ctx);
  if (!v) throw new Error("AuthProvider missing");
  return v;
}
