"use client";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

const STORAGE_KEY = "clipforge:office-3d-enabled";

type OfficeRuntimeValue = {
  enabled: boolean;
  setEnabled: (value: boolean) => void;
  toggleEnabled: () => void;
};

const OfficeRuntimeContext = createContext<OfficeRuntimeValue | null>(null);

/**
 * Master on/off for the AI Office 3D floor. Defaults to OFF so a fresh
 * browser never pays the WebGL animation cost until the operator opts in.
 */
export function OfficeRuntimeProvider({ children }: { children: ReactNode }) {
  const [enabled, setEnabledState] = useState(false);
  useEffect(() => {
    let saved: string | null = null;
    try { saved = window.localStorage.getItem(STORAGE_KEY); } catch { /* storage unavailable */ }
    if (saved !== null) setEnabledState(saved === "true");
  }, []);
  const setEnabled = useCallback((value: boolean) => {
    setEnabledState(value);
    try { window.localStorage.setItem(STORAGE_KEY, String(value)); } catch { /* storage unavailable */ }
  }, []);
  const toggleEnabled = useCallback(() => {
    setEnabledState(previous => {
      const next = !previous;
      try { window.localStorage.setItem(STORAGE_KEY, String(next)); } catch { /* storage unavailable */ }
      return next;
    });
  }, []);
  const value = { enabled, setEnabled, toggleEnabled };
  return <OfficeRuntimeContext.Provider value={value}>{children}</OfficeRuntimeContext.Provider>;
}

export function useOfficeRuntime(): OfficeRuntimeValue {
  const context = useContext(OfficeRuntimeContext);
  if (!context) throw new Error("useOfficeRuntime harus berada di dalam OfficeRuntimeProvider");
  return context;
}
