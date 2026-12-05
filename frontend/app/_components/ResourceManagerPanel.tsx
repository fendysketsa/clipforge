"use client";

import { useEffect, useState } from "react";
import { Gauge, Loader2, RefreshCw, Save, ShieldCheck, ShieldOff } from "lucide-react";
import {
  getResourceManager,
  updateResourceManager,
  type ResourceManagerSettings,
  type ResourceManagerStatus,
} from "../../lib/apiClient";

const POLL_MS = 15_000;

function percent(value: number | null, suffix = "%") {
  if (value === null || !Number.isFinite(value)) return "—";
  return `${value.toLocaleString("id-ID", { maximumFractionDigits: 1 })}${suffix}`;
}

function gigabytes(bytesMb: number) {
  return `${(bytesMb / 1024).toLocaleString("id-ID", { maximumFractionDigits: 1 })} GB`;
}

type FormState = {
  cpu_soft_percent: string;
  pressure_percent: string;
  min_available_mb: string;
  max_heavy_jobs: string;
  max_wait_seconds: string;
};

function formFrom(settings: ResourceManagerSettings): FormState {
  return {
    cpu_soft_percent: String(settings.cpu_soft_percent),
    pressure_percent: String(settings.pressure_percent),
    min_available_mb: String(settings.min_available_mb),
    max_heavy_jobs: String(settings.max_heavy_jobs),
    max_wait_seconds: String(settings.max_wait_seconds),
  };
}

export function ResourceManagerPanel() {
  const [status, setStatus] = useState<ResourceManagerStatus | null>(null);
  const [form, setForm] = useState<FormState | null>(null);
  const [busy, setBusy] = useState<"load" | "save" | "toggle" | null>("load");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load(initial: boolean) {
      try {
        const value = await getResourceManager();
        if (!active) return;
        setStatus(value);
        if (initial) setForm(formFrom(value.limits));
      } catch (reason) {
        if (active) setError(reason instanceof Error ? reason.message : "Status Resource Manager gagal dibaca.");
      } finally {
        if (active && initial) setBusy(null);
      }
    }
    void load(true);
    const timer = window.setInterval(() => { void load(false); }, POLL_MS);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  async function apply(updates: Partial<ResourceManagerSettings>, mode: "save" | "toggle") {
    setBusy(mode);
    setError("");
    setMessage("");
    try {
      const value = await updateResourceManager(updates);
      setStatus(value);
      setForm(formFrom(value.limits));
      setMessage(mode === "toggle"
        ? value.enabled ? "Resource Manager aktif." : "Resource Manager dijeda; job berjalan tetap diselesaikan."
        : "Ambang Resource Manager disimpan.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Pengaturan belum dapat disimpan.");
    } finally {
      setBusy(null);
    }
  }

  function save() {
    if (!form) return;
    const numbers = {
      cpu_soft_percent: Number(form.cpu_soft_percent),
      pressure_percent: Number(form.pressure_percent),
      min_available_mb: Number(form.min_available_mb),
      max_heavy_jobs: Number(form.max_heavy_jobs),
      max_wait_seconds: Number(form.max_wait_seconds),
    };
    if (Object.values(numbers).some(value => !Number.isFinite(value))) {
      setError("Semua ambang harus berupa angka.");
      return;
    }
    void apply(numbers, "save");
  }

  const snapshot = status?.snapshot;
  const reasons = status?.admission.reasons ?? [];
  const input = (key: keyof FormState, label: string, hint: string) => (
    <label key={key}>
      <span>{label}</span>
      <input
        type="number"
        min={1}
        step={1}
        value={form?.[key] ?? ""}
        onChange={event => setForm(current => current ? { ...current, [key]: event.target.value } : current)}
      />
      <small>{hint}</small>
    </label>
  );

  return <section className="connectionCard resourceManagerPanel" aria-labelledby="resource-manager-heading">
    <header>
      <span className="connectionLogo"><Gauge size={24} /></span>
      <div>
        <h2 id="resource-manager-heading">Resource Manager</h2>
        <p>Menahan start render berat saat laptop sibuk; render aktif tidak pernah dihentikan.</p>
      </div>
    </header>
    {status && <span className={`connectionState ${status.enabled ? "isReady" : ""}`}>
      {status.enabled ? <ShieldCheck size={14} /> : <ShieldOff size={14} />}
      {status.enabled ? "Aktif — batas lunak (soft limit)" : "Dijeda — job baru langsung berjalan"}
    </span>}
    {snapshot && <>
      <dl className="resourceManagerRows">
        <div><dt>CPU host</dt><dd>{percent(snapshot.cpu_percent)} {snapshot.cpu_percent !== null && `(batas ${status?.limits.cpu_soft_percent}%)`}</dd></div>
        <div><dt>Tekanan CPU</dt><dd>{percent(snapshot.cpu_pressure)}</dd></div>
        <div><dt>Tekanan memori</dt><dd>{percent(snapshot.memory_pressure)}</dd></div>
        <div><dt>RAM tersedia</dt><dd>{gigabytes(snapshot.available_mb)} {status && `(minimum ${gigabytes(status.limits.min_available_mb)})`}</dd></div>
        <div><dt>Job berat aktif</dt><dd>{snapshot.active_heavy_jobs} / {status?.limits.max_heavy_jobs}</dd></div>
        <div><dt>Load 1 menit</dt><dd>{percent(snapshot.load1, "")}</dd></div>
      </dl>
      <p className={`resourceManagerDecision ${status?.admission.allowed ? "isReady" : ""}`} role="status">
        {status?.admission.allowed
          ? "Siap menerima render berat berikutnya."
          : `Menahan start: ${reasons.join("; ")}.`}
      </p>
    </>}
    <div className="resourceManagerActions">
      <button type="button" className="uiButton" disabled={!status || busy !== null}
        onClick={() => void apply({ enabled: !status?.enabled }, "toggle")}>
        {busy === "toggle" ? <Loader2 size={15} className="spin" /> : status?.enabled ? <ShieldOff size={15} /> : <ShieldCheck size={15} />}
        {status?.enabled ? "Jeda sementara" : "Aktifkan"}
      </button>
      <button type="button" className="uiButton" disabled={!status || busy !== null}
        onClick={() => void getResourceManager().then(value => { setStatus(value); setForm(formFrom(value.limits)); }).catch(reason => setError(String(reason)))}>
        <RefreshCw size={15} /> Periksa sekarang
      </button>
    </div>
    <details className="connectionAdvanced resourceManagerDetails">
      <summary>Ambang batas</summary>
      {form && <div className="resourceManagerForm">
        {input("cpu_soft_percent", "CPU soft (%)", "Job baru menunggu bila CPU host di atas nilai ini.")}
        {input("pressure_percent", "Tekanan (%)", "Batas PSI CPU/memori sebelum job baru ditahan.")}
        {input("min_available_mb", "RAM minimum (MB)", "Job baru menunggu bila RAM tersedia di bawah nilai ini (3072 = 3 GB).")}
        {input("max_heavy_jobs", "Maks job berat", "Jumlah render berat bersamaan; 1 menjaga laptop responsif.")}
        {input("max_wait_seconds", "Batas tunggu (dtk)", "Setelah batas ini job tetap dijalankan dengan beban saat itu (soft limit).")}
      </div>}
      <div className="resourceManagerActions">
        <button type="button" className="uiButton uiButton--primary" disabled={!form || busy !== null} onClick={save}>
          {busy === "save" ? <Loader2 size={15} className="spin" /> : <Save size={15} />} Simpan ambang
        </button>
      </div>
      <p>Pengaturan disimpan di data operator dan bertahan setelah rebuild. Mengubah ambang tidak membatalkan atau menghentikan job yang sedang berjalan.</p>
    </details>
    <div className="resourceManagerFeedback" role="status">
      {message && <p>{message}</p>}
      {error && <p role="alert">{error}</p>}
    </div>
  </section>;
}
