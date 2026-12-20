"use client";

import { useEffect, useRef, useState } from "react";
import type { FormEvent, PointerEvent, ReactNode } from "react";
import { ArrowLeft, AudioLines, Check, Clapperboard, Download, ImagePlus, Pencil, Play, Plus, Square, Trash2 } from "lucide-react";
import styles from "./studio.module.css";

type Point = [number, number];
type Box = [number, number, number, number];
type Region = { id: string; label: string; bbox: Box; mask: Point[]; mask_parts: Point[][]; depth: number };
type Actor = Region & { expression: string; action: string; anchors: Record<string, Point>; target: string | null; enabled: boolean };
type Element = Region & { effect: string };
type Draft = {
  scene: { actors: Actor[]; elements: Element[]; source: string; camera: string; notes: string[] };
  timeline: object; direction: string; aspect: "9:16" | "16:9"; seconds: number; intensity: number;
  effects: boolean; music: boolean; seed: number;
};
type Project = {
  id: string; revision: number; image_url: string; storyboard_keyframe: string | null; size: [number, number];
  source_sha256: string; draft: Draft; latest_job: string | null; latest_preview?: string | null; audio: { seconds: number } | null;
};
type Job = {
  id: string; mode: "preview" | "final"; revision: number; status: string; progress: number;
  video_url?: string; error?: string;
  qc?: { passed: boolean; width: number; height: number; decoded_frames: number; duration_seconds: number;
    notes: string[]; issues: string[]; rendered_layers: string[] };
};
const base = "/api/image-motion/projects";
const anchors = {
  head: "Kepala", neck: "Leher / pivot", torso: "Dada", eye_l: "Mata kiri karakter", eye_r: "Mata kanan karakter",
  brow_l: "Alis kiri", brow_r: "Alis kanan", mouth: "Mulut", shoulder_l: "Bahu kiri", shoulder_r: "Bahu kanan",
  elbow_l: "Siku kiri", elbow_r: "Siku kanan", hand_l: "Tangan kiri", hand_r: "Tangan kanan",
  finger_l: "Ujung jari kiri", finger_r: "Ujung jari kanan",
};
const actorActions = [
  ["idle", "Reaksi halus"], ["nod", "Angguk"], ["tilt", "Miringkan kepala"], ["look", "Melirik"],
  ["smile", "Senyum"], ["gesture", "Isyarat tangan"], ["point", "Menunjuk"], ["touch", "Menyentuh"], ["type", "Mengetik"],
];
const elementEffects = [
  ["static", "Diam / lindungi area"], ["light", "Pantulan cahaya"], ["water", "Riak air"],
  ["foliage", "Dedaunan"], ["fog", "Kabut"], ["move", "Geser objek"],
];
const cameras = [["static", "Statis"], ["push_in", "Mendekat"], ["pull_out", "Menjauh"],
  ["pan_left", "Geser kiri"], ["pan_right", "Geser kanan"]];
const labels: Record<string, string> = {
  queued: "Dalam antrean", running: "Sedang merender", failed: "Render gagal",
  cancelled: "Render dibatalkan", interrupted: "Render terputus", completed: "Render selesai",
};
const rigColors = ["#5de3d6", "#ffbd86", "#b6aeff", "#f5e666", "#8dc7ff", "#ff99b0"];

async function request<T>(url: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(url, { ...options, cache: "no-store" });
  if (response.ok) return response.json() as Promise<T>;
  const result = await response.json().catch(() => ({}));
  const detail = result.detail;
  if (Array.isArray(detail)) {
    throw new Error(detail.map(item => `${item.loc?.slice(1).join(".") || "Input"} · ${item.msg}`).join(" | "));
  }
  throw new Error(typeof detail === "string" ? detail : `Permintaan gagal (${response.status}).`);
}
const json = (method: string, data: object): RequestInit =>
  ({ method, headers: { "content-type": "application/json" }, body: JSON.stringify(data) });

function Choice({ label, value, options, onChange }: {
  label: string; value: string; options: string[][]; onChange: (value: string) => void;
}) {
  return <label>{label}<select value={value} onChange={event => onChange(event.target.value)}>
    {options.map(([key, name]) => <option key={key} value={key}>{name}</option>)}
  </select></label>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className={styles.section}><h2>{title}</h2>{children}</section>;
}

export default function ImageMotionPage() {
  const [project, setProject] = useState<Project | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [keyframe, setKeyframe] = useState("");
  const [inputAspect, setInputAspect] = useState<Draft["aspect"]>("9:16");
  const [image, setImage] = useState<File | null>(null);
  const [direction, setDirection] = useState("");
  const [selected, setSelected] = useState("");
  const [tool, setTool] = useState("box");
  const [firstCorner, setFirstCorner] = useState<Point | null>(null);
  const [spot, setSpot] = useState<Point>([.5, .5]);
  const [job, setJob] = useState<Job | null>(null);
  const [preview, setPreview] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [timelineText, setTimelineText] = useState("{}");
  const [presetText, setPresetText] = useState("");
  const [loaded, setLoaded] = useState(false);
  const initialized = useRef(false);

  function load(info: Project) {
    setProject(info);
    setDraft(info.draft);
    setTimelineText(JSON.stringify(info.draft.timeline, null, 2));
    setSelected(info.draft.scene.actors[0]?.id || info.draft.scene.elements[0]?.id || "");
  }

  useEffect(() => {
    if (initialized.current) return;
    initialized.current = true;
    const params = new URLSearchParams(window.location.search);
    setKeyframe(params.get("keyframe") || "");
    setInputAspect(params.get("aspect") === "16:9" ? "16:9" : "9:16");
    const projectId = params.get("project");
    if (!projectId) { setLoaded(true); return; }
    request<Project>(`${base}/${projectId}`).then(async info => {
      load(info);
      if (info.latest_job) {
        const latest = await request<Job>(`${base}/${info.id}/renders/${info.latest_job}`);
        setJob(latest);
        if (latest.status === "completed" && latest.mode === "preview") setPreview(latest);
      }
      if (info.latest_preview && info.latest_preview !== info.latest_job) {
        const lastPreview = await request<Job>(`${base}/${info.id}/renders/${info.latest_preview}`);
        if (lastPreview.status === "completed") setPreview(lastPreview);
      }
    }).catch(cause => setError(cause.message)).finally(() => setLoaded(true));
  }, []);

  const active = job?.status === "queued" || job?.status === "running";
  const projectId = project?.id;
  const jobId = job?.id;
  useEffect(() => {
    if (!active || !projectId || !jobId) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const result = await request<Job>(`${base}/${projectId}/renders/${jobId}`);
        if (stopped) return;
        setJob(result);
        if (result.mode === "preview" && result.status === "completed") setPreview(result);
        if (result.status !== "queued" && result.status !== "running") return;
      } catch (cause) {
        if (stopped) return;
        setError(cause instanceof Error ? cause.message : "Status render belum tersedia.");
      }
      timer = setTimeout(poll, 1700);
    }
    timer = setTimeout(poll, 700);
    return () => { stopped = true; clearTimeout(timer); };
  }, [active, projectId, jobId]);

  const actor = draft?.scene.actors.find(item => item.id === selected);
  const element = draft?.scene.elements.find(item => item.id === selected);
  const region = actor || element;
  const dirty = Boolean(project && draft && (
    JSON.stringify(project.draft) !== JSON.stringify(draft)
    || timelineText !== JSON.stringify(project.draft.timeline, null, 2)
  ));
  const editing = busy || active;
  const availablePreview = preview?.qc?.passed && preview.revision === project?.revision && !dirty ? preview : null;

  async function run(work: () => Promise<void>) {
    setBusy(true);
    setNotice("");
    setError("");
    try { await work(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Operasi gagal."); }
    finally { setBusy(false); }
  }

  function create(event: FormEvent) {
    event.preventDefault();
    if (!image && !keyframe) return;
    void run(async () => {
      const form = new FormData();
      if (image) form.set("file", image);
      else form.set("storyboard_keyframe", keyframe);
      form.set("direction", direction);
      form.set("aspect", inputAspect);
      const info = await request<Project>(base, { method: "POST", body: form });
      load(info);
      const url = new URL(window.location.href);
      url.search = "";
      url.searchParams.set("project", info.id);
      window.history.replaceState(null, "", url);
    });
  }

  function patch(change: Partial<Draft>) {
    setDraft(value => value ? { ...value, ...change } : value);
  }

  function updateRegion(change: Partial<Actor & Element>) {
    if (!draft || !region) return;
    patch({ scene: { ...draft.scene,
      actors: draft.scene.actors.map(item => item.id === selected ? { ...item, ...change } : item),
      elements: draft.scene.elements.map(item => item.id === selected ? { ...item, ...change } : item),
    } });
  }

  function addRegion(kind: "actor" | "element") {
    if (!draft) return;
    const id = `${kind}-${crypto.randomUUID().slice(0, 8)}`;
    const area: Region = {
      id, label: kind === "actor" ? `Karakter ${draft.scene.actors.length + 1}` : `Objek ${draft.scene.elements.length + 1}`,
      bbox: [.25, .24, .74, .8], mask: [], mask_parts: [], depth: .5,
    };
    const scene = { ...draft.scene,
      actors: kind === "actor" ? [...draft.scene.actors, { ...area, enabled: true, anchors: {},
        action: "idle", expression: "neutral", target: null }] : draft.scene.actors,
      elements: kind === "element" ? [...draft.scene.elements, { ...area, effect: "static" }] : draft.scene.elements,
    };
    patch({ scene });
    setSelected(id);
    setTool("box");
    setFirstCorner(null);
  }

  function choose(id: string) {
    setSelected(id);
    setFirstCorner(null);
    setTool("box");
  }

  function removeRegion() {
    if (!draft) return;
    patch({ scene: { ...draft.scene,
      actors: draft.scene.actors.filter(item => item.id !== selected)
        .map(item => item.target === selected ? { ...item, target: null } : item),
      elements: draft.scene.elements.filter(item => item.id !== selected),
    } });
    choose("");
  }

  function place(point: Point) {
    if (!region || editing) return;
    if (point.some(value => !Number.isFinite(value) || value < 0 || value > 1)) {
      setError("Koordinat harus berada dalam rentang 0 sampai 1.");
      return;
    }
    if (tool === "box") {
      if (!firstCorner) { setFirstCorner(point); return; }
      const bbox: Box = [Math.min(firstCorner[0], point[0]), Math.min(firstCorner[1], point[1]),
        Math.max(firstCorner[0], point[0]), Math.max(firstCorner[1], point[1])];
      if (bbox[2] - bbox[0] < .01 || bbox[3] - bbox[1] < .01) return;
      const inside = ([x, y]: Point) => x >= bbox[0] && y >= bbox[1] && x <= bbox[2] && y <= bbox[3];
      updateRegion({ bbox, mask: region.mask.filter(inside).length === region.mask.length ? region.mask : [],
        mask_parts: region.mask_parts.filter(polygon => polygon.every(inside)),
        ...(actor ? { anchors: Object.fromEntries(Object.entries(actor.anchors).filter(([, item]) => inside(item))) } : {}) });
      setFirstCorner(null);
      return;
    }
    const [left, top, right, bottom] = region.bbox;
    if (point[0] < left || point[0] > right || point[1] < top || point[1] > bottom) {
      setError("Titik harus berada di dalam kotak area terpilih.");
      return;
    }
    setError("");
    if (tool === "mask" && region.mask.length < 48) updateRegion({ mask: [...region.mask, point] });
    if (tool in anchors && actor) updateRegion({ anchors: { ...actor.anchors, [tool]: point } });
  }

  function placeOnImage(event: PointerEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const clamp = (value: number) => Math.round(Math.min(1, Math.max(0, value)) * 10000) / 10000;
    place([clamp((event.clientX - rect.left) / rect.width), clamp((event.clientY - rect.top) / rect.height)]);
  }

  async function save(): Promise<Project> {
    if (!project || !draft) throw new Error("Proyek belum siap.");
    let timeline: object;
    try { timeline = JSON.parse(timelineText); }
    catch { throw new Error("Timeline harus berupa JSON yang valid."); }
    if (!timeline || typeof timeline !== "object" || Array.isArray(timeline)) throw new Error("Gunakan objek JSON untuk timeline.");
    const info = await request<Project>(`${base}/${project.id}`,
      json("PATCH", { ...draft, timeline, revision: project.revision }));
    setProject(info);
    setDraft(info.draft);
    setTimelineText(JSON.stringify(info.draft.timeline, null, 2));
    return info;
  }

  function start(mode: Job["mode"]) {
    void run(async () => {
      const info = await save();
      const next = await request<Job>(`${base}/${info.id}/renders`,
        json("POST", { mode, revision: info.revision, preview_id: mode === "final" ? availablePreview?.id : undefined }));
      setJob(next);
      if (next.mode === "preview" && next.status === "completed") setPreview(next);
    });
  }

  function attachAudio(file?: File) {
    if (!file && !project?.audio) return;
    void run(async () => {
      const info = await save();
      const url = `${base}/${info.id}/audio`;
      const form = new FormData();
      if (file) form.set("file", file);
      form.set("revision", String(info.revision));
      const updated = await request<Project>(file ? url : `${url}?revision=${info.revision}`,
        file ? { method: "POST", body: form } : { method: "DELETE" });
      setProject(updated);
    });
  }

  function importPreset() {
    if (!project) return;
    try {
      const preset = JSON.parse(presetText);
      if (preset.image_sha256 !== project.source_sha256 || !preset.scene) {
        throw new Error("Preset harus berasal dari gambar yang sama.");
      }
      void run(async () => {
        const info = await request<Project>(`${base}/${project.id}`, json("PATCH", {
          ...draft, scene: preset.scene, timeline: preset.timeline || {}, revision: project.revision,
        }));
        load(info);
        setNotice("Preset dimuat.");
      });
    } catch (cause) { setError(cause instanceof Error ? cause.message : "Preset tidak valid."); }
  }

  const shownJob = job?.video_url ? job : preview;
  const regions = draft ? [...draft.scene.actors, ...draft.scene.elements] : [];
  const selectedIndex = regions.findIndex(item => item.id === selected);

  return <main className={styles.shell}>
    <header className={styles.header}>
      <a className={styles.back} href="/"><ArrowLeft size={17} /> ClipForge</a>
      {project && <a href="/image-motion"><Plus size={16} /> Proyek baru</a>}
    </header>
    <div className={styles.title}>
      <div className={styles.icon}><Clapperboard size={26} /></div>
      <div><h1>Animasi Karakter</h1><p>Animasikan gambar atau keyframe storyboard dengan renderer 2D lokal.</p></div>
    </div>
    {error && <p className={styles.error} role="alert">{error}</p>}
    {notice && <p className={styles.notice} role="status">{notice}</p>}
    {!loaded && <p role="status">Memuat proyek…</p>}
    {loaded && !project && <form className={styles.intake} onSubmit={create}>
      <label className={styles.upload}><ImagePlus size={27} /><strong>{image?.name || (keyframe ? "Keyframe storyboard dipilih" : "Pilih ilustrasi")}</strong>
        <small>PNG, JPG, WebP · Maksimal 16 MB</small>
        <input type="file" accept="image/png,image/jpeg,image/webp" disabled={busy} onChange={event => setImage(event.target.files?.[0] || null)} />
      </label>
      <label>Arahan adegan <textarea value={direction} onChange={event => setDirection(event.target.value)} maxLength={2000} rows={3}
        placeholder="Contoh: Karakter kiri mengetik. Karakter kanan mengangguk. Kamera mendekat." /></label>
      <Choice label="Format video" value={inputAspect} options={[["9:16", "9:16 · Shorts"], ["16:9", "16:9 · Layar lebar"]]}
        onChange={value => setInputAspect(value as Draft["aspect"])} />
      <button className={styles.primary} disabled={busy || (!image && !keyframe)}>{busy ? "Menganalisis…" : "Analisis gambar"}</button>
    </form>}
    {project && draft && <div className={styles.workspace}>
      <div className={styles.visual}>
        <Section title="Peta adegan">
          <div className={styles.stage}>
            <div className={styles.art} style={{ aspectRatio: project.size.join("/"), maxWidth: Math.min(760, 660 * project.size[0] / project.size[1]) }}>
              <img src={project.image_url} width={project.size[0]} height={project.size[1]} alt="Gambar sumber animasi" />
              <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" onPointerDown={placeOnImage}
                className={editing || !region ? "" : styles.marking} aria-hidden="true">
                {regions.map((item, index) => {
                  const [x, y, x1, y1] = item.bbox;
                  const color = rigColors[index % rigColors.length];
                  const activeActor = draft.scene.actors.find(entry => entry.id === item.id);
                  const target = regions.find(entry => entry.id === activeActor?.target);
                  const start = activeActor?.anchors.hand_r || activeActor?.anchors.hand_l || activeActor?.anchors.head;
                  return <g key={item.id} opacity={item.id === selected ? 1 : .48}>
                    <rect x={x * 1000} y={y * 1000} width={(x1 - x) * 1000} height={(y1 - y) * 1000}
                      fill="none" stroke={color} strokeWidth={item.id === selected ? 2 : 1} vectorEffect="non-scaling-stroke" />
                    {[item.mask, ...item.mask_parts].filter(polygon => polygon.length > 0).map((polygon, part) =>
                      <polygon key={part} points={polygon.map(([px, py]) => `${px * 1000},${py * 1000}`).join(" ")}
                        fill={color} fillOpacity={.16} stroke={color} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />)}
                    {target && start && <line x1={start[0] * 1000} y1={start[1] * 1000}
                      x2={(target.bbox[0] + target.bbox[2]) * 500} y2={(target.bbox[1] + target.bbox[3]) * 500}
                      stroke={color} strokeDasharray="4 5" strokeWidth={2} vectorEffect="non-scaling-stroke" />}
                    {Object.entries(activeActor?.anchors || {}).map(([name, [ax, ay]]) =>
                      <circle key={name} cx={ax * 1000} cy={ay * 1000} r={6} fill={color} stroke="#101117" strokeWidth={1.3}
                        vectorEffect="non-scaling-stroke" />)}
                  </g>;
                })}
                {firstCorner && <circle cx={firstCorner[0] * 1000} cy={firstCorner[1] * 1000} r={7} fill="white" />}
              </svg>
            </div>
          </div>
          {region && <p className={styles.hint}>{tool === "box" ? (firstCorner ? "Pilih sudut kedua kotak." : "Pilih dua sudut kotak pada gambar.")
            : tool === "mask" ? `Klik tepi objek untuk menggambar poligon · ${region.mask.length} titik.`
              : "Klik posisi titik yang dipilih pada gambar."}</p>}
          {draft.scene.notes.map(note => <p className={styles.hint} key={note}>{note}</p>)}
        </Section>
        {(shownJob || job) && <Section title={shownJob?.mode === "final" ? "Ekspor" : "Preview"}>
          {job && <p className={styles.hint} role="status">{labels[job.status] || job.status} {active ? `· ${job.progress}%` : ""}</p>}
          {active && <progress className={styles.progress} max={100} value={job.progress} />}
          {job?.error && <p className={styles.error} role="alert">{job.error}</p>}
          {shownJob?.video_url && <>
            <video className={styles.video} key={shownJob.video_url} src={shownJob.video_url} controls playsInline preload="metadata" />
            <p className={styles.hint}>
              {shownJob.qc?.width} × {shownJob.qc?.height} · 30 fps · {shownJob.qc?.duration_seconds.toFixed(2)} detik
              {shownJob.qc?.rendered_layers.length ? " · Gerak berlapis" : " · Kamera / gambar diam"}
            </p>
            {shownJob.revision !== project.revision || dirty ? <p className={styles.hint}>Preview berasal dari revisi sebelumnya.</p> : null}
            {shownJob.qc?.issues.map(issue => <p key={issue} className={styles.error}>{issue}</p>)}
            {shownJob.qc?.notes.filter(note => !draft.scene.notes.includes(note)).map(note => <p className={styles.hint} key={note}>{note}</p>)}
            <div className={styles.actions}>
              {shownJob.mode === "final" && <a href={`${shownJob.video_url}?download=true`}><Download size={16} /> MP4</a>}
              {["rig", "timeline", "qc"].map(asset => <a key={asset} href={`${base}/${project.id}/renders/${shownJob.id}/${asset}?download=true`}>
                {asset === "rig" ? "Peta rig" : asset === "timeline" ? "Timeline" : "Laporan QC"}</a>)}
            </div>
          </>}
        </Section>}
      </div>
      <div className={styles.controls}>
        <fieldset disabled={editing}>
          <Section title="Karakter dan objek">
            <div className={styles.actions}>
              <button onClick={() => addRegion("actor")} disabled={draft.scene.actors.length >= 8}><Plus size={16} /> Karakter</button>
              <button onClick={() => addRegion("element")} disabled={draft.scene.elements.length >= 8}><Plus size={16} /> Objek</button>
            </div>
            {regions.length > 0 && <div className={styles.regionList}>
              {regions.map((item, index) => <button key={item.id} aria-pressed={selected === item.id} onClick={() => choose(item.id)}>
                <span style={{ background: rigColors[index % rigColors.length] }} />{item.label}</button>)}
            </div>}
            {region && <div className={styles.stack}>
              <label>Nama area<input value={region.label} maxLength={80} onChange={event => updateRegion({ label: event.target.value })} /></label>
              <Choice label="Tandai pada gambar" value={tool} options={[["box", "Kotak area"], ["mask", "Poligon mask"],
                ...(actor ? Object.entries(anchors) : [])]} onChange={value => { setTool(value); setFirstCorner(null); }} />
              <details>
                <summary>Koordinat titik</summary>
                <div className={styles.duo}>
                  <label>X <input type="number" min={0} max={1} step={.01} value={spot[0]} onChange={event => setSpot([Number(event.target.value), spot[1]])} /></label>
                  <label>Y <input type="number" min={0} max={1} step={.01} value={spot[1]} onChange={event => setSpot([spot[0], Number(event.target.value)])} /></label>
                </div>
                <button onClick={() => place(spot)}>Tempatkan titik</button>
              </details>
              {tool === "mask" && <div className={styles.actions}>
                <button disabled={!region.mask.length} onClick={() => updateRegion({ mask: region.mask.slice(0, -1) })}>Urungkan titik</button>
                <button disabled={region.mask.length < 3 || region.mask_parts.length >= 4}
                  onClick={() => updateRegion({ mask: [], mask_parts: [...region.mask_parts, region.mask] })}>Simpan poligon</button>
                <button disabled={!region.mask.length && !region.mask_parts.length} onClick={() => updateRegion({ mask: [], mask_parts: [] })}>Reset mask</button>
              </div>}
              {actor && tool in actor.anchors && <button onClick={() => updateRegion({
                anchors: Object.fromEntries(Object.entries(actor.anchors).filter(([name]) => name !== tool)),
              })}>Hapus titik terpilih</button>}
              <label>Kedalaman · {Math.round(region.depth * 100)}% <input type="range" min={0} max={1} step={.01} value={region.depth}
                onChange={event => updateRegion({ depth: Number(event.target.value) })} /></label>
              {actor && <>
                <div className={styles.duo}>
                  <Choice label="Aksi" value={actor.action} options={actorActions} onChange={value => updateRegion({ action: value })} />
                  <Choice label="Ekspresi" value={actor.expression} options={[["neutral", "Netral"], ["smile", "Senyum"],
                    ["alert", "Waspada"], ["sad", "Sedih"]]} onChange={value => updateRegion({ expression: value })} />
                </div>
                <Choice label="Target pandangan / tangan" value={actor.target || ""} options={[["", "Bebas"], ...regions
                  .filter((_, index) => index !== selectedIndex).map(item => [item.id, item.label])]} onChange={value => updateRegion({ target: value || null })} />
                <label className={styles.check}><input type="checkbox" checked={actor.enabled} onChange={event => updateRegion({ enabled: event.target.checked })} /> Animasi aktif</label>
              </>}
              {element && <Choice label="Gerak objek" value={element.effect} options={elementEffects} onChange={value => updateRegion({ effect: value })} />}
              <button className={styles.remove} onClick={removeRegion}><Trash2 size={15} /> Hapus area</button>
            </div>}
          </Section>
          <Section title="Kamera dan audio">
            <div className={styles.duo}>
              <Choice label="Kamera" value={draft.scene.camera} options={cameras} onChange={value => patch({ scene: { ...draft.scene, camera: value } })} />
              <Choice label="Format" value={draft.aspect} options={[["9:16", "9:16 · Shorts"], ["16:9", "16:9 · Layar lebar"]]}
                onChange={value => patch({ aspect: value as Draft["aspect"] })} />
              <label>Durasi minimum (detik)<input type="number" min={1} max={60} step=".1" value={draft.seconds}
                onChange={event => patch({ seconds: Number(event.target.value) })} /></label>
              <label>Intensitas · {Math.round(draft.intensity * 100)}%<input type="range" min={0} max={1} step=".01" value={draft.intensity}
                onChange={event => patch({ intensity: Number(event.target.value) })} /></label>
            </div>
            <div className={styles.actions}>
              <label className={styles.check}><input type="checkbox" checked={draft.effects} onChange={event => patch({ effects: event.target.checked })} /> Efek suara</label>
              <label className={styles.check}><input type="checkbox" checked={draft.music} onChange={event => patch({ music: event.target.checked })} /> Musik lokal</label>
            </div>
            <label className={styles.audio}><AudioLines size={16} /> Unggah narasi / dialog
              <input type="file" accept="audio/*" onChange={event => attachAudio(event.target.files?.[0])} /></label>
            {project.audio && <div className={styles.actions}><small>Narasi · {project.audio.seconds.toFixed(2)} detik</small>
              <button onClick={() => attachAudio()}><Trash2 size={15} /> Lepas audio</button></div>}
            <details><summary>Timeline, dialog, dan subtitle</summary>
              <label>JSON timeline<textarea spellCheck={false} className={styles.code} rows={9} value={timelineText} onChange={event => setTimelineText(event.target.value)} /></label>
              <p className={styles.hint}>Koreksi trek dengan <code>tracks</code>, potongan kamera dengan <code>shots</code>, efek dengan <code>sounds</code>, pembicara dengan <code>dialogue</code>, dan subtitle dengan <code>captions</code>. Waktu dalam detik.</p>
              <pre className={styles.example}>{'{\n  "dialogue": [{"actor":"actor-1","start":0,"end":2}],\n  "captions": [{"start":0,"end":2,"text":"Halo!"}]\n}'}</pre>
            </details>
            <details><summary>Muat preset dari gambar ini</summary>
              <label>JSON peta rig<textarea className={styles.code} spellCheck={false} rows={4} value={presetText}
                onChange={event => setPresetText(event.target.value)} /></label>
              <button onClick={importPreset} disabled={!presetText.trim()}>Muat preset</button>
            </details>
          </Section>
        </fieldset>
        <div className={styles.renderBar}>
          {dirty && <span className={styles.hint}>Perubahan belum disimpan.</span>}
          <div className={styles.actions}>
            <button disabled={editing || !dirty} onClick={() => void run(async () => { await save(); setNotice("Perubahan disimpan."); })}>
              <Pencil size={15} /> Simpan</button>
            {active ? <button onClick={() => void run(async () => {
              await request<Job>(`${base}/${project.id}/renders/${job.id}`, { method: "DELETE" });
              setNotice("Pembatalan diminta.");
            })}><Square size={15} /> Batalkan render</button>
              : <button className={styles.primary} disabled={busy} onClick={() => start("preview")}><Play size={16} /> Buat preview</button>}
            <button disabled={editing || !availablePreview} onClick={() => start("final")}><Download size={16} /> Ekspor MP4</button>
            {project.storyboard_keyframe && <button disabled={editing || !availablePreview || !availablePreview.qc?.rendered_layers.length}
              onClick={() => void run(async () => {
                if (!availablePreview) return;
                await request(`${base}/${project.id}/storyboard/${availablePreview.id}`, { method: "POST" });
                setNotice("Peta gerak akan digunakan saat storyboard dirender.");
              })}><Check size={16} /> Pakai di storyboard</button>}
          </div>
        </div>
      </div>
    </div>}
  </main>;
}
