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
type V6Settings = { script: string; visual_direction?: string; planner: "ollama" | "authored"; max_seconds: number; target_seconds?: number; aspect: string; fps: number };
type V6Readiness = {
  hardware: { cpu_threads: number; cpu_percent: number | null; ram_available_mib: number | null; disk_free_mib: number;
    gpus: { name: string; free_mib: number; total_mib: number }[] };
  preview: { installed: boolean; error?: string };
  model: { ready: boolean; name?: string; license?: string; error?: string } | null;
};
type RigCatalog = { enabled: boolean; actors: { id: string; name: string; anatomy: string; has_kit: boolean; source?: "uploaded" | "template" | null }[] };
type SceneCue = { actor: string; start: number; end: number };
type SceneBoard = {
  id: string; title: string; location: string; purpose: string; plates: string[]; actors: string[];
  time_of_day?: string | null; atmosphere?: string | null; frames: number;
  direction?: Partial<Record<"staging" | "visual_motif" | "light" | "sound" | "continuity", string | null>> | null;
  actions: (SceneCue & { id: string; kind: string; target?: string | null; emotion?: string | null; recipient?: string | null })[];
  dialogue: (SceneCue & { text: string; number: number; recorded: boolean })[];
};
type ImageBoard = {
  rigged: boolean;
  fps: number;
  scenes: SceneBoard[];
  shots: { number: number; scene: string; framing: string; purpose: string; subject?: string | null }[];
};
const imageSamples = { first: "Awal", middle: "Tengah", last: "Akhir" };
const directionLabels = {
  staging: "Aksi dan reaksi", visual_motif: "Motif visual", light: "Cahaya",
  sound: "Rencana suara", continuity: "Kontinuitas",
} as const;
type Project = {
  id: string;
  source_url: string;
  status: string;
  options: { local_idea?: string; niche?: string; duration_seconds?: number; style?: string; language?: string;
    video2d?: { frames: number; audio: boolean };
    mode?: string; islamic?: boolean; cinematic?: CinematicSettings; comic?: ComicSettings; panel_count?: number;
    animation_v6?: Omit<V6Settings, "script" | "visual_direction">; rig_preview?: boolean };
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
  animation_v6?: { max_seconds: number };
};

const statusText: Record<string, string> = {
  draft: "Draf", queued: "Antrean", running: "Diproses", review: "Menunggu review",
  completed: "Selesai", blocked: "Ditahan", failed: "Gagal", cancelled: "Dibatalkan",
  pending: "Belum jalan", skipped: "Dilewati", interrupted: "Terputus · bisa dilanjutkan",
  needs_review: "Perlu review",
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

function SceneBreakdown({ scene, fps }: { scene: SceneBoard; fps: number }) {
  const seconds = (frames: number) => (frames / fps).toLocaleString("id-ID", { maximumFractionDigits: 2 });
  const span = (cue: SceneCue) => `${seconds(cue.start)}–${seconds(cue.end)} dtk`;
  return (
    <details className={styles.sceneBreakdown} open>
      <summary>Detail naskah · {scene.title} · {seconds(scene.frames)} dtk</summary>
      <p>{[scene.location, scene.time_of_day, scene.atmosphere].filter(Boolean).join(" · ")}</p>
      <p>{scene.purpose}</p>
      {scene.actors.length > 0 && <p><strong>Pemeran:</strong> {scene.actors.join(", ")}</p>}
      {scene.direction && (Object.keys(directionLabels) as (keyof typeof directionLabels)[]).map(key => (
        scene.direction?.[key] && <p key={key}><strong>{directionLabels[key]}:</strong> {scene.direction[key]}</p>
      ))}
      {scene.actions.length > 0 && <>
        <strong>Aksi terjadwal</strong>
        <ul>
          {scene.actions.map(cue => <li key={cue.id}>
            {span(cue)} · {cue.actor}: {cue.kind.replaceAll("_", " ")}
            {cue.target ? ` → ${cue.target}` : ""}{cue.recipient ? ` → ${cue.recipient}` : ""}
            {cue.emotion ? ` · ${cue.emotion}` : ""}
          </li>)}
        </ul>
      </>}
      {scene.dialogue.length > 0 && <>
        <strong>Dialog</strong>
        <ul>
          {scene.dialogue.map((line, index) => <li key={index}>
            {span(line)} · {line.actor}: “{line.text}”
          </li>)}
        </ul>
      </>}
    </details>
  );
}

function DialogueRecording({ scene, base, disabled, revision, save }: {
  scene: SceneBoard; base: string; disabled: boolean; revision: number;
  save: (path: string, request: RequestInit, message: string) => void;
}) {
  const [number, setNumber] = useState(1);
  const line = scene.dialogue.find(row => row.number === number);
  if (!line) return null;
  const path = `${base}/dialogue-audio/${scene.id}/${line.number}`;
  return (
    <details className={styles.sceneBreakdown}>
      <summary>Rekaman dialog dan gerak bibir</summary>
      <form key={line.number} onSubmit={event => {
        event.preventDefault();
        save(path, { method: "PUT", body: new FormData(event.currentTarget) }, "Rekaman terpasang pada cue dialog.");
      }}>
        <label className={styles.field}>Baris dialog
          <select value={line.number} onChange={event => setNumber(Number(event.target.value))} disabled={disabled}>
            {scene.dialogue.map(row => <option key={row.number} value={row.number}>
              {row.actor}: {row.text}{row.recorded ? " · rekaman siap" : ""}
            </option>)}
          </select>
        </label>
        <label className={styles.field}>Rekaman WAV PCM 16-bit
          <input name="audio" type="file" accept=".wav,audio/wav,audio/x-wav" required disabled={disabled} />
          <small>Maksimal 12 MB. Pilih rekaman yang muat dalam durasi cue; jeda rekaman dipertahankan.</small>
        </label>
        <button type="submit" className={styles.secondary} disabled={disabled}>Terapkan rekaman</button>
        {line.recorded && <button type="button" className={styles.secondary} disabled={disabled}
          onClick={() => save(path, { method: "DELETE" }, "Rekaman dilepas dari cue.")}>Lepas rekaman</button>}
      </form>
      {line.recorded && <audio controls preload="none" key={`${line.number}-${revision}`}
        aria-label={`Rekaman dialog ${line.actor}`} src={`${API_BASE}/api/inspiration${path}?v=${revision}`} />}
    </details>
  );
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
  const [v6, setV6] = useState<V6Settings>({ script: "", planner: "ollama", max_seconds: 60, aspect: "16:9", fps: 24 });
  const [autoCast, setAutoCast] = useState(true);
  const [v6Story, setV6Story] = useState("");
  const [v6Readiness, setV6Readiness] = useState<V6Readiness | null>(null);
  const [directionText, setDirectionText] = useState("");
  const [storyboardText, setStoryboardText] = useState("");
  const [rigCatalog, setRigCatalog] = useState<RigCatalog | null>(null);
  const [rigActor, setRigActor] = useState("");
  const [rigText, setRigText] = useState("");
  const [imageBoard, setImageBoard] = useState<ImageBoard | null>(null);
  const [imageShot, setImageShot] = useState(1);
  const [imageSample, setImageSample] = useState<keyof typeof imageSamples>("middle");
  const [imageRevision, setImageRevision] = useState(0);
  const [previewShot, setPreviewShot] = useState(0);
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
  const v6Mode = source === "animation_v6";
  const selectedFilm = project?.options.cinematic;
  const selectedComic = project?.options.comic;
  const selectedVideo = project?.options.video2d;
  const selectedV6 = project?.options.animation_v6;
  const viewedShot = imageBoard?.shots.find(shot => shot.number === imageShot);
  const viewedScene = imageBoard?.scenes.find(scene => scene.id === viewedShot?.scene);
  const selectedLocalRender = Boolean(selectedFilm || selectedComic || selectedVideo || selectedV6);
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
      setStoryboardText("");
      setRigCatalog(null);
      setRigActor("");
      setRigText("");
      setImageBoard(null);
      setImageShot(1);
      setImageSample("middle");
      setPreviewShot(0);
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
    if (v6Mode) {
      if (v6.script.trim().length < 8) {
        setError("Masukkan naskah lokal.");
        return;
      }
      if (v6.planner === "authored" && !v6Story.trim()) {
        setError("Masukkan storyboard V6 yang sudah diarahkan.");
        return;
      }
      void perform("create", async () => {
        let story: unknown;
        if (v6Story.trim()) {
          try { story = JSON.parse(v6Story); }
          catch { throw new Error("Storyboard V6 bukan JSON yang valid."); }
        }
        const created = await request<Project>("/projects?plan_only=true",
          json("POST", { animation_v6: { ...v6, story }, auto_cast: autoCast }));
        selectProject(created.id);
      }, "Proyek V6 tersimpan. Setelah storyboard siap, tinjau Image View lalu render animatik.");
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

  const runProject = (stage?: StageKey, planOnly = false) => {
    if (!project) return;
    if (selectedV6) setPreviewShot(0);
    void perform(`run:${stage || "all"}`, () => request(`/projects/${project.id}/run`, json("POST", {
      stage: stage || null, ...(selectedV6 ? { plan_only: planOnly } : selectedLocalRender ? {} : { mode }),
    })),
      stage ? `Tahap ${stage} masuk antrean ulang.` : planOnly ? "Storyboard masuk antrean." : "Project masuk antrean proses.");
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
              if (event.target.value === "animation_v6" && capabilities?.animation_v6) {
                const limit = capabilities.animation_v6.max_seconds;
                setV6(current => ({ ...current, max_seconds: Math.min(current.max_seconds, limit) }));
              }
            }} disabled={!enabled}>
              <option value="video2d">Video ke 2D · Pertahankan adegan asli</option>
              <option value="url">Link untuk cerita baru</option>
              <option value="idea">Ide lokal · Studio Inspirasi</option>
              {capabilities?.cinematic && <option value="cinematic">Ide lokal · Cinematic Engine</option>}
              {capabilities?.comic && <option value="comic">Naskah lokal · Motion Comic</option>}
              {capabilities?.animation_v6 && <option value="animation_v6">Animasi V6 · Storyboard dan animatik</option>}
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
          </> : v6Mode && capabilities?.animation_v6 ? <>
            <p className={styles.empty}>Susun storyboard lokal, tinjau komposisi di Image View, lalu render animatik. Kit karakter dan gambar latar dapat ditambahkan untuk pratinjau sinematik.</p>
            <label className={styles.field}>Naskah
              <textarea value={v6.script} rows={8} maxLength={16000}
                onChange={event => setV6(current => ({ ...current, script: event.target.value }))} disabled={!enabled} />
            </label>
            <div className={styles.grid2}>
              <label className={styles.field}>Perencana
                <select value={v6.planner} onChange={event => setV6(current => ({
                  ...current, planner: event.target.value === "authored" ? "authored" : "ollama",
                }))} disabled={!enabled}>
                  <option value="ollama">Otomatis · Ollama lokal</option>
                  <option value="authored">Manual · JSON storyboard</option>
                </select>
              </label>
              <label className={styles.field}>Batas durasi (detik)
                <input type="number" min={1} max={capabilities.animation_v6.max_seconds} value={v6.max_seconds}
                  onChange={event => setV6(current => ({ ...current, max_seconds: Number(event.target.value) }))} disabled={!enabled} />
              </label>
              <label className={styles.field}>Target durasi pasti (opsional)
                <input type="number" min={1} max={v6.max_seconds} value={v6.target_seconds ?? ""}
                  onChange={event => setV6(current => ({
                    ...current, target_seconds: event.target.value ? Number(event.target.value) : undefined,
                  }))} disabled={!enabled} />
              </label>
              <label className={styles.field}>Rasio
                <select value={v6.aspect} onChange={event => setV6(current => ({ ...current, aspect: event.target.value }))} disabled={!enabled}>
                  <option>16:9</option><option>9:16</option>
                </select>
              </label>
              <label className={styles.field}>FPS
                <select value={v6.fps} onChange={event => setV6(current => ({ ...current, fps: Number(event.target.value) }))} disabled={!enabled}>
                  <option>24</option><option>30</option>
                </select>
              </label>
            </div>
            {v6.planner === "ollama" && <label className={styles.field}>Arahan visual (opsional)
              <textarea value={v6.visual_direction ?? ""} rows={3} maxLength={500}
                placeholder="Contoh: mulai dengan siluet, pakai pantulan sebagai motif, tutup dengan close-up reaksi."
                onChange={event => setV6(current => ({ ...current, visual_direction: event.target.value }))} disabled={!enabled} />
            </label>}
            <label className={styles.field}>
              <span><input type="checkbox" checked={autoCast} disabled={!enabled}
                onChange={event => setAutoCast(event.target.checked)} /> Pilihkan kit karakter lokal</span>
              <small>Template manusia dewasa dan rubah. Pemeran lain perlu kit yang sesuai.</small>
            </label>
            <label className={styles.field}>{v6.planner === "authored" ? "Storyboard V6 (JSON)" : "Storyboard cadangan (JSON, opsional)"}
              <textarea value={v6Story} rows={4} onChange={event => setV6Story(event.target.value)} disabled={!enabled} />
            </label>
            <button type="button" className={styles.secondary} disabled={!enabled || Boolean(busy)}
              onClick={() => void perform("v6-ready", async () => {
                setV6Readiness(await request<V6Readiness>("/animation-v6/readiness?check_model=true"));
              }, "Pemeriksaan perangkat selesai.")}>Cek model dan perangkat lokal</button>
            {v6Readiness && <div className={styles.checkpoint}>
              <p>{v6Readiness.preview.installed ? "Renderer siap" : v6Readiness.preview.error} · {v6Readiness.hardware.cpu_threads} thread CPU
                {v6Readiness.hardware.cpu_percent != null && ` (${v6Readiness.hardware.cpu_percent}%)`}
                {" · "}RAM bebas {v6Readiness.hardware.ram_available_mib ?? "–"} MiB · Disk bebas {v6Readiness.hardware.disk_free_mib} MiB</p>
              <p>{v6Readiness.hardware.gpus.map(gpu => `${gpu.name}: ${gpu.free_mib}/${gpu.total_mib} MiB`).join(" · ") || "GPU tidak terdeteksi · perencanaan CPU"}</p>
              <p>{v6Readiness.model?.ready ? `${v6Readiness.model.name} · ${v6Readiness.model.license}` : v6Readiness.model?.error}</p>
            </div>}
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
            {converting ? busy === "create" ? "Menyiapkan pratinjau…" : "Buat pratinjau 2D" : v6Mode ? "Susun storyboard" : "Buat project"}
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
              {selectedV6 && project.stages.blocking?.status !== "completed" && <button type="button"
                className={styles.secondary} onClick={() => runProject(undefined, true)} disabled={active || Boolean(busy)}>
                Susun storyboard saja
              </button>}
              {!(selectedVideo && (active || project.status === "completed")) && <button type="button" className={selectedVideo ? styles.primary : styles.secondary} onClick={() => runProject()} disabled={Boolean(busy) || (selectedLocalRender && active)}>
                {busy === "run:all" ? <Loader2 size={15} className={styles.spin} /> : <Play size={15} />}
                {selectedLocalRender && ["interrupted", "failed", "cancelled"].includes(project.status) ? "Lanjutkan" : selectedVideo ? "Render video 2D" : selectedV6 ? "Render animatik" : "Jalankan"}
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
          {selectedV6 && (
            <div className={styles.checkpoint}>
              <button type="button" className={styles.secondary} disabled={active || Boolean(busy)}
                onClick={() => void perform("v6-storyboard", async () => {
                  const story = await request(`/projects/${project.id}/animation-v6/storyboard`);
                  if (selection.current === project.id) setStoryboardText(JSON.stringify(story, null, 2));
                }, "Storyboard V6 dimuat.")}>Buka storyboard V6</button>
              {storyboardText && <>
                <label className={styles.field}>Storyboard V6 (JSON)
                  <textarea rows={12} value={storyboardText} onChange={event => setStoryboardText(event.target.value)} disabled={active} />
                </label>
                <button type="button" className={styles.secondary} disabled={active || Boolean(busy)}
                  onClick={() => void perform("v6-save-storyboard", async () => {
                    let story: object;
                    try { story = JSON.parse(storyboardText); }
                    catch { throw new Error("Storyboard V6 bukan JSON yang valid."); }
                     await request(`/projects/${project.id}/animation-v6/storyboard`, json("PUT", story));
                     setCheckpoint(null);
                     setImageBoard(null);
                     setRigCatalog(null);
                    setPreviewShot(0);
                  }, "Storyboard manual disimpan. Jalankan ulang untuk memperbarui animatik.")}>Simpan storyboard</button>
              </>}
              <button type="button" className={styles.secondary} disabled={active || Boolean(busy)}
                onClick={() => void perform("v6-rigs", async () => {
                  const catalog = await request<RigCatalog>(`/projects/${project.id}/animation-v6/rigs`);
                  if (selection.current !== project.id) return;
                  setRigCatalog(catalog);
                  setRigActor(catalog.actors[0]?.id ?? "");
                  setRigText("");
                }, "Kit karakter dimuat.")}>Kelola kit karakter</button>
              {rigCatalog && <>
                {rigCatalog.actors.length ? <>
                  <label className={styles.field}>Karakter
                    <select value={rigActor} onChange={event => { setRigActor(event.target.value); setRigText(""); }}
                      disabled={active || Boolean(busy)}>
                      {rigCatalog.actors.map(actor => <option key={actor.id} value={actor.id}>
                        {actor.name} · {actor.anatomy} {actor.source === "template" ? "· kit otomatis" : actor.has_kit ? "· kit siap" : "· belum ada kit"}
                      </option>)}
                    </select>
                  </label>
                  <button type="button" className={styles.secondary} disabled={Boolean(busy) || !rigCatalog.actors.find(actor => actor.id === rigActor)?.has_kit}
                    onClick={() => void perform("load-rig", async () => {
                      const kit = await request(`/projects/${project.id}/animation-v6/rigs/${rigActor}`);
                      setRigText(JSON.stringify(kit, null, 2));
                    }, "Kit dibuka.")}>Buka kit tersimpan</button>
                  <label className={styles.field}>Kit vektor (JSON)
                    <textarea rows={7} value={rigText} onChange={event => setRigText(event.target.value)} disabled={active} />
                  </label>
                  <label className={styles.field}>Atau buka file kit
                    <input type="file" accept=".json,application/json" disabled={active || Boolean(busy)}
                      onChange={event => {
                        const file = event.target.files?.[0];
                        if (file) void perform("rig-file", async () => setRigText(await file.text()), "File kit dimuat.");
                      }} />
                  </label>
                  <button type="button" className={styles.secondary} disabled={active || Boolean(busy) || !rigText.trim()}
                    onClick={() => void perform("save-rig", async () => {
                      let kit: object;
                      try { kit = JSON.parse(rigText); }
                      catch { throw new Error("Kit karakter bukan JSON yang valid."); }
                      await request(`/projects/${project.id}/animation-v6/rigs/${rigActor}`, json("PUT", kit));
                      setRigCatalog(await request<RigCatalog>(`/projects/${project.id}/animation-v6/rigs`));
                      setCheckpoint(null);
                      setImageRevision(current => current + 1);
                    }, "Kit dan overlap pivot sudah divalidasi.")}>Simpan kit</button>
                </> : <p className={styles.empty}>Tidak ada karakter aktif di storyboard.</p>}
                <button type="button" className={styles.secondary}
                  disabled={active || Boolean(busy) || (!project.options.rig_preview && rigCatalog.actors.some(actor => !actor.has_kit))}
                  onClick={() => void perform("rig-preview", async () => {
                    const enabled = !project.options.rig_preview;
                    await request(`/projects/${project.id}/animation-v6/rig-preview?enabled=${enabled}`, { method: "PUT" });
                    setCheckpoint(null);
                    setPreviewShot(0);
                    setImageBoard(null);
                  }, "Mode pratinjau berubah. Jalankan proyek untuk merender.")}>
                  {project.options.rig_preview ? "Kembali ke blocking" : "Aktifkan pratinjau rig"}
                </button>
              </>}
              <button type="button" className={styles.secondary} disabled={Boolean(busy)}
                onClick={() => void perform("image-view", async () => {
                  const board = await request<ImageBoard>(`/projects/${project.id}/animation-v6/image-view`);
                  if (selection.current !== project.id) return;
                  setImageBoard(board);
                  setImageShot(current => board.shots.some(shot => shot.number === current) ? current : 1);
                  setImageRevision(current => current + 1);
                }, "Image View siap ditinjau.")}>Buka Image View</button>
              {imageBoard && viewedShot && <>
                <div className={styles.grid2}>
                  <label className={styles.field}>Komposisi shot
                    <select value={imageShot} onChange={event => setImageShot(Number(event.target.value))}>
                      {imageBoard.shots.map(shot => <option key={shot.number} value={shot.number}>
                        {shot.number} · {shot.scene} · {shot.framing.replaceAll("_", " ")}
                      </option>)}
                    </select>
                  </label>
                  <label className={styles.field}>Posisi gambar
                    <select value={imageSample} onChange={event => setImageSample(event.target.value as keyof typeof imageSamples)}>
                      {Object.entries(imageSamples).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
                    </select>
                  </label>
                </div>
                <figure className={styles.imageView}>
                  <img key={`${imageShot}-${imageSample}-${imageRevision}`}
                    src={`${API_BASE}/api/inspiration/projects/${project.id}/animation-v6/image-view/${imageShot}/${imageSample}?v=${imageRevision}`}
                    alt={`Shot ${imageShot} · ${imageSamples[imageSample]} · ${viewedShot.framing}`} />
                  <figcaption>{viewedShot.purpose}</figcaption>
                </figure>
                {viewedScene && <SceneBreakdown key={viewedScene.id} scene={viewedScene} fps={imageBoard.fps} />}
                {viewedScene && viewedScene.dialogue.length > 0 && <DialogueRecording key={viewedScene.id}
                  scene={viewedScene} base={`/projects/${project.id}/animation-v6`} disabled={active || Boolean(busy)}
                  revision={imageRevision} save={(path, init, message) => void perform("dialogue-audio", async () => {
                    await request(path, init);
                    setImageBoard(await request<ImageBoard>(`/projects/${project.id}/animation-v6/image-view`));
                    setImageRevision(current => current + 1);
                    setCheckpoint(null);
                  }, message)} />}
                {imageBoard.rigged && viewedScene && <form key={viewedScene.id} onSubmit={event => {
                  event.preventDefault();
                  const form = event.currentTarget;
                  const data = new FormData(form);
                  const plane = String(data.get("plane"));
                  data.delete("plane");
                  void perform("scene-art", async () => {
                    const base = `/projects/${project.id}/animation-v6`;
                    await request(`${base}/scene-art/${viewedScene.id}/${plane}`, { method: "PUT", body: data });
                    setImageBoard(await request<ImageBoard>(`${base}/image-view`));
                    setImageRevision(current => current + 1);
                    setCheckpoint(null);
                    form.reset();
                  }, "Gambar adegan diterapkan ke Image View dan render berikutnya.");
                }}>
                  <div className={styles.grid2}>
                    <label className={styles.field}>Lapisan gambar · {viewedScene.title}
                      <select name="plane" disabled={active || Boolean(busy)}>
                        <option value="background">Latar {viewedScene.plates.includes("background") ? "· tersimpan" : ""}</option>
                        <option value="foreground">Foreground transparan {viewedScene.plates.includes("foreground") ? "· tersimpan" : ""}</option>
                      </select>
                    </label>
                    <label className={styles.field}>Gambar adegan
                      <input name="image" type="file" accept="image/jpeg,image/png,image/webp" required disabled={active || Boolean(busy)} />
                    </label>
                  </div>
                  <button type="submit" className={styles.secondary} disabled={active || Boolean(busy)}>Terapkan gambar</button>
                </form>}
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
          {selectedV6 && project.stages.qc?.status === "completed" && ["completed", "needs_review"].includes(project.status) && <>
            <p className={styles.empty}>{project.options.rig_preview ? "Pratinjau karakter berlapis" : "Pratinjau animatik"} · bukan master film</p>
            <label className={styles.field}>Pratinjau
              <select value={previewShot} onChange={event => setPreviewShot(Number(event.target.value))}>
                <option value={0}>Seluruh animatik</option>
                {Array.from({ length: project.job?.shots_total ?? 0 }, (_, i) => (
                  <option key={i+1} value={i+1}>Shot {i+1}</option>
                ))}
              </select>
            </label>
            <video controls playsInline preload="metadata" style={{ width: "100%", maxHeight: 480 }}
              key={`${project.id}-${project.stages.qc.updated_at}-${previewShot}`}
              src={`${API_BASE}/api/inspiration/projects/${project.id}/animation-v6/${previewShot ? `shots/${previewShot}` : "animatic"}`} />
          </>}
          {!selectedV6 && project.stages.qc?.status === "completed" && (!selectedLocalRender || project.status === "completed") && <>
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
