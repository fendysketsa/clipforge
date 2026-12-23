"use client";

import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { API_BASE } from "../../lib/apiClient";

type RecoveryStatus = {
  active: boolean;
  state: string;
  strike_count: number;
  risk?: "guarded" | "contained_by_upload_hold" | "exposed" | "clear";
  upload_paused?: boolean;
  upload_hold?: { reason?: string; review_on?: string; automatic_resume?: boolean };
  resume_blocked_reason?: string | null;
  emergency_stop?: boolean;
  enforced_visibility?: string;
  public_pause_until?: string | null;
  recovery_plan?: { daily_targets: { private_short: number } };
  scheduled_demotion?: { pending: number; failed?: number; sweeper_running: boolean; scope?: string };
};

const jakartaDate = new Intl.DateTimeFormat("id-ID", {
  dateStyle: "long", timeStyle: "short", timeZone: "Asia/Jakarta",
});

export function ChannelRecoveryStatus() {
  const [status, setStatus] = useState<RecoveryStatus | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    const refresh = async () => {
      try {
        const response = await fetch(`${API_BASE}/api/channel-safety/status`, {
          cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw new Error("Status pemulihan tidak tersedia");
        const data: RecoveryStatus = await response.json();
        if (!controller.signal.aborted) setStatus(data);
      } catch {
        if (!controller.signal.aborted) setStatus(null);
      }
    };
    void refresh();
    const timer = window.setInterval(refresh, 30_000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);

  const publicPause = status?.public_pause_until ? Date.parse(status.public_pause_until) : NaN;
  return (
    <section className="connectionCard" aria-label="Pemulihan RYUUNDY">
      <header>
        <span className="connectionLogo isYoutube"><ShieldCheck size={22} /></span>
        <div><h2>Pemulihan RYUUNDY</h2><p>Perlindungan publikasi dan status jadwal YouTube.</p></div>
      </header>
      <p>{!status ? "Status belum tersedia." : status.emergency_stop ? "Pengiriman YouTube dihentikan."
        : status.state === "awaiting_studio_verification" ? "Perlindungan aktif sambil menunggu verifikasi di Studio."
        : status.active ? status.enforced_visibility === "private" ? "Perlindungan aktif. Upload baru masuk Private."
          : "Perlindungan sumber aktif. Periksa aturan visibilitas upload."
        : status.risk === "exposed" ? "Teguran masih tercatat tanpa perlindungan: upload YouTube ditolak sampai guard diaktifkan."
        : status.upload_paused ? "Perlindungan pemulihan tidak aktif, tetapi upload YouTube dijeda operator."
        : "Perlindungan pemulihan tidak aktif."}</p>
      {status ? <p>Teguran tercatat {status.strike_count} · verifikasi melalui Studio</p> : null}
      {publicPause > Date.now() ? <p>
        Jeda publikasi publik sampai {jakartaDate.format(publicPause)} WIB.
        {status?.active ? " Guard tetap aktif sampai operator memverifikasi status di Studio." : ""}
      </p> : null}
      {status?.upload_paused ? <p>
        Upload YouTube dijeda sampai {status.upload_hold?.review_on || "pemeriksaan berikutnya"}
        {status.upload_hold?.automatic_resume ? "; resume otomatis menyala." : "; resume otomatis mati."}
      </p> : null}
      {status?.resume_blocked_reason ? <p>{status.resume_blocked_reason}</p> : null}
      {status?.scheduled_demotion?.sweeper_running ? <p>
        {status.scheduled_demotion.scope === "copyright_hold_video_ids"
          ? `${status.scheduled_demotion.pending} video terkait teguran menunggu pemeriksaan Private.`
          : `${status.scheduled_demotion.pending} jadwal menunggu pemeriksaan Private pada worker versi lama.`}
        {status.scheduled_demotion.failed ? ` ${status.scheduled_demotion.failed} percobaan terakhir belum berhasil.` : ""}
      </p> : null}
      {status?.recovery_plan && status.active ? <p>
        Target {status.recovery_plan.daily_targets.private_short} Short orisinal Private per hari. Publikasi menunggu persetujuan operator.
      </p> : null}
    </section>
  );
}
