"use client";

import { usePathname, useRouter } from "next/navigation";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { api, refreshAccessToken, setAccessToken } from "@/lib/api";
import { isRecord, normalizeUser, pick } from "@/lib/normalize";
import type { ProfessorRegisterPayload, RegisterPayload, Role, User } from "@/lib/types";

type AuthStatus = "loading" | "authenticated" | "unauthenticated";

interface AuthContextValue {
  user: User | null;
  status: AuthStatus;
  login: (email: string, password: string) => Promise<User>;
  acceptAuth: (payload: unknown) => User;
  register: (payload: RegisterPayload) => Promise<void>;
  registerProfessor: (payload: ProfessorRegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  refresh: () => Promise<boolean>;
  hasRole: (roles: Role[]) => boolean;
  updateUser: (user: User) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [status, setStatus] = useState<AuthStatus>("loading");

  const clearSession = useCallback(() => {
    setAccessToken(null);
    setUser(null);
    setStatus("unauthenticated");
  }, []);

  useEffect(() => {
    let active = true;
    if (status === "authenticated") return;
    if (
      pathname === "/login" ||
      pathname === "/register" ||
      pathname === "/register-professor" ||
      pathname.startsWith("/join/")
    ) {
      setStatus("unauthenticated");
      return () => {
        active = false;
      };
    }
    void (async () => {
      const refreshedUser = await refreshAccessToken();
      if (!active) return;
      if (!refreshedUser) {
        setStatus("unauthenticated");
        return;
      }
      setUser(refreshedUser);
      setStatus("authenticated");
    })();
    return () => {
      active = false;
    };
  }, [pathname, status]);

  useEffect(() => {
    window.addEventListener("auth:unauthorized", clearSession);
    return () => window.removeEventListener("auth:unauthorized", clearSession);
  }, [clearSession]);

  useEffect(() => {
    const redirect = () => {
      if (pathname === "/admin/change-password") return;
      router.replace("/admin/change-password");
    };
    window.addEventListener("auth:password-change-required", redirect);
    return () => window.removeEventListener("auth:password-change-required", redirect);
  }, [pathname, router]);

  const acceptAuth = useCallback((payload: unknown): User => {
    const envelope = isRecord(payload) ? payload : {};
    const token = pick(envelope, ["access_token", "accessToken", "token"]);
    if (!token || !isRecord(envelope.user)) {
      throw new Error("The server did not return a complete session.");
    }
    const profile = normalizeUser(envelope.user);
    setAccessToken(token);
    setUser(profile);
    setStatus("authenticated");
    return profile;
  }, []);

  const login = useCallback(
    async (email: string, password: string): Promise<User> => {
      const payload = await api.post<unknown>(
        "/auth/login",
        { email, password },
        { skipAuth: true },
      );
      return acceptAuth(payload);
    },
    [acceptAuth],
  );

  const register = useCallback(async (payload: RegisterPayload) => {
    await api.post<unknown>("/auth/register", payload, { skipAuth: true });
  }, []);

  const registerProfessor = useCallback(async (payload: ProfessorRegisterPayload) => {
    await api.post<unknown>("/auth/register-professor", payload, { skipAuth: true });
  }, []);

  const logout = useCallback(async () => {
    clearSession();
    void api
      .post<unknown>("/auth/logout", undefined, { keepalive: true })
      .catch(() => undefined);
  }, [clearSession]);

  const refresh = useCallback(async (): Promise<boolean> => {
    const refreshedUser = await refreshAccessToken();
    if (!refreshedUser) {
      clearSession();
      return false;
    }
    setUser(refreshedUser);
    setStatus("authenticated");
    return true;
  }, [clearSession]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      status,
      login,
      acceptAuth,
      register,
      registerProfessor,
      logout,
      refresh,
      hasRole: (roles: Role[]) => (user ? roles.includes(user.role) : false),
      updateUser: setUser,
    }),
    [user, status, login, acceptAuth, register, registerProfessor, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
