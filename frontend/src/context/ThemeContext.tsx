import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { useAuth } from "./AuthContext";

export type ThemeMode = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

const THEME_STORAGE_KEY = "pc_theme";

interface ThemeContextValue {
  theme: ThemeMode;
  resolvedTheme: ResolvedTheme;
  setTheme: (mode: ThemeMode) => Promise<void>;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function getSystemTheme(): ResolvedTheme {
  if (typeof window !== "undefined" && window.matchMedia) {
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  return "light";
}

function resolveTheme(mode: ThemeMode): ResolvedTheme {
  return mode === "system" ? getSystemTheme() : mode;
}

function applyThemeToDom(resolved: ResolvedTheme) {
  const root = document.documentElement;
  if (resolved === "dark") {
    root.classList.add("dark");
    root.style.colorScheme = "dark";
  } else {
    root.classList.remove("dark");
    root.style.colorScheme = "light";
  }
}

export function ThemeProvider({ children }: { children: React.ReactNode }) {
  const { user, refreshUser } = useAuth();
  const [theme, setThemeState] = useState<ThemeMode>(() => {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return stored === "light" || stored === "dark" || stored === "system" ? stored : "system";
  });
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>(() => resolveTheme(theme));

  // Sync from authenticated user's persisted preference
  useEffect(() => {
    const pref = user?.theme_preference;
    if (pref === "light" || pref === "dark" || pref === "system") {
      setThemeState(pref);
      localStorage.setItem(THEME_STORAGE_KEY, pref);
    }
  }, [user?.id, user?.theme_preference]);

  // Apply to DOM and subscribe to OS theme changes when in "system" mode
  useEffect(() => {
    const apply = () => {
      const nextResolved = resolveTheme(theme);
      setResolvedTheme(nextResolved);
      applyThemeToDom(nextResolved);
    };
    apply();

    if (theme !== "system" || !window.matchMedia) return;
    const mql = window.matchMedia("(prefers-color-scheme: dark)");
    const handler = () => apply();
    mql.addEventListener("change", handler);
    return () => mql.removeEventListener("change", handler);
  }, [theme]);

  const setTheme = useCallback(
    async (mode: ThemeMode) => {
      setThemeState(mode);
      localStorage.setItem(THEME_STORAGE_KEY, mode);
      const nextResolved = resolveTheme(mode);
      setResolvedTheme(nextResolved);
      applyThemeToDom(nextResolved);

      if (user) {
        try {
          await apiRequest("/auth/me", {
            method: "PUT",
            body: JSON.stringify({ theme_preference: mode }),
          });
          await refreshUser();
        } catch {
          // keep local preference even if offline
        }
      }
    },
    [user, refreshUser]
  );

  return (
    <ThemeContext.Provider value={{ theme, resolvedTheme, setTheme }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}
