"use client";

/**
 * Who is signed in, available anywhere in the app.
 *
 * The token lives in localStorage. That is the right trade-off here: RaiseIQ
 * is an internal tool behind a login, and the alternative (an httpOnly cookie)
 * needs same-site hosting and CSRF protection, which is real complexity for a
 * system that is not yet deployed. It is recorded in the security notes as
 * something to revisit before a public deployment.
 */

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { api, ApiError, setToken } from "./api";
import type { User, UserRole } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  error: string | null;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => void;
  can: (...roles: UserRole[]) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();

  // On first load, ask the backend who the stored token belongs to. This also
  // detects a token that has expired since the last visit.
  useEffect(() => {
    let cancelled = false;
    api.auth
      .me()
      .then((me) => {
        if (!cancelled) setUser(me);
      })
      .catch(() => {
        if (!cancelled) setUser(null);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const signIn = useCallback(
    async (email: string, password: string) => {
      setError(null);
      try {
        const result = await api.auth.login(email, password);
        setToken(result.access_token);
        setUser(result.user);
        router.push("/dashboard");
      } catch (caught) {
        const message =
          caught instanceof ApiError ? caught.message : "Sign in failed. Please try again.";
        setError(message);
        throw caught;
      }
    },
    [router],
  );

  const signOut = useCallback(() => {
    setToken(null);
    setUser(null);
    router.push("/login");
  }, [router]);

  /** Admin passes every check, so a new screen cannot lock them out. */
  const can = useCallback(
    (...roles: UserRole[]) => {
      if (!user) return false;
      if (user.role === "admin") return true;
      return roles.includes(user.role);
    },
    [user],
  );

  const value = useMemo(
    () => ({ user, loading, error, signIn, signOut, can }),
    [user, loading, error, signIn, signOut, can],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>.");
  return context;
}
