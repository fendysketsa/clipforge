"use client";

import { useEffect, useState } from "react";
import { HardDrive, Loader2, RefreshCw, Trash2 } from "lucide-react";
import {
  cleanRuntimeCache, getCacheMaintenance, type CacheCleanupResult, type CacheMaintenanceStatus,
} from "../../lib/apiClient";

const categories = [
  ["youtube_debug", "Debug YouTube"],
  ["tiktok_debug", "Debug TikTok"],
  ["youtube_staging", "Staging upload YouTube"],
  ["report_cache", "Cache laporan"],
] as const;

function cacheSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const unit = bytes < 1024 ** 2 ? "KiB" : bytes < 1024 ** 3 ? "MiB" : "GiB";
  const exponent = unit === "KiB" ? 1 : unit === "MiB" ? 2 : 3;
  return `${(bytes / 1024 ** exponent).toLocaleString("id-ID", { maximumFractionDigits: 1 })} ${unit}`;
}

export function CacheMaintenancePanel() {
  const [status, setStatus] = useState<CacheMaintenanceStatus | null>(null);
  const [result, setResult] = useState<CacheCleanupResult | null>(null);
  const [busy, setBusy] = useState<"scan" | "cleanup" | null>("scan");
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    getCacheMaintenance()
      .then(value => { if (active) setStatus(value); })
      .catch((reason: Error) => { if (active) setError(reason.message); })
      .finally(() => { if (active) setBusy(null); });
    return () => { active = false; };
  }, []);

  async function run(cleanup: boolean) {
    if (cleanup && (!status?.preview.files || !window.confirm(
      `Bersihkan ${status.preview.files} file sementara (${cacheSize(status.preview.bytes)})?`,
    ))) return;
    setBusy(cleanup ? "cleanup" : "scan");
    setError("");
    try {
      if (cleanup) setResult(await cleanRuntimeCache());
      setStatus(await getCacheMaintenance());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Pemeriksaan cache gagal.");
    } finally {
      setBusy(null);
    }
  }

  const last = status?.last_run;
  const intervalMinutes = status ? Math.ceil(status.interval_seconds / 60) : 0;
  const reportedResult = result ?? last;
  return <section className="connectionCard cacheMaintenancePanel" aria-labelledby="cache-maintenance-heading">
    <header>
      <span className="connectionLogo"><HardDrive size={24} /></span>
      <div><h2 id="cache-maintenance-heading">Penyimpanan &amp; Cache</h2><p>Debug upload, staging kedaluwarsa, dan cache laporan sementara.</p></div>
    </header>
    {status && <>
      <span className={`connectionState ${status.worker_running ? "isReady" : ""}`}>
        {!status.automatic_enabled ? "Pembersihan otomatis dijeda"
          : status.worker_running ? `Pembersihan otomatis aktif · setiap ${intervalMinutes} menit`
            : "Pekerja pembersihan otomatis belum aktif"}
      </span>
      <dl className="cacheMaintenanceRows">
        {categories.map(([key, label]) => {
          const row = status.preview.categories[key];
          if (!row) return null;
          return <div key={key}><dt>{label}</dt><dd>
            {row.deferred ? "Ditunda: upload sedang berjalan" : `${row.files} file · ${cacheSize(row.bytes)}`}
            {row.errors > 0 && ` · ${row.errors} kendala akses`}
          </dd></div>;
        })}
      </dl>
    </>}
    <p>Debug dan cache laporan yang baru dibuat tetap tersedia selama satu jam. Video aktif, hasil produksi, dan sesi login tetap tersimpan.</p>
    <div className="connectionActions">
      <button type="button" className="uiButton" disabled={!!busy} onClick={() => void run(false)}>
        {busy === "scan" ? <Loader2 size={15} className="spin" /> : <RefreshCw size={15} />} Periksa cache
      </button>
      <button type="button" className="uiButton uiButton--danger" disabled={!!busy || !status?.preview.files} onClick={() => void run(true)}>
        {busy === "cleanup" ? <Loader2 size={15} className="spin" /> : <Trash2 size={15} />} Bersihkan cache
      </button>
    </div>
    <div className="cacheMaintenanceFeedback" role="status">
      {reportedResult && <p>
        {result ? "Hasil pembersihan manual" : `Terakhir · ${last?.trigger === "automatic" ? "otomatis" : "manual"}`}
        {last && !result && ` · ${new Date(last.at).toLocaleString("id-ID", { timeZone: "Asia/Jakarta" })} WIB`}:{" "}
        {reportedResult.files} file ({cacheSize(reportedResult.bytes)}) dibersihkan.
        {reportedResult.errors > 0 && ` ${reportedResult.errors} kendala akses.`}
        {Object.values(reportedResult.categories).some(row => row.deferred) && " Staging upload masih ditunda."}
      </p>}
    </div>
    {error && <p role="alert">{error}</p>}
  </section>;
}
