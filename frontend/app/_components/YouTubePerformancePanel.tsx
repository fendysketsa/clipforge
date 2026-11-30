"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BarChart3, ExternalLink, Loader2, RefreshCw, ShieldCheck } from "lucide-react";
import type { YouTubeUploadJob } from "../../types/clip.type";
import { getYouTubeUpload, refreshYouTubeUploadPerformance } from "../../lib/apiClient";
import { queueDate } from "../../lib/studioQueue";
import toast from "react-hot-toast";

type Snapshot = NonNullable<YouTubeUploadJob["performance_snapshots"]>[number];

const statusLabel: Record<YouTubeUploadJob["performance_status"], string> = {
  not_measured: "Belum diukur",
  learning: "Masih dipelajari",
  views_target_met: "Target view tercapai",
  target_met: "Target tercapai",
};

const sourceLabel: Record<Snapshot["source"], string> = {
  youtube_analytics: "YouTube Analytics (OAuth)",
  youtube_public: "Statistik publik YouTube",
  manual: "Input manual",
};

const number = (value: number | null | undefined) =>
  typeof value === "number" && Number.isFinite(value) ? value.toLocaleString("id-ID") : "—";
const percent = (value: number | null | undefined) =>
  typeof value === "number" && Number.isFinite(value) ? `${value.toFixed(1)}%` : "—";
const duration = (value: number | null | undefined) => {
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) return "—";
  const seconds = Math.round(value);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

export function YouTubePerformancePanel({
  uploads,
  onUpdated,
}: {
  uploads: YouTubeUploadJob[];
  onUpdated?: (upload: YouTubeUploadJob) => void;
}) {
  const [details, setDetails] = useState<Record<string, YouTubeUploadJob>>({});
  const [limit, setLimit] = useState(6);
  const [busy, setBusy] = useState<string | null>(null);
  const loading = useRef(new Set<string>());

  const candidates = useMemo(
    () => uploads
      .filter(row => !row.dry_run && !row.attention_archived_at && row.status === "completed" && Boolean(row.video_url))
      .sort((a, b) => (Number(b.performance_status !== "not_measured") - Number(a.performance_status !== "not_measured"))
        || Date.parse(b.finished_at || b.updated_at) - Date.parse(a.finished_at || a.updated_at)),
    [uploads],
  );
  const visible = useMemo(() => candidates.slice(0, limit), [candidates, limit]);

  const loadDetail = useCallback(async (id: string) => {
    if (loading.current.has(id)) return;
    loading.current.add(id);
    try {
      const value = await getYouTubeUpload(id);
      setDetails(current => ({ ...current, [value.id]: value }));
    } catch {
      // Keep the queue row usable when a single detail read fails.
    } finally {
      loading.current.delete(id);
    }
  }, []);

  useEffect(() => {
    for (const row of visible) {
      if (!details[row.id]) void loadDetail(row.id);
    }
  }, [details, loadDetail, visible]);

  const refresh = async (id: string) => {
    setBusy(id);
    try {
      const updated = await refreshYouTubeUploadPerformance(id);
      setDetails(current => ({ ...current, [id]: updated }));
      onUpdated?.(updated);
      toast.success("Statistik terbaru berhasil diambil.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Statistik belum dapat diperbarui.");
    } finally {
      setBusy(null);
    }
  };

  return <section className="performancePanel" aria-label="Performa video YouTube">
    <header className="performancePanelHeader">
      <span className="performancePanelIcon"><BarChart3 size={20} /></span>
      <div><h2>Performa video YouTube</h2>
        <p>Metrik dibaca dari YouTube Analytics / Data API lewat OAuth resmi. Panel ini hanya membaca dan tidak menambah view, like, atau subscriber palsu.</p></div>
    </header>
    {candidates.length ? <div className="performanceList">{visible.map(row => {
      const snapshot = details[row.id]?.performance_snapshots?.at(-1);
      return <article className="performanceRow" key={row.id}>
        <div className="performanceRowHead">
          <span className={`performanceBadge is-${row.performance_status}`}>{statusLabel[row.performance_status]}</span>
          <strong>{row.title || row.clip_name}</strong>
          <a href={row.video_url || "https://studio.youtube.com"} target="_blank" rel="noreferrer" aria-label={`Buka ${row.title} di YouTube`}><ExternalLink size={14} /></a>
        </div>
        <p className="performanceRowMeta">Dipublish {queueDate(row.finished_at || row.updated_at)} · target {number(row.growth_target_views)} view / {number(row.growth_target_subscribers)} subscriber</p>
        {snapshot ? <div className="performanceMetrics">
          <span><strong>{number(snapshot.views)}</strong> view</span>
          <span><strong>{percent(snapshot.retention_first_30_seconds)}</strong> retensi 30 detik</span>
          <span><strong>{duration(snapshot.average_view_duration)}</strong> durasi rata-rata</span>
          <span><strong>{snapshot.subscribers_gained == null ? "—" : `+${number(snapshot.subscribers_gained)}`}</strong> subscriber</span>
          <span><strong>{number(snapshot.likes)}</strong> like</span>
          <small>{sourceLabel[snapshot.source]} · {queueDate(snapshot.captured_at)}</small>
        </div> : details[row.id] ? <p className="performanceNoMetrics">Belum ada metrik resmi untuk video ini. Gunakan “Perbarui metrik” untuk mengambilnya.</p>
          : <p className="performanceLoading"><Loader2 size={13} className="spin" /> Membaca metrik resmi…</p>}
        {row.performance_diagnosis?.length ? <ul className="performanceDiagnosis">{row.performance_diagnosis.map((item, index) => <li key={index}>{item}</li>)}</ul> : null}
        <button className="uiButton" type="button" disabled={busy === row.id} onClick={() => { void refresh(row.id); }}>
          {busy === row.id ? <Loader2 size={13} className="spin" /> : <RefreshCw size={13} />} Perbarui metrik
        </button>
      </article>;
    })}</div> : <p className="performanceEmpty">Belum ada video YouTube terverifikasi yang bisa dianalisis.</p>}
    {candidates.length > visible.length ? <button className="uiButton performanceMore" type="button" onClick={() => setLimit(value => value + 6)}>Tampilkan 6 video berikutnya</button> : null}
    <div className="performanceGuide"><ShieldCheck size={17} /><div><strong>Panduan pertumbuhan aman</strong><ul>
      <li>Perkuat hook di beberapa detik pertama agar penonton bertahan lebih lama.</li>
      <li>Gunakan judul dan thumbnail yang spesifik; ubah hanya satu variabel per eksperimen.</li>
      <li>Jaga konsistensi jadwal unggah dan ajak like, komentar, serta subscribe secara sukarela.</li>
      <li>Hindari bot, jasa view, dan sub4sub — melanggar kebijakan YouTube serta dapat merusak kanal.</li>
    </ul></div></div>
  </section>;
}
