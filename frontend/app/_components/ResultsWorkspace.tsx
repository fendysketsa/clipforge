import type { ReactNode } from "react";
import type { AutoViralScheduleStatus, ClipJob } from "../../types/clip.type";
import { OutputWorkspace } from "./OutputWorkspace";

type ResultsWorkspaceProps = {
  studioView: "results" | "history";
  latestActiveHistoryJob: ClipJob | null;
  cronSchedule: AutoViralScheduleStatus | null;
  jobsRefreshFailed: boolean;
  jobsLoaded: boolean;
  resultJobs: ClipJob[];
  job: ClipJob | null;
  onSelectJob: (job: ClipJob) => void;
  results: ReactNode;
  history: ReactNode;
};

export function ResultsWorkspace({
  studioView,
  latestActiveHistoryJob,
  cronSchedule,
  jobsRefreshFailed,
  jobsLoaded,
  resultJobs,
  job,
  onSelectJob,
  results,
  history,
}: ResultsWorkspaceProps) {
  return (
    <div>
      {latestActiveHistoryJob ? (
        <p className="studioProductionStatus" role="status">
          <strong>{latestActiveHistoryJob.status === "running" ? `Produksi berjalan · ${latestActiveHistoryJob.progress_percent ?? 0}%` : "Produksi mengantre"}</strong>
          {latestActiveHistoryJob.progress_detail ? <span>{latestActiveHistoryJob.progress_detail}</span> : null}
          {studioView === "results" ? <a href="/#history">Lihat riwayat</a> : null}
        </p>
      ) : cronSchedule?.activity?.state === "running" ? (
        <p className="studioProductionStatus" role="status">
          <strong>{cronSchedule.activity.label}</strong><span>{cronSchedule.activity.detail}</span>
        </p>
      ) : null}
      {jobsRefreshFailed && jobsLoaded ? <p className="studioProductionStatus" role="status">Pembaruan riwayat tertunda. Menampilkan data terakhir.</p> : null}
      {!jobsLoaded ? (
        <div className="studioPanelLoading" role="status">
          {jobsRefreshFailed ? "Riwayat produksi belum dapat dimuat. Sistem akan mencoba lagi." : "Memuat status produksi dan hasil…"}
        </div>
      ) : (
        <>
          {studioView === "results" && resultJobs.length ? (
            <label className="studioResultPicker">
              <span>Hasil dari produksi</span>
              <select
                aria-label="Pilih hasil produksi"
                value={job?.clips.length ? job.id : ""}
                onChange={(event) => {
                  const selected = resultJobs.find((item) => item.id === event.target.value);
                  if (selected) onSelectJob(selected);
                }}
              >
                {resultJobs.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.source_title || `Produksi ${item.id.slice(0, 8)}`} · {item.clips.length} video
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          <OutputWorkspace activeView={studioView === "history" ? "history" : "results"}>
            {results}
            {history}
          </OutputWorkspace>
        </>
      )}
    </div>
  );
}
