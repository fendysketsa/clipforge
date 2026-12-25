"use client";

import { useCallback, useEffect, useRef, useState } from "react";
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
type CinematicSettings = {
  idea: string; genre: string; seconds: number; style: string; profile: string;
  aspect: string; fps: number; seed: number; director: string; audio: string; demo: boolean;
};
type ComicSettings = { title: string; script: string; seconds: number };
type Project = {
  id: string;
  source_url: string;
  status: string;
  options: { local_idea?: string; niche?: string; duration_seconds?: number; style?: string; language?: string;
    video2d?: { frames: number; audio: boolean };
    mode?: string; islamic?: boolean; cinematic?: CinematicSettings; comic?: ComicSettings; panel_count?: number };
  created_at?: string;
  updated_at?: string;
  progress?: { completed: number; total: number; percent: number; current_stage?: string };
  stages: Record<StageKey, StageState>;
  job?: { message?: string; cancel_requested?: boolean; shots_done?: number; shots_total?: number };
};
type Capabilities = {
  enabled: boolean;
  cron_enabled: boolean;
  max_seconds: number;
  similarity_max: number;
  stages: { key: StageKey; label: string }[];
  llm: { configured: boolean; model?: string; message?: string };
  video2d?: { max_bytes: number };
  cinematic?: { max_seconds: number; demo: { title: string; idea: string } };
  comic?: { max_seconds: number; views: string[]; demo: { title: string; idea: string; script: string } };
};

const statusText: Record<string, string> = {
  draft: "Draf", queued: "Antrean", running: "Diproses", review: "Menunggu review",
  completed: "Selesai", blocked: "Ditahan", failed: "Gagal", cancelled: "Dibatalkan",
  pending: "Belum jalan", skipped: "Dilewati", interrupted: "Terputus · bisa dilanjutkan",
};

const cinematicDefaults: CinematicSettings = {
  idea: "", genre: "drama", seconds: 15, style: "golden", profile: "balanced",
  aspect: "16:9", fps: 24, seed: 1842, director: "auto", audio: "silent", demo: false,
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
  const selection = useRef("");
  const [project, setProject] = useState<Project | null>(null);
  const [checkpoint, setCheckpoint] = useState<{ stage: string; checkpoint: Record<string, unknown> } | null>(null);
  const [source, setSource] = useState("video2d");
  const videoInput = useRef<HTMLInputElement>(null);
  const [film, setFilm] = useState(cinematicDefaults);
  const [comic, setComic] = useState<ComicSettings>({ title: "", script: "", seconds: 300 });
  const [directionText, setDirectionText] = useState("");
  const [idea, setIdea] = useState("");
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
  const converting = source === "video2d";
  const local = source === "idea";
  const cinematic = source === "cinematic";
  const comicMode = source === "comic";
  const selectedFilm = project?.options.cinematic;
  const selectedComic = project?.options.comic;
  const selectedVideo = project?.options.video2d;
  const selectedLocalRender = Boolean(selectedFilm || selectedComic || selectedVideo);
  const active = project?.status === "running" || project?.status === "queued";
  const setFilmField = <K extends keyof CinematicSettings>(key: K, value: CinematicSettings[K]) =>
    setFilm(current => ({ ...current, [key]: value }));

  const loadProject = useCallback(async (projectId: string) => {
    const next = await request<Project>(`/projects/${projectId}`);
    if (selection.current === projectId) setProject(next);
  }, []);

  const selectProject = useCallback((projectId: string) => {
    if (selection.current !== projectId) {
      selection.current = projectId;
      setSelectedId(projectId);
      setProject(null);
      setCheckpoint(null);
      setDirectionText("");
    }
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
      const chosen = list.projects.some(row => row.id === selection.current)
        ? selection.current : list.projects[0]?.id || "";
      selectProject(chosen);
      if (chosen) await loadProject(chosen);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Studio Inspirasi belum dapat dimuat.");
    }
  }, [loadProject, selectProject]);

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
    if (converting) {
      const file = videoInput.current?.files?.[0];
      if (!file || !capabilities?.video2d) {
        setError("Pilih file video MP4 atau MOV.");
        return;
      }
      if (file.size > capabilities.video2d.max_bytes) {
        setError("Ukuran video melebihi 512 MB.");
        return;
      }
      const data = new FormData();
      data.append("video", file);
      void perform("create", async () => {
        const created = await request<Project>("/video2d", { method: "POST", body: data });
        selectProject(created.id);
        if (videoInput.current) videoInput.current.value = "";
      }, "Bandingkan kedua gambar di bawah. Pilih Render video 2D untuk memproses seluruh durasi.");
      return;
    }
    if (comicMode && (!comic.title.trim() || !comic.script.trim())) {
      setError("Masukkan judul dan naskah komik.");
      return;
    }
    if (!comicMode && !(cinematic ? film.idea : local ? idea : url).trim()) {
      setError("Masukkan ide cerita atau link sumber.");
      return;
    }
    void perform("create", async () => {
      const created = await request<Project>("/projects", json("POST", comicMode ? { comic } : cinematic ? { cinematic: film } : {
        ...(local ? { local_idea: idea.trim() } : { source_url: url.trim() }),
        niche, duration_seconds: duration, style, language: local ? "id" : language, mode, islamic,
      }));
      selectProject(created.id);
      setUrl("");
    }, "Project inspirasi dibuat.");
  };

  const runProject = (stage?: StageKey) => {
    if (!project) return;
    void perform(`run:${stage || "all"}`, () => request(`/projects/${project.id}/run`, json("POST", {
      stage: stage || null, ...(selectedLocalRender ? {} : { mode }),
    })),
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
          <h2>Video ke 2D dan studio cerita</h2>
          <p>Ubah tampilan video Anda atau buat animasi baru dari ide, naskah, dan referensi.</p>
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
      {source === "url" && capabilities && !capabilities.llm.configured ? (
        <p className={styles.warning} role="status">
          Model AI belum dikonfigurasi: {capabilities.llm.message || "set INSPIRATION_AI_BASE_URL dan INSPIRATION_AI_MODEL."}
        </p>
      ) : null}
      {error ? <p className={styles.error} role="alert">{error}</p> : null}
      {notice && !(selectedVideo && project?.status === "completed") ? <p className={styles.notice} role="status">{notice}</p> : null}

      <div className={styles.layout}>
        <section className={styles.panel} aria-labelledby="inspiration-start">
          <h3 id="inspiration-start"><Link2 size={16} /> Proyek baru</h3>
          <label className={styles.field}>Jenis proyek
            <select value={source} onChange={event => {
              setSource(event.target.value);
              if (event.target.value === "comic" && capabilities?.comic) {
                const limit = capabilities.comic.max_seconds;
                setComic(current => ({ ...current, seconds: Math.min(current.seconds, limit) }));
              }
            }} disabled={!enabled}>
              <option value="video2d">Video ke 2D · Pertahankan adegan asli</option>
              <option value="url">Link untuk cerita baru</option>
              <option value="idea">Ide lokal · Studio Inspirasi</option>
              {capabilities?.cinematic && <option value="cinematic">Ide lokal · Cinematic Engine</option>}
              {capabilities?.comic && <option value="comic">Naskah lokal · Motion Comic</option>}
            </select>
          </label>
          {converting ? <>
            <p className={styles.empty}>
              Kontur tinta dan warna datar mengikuti adegan asli. Saat render, peralihan adegan diperhalus.
              Kedipan dan gerak bibir mengikuti video Anda.
              Hasil disimpan lokal tanpa publikasi otomatis.
            </p>
            {capabilities && !capabilities.video2d ? (
              <p className={styles.warning}>Backend belum mendukung Video ke 2D. Perbarui layanan ClipForge.</p>
            ) : <label className={styles.field}>Video asli
              <input type="file" accept=".mp4,.mov,video/mp4,video/quicktime" ref={videoInput}
                disabled={!enabled || Boolean(busy)} />
              <small>MP4 atau MOV · hingga 512 MB · {capabilities?.max_seconds ?? 300} detik · hasil hingga 720p</small>
            </label>}
          </> : comicMode && capabilities?.comic ? <>
            <p className={styles.empty}>Panel komik statis dengan kamera halus, transisi, dan narasi Indonesia lokal. Ekspor 1080p, 16:9.</p>
            <button className={styles.secondary} type="button" disabled={!enabled}
              onClick={() => {
                const { demo, max_seconds } = capabilities.comic!;
                setComic({ title: demo.title, script: demo.script, seconds: max_seconds });
              }}>
              Muat demo · {capabilities.comic.demo.title}
            </button>
            <label className={styles.field}>Judul cerita
              <input value={comic.title} maxLength={100} required disabled={!enabled}
                onChange={event => setComic(current => ({ ...current, title: event.target.value }))} />
            </label>
            <label className={styles.field}>Batas durasi (detik)
              <input type="number" min={15} max={capabilities.comic.max_seconds} value={comic.seconds || ""}
                onChange={event => setComic(current => ({ ...current, seconds: Number(event.target.value) }))} disabled={!enabled} />
            </label>
            <label className={styles.field}>Naskah panel
              <textarea value={comic.script} rows={11} maxLength={20000} disabled={!enabled}
                placeholder={"pasar | Pagi di Pasar Pucuk\nNarasi panel pertama.\n\ngambar | Adegan berikutnya\nNarasi panel kedua."}
                onChange={event => setComic(current => ({ ...current, script: event.target.value }))} />
            </label>
            <p className={styles.empty}>
              Pisahkan 2–36 panel dengan baris kosong. Tulis <code>adegan | judul pendek</code>, lalu narasi.
              Pilihan: {capabilities.comic.views.join(", ")}. Pakai <code>gambar</code> untuk panel yang akan diunggah setelah project dibuat.
            </p>
          </> : cinematic ? <>
            <p className={styles.empty}>Film lokal dua tokoh dengan empat shot. Pilih preset untuk berkarya tanpa Ollama.</p>
            {capabilities?.cinematic && <button className={styles.secondary} type="button" disabled={!enabled}
              onClick={() => setFilm({ ...cinematicDefaults, idea: capabilities.cinematic!.demo.idea,
                demo: true, director: "preset", audio: "local_voice" })}>
              Muat demo · {capabilities.cinematic.demo.title}
            </button>}
            <label className={styles.field}>Ide cerita
              <textarea value={film.idea} rows={4} maxLength={1600}
                onChange={event => setFilm(current => ({ ...current, idea: event.target.value, demo: false }))} disabled={!enabled} />
            </label>
            <div className={styles.grid2}>
              <label className={styles.field}>Genre
                <input value={film.genre} maxLength={80} onChange={event => setFilmField("genre", event.target.value)}
                  disabled={!enabled || film.demo} />
              </label>
              <label className={styles.field}>Durasi (detik)
                <input type="number" min={15} max={capabilities?.cinematic?.max_seconds ?? 60} value={film.seconds}
                  onChange={event => setFilmField("seconds", Number(event.target.value))} disabled={!enabled || film.demo} />
              </label>
              <label className={styles.field}>Pencahayaan
                <select value={film.style} onChange={event => setFilmField("style", event.target.value)} disabled={!enabled || film.demo}>
                  <option value="golden">Senja emas</option><option value="daylight">Siang</option>
                  <option value="moody">Fajar</option><option value="night">Malam</option>
                </select>
              </label>
              <label className={styles.field}>Profil ekspor
                <select value={film.profile} onChange={event => setFilmField("profile", event.target.value)} disabled={!enabled}>
                  <option value="low">Draft · 360p</option><option value="balanced">Preview · 720p</option>
                  <option value="high">Full HD · 1080p</option>
                </select>
              </label>
              <label className={styles.field}>Rasio
                <select value={film.aspect} onChange={event => setFilmField("aspect", event.target.value)} disabled={!enabled}>
                  <option>16:9</option><option>9:16</option>
                </select>
              </label>
              <label className={styles.field}>FPS
                <select value={film.fps} onChange={event => setFilmField("fps", Number(event.target.value))} disabled={!enabled}>
                  <option>24</option><option>30</option>
                </select>
              </label>
              <label className={styles.field}>Director
                <select value={film.director} onChange={event => setFilmField("director", event.target.value)} disabled={!enabled || film.demo}>
                  <option value="auto">Ollama lokal</option><option value="preset">Preset tanpa model</option>
                  <option value="manual">Manual · JSON</option>
                </select>
              </label>
              <label className={styles.field}>Audio
                <select value={film.audio} onChange={event => setFilmField("audio", event.target.value)} disabled={!enabled}>
                  <option value="silent">Tanpa audio</option><option value="local_voice">Dialog neural Indonesia · lokal</option>
                </select>
              </label>
              <label className={styles.field}>Seed angin
                <input type="number" min={0} max={2147483647} value={film.seed}
                  onChange={event => setFilmField("seed", Number(event.target.value))} disabled={!enabled} />
              </label>
            </div>
          </> : <>{local ? <label className={styles.field}>Ide cerita
            <textarea value={idea} maxLength={1600} rows={4} onChange={event => setIdea(event.target.value)}
              placeholder="Ceritakan dua tokoh, masalah dan penyelesaiannya." disabled={!enabled} />
          </label> : (<>
          <p className={styles.warning}>
            Mode ini memakai transkrip untuk menulis cerita dengan tokoh dan adegan baru.
            Untuk mempertahankan adegan asli, pilih Video ke 2D dan unggah file.
          </p>
          <label className={styles.field}>Link referensi dengan subtitel
            <input value={url} onChange={event => setUrl(event.target.value)} placeholder="https://www.youtube.com/watch?v=..." inputMode="url" disabled={!enabled} />
          </label></>)}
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
            {!local && <label className={styles.field}>Gaya visual
              <select value={style} onChange={event => setStyle(event.target.value)} disabled={!enabled}>
                <option>2D monokrom</option>
                <option>2D editorial</option>
                <option>2D kartun</option>
                <option>2D sinematik</option>
              </select>
            </label>}
            {!local && <label className={styles.field}>Bahasa
              <select value={language} onChange={event => setLanguage(event.target.value)} disabled={!enabled}>
                <option value="id">Indonesia</option>
                <option value="en">English</option>
                <option value="jv">Jawa</option>
                <option value="su">Sunda</option>
              </select>
            </label>}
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
          </>}
          <button className={styles.primary} type="button" onClick={createProject} disabled={!enabled || Boolean(busy) || (converting && !capabilities?.video2d)}>
            {busy === "create" ? <Loader2 size={16} className={styles.spin} /> : <Sparkles size={16} />}
            {converting ? busy === "create" ? "Menyiapkan pratinjau…" : "Buat pratinjau 2D" : "Buat project"}
          </button>
        </section>

        <section className={styles.panel} aria-labelledby="inspiration-projects">
          <h3 id="inspiration-projects"><FileText size={16} /> Project ({projects.length})</h3>
          {!projects.length ? <p className={styles.empty}>Belum ada proyek.</p> : (
            <ul className={styles.projectList}>
              {projects.map(row => (
                <li key={row.id}>
                  <button type="button" className={row.id === selectedId ? styles.projectActive : styles.projectButton}
                    disabled={Boolean(busy)}
                    onClick={() => { selectProject(row.id); void loadProject(row.id).catch(reason => setError(String(reason))); }}>
                    <span>
                      <strong>{row.options?.niche || "umum"} · {row.options.comic && "maks. "}{row.options?.duration_seconds || 0}s</strong>
                      <small>{row.options.local_idea || row.source_url}</small>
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
              {!(selectedVideo && (active || project.status === "completed")) && <button type="button" className={selectedVideo ? styles.primary : styles.secondary} onClick={() => runProject()} disabled={Boolean(busy) || (selectedLocalRender && active)}>
                {busy === "run:all" ? <Loader2 size={15} className={styles.spin} /> : <Play size={15} />}
                {selectedLocalRender && ["interrupted", "failed", "cancelled"].includes(project.status) ? "Lanjutkan" : selectedVideo ? "Render video 2D" : "Jalankan"}
              </button>}
              {selectedLocalRender && active && <button type="button" className={styles.secondary}
                onClick={() => void perform("cancel", () => request(`/projects/${project.id}/cancel`, { method: "POST" }), "Pembatalan diminta.")}
                disabled={Boolean(busy) || project.job?.cancel_requested}>
                Batalkan
              </button>}
            </div>
          </div>
          <p className={styles.projectUrl}>{selectedLocalRender ? project.options.local_idea : project.source_url}</p>
          {project.source_url && <p className={styles.warning}>
            Proyek ini membuat cerita baru dari link. Untuk mengubah video yang sama, unggah file asli di Video ke 2D.
          </p>}
          {selectedVideo && <>
            <p className={styles.empty}>{project.options.duration_seconds} detik · {selectedVideo.frames} frame · {selectedVideo.audio ? "Audio asli" : "Tanpa audio"}</p>
            <div className={styles.framePair}>
              {(["original", "cel"] as const).map(view => (
                <figure key={view}>
                  <figcaption>{view === "original" ? "Asli" : "Pratinjau 2D"}</figcaption>
                  <img alt={view === "original" ? "Frame video asli" : "Frame yang sama dengan kontur dan warna datar"}
                    src={`${API_BASE}/api/inspiration/projects/${project.id}/frame/${view}`} />
                </figure>
              ))}
            </div>
          </>}
          {selectedLocalRender && project.job?.message && (
            <p className={styles.empty} role="status">
              {project.job.message}
              {project.job.shots_total ? ` · ${project.job.shots_done ?? 0}/${project.job.shots_total} ${selectedVideo ? "frame" : selectedComic ? "panel" : "shot"}` : ""}
            </p>
          )}
          {selectedComic && (
            <div className={styles.checkpoint}>
              <button className={styles.secondary} type="button" disabled={!enabled || Boolean(busy)}
                onClick={() => { setComic(selectedComic); setSource("comic"); }}>
                Salin naskah ke project baru
              </button>
              <form key={project.id} onSubmit={event => {
                event.preventDefault();
                const form = event.currentTarget;
                const data = new FormData(form);
                const panel = Number(data.get("panel"));
                data.delete("panel");
                void perform("artwork", async () => {
                  await request(`/projects/${project.id}/comic/artwork/${panel}`, { method: "PUT", body: data });
                  setCheckpoint(null);
                  form.reset();
                }, `Ilustrasi panel ${panel} disimpan.`);
              }}>
                <div className={styles.grid2}>
                  <label className={styles.field}>Nomor panel
                    <input name="panel" type="number" min={1} max={project.options.panel_count} defaultValue={1}
                      required disabled={active || Boolean(busy)} />
                  </label>
                  <label className={styles.field}>Ilustrasi sendiri (opsional)
                    <input name="image" type="file" accept="image/jpeg,image/png,image/webp" required
                      disabled={active || Boolean(busy)} />
                  </label>
                </div>
                <p className={styles.empty}>JPEG, PNG, atau WebP, maks. 12 MB. Gambar dipotong ke rasio 16:9 dari tengah.</p>
                <button type="submit" className={styles.secondary} disabled={active || Boolean(busy)}>Simpan ilustrasi panel</button>
              </form>
            </div>
          )}
          {selectedFilm?.director === "manual" && !selectedFilm.demo && (
            <div className={styles.checkpoint}>
              <button type="button" className={styles.secondary} disabled={active || Boolean(busy)}
                onClick={() => void perform("direction", async () => {
                  const direction = await request(`/projects/${project.id}/cinematic/direction`);
                  setDirectionText(JSON.stringify(direction, null, 2));
                }, "Arah manual dimuat.")}>
                Buka arah manual
              </button>
              {directionText && <>
                <label className={styles.field}>Arah manual (JSON)
                  <textarea rows={12} value={directionText} onChange={event => setDirectionText(event.target.value)} disabled={active} />
                </label>
                <button type="button" className={styles.secondary} disabled={active || Boolean(busy)}
                  onClick={() => void perform("save-direction", () => request(`/projects/${project.id}/cinematic/direction`,
                    json("PUT", JSON.parse(directionText))), "Arah manual disimpan.")}>Simpan arah</button>
              </>}
            </div>
          )}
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
          {project.stages.qc?.status === "completed" && (!selectedLocalRender || project.status === "completed") && <>
            <video controls playsInline preload="metadata" style={{ width: "100%", minWidth: 0, maxHeight: 480 }}
              poster={selectedVideo ? `${API_BASE}/api/inspiration/projects/${project.id}/frame/cel` : undefined}
              key={`${project.id}-${project.stages.qc.updated_at}`}
              src={`${API_BASE}/api/inspiration/projects/${project.id}/video`} />
            {selectedLocalRender && <a className={styles.secondary}
              href={`${API_BASE}/api/inspiration/projects/${project.id}/video?download=true`}>Unduh MP4</a>}
          </>}
          <ol className={styles.stageList}>
            {Object.entries(project.stages).map(([key, state], index) => {
              const label = state.label || key;
              return (
                <li key={key} className={stageTone(state.status)}>
                  <span className={styles.stageIndex}>{index + 1}</span>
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
                    <button type="button" onClick={() => runProject(key)} disabled={Boolean(busy) || (selectedLocalRender && active)} title="Lanjut ulang dari tahap ini">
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
