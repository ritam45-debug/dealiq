"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { NumberStyle } from "./format";

export type Theme = "light" | "dark";

export interface Preferences {
  theme: Theme;
  accent: string | null; // null = theme default
  numberStyle: NumberStyle;
}

const DEFAULTS: Preferences = { theme: "light", accent: null, numberStyle: "indian" };
const KEY = "dealiq.preferences.v1";

const Ctx = createContext<{ prefs: Preferences; update: (p: Partial<Preferences>) => void }>({
  prefs: DEFAULTS,
  update: () => {},
});

function readStored(): Preferences {
  try {
    const raw = window.localStorage.getItem(KEY);
    if (raw) return { ...DEFAULTS, ...JSON.parse(raw) };
  } catch {}
  const prefersDark = window.matchMedia?.("(prefers-color-scheme: dark)").matches;
  return { ...DEFAULTS, theme: prefersDark ? "dark" : "light" };
}

/** Pick black or white text for a given background hex (WCAG relative luminance). */
export function readableInk(hex: string): string {
  const n = parseInt(hex.replace("#", ""), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return L > 0.4 ? "#10172e" : "#ffffff";
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [prefs, setPrefs] = useState<Preferences>(DEFAULTS);

  useEffect(() => setPrefs(readStored()), []);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = prefs.theme;
    if (prefs.accent) {
      root.style.setProperty("--accent", prefs.accent);
      root.style.setProperty("--focus", prefs.accent);
      root.style.setProperty("--accent-ink", readableInk(prefs.accent));
    } else {
      ["--accent", "--focus", "--accent-ink"].forEach((v) => root.style.removeProperty(v));
    }
  }, [prefs]);

  const update = (p: Partial<Preferences>) =>
    setPrefs((prev) => {
      const next = { ...prev, ...p };
      try {
        window.localStorage.setItem(KEY, JSON.stringify(next));
      } catch {}
      return next;
    });

  return <Ctx.Provider value={{ prefs, update }}>{children}</Ctx.Provider>;
}

export const usePreferences = () => useContext(Ctx);
