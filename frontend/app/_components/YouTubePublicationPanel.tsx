"use client";

import { useEffect, useState } from "react";
import { CalendarClock } from "lucide-react";
import { API_BASE } from "../../lib/apiClient";

type Entry = {
  id: string;
  title: string;
  state: string;
  reason?: string;
  scheduled_at?: string;
  native_confirmed?: boolean;
};
type Verification = Entry & { review_key: string; privacy: string };
type Queue = {
  oauth_configured: boolean;
  worker_running: boolean;
  gate: string;
  last_error: string;
  studio_verified_until?: string;
  intake?: Record<string, number>;
  videos: Entry[];
};
type Audit = { counts: Record<string, number>; videos: Entry[] };
const labels: Record<string, string> = {
  DRAFT: "Draf",
  COPYRIGHT_REVIEW: "Tinjau hak cipta",
  QUALITY_REVIEW: "Tinjau kualitas",
  APPROVED: "Disetujui",
  UPLOADED_PRIVATE: "Sudah Private",
  SCHEDULED: "Terjadwal",
  PUBLISHING: "Sedang menerbitkan",
  PUBLISHED: "Terbit terverifikasi",
  FAILED: "Menunggu pemulihan",
  BLOCKED: "Ditahan",
};

function dateLabel(value: string) {
  return new Date(value).toLocaleString("id-ID", { timeZone: "Asia/Jakarta", dateStyle: "medium", timeStyle: "short" });
}

async function request<T>(path = "", body?: object): Promise<T> {
  const response = await fetch(`${API_BASE}/api/youtube/private-publication${path}`, {
    method: body ? "POST" : "GET",
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
    signal: AbortSignal.timeout(120_000),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.detail || "Antrean publikasi belum bisa diakses.");
  return payload as T;
}

export function YouTubePublicationPanel() {
  const [queue, setQueue] = useState<Queue | null>(null);
  const [audit, setAudit] = useState<Audit | null>(null);
  const [video, setVideo] = useState<Verification | null>(null);
  const [identity, setIdentity] = useState("");
  const [evidence, setEvidence] = useState("");
  const [history, setHistory] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [refreshChannel, setRefreshChannel] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    const refresh = () => { void request<Queue>().then(value => {
      if (active) setQueue(value);
    }).catch(() => {
      if (active) setQueue(null);
    }); };
    refresh();
    const timer = window.setInterval(refresh, 30_000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try { await action(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "Permintaan gagal."); }
    finally { setBusy(false); }
  }

  async function inspect(id: string) {
    setIdentity(id);
    setVideo(null);
    setConfirmed(false);
    setHistory("");
    setEvidence("");
    setVideo(await request<Verification>(`/videos/${encodeURIComponent(id)}`));
  }

  return (
    <section className="communityPanel" aria-label="Antrean publikasi Short YouTube">
      <header className="communityHeading"><CalendarClock size={20} />
        <div><h3>Antrean publikasi Short YouTube</h3><p>Dua slot per hari · 12.00 dan 19.00 WIB</p></div>
      </header>
      <p role="status">{queue ? queue.gate || queue.last_error || (queue.worker_running ? "Worker jadwal aktif" : "Worker belum aktif")
        : "Antrean belum tersedia."}</p>
      {queue && !queue.oauth_configured ? <p>OAuth YouTube untuk publikasi belum dikonfigurasi.</p> : null}
      {queue?.studio_verified_until ? <p>Verifikasi channel berlaku sampai {dateLabel(queue.studio_verified_until)} WIB.</p> : null}
      {queue?.intake && Object.keys(queue.intake).length ? <p>
        {Object.entries(queue.intake).map(([stage, count]) => `${labels[stage] || stage} ${count}`).join(" · ")}
      </p> : null}
      <div className="communityActions">
        <button type="button" className="uiButton" disabled={busy || !queue?.oauth_configured} onClick={() => run(async () => {
          setAudit(await request<Audit>("/audit"));
        })}>Audit video Private</button>
        <button type="button" className="uiButton" disabled={busy || !queue?.oauth_configured}
          onClick={() => { setRefreshChannel(value => !value); setConfirmed(false); setEvidence(""); setVideo(null); }}>
          Verifikasi status channel
        </button>
      </div>
      {refreshChannel ? <form className="communityReconcile" onSubmit={event => {
        event.preventDefault();
        void run(async () => {
          await request("/channel-review", { studio_checked: confirmed, evidence_reference: evidence });
          setQueue(await request<Queue>());
          setRefreshChannel(false);
          setMessage("Verifikasi channel tersimpan. Antrean yang sudah disetujui diperiksa kembali.");
        });
      }}>
        <label>Catatan pemeriksaan Studio<input value={evidence} minLength={8} required onChange={event => setEvidence(event.target.value)} /></label>
        <label><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />
          Saya sudah memeriksa status teguran dan pembatasan channel di Studio.</label>
        <button type="submit" className="uiButton" disabled={busy || !confirmed}>Simpan verifikasi channel</button>
      </form> : <form className="communityReconcile" onSubmit={event => {
        event.preventDefault();
        void run(() => inspect(identity.trim()));
      }}>
        <label>ID video Private<input value={identity} pattern="[A-Za-z0-9_-]{11}" required onChange={event => setIdentity(event.target.value)} /></label>
        <button type="submit" className="uiButton" disabled={busy || !queue?.oauth_configured}>Periksa video</button>
      </form>}
      {audit ? <details open className="communityHistory">
        <summary>{audit.videos.length} entri Private dan entri yang perlu dicocokkan</summary>
        <ul>{audit.videos.map(row => <li key={row.id}>
          <button type="button" className="uiButton" disabled={busy} onClick={() => {
            setRefreshChannel(false);
            void run(() => inspect(row.id));
          }}>{row.title || row.id}</button>
          <span>{labels[row.state] || row.state}{row.reason ? ` · ${row.reason}` : ""}</span>
        </li>)}</ul>
      </details> : null}
      {video ? <div>
        <p><strong>{video.title || video.id}</strong> · {video.reason || (video.privacy !== "private" ? "Video sudah tayang." : "Menunggu persetujuan publikasi")}</p>
        <a href={`https://studio.youtube.com/video/${video.id}/edit`} target="_blank" rel="noreferrer">Periksa Checks di Studio</a>
      </div> : null}
      {video?.review_key && video.privacy === "private" ? <form className="communitySettings" onSubmit={event => {
        event.preventDefault();
        void run(async () => {
          await request(`/videos/${video.id}/approve`, {
            original_confirmed: confirmed, quality_confirmed: confirmed,
            studio_checks_clear: confirmed, channel_status_checked: confirmed,
            previously_public: history === "published", evidence_reference: evidence, review_key: video.review_key,
          });
          setQueue(await request<Queue>());
          setVideo(null);
          setMessage("Persetujuan tersimpan. Worker akan mengambil slot yang tersedia.");
        });
      }}>
        <label>Riwayat publikasi<select value={history} onChange={event => setHistory(event.target.value)} required>
          <option value="">Pilih dari bukti Studio</option><option value="never">Belum pernah Publik</option><option value="published">Pernah Publik</option>
        </select></label>
        <label>Catatan hak aset dan Checks<input value={evidence} minLength={8} required onChange={event => setEvidence(event.target.value)} /></label>
        <label className="communityEngagementToggle"><input type="checkbox" checked={confirmed}
          onChange={event => setConfirmed(event.target.checked)} />
          <span>Saya menyetujui publikasi Short orisinal ini. Hak aset, QC, Checks dan status channel sudah saya periksa.</span>
        </label>
        <button type="submit" className="uiButton" disabled={busy || !confirmed || !history}>Setujui publikasi otomatis</button>
      </form> : null}
      {queue?.videos.length ? <details className="communityHistory" open><summary>Jadwal dan hasil publikasi</summary>
        <ul>{queue.videos.map(row => <li key={row.id}>
          <strong>{row.title || row.id}</strong>
          <span>{labels[row.state] || row.state}{row.scheduled_at ? ` · ${dateLabel(row.scheduled_at)} WIB` : ""}
            {row.native_confirmed ? " · Jadwal YouTube terverifikasi" : ""}
            {row.reason ? ` · ${row.reason}` : ""}</span>
        </li>)}</ul>
      </details> : null}
      {message ? <p role="status">{message}</p> : null}
    </section>
  );
}
