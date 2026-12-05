"use client";
import { useCallback, useEffect, useState } from "react";
import { ArrowUpRight, CalendarClock, CheckCircle2, Loader2, Play, RefreshCw, Scissors, TriangleAlert, Wand2 } from "lucide-react";
import toast from "react-hot-toast";
import { API_BASE, getDailyBoost, runDailyBoost } from "../../lib/apiClient";
import type { DailyBoostAction, DailyBoostSnapshot } from "../../types/clip.type";

const kindLabel: Record<string, string> = { remix: "Remix Short", repair: "Perbaikan thumbnail/hook" };
const statusLabel: Record<string, string> = {
  queued: "Antre",
  running: "Berjalan",
  ready_for_review: "Siap ditinjau",
  completed: "Selesai",
  failed: "Gagal",
  cancelled: "Batal",
  deferred: "Ditunda",
};

function ActionRow({ action, planned }: { action: DailyBoostAction; planned: boolean }) {
  const liveStatus = action.job_status || action.status;
  const status = liveStatus ? statusLabel[liveStatus] || liveStatus : "";
  const artifacts = action.artifacts || [];
  const images = artifacts.filter(path => /\.(jpe?g|png|webp)$/i.test(path));
  const manifestUrl = action.manifest?.startsWith("/") ? `${API_BASE}${action.manifest}` : "";
  return (
    <li className={`dailyBoostAction is-${action.kind}`}>
      <span className="dailyBoostKind">{action.kind === "remix" ? <Scissors size={13} /> : <Wand2 size={13} />}{kindLabel[action.kind] || action.kind}</span>
      <div>
        {action.url ? <a href={action.url} target="_blank" rel="noreferrer">{action.title || action.video_id}<ArrowUpRight size={12} /></a> : <strong>{action.title || action.video_id}</strong>}
        {action.reason ? <p>{action.reason}</p> : null}
        {action.error ? <p className="dailyBoostError"><TriangleAlert size={12} />{action.error}</p> : null}
        {images.length ? <div className="dailyBoostThumbs">{images.map(path => <a key={path} href={`${API_BASE}${path}`} target="_blank" rel="noreferrer"><img src={`${API_BASE}${path}`} alt={`Varian thumbnail ${action.video_id}`} loading="lazy" /></a>)}</div> : null}
        {manifestUrl ? <small><a href={manifestUrl} target="_blank" rel="noreferrer">Buka manifest perbaikan</a></small> : action.manifest ? <small>Manifest: {action.manifest}</small> : null}
      </div>
      <span className="dailyBoostStatus">{planned ? "Rencana" : status || "Tercatat"}</span>
    </li>
  );
}

export function DailyBoostPanel() {
  const [snapshot, setSnapshot] = useState<DailyBoostSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [refreshFailed, setRefreshFailed] = useState(false);

  const load = useCallback(async (refresh = false) => {
    try {
      setSnapshot(await getDailyBoost(refresh));
      setRefreshFailed(false);
    } catch {
      setRefreshFailed(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => { if (!document.hidden) void load(); }, 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const run = async () => {
    if (running) return;
    setRunning(true);
    try {
      const result = await runDailyBoost(true);
      setSnapshot(result);
      const count = result.executed?.length ?? 0;
      if (count) toast.success(`Daily Boost menjalankan ${count} aksi (maksimal dua per hari).`);
      else toast(`Tidak ada aksi baru: ${result.note}`, { icon: "ℹ️" });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Daily Boost belum dapat dijalankan");
    } finally {
      setRunning(false);
    }
  };

  const used = snapshot ? Math.max(0, snapshot.per_day - snapshot.remaining) : 0;
  return (
    <section className="dailyBoost" aria-labelledby="daily-boost-title">
      <header className="dailyBoostHeading">
        <div><span className="studioEyebrow">YOUTUBE / HARIAN</span><h2 id="daily-boost-title">Daily Boost</h2></div>
        <div className="dailyBoostCommands">
          <button type="button" className="officeQuietButton" onClick={() => void load(true)} disabled={loading || running}><RefreshCw size={14} />Muat ulang</button>
          <button type="button" className="officeCommand" onClick={() => void run()} disabled={running}><Play size={14} />{running ? "Menjalankan…" : "Jalankan manual"}</button>
        </div>
      </header>

      {loading && !snapshot ? <div className="dailyBoostLoading"><Loader2 size={18} className="spin" />Membaca rencana hari ini…</div> : null}
      {refreshFailed && !snapshot ? <div className="dailyBoostLoading"><TriangleAlert size={18} />Server belum dapat dihubungi.</div> : null}

      {snapshot ? <>
        <div className="dailyBoostQuota" role="status">
          <span className={snapshot.remaining ? "is-open" : "is-full"}><CalendarClock size={14} />{snapshot.day} · WIB</span>
          <span>{used}/{snapshot.per_day} aksi terpakai</span>
          <span>Batas keras {snapshot.hard_max_per_day}/hari</span>
          <span>Sisa {snapshot.remaining}</span>
          <span className={snapshot.enabled ? "is-open" : "is-off"}>{snapshot.enabled ? "Otomatis aktif" : "Otomatis nonaktif"}</span>
        </div>
        {snapshot.error ? <p className="dailyBoostError"><TriangleAlert size={13} />{snapshot.error}</p> : null}

        <div className="dailyBoostColumns">
          <section aria-labelledby="daily-boost-plan">
            <h3 id="daily-boost-plan">Rencana berikutnya</h3>
            {snapshot.plan.length ? <ol className="dailyBoostList">{snapshot.plan.map((action, index) => <ActionRow key={`plan-${action.kind}-${action.video_id}-${index}`} action={action} planned />)}</ol> : <p className="dailyBoostEmpty"><CheckCircle2 size={15} />{snapshot.note}</p>}
          </section>
          <section aria-labelledby="daily-boost-today">
            <h3 id="daily-boost-today">Sudah dijalankan hari ini</h3>
            {snapshot.actions.length ? <ol className="dailyBoostList">{snapshot.actions.map((action, index) => <ActionRow key={`done-${action.kind}-${action.video_id}-${action.status}-${index}`} action={action} planned={false} />)}</ol> : <p className="dailyBoostEmpty">Belum ada aksi hari ini.</p>}
          </section>
        </div>

        <footer className="dailyBoostMeta">
          <span>{snapshot.candidate_count} kandidat dari {snapshot.channel_videos} video</span>
          <span>Median {snapshot.channel_median_views_per_day}/hari</span>
          <span>Remix {snapshot.remix_duration_seconds[0]}–{snapshot.remix_duration_seconds[1]} detik</span>
          <span>Mulai otomatis jam {String(snapshot.start_hour_wib).padStart(2, "0")}:00 WIB</span>
        </footer>
      </> : null}
    </section>
  );
}
