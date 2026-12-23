"use client";

import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  ChevronRight,
  Clock3,
  FileText,
  Link2,
  Loader2,
  Play,
  RotateCcw,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { API_BASE } from "../../lib/apiClient";
import styles from "./InspirationWorkspace.module.css";

type StageKey = string;
type StageState = { status: string; attempts: number; updated_at?: string; error?: string; label?: string };
type Project = {
  id: string;
  source_url: string;
  status: string;
  options: { niche?: string; duration_seconds?: number; style?: string; language?: string; mode?: string; islamic?: boolean };
  created_at?: string;
  updated_at?: string;
  progress?: { completed: number; total: number; percent: number; current_stage?: string };
  stages: Record<StageKey, StageState>;
};
type Capabilities = {
  enabled: boolean;
  cron_enabled: boolean;
  max_seconds: number;
  similarity_max: number;
  stages: { key: StageKey; label: string }[];
  llm: { configured: boolean; model?: string; message?: string };
};

const statusText: Record<string, string> = {
  draft: "Draf", queued: "Antrean", running: "Diproses", review: "Menunggu review",
  completed: "Selesai", blocked: "Ditahan", failed: "Gagal", cancelled: "Dibatalkan",
  pending: "Belum jalan", skipped: "Dilewati",
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_BASE}/api/inspiration${path}`, { ...init, cache: "no-store" });
  if (response.ok) return response.json() as Promise<T>;
  const payload = await response.json().catch(() => ({}));
  const detail = (payload as { detail?: unknown }).detail;
  if (Array.isArray(detail)) {
    throw new Error(detail.map(item => `${item.loc?.slice(1).join(".") || "Input"} · ${item.msg}`).join(" | "));
  }
  throw new Error(typeof detail === "string" ? detail : `Permintaan gagal (${response.status}).`);
}

const json = (method: string, body: object): RequestInit => ({
  method, headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

function stageTone(status: string) {
  if (status === "completed") return styles.stageDone;
  if (status === "failed") return styles.stageFailed;
  if (status === "running") return styles.stageRunning;
  return styles.stagePending;
}

export function InspirationWorkspace() {
  const [capabilities, setCapabilities] = useState<Capabilities | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [project, setProject] = useState<Project | null>(null);
  const [checkpoint, setCheckpoint] = useState<{ stage: string; checkpoint: Record<string, unknown> } | null>(null);
  const [url, setUrl] = useState("");
  const [niche, setNiche] = useState("islami");
  const [duration, setDuration] = useState(60);
  const [style, setStyle] = useState("2D monokrom");
  const [language, setLanguage] = useState("id");
  const [mode, setMode] = useState("review");
  const [islamic, setIslamic] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const enabled = capabilities?.enabled === true;

  const loadProject = useCallback(async (projectId: string) => {
    if (!projectId) { setProject(null); return; }
    const next = await request<Project>(`/projects/${projectId}`);
    setProject(next);
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [capability, list] = await Promise.all([
        request<Capabilities>(""),
        request<{ projects: Project[] }>("/projects").catch(() => ({ projects: [] as Project[] })),
      ]);
      setCapabilities(capability);
      setProjects(list.projects);
      setError("");
      const chosen = selectedId && list.projects.some(row => row.id === selectedId)
        ? selectedId : list.projects[0]?.id || "";
      setSelectedId(chosen);
      if (chosen) await loadProject(chosen);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Studio Inspirasi belum dapat dimuat.");
    }
  }, [loadProject, selectedId]);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!project || !["running", "queued"].includes(project.status)) return;
    const timer = window.setInterval(() => {
      void loadProject(project.id).catch(() => undefined);
      void request<{ projects: Project[] }>("/projects")
        .then(list => setProjects(list.projects)).catch(() => undefined);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [project, loadProject]);

  const perform = async (key: string, action: () => Promise<unknown>, message: string) => {
    setBusy(key); setError(""); setNotice("");
    try {
      await action();
      setNotice(message);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Tindakan belum berhasil.");
    } finally {
      setBusy("");
    }
  };

  const createProject = () => {
    if (!url.trim()) { setError("Masukkan link sumber terlebih dahulu."); return; }
    void perform("create", async () => {
      const created = await request<Project>("/projects", json("POST", {
        source_url: url.trim(), niche, duration_seconds: duration, style, language, mode, islamic,
      }));
      setSelectedId(created.id);
      setUrl("");
    }, "Project inspirasi dibuat.");
  };

  const runProject = (stage?: StageKey) => {
    if (!project) return;
    void perform(`run:${stage || "all"}`, () => request(`/projects/${project.id}/run`, json("POST", { stage: stage || null, mode })),
      stage ? `Tahap ${stage} masuk antrean ulang.` : "Project masuk antrean proses.");
  };

  const openCheckpoint = (stage: StageKey) => {
    if (!project) return;
    void perform(`check:${stage}`, async () => {
      const result = await request<{ stage: string; checkpoint: Record<string, unknown> }>(`/projects/${project.id}/stages/${stage}`);
      setCheckpoint(result);
    }, "Checkpoint dimuat.");
  };

  return (
    <section className={styles.workspace} aria-label="Studio Inspirasi">
      <header className={styles.hero}>
        <div>
          <span className={styles.eyebrow}><Sparkles size={14} /> STUDIO INSPIRASI</span>
          <h2>Dari satu link menjadi karya orisinal.</h2>
          <p>Ambil ide, struktur, dan pesan. Naskah, karakter, dan visual dibuat baru dari Character Bible sendiri.</p>
        </div>
        <div className={styles.heroBadges}>
          <span><ShieldCheck size={14} /> {enabled ? "Siap dipakai" : "Nonaktif"}</span>
          <span><Clock3 size={14} /> Cron {capabilities?.cron_enabled ? "aktif" : "dijeda"}</span>
          <span><FileText size={14} /> Ambang kemiripan {Math.round((capabilities?.similarity_max ?? 0.18) * 100)}%</span>
        </div>
      </header>

      {!enabled && capabilities ? (
        <p className={styles.notice} role="status">
          Studio Inspirasi sedang nonaktif. Operator dapat mengaktifkannya dengan <code>INSPIRATION_ENABLED=true</code>.
        </p>
      ) : null}
      {capabilities && !capabilities.llm.configured ? (
        <p className={styles.warning} role="status">
          Model AI belum dikonfigurasi: {capabilities.llm.message || "set INSPIRATION_AI_BASE_URL dan INSPIRATION_AI_MODEL."}
        </p>
      ) : null}
      {error ? <p className={styles.error} role="alert">{error}</p> : null}
      {notice ? <p className={styles.notice} role="status">{notice}</p> : null}

      <div className={styles.layout}>
        <section className={styles.panel} aria-labelledby="inspiration-start">
          <h3 id="inspiration-start"><Link2 size={16} /> Mulai dari link</h3>
          <label className={styles.field}>Link sumber
            <input value={url} onChange={event => setUrl(event.target.value)} placeholder="https://www.youtube.com/watch?v=..." inputMode="url" disabled={!enabled} />
          </label>
          <div className={styles.grid2}>
            <label className={styles.field}>Niche
              <select value={niche} onChange={event => setNiche(event.target.value)} disabled={!enabled}>
                <option value="islami">Islami</option>
                <option value="kisah hidup">Kisah hidup</option>
                <option value="edukasi">Edukasi</option>
                <option value="motivasi">Motivasi</option>
                <option value="horor">Horor</option>
              </select>
            </label>
            <label className={styles.field}>Durasi (detik)
              <input type="number" min={15} max={capabilities?.max_seconds ?? 300} value={duration}
                onChange={event => setDuration(Number(event.target.value) || 60)} disabled={!enabled} />
            </label>
            <label className={styles.field}>Gaya visual
              <select value={style} onChange={event => setStyle(event.target.value)} disabled={!enabled}>
                <option>2D monokrom</option>
                <option>2D editorial</option>
                <option>2D kartun</option>
                <option>2D sinematik</option>
              </select>
            </label>
            <label className={styles.field}>Bahasa
              <select value={language} onChange={event => setLanguage(event.target.value)} disabled={!enabled}>
                <option value="id">Indonesia</option>
                <option value="en">English</option>
                <option value="jv">Jawa</option>
                <option value="su">Sunda</option>
              </select>
            </label>
            <label className={styles.field}>Mode
              <select value={mode} onChange={event => setMode(event.target.value)} disabled={!enabled}>
                <option value="review">Review</option>
                <option value="full_auto">Full auto</option>
                <option value="manual">Manual</option>
              </select>
            </label>
            <label className={styles.check}>
              <input type="checkbox" checked={islamic} onChange={event => setIslamic(event.target.checked)} disabled={!enabled} />
              Konten Islami (gate akurasi ketat)
            </label>
          </div>
          <button className={styles.primary} type="button" onClick={createProject} disabled={!enabled || busy === "create"}>
            {busy === "create" ? <Loader2 size={16} className={styles.spin} /> : <Sparkles size={16} />} Buat project
          </button>
        </section>

        <section className={styles.panel} aria-labelledby="inspiration-projects">
          <h3 id="inspiration-projects"><FileText size={16} /> Project ({projects.length})</h3>
          {!projects.length ? <p className={styles.empty}>Belum ada project. Mulai dari satu link di samping.</p> : (
            <ul className={styles.projectList}>
              {projects.map(row => (
                <li key={row.id}>
                  <button type="button" className={row.id === selectedId ? styles.projectActive : styles.projectButton}
                    onClick={() => { setSelectedId(row.id); setCheckpoint(null); void loadProject(row.id).catch(reason => setError(String(reason))); }}>
                    <span>
                      <strong>{row.options?.niche || "umum"} · {row.options?.duration_seconds || 0}s</strong>
                      <small>{row.source_url}</small>
                    </span>
                    <em>{statusText[row.status] || row.status}</em>
                    <ChevronRight size={14} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {project ? (
        <section className={styles.panel} aria-labelledby="inspiration-stages">
          <div className={styles.stageHeader}>
            <h3 id="inspiration-stages"><Play size={16} /> Tahap project</h3>
            <div className={styles.stageActions}>
              <span className={`${styles.statusPill} ${project.status === "completed" ? styles.stageDone : project.status === "failed" ? styles.stageFailed : ""}`}>
                {statusText[project.status] || project.status}
              </span>
              <button type="button" className={styles.secondary} onClick={() => runProject()} disabled={Boolean(busy)}>
                {busy === "run:all" ? <Loader2 size={15} className={styles.spin} /> : <Play size={15} />} Jalankan
              </button>
            </div>
          </div>
          <p className={styles.projectUrl}>{project.source_url}</p>
          {project.progress ? (
            <div className={styles.progressWrap} aria-label="Progres tahap">
              <div className={styles.progressLabel}>
                <span>Progres {project.progress.completed}/{project.progress.total} tahap</span>
                <strong>{project.progress.percent}%</strong>
              </div>
              <div className={styles.progressBar} role="progressbar" aria-valuenow={project.progress.percent}
                aria-valuemin={0} aria-valuemax={100}>
                <span className={styles.progressFill} style={{ width: `${project.progress.percent}%` }} />
              </div>
            </div>
          ) : null}
          <ol className={styles.stageList}>
            {(capabilities?.stages || []).map(({ key, label }) => {
              const state = project.stages[key];
              if (!state) return null;
              return (
                <li key={key} className={stageTone(state.status)}>
                  <span className={styles.stageIndex}>{(capabilities?.stages || []).findIndex(row => row.key === key) + 1}</span>
                  <div className={styles.stageBody}>
                    <strong>{label}</strong>
                    <small>{statusText[state.status] || state.status}
                      {state.attempts ? ` · ${state.attempts} percobaan` : ""}
                      {state.updated_at ? ` · ${new Date(state.updated_at).toLocaleString("id-ID", { timeZone: "Asia/Jakarta" })}` : ""}
                    </small>
                    {state.error ? <em>{state.error}</em> : null}
                  </div>
                  <div className={styles.stageButtons}>
                    {state.status === "completed" ? (
                      <button type="button" onClick={() => openCheckpoint(key)} disabled={Boolean(busy)} title="Lihat checkpoint">
                        <FileText size={14} /> Checkpoint
                      </button>
                    ) : null}
                    <button type="button" onClick={() => runProject(key)} disabled={Boolean(busy)} title="Lanjut ulang dari tahap ini">
                      {state.status === "completed" ? <RotateCcw size={14} /> : <Play size={14} />} Ulang
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>
          {checkpoint ? (
            <div className={styles.checkpoint}>
              <div><CheckCircle2 size={15} /> Checkpoint <strong>{checkpoint.stage}</strong></div>
              <pre>{JSON.stringify(checkpoint.checkpoint, null, 2).slice(0, 6000)}</pre>
            </div>
          ) : null}
        </section>
      ) : null}
    </section>
  );
}
