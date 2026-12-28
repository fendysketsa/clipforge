"use client";
import { useEffect, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Crosshair, LocateFixed, Maximize2, MessageCircle, Minimize2, Minus, MoveVertical, Plus, Power, PowerOff, Radio, RotateCcw, RotateCw, Sun, Moon, Users } from "lucide-react";
import toast from "react-hot-toast";
import { officeActivityStatus, officeAgentWork, officeEmotion, officeRepairAction, officeWorkLabel, officeSpeech, type AIOfficeSnapshot } from "../../lib/aiOffice";
import { OFFICE_PEOPLE, type OfficeActivity, type OfficeWorkCue } from "../../lib/officeChoreography";
import type { createOfficeScene, OfficeProjection } from "../../lib/createOfficeScene";
import { useOfficeRuntime } from "./OfficeRuntimeProvider";
import { setAIOfficeEnabled } from "../../lib/apiClient";

const officeFloorAreas = [
  { id: "meeting", label: "Ruang rapat", x: -8, z: 1.7 },
  { id: "creative", label: "Produksi & QC", x: 0, z: -5.9 },
  { id: "media", label: "Distribusi & pemulihan", x: 8, z: -5.9 },
  { id: "assets", label: "Studio sosial & aset", x: -7.5, z: 5.8 },
  { id: "lounge", label: "Lounge", x: 0, z: 5.8 },
  { id: "pantry", label: "Coffee bar", x: 7.5, z: 5.8 },
];
const repairSeat: Record<string, number> = { production: 0, quality: 1, distribution: 2, recovery: 3, cleanup: 4, facebook: 5 };
const dockNames: Record<string, string> = { production: "Produksi", quality: "QC", distribution: "Distribusi", recovery: "Pemulihan", cleanup: "Aset", facebook: "Facebook" };
const activityLabel: Record<OfficeActivity, string> = { desk: "Di meja kerja", walk: "Berjalan", greet: "Salaman saat papasan", patrol: "Keliling mengecek tim", meeting: "Diskusi tim", briefing: "Menerima arahan pimpinan", observing: "Memantau tim", notice: "Mengecek papan tugas", chat: "Berbincang dengan tim", coffee: "Di coffee bar", lounge: "Di lounge", reading: "Membaca", sofa: "Beristirahat sebentar", cards: "Menyusun ide", copy: "Menyiapkan bahan", write: "Menyiapkan langkah", call: "Menghubungi tim", snack: "Ngopi sebentar" };

type FloorFailure = "asset" | "graphics" | "scene";
const floorFailureMessage: Record<FloorFailure, string> = {
  asset: "Aset 3D gagal dimuat. Muat ulang halaman untuk mengambil versi terbaru.",
  graphics: "WebGL2 tidak bisa diaktifkan. Untuk membuka 3D, gunakan Chrome dengan akselerasi grafis aktif.",
  scene: "Adegan Kantor AI gagal disiapkan. Denah kantor tetap tersedia.",
};

function readViewPreferences() {
  try { return JSON.parse(localStorage.getItem("office3d-view") || "{}") as Record<string, unknown> || {}; }
  catch { return {}; }
}

export function Office3DFloor({ snapshot, now, refreshFailed, selected, onSelect, animate }: {
  snapshot: AIOfficeSnapshot; now: number; refreshFailed: boolean; selected: string; onSelect: (value: string) => void; animate: boolean;
}) {
  const host = useRef<HTMLDivElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const [fullscreen, setFullscreen] = useState(false);
  useEffect(() => {
    const change = () => setFullscreen(Boolean(document.fullscreenElement && document.fullscreenElement === stage.current));
    document.addEventListener("fullscreenchange", change);
    return () => document.removeEventListener("fullscreenchange", change);
  }, []);
  const toggleFullscreen = async () => {
    try {
      if (document.fullscreenElement === stage.current) await document.exitFullscreen();
      else if (stage.current?.requestFullscreen) await stage.current.requestFullscreen();
      else toast.error("Layar penuh tidak tersedia di browser ini.");
    } catch {
      toast.error("Layar penuh belum bisa dibuka.");
    }
  };
  const labels = useRef(new Map<string, HTMLButtonElement>()), areas = useRef(new Map<string, HTMLSpanElement>());
  const scene = useRef<ReturnType<typeof createOfficeScene> | null>(null);
  const elapsed = useRef(0), signature = useRef("");
  const [ready, setReady] = useState(false), [inView, setInView] = useState(true);
  const [attempt, setAttempt] = useState(0), [failure, setFailure] = useState<FloorFailure | null>(null);
  const [contextLost, setContextLost] = useState(false);
  const retryScene = () => {
    setReady(false);
    setFailure(null);
    setContextLost(false);
    setAttempt(value => value + 1);
  };
  const { enabled, setEnabled } = useOfficeRuntime();
  const [monitorUpdating, setMonitorUpdating] = useState(false);
  const toggleOffice = async () => {
    if (monitorUpdating) return;
    setMonitorUpdating(true);
    try {
      const result = await setAIOfficeEnabled(!snapshot.enabled);
      if (result && typeof result.enabled === "boolean") setEnabled(result.enabled);
    } catch {
      toast.error("Status pemantauan belum bisa diubah.");
    } finally {
      setMonitorUpdating(false);
    }
  };
  const [initial] = useState(readViewPreferences);
  const [bubbles, setBubbles] = useState(initial.bubbles !== false), [zoom, setZoom] = useState(typeof initial.zoom === 'number' ? initial.zoom : 1),
    [lighting, setLighting] = useState<"auto" | "day" | "night">(initial.lighting === 'day' || initial.lighting === 'night' ? initial.lighting : 'auto'),
    [follow, setFollow] = useState(initial.follow === true), [autoFocus, setAutoFocus] = useState(initial.autoFocus !== false),
    [wide, setWide] = useState(initial.wide === true);
  useEffect(() => { try { localStorage.setItem('office3d-view', JSON.stringify({ bubbles, zoom, lighting, follow, autoFocus, wide })); } catch { /* storage unavailable */ } }, [bubbles, zoom, lighting, follow, autoFocus, wide]);
  const [activities, setActivities] = useState<Record<string, OfficeActivity>>({});
  const [chats, setChats] = useState<Record<string, string>>({});
  const status = officeActivityStatus(snapshot, now, refreshFailed);
  const hour = new Date(now).getUTCHours();
  const night = lighting === "night" || lighting === "auto" && hour >= 12 && hour < 22;
  const workRows = OFFICE_PEOPLE.map(person => officeAgentWork(snapshot, person.id, now, refreshFailed));
  const states = Object.fromEntries(workRows.map(row => [row.id, row.state]));
  const workCues: Record<string, OfficeWorkCue> = Object.fromEntries(workRows.map(row => {
    const { mood, urgent } = officeEmotion(snapshot, row.id, now, refreshFailed);
    const work = row.work[0];
    return [row.id, { state: row.state, stage: work?.stage || "", stage_key: work?.stage_key || "",
      title: work?.title || "", mood, urgent }];
  }));
  const activeRepair = snapshot.director?.active_repair || null;
  const leadIncident = (snapshot.incidents || []).find(row => row.state !== "needs_operator" && row.automatic) || null;
  const attentionSeat = repairSeat[activeRepair?.department || leadIncident?.department || ""] ?? null;
  const repairBrief = activeRepair ? activeRepair.summary
    : leadIncident ? `Kendala: ${leadIncident.title} · ${officeRepairAction[leadIncident.action] || "memeriksa"}` : "";
  const prominentSeat = attentionSeat ?? (() => {
    const active = workRows.filter(row => row.id !== 'director' && row.state === 'running');
    const top = active.sort((a, b) => (b.work[0]?.progress_percent ?? -1) - (a.work[0]?.progress_percent ?? -1))[0];
    return top ? repairSeat[top.id] ?? null : null;
  })();
  const spotlight = prominentSeat === null ? null : OFFICE_PEOPLE[prominentSeat];
  const spotlightWork = spotlight ? workRows.find(row => row.id === spotlight.id)?.work[0] : null;
  const latest = useRef({ selected, bubbles, states, workCues, night, repairing: Boolean(repairBrief) });
  latest.current = { selected, bubbles, states, workCues, night, repairing: Boolean(repairBrief) };
  useEffect(() => {
    if (!host.current) return;
    const element = host.current;
    let disposed = false;
    const project = (people: OfficeProjection[], rooms: OfficeProjection[]) => {
      const width = element.clientWidth;
      const bubbleHalfWidth = width < 640 ? 57.5 : 76.5;
      const priority: Record<string,number> = { running:0,blocked:1,queued:2 };
      const candidates = people.filter(person => latest.current.states[person.id] in priority)
        .sort((a,b)=>priority[latest.current.states[a.id]]-priority[latest.current.states[b.id]]);
      const lead = candidates[0];
      const second = lead ? candidates.find(person => Math.hypot(person.x-lead.x,person.y-lead.y)>180) : undefined;
      for (const person of people) {
        const label = labels.current.get(person.id);
        if (!label) continue;
        label.style.left = `${person.x}px`; label.style.top = `${person.y}px`;
        const focus = latest.current.selected;
        const talking = latest.current.bubbles && (Boolean(person.chatWith)
          || (person.id === "director" && latest.current.repairing)
          || focus === person.id || focus === "all" && (person.id === lead?.id || person.id === second?.id));
        label.dataset.bubble = String(talking);
        label.style.zIndex = focus === person.id ? "9" : talking ? "6" : "3";
        const shift = Math.max(bubbleHalfWidth + 10 - person.x, Math.min(0, width - bubbleHalfWidth - 10 - person.x));
        label.style.setProperty("--speech-shift", `${shift}px`);
        label.dataset.activity = person.activity;
        label.dataset.worldX = String(person.worldX);
        label.dataset.worldZ = String(person.worldZ);
      }
      for (const room of rooms) {
        const label = areas.current.get(room.id);
        if (label) { label.style.left = `${room.x}px`; label.style.top = `${room.y}px`; }
      }
      const next = people.map(person => `${person.activity}:${person.chatWith || ""}`).join("|");
      if (signature.current !== next) {
        signature.current = next;
        setActivities(Object.fromEntries(people.map(person => [person.id, person.activity])));
        setChats(Object.fromEntries(people.map(person => [person.id, person.chatWith || ""])));
      }
    };
    let timeout = 0;
    const fail = (reason: FloorFailure) => {
      if (disposed) return;
      window.clearTimeout(timeout);
      element.replaceChildren();
      setFailure(reason);
    };
    timeout = window.setTimeout(() => fail("asset"), 15_000);
    void import("../../lib/createOfficeScene").then(({ createOfficeScene, OfficeWebGLUnavailable }) => {
      if (disposed) return;
      window.clearTimeout(timeout);
      try {
        scene.current = createOfficeScene(element, project, value => setZoom(value),
          () => setContextLost(true), () => setContextLost(false));
        setReady(true);
        setFailure(null);
      } catch (error) {
        if (error instanceof OfficeWebGLUnavailable) fail("graphics");
        else {
          console.error("Kantor AI 3D:", error);
          fail("scene");
        }
      }
    }, () => fail("asset"));
    const observer = typeof IntersectionObserver === "undefined" ? null
      : new IntersectionObserver(([entry]) => setInView(entry.isIntersecting), { rootMargin: "80px" });
    observer?.observe(element);
    return () => {
      disposed = true; window.clearTimeout(timeout); observer?.disconnect();
      scene.current?.dispose(); scene.current = null;
    };
  }, [attempt]);
  useEffect(() => {
    if (!ready || contextLost || !scene.current) return;
    const render = () => {
      const current = latest.current;
      scene.current?.render(elapsed.current, current.night, current.states, current.workCues);
    };
    render();
    if (!animate || !enabled || !inView) return;
    let frame = 0, previous = performance.now();
    const tick = (time: number) => {
      if (time - previous >= 32) {
        elapsed.current += Math.min((time - previous) / 1000, .1); previous = time;
        render();
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [ready, contextLost, animate, enabled, inView]);
  useEffect(() => { if (ready) scene.current?.zoom(zoom); }, [ready, zoom]);
  useEffect(() => {
    const current = latest.current;
    scene.current?.render(elapsed.current, current.night, current.states, current.workCues);
  }, [selected, bubbles, night, snapshot]);
  useEffect(() => { if (follow && selected !== 'all') scene.current?.focusOn(selected); }, [follow, selected]);
  useEffect(() => { scene.current?.setAttention(attentionSeat); }, [ready, attentionSeat]);
  useEffect(() => {
    if (!ready || !scene.current) return;
    if (autoFocus) scene.current.autoFocus(prominentSeat);
    else scene.current.cancelAutoFocus();
  }, [ready, autoFocus, prominentSeat]);

  const chosen = OFFICE_PEOPLE.find(person => person.id === selected);
  const department = snapshot.departments.find(row => row.id === selected);
  const chosenWork = officeAgentWork(snapshot,selected,now,refreshFailed);
  const activeCount = workRows.filter(row => row.state === "running").length;
  const blockedCount = workRows.filter(row => row.state === "blocked").length;
  return <div className={`officeDiorama${night ? " is-night" : ""}${wide ? " is-wide" : ""}`} data-live={status.fresh ? "true" : "false"}>
    <div className="officeDioramaBar"><div><span className="officeDioramaMark"><Users size={14} /></span><strong>RYUUNDY HQ <span>/ LANTAI 01</span></strong></div>
      <span className={`officeConnection${!status.fresh ? " is-stale" : ""}`}><i />{!status.fresh ? "Data terakhir" : "Antrean langsung"}</span>
    </div>
    <div ref={stage} className="office3dFloor officeDioramaStage" data-ready={ready} data-animated={animate && enabled && inView} data-fullscreen={fullscreen} aria-label="AI Office 3D: ruangan kantor, karyawan berjalan, dan bubble percakapan">
      <div ref={host} className="officeCanvas" aria-hidden="true" />
      {!ready && !failure ? <div className="officeSceneLoading" role="status"><Users size={28} /><strong>Membuka pintu studio…</strong><span>Menyiapkan ruangan & tim Anda</span></div> : null}
      {!ready && failure ? <div className="officeSceneFallback">
        <svg viewBox="0 0 900 420" role="img" aria-label="Denah kantor studio">
          <polygon points="360,70 840,190 540,370 60,250" className="floorShape" />
          {officeFloorAreas.map(area => {
            const x = 450 + (area.x + area.z) * 24, y = 210 + (area.z - area.x) * 10;
            return <g key={area.id}><rect x={x - 52} y={y - 18} width="104" height="36" rx="7" className="roomShape" />
              <text x={x} y={y + 4} textAnchor="middle" className="roomLabel">{area.label}</text></g>;
          })}
          {OFFICE_PEOPLE.map(person => {
            const x = 450 + (person.desk.x + person.desk.z) * 24, y = 210 + (person.desk.z - person.desk.x) * 10;
            return <g key={person.id}><circle cx={x} cy={y - 12} r="13" fill={person.color} className={`personShape is-${states[person.id] || 'unavailable'}`} />
              <text x={x} y={y + 14} textAnchor="middle" className="personLabel">{person.name}</text></g>;
          })}
        </svg>
        <div className="officeFallbackNote" role="status"><strong>Tampilan 3D tidak tersedia</strong>
          <span>{floorFailureMessage[failure]}</span>
          {failure === "asset"
            ? <button type="button" onClick={() => window.location.reload()}>Muat ulang halaman</button>
            : <button type="button" onClick={retryScene}>Coba lagi 3D</button>}</div>
      </div> : null}
      {ready && contextLost ? <div className="officeSceneLoading" role="status">
        <strong>Koneksi grafis 3D terputus</strong><span>Browser akan mencoba memulihkannya.</span>
        <button type="button" onClick={retryScene}>Coba lagi 3D</button>
      </div> : null}
      {ready ? <>
        <div className="officeSceneHero"><span className="officeSceneEyebrow"><i />LIVE CONTROL FLOOR</span><strong>AI Office <em>3D</em></strong><small>{status.fresh ? `${activeCount} bekerja · ${blockedCount} tertahan` : "Menunggu data worker"}</small></div>
        <div className="officeScenePulse" data-live={status.fresh && activeCount > 0 ? "true" : "false"} aria-hidden="true"><i /><i /><i /><i /></div>
        {fullscreen && <div className="officeSceneDock" role="group" aria-label="Pilih ruangan">{snapshot.departments.map(row => <button type="button" key={row.id}
          className={`officeDockPill is-${states[row.id] || "unavailable"}${selected === row.id ? " is-selected" : ""}`}
          data-department={row.id} aria-pressed={selected === row.id} onClick={() => onSelect(selected === row.id ? "all" : row.id)}>
          <i />{dockNames[row.id] || row.name}</button>)}</div>}
        {autoFocus && spotlight && spotlightWork ? <div className="officeSceneSpotlight" data-state={spotlightWork.state}>
          <span>FOKUS TUGAS · {spotlight.name.toUpperCase()}</span>
          <strong>{spotlightWork.title}</strong>
          <small>{spotlightWork.stage}{spotlightWork.state === 'running' && spotlightWork.progress_percent != null ? ` · ${Math.round(spotlightWork.progress_percent)}%` : ''}</small>
        </div> : null}
      </> : null}
      {ready ? <div className="officeSceneLabels" data-bubbles={bubbles}>{officeFloorAreas.map(({ id, label }) => <span className={`officeAreaLabel is-${id}`} key={id} ref={element => { if (element) areas.current.set(id, element); else areas.current.delete(id); }}>{label}</span>)}
        {OFFICE_PEOPLE.map(person => {
          const activity = activities[person.id] || "desk";
          const work = officeAgentWork(snapshot,person.id,now,refreshFailed);
          const speech = officeSpeech(snapshot, person.id, now, refreshFailed);
          const chatWith = chats[person.id];
          const chatName = OFFICE_PEOPLE.find(row => row.id === chatWith)?.name || chatWith;
          const emotion = officeEmotion(snapshot, person.id, now, refreshFailed);
          // The answer is always the colleague's real queue status; no made-up work.
          const repairing = person.id === "director" && Boolean(repairBrief);
          const bubble = repairing ? repairBrief
            : chatWith
              ? person.id === "director" ? `Cek progres ${chatName}: apa yang sedang dikerjakan?` : `Menjawab pimpinan: ${speech.text}`
              : speech.text;
          return <button type="button" key={person.id} ref={element => { if (element) labels.current.set(person.id, element); else labels.current.delete(person.id); }}
            className={`officeWalker officePersonLabel${selected === person.id ? " is-selected" : ""}`} style={{ ["--person-color" as string]: person.color }}
            data-person={person.id} data-work-state={work.state} data-stage={work.work[0]?.stage_key || undefined}
            data-progress={work.work[0]?.state === "running" && work.work[0]?.progress_percent != null ? Math.round(work.work[0].progress_percent) : undefined}
            data-job-id={work.work[0]?.job_id || undefined} data-bubble="false" data-chat={chatWith || undefined}
            data-mood={emotion.mood} data-urgent={emotion.urgent || undefined} aria-pressed={selected === person.id}
            aria-label={`${person.name}, ${person.role}. ${activityLabel[activity]}. ${emotion.label}. ${bubble}`}
            onClick={() => onSelect(selected === person.id ? "all" : person.id)}>
            <span className="officeSpeech"><span>{chatWith || repairing ? <MessageCircle size={10} /> : <Radio size={10} />}<b data-mood={emotion.mood}>{emotion.emoticon}</b>{repairing ? "Perbaikan" : chatWith ? "Obrolan" : officeWorkLabel[work.state]}</span><strong>{bubble}</strong></span>
            <span className="officePersonName"><i />{emotion.emoticon} {person.name}<small>{person.role} · {emotion.label}</small></span>
          </button>;
        })}</div> : null}
      {ready && !contextLost && <div className="officeSceneTools" role="group" aria-label="Kontrol tampilan kantor"><button type="button" aria-pressed={snapshot.enabled} disabled={monitorUpdating} aria-label="Pemantauan Kantor AI" title={snapshot.enabled ? "Jeda pemantauan Kantor AI" : "Aktifkan pemantauan Kantor AI"} onClick={() => void toggleOffice()}>{snapshot.enabled ? <PowerOff size={15} /> : <Power size={15} />}</button>
        <button type="button" aria-label="Putar sudut pandang ke kiri" onClick={() => scene.current?.rotate(-Math.PI / 8)}><RotateCcw size={14} /></button>
        <button type="button" aria-label="Putar sudut pandang ke kanan" onClick={() => scene.current?.rotate(Math.PI / 8)}><RotateCw size={14} /></button>
        <button type="button" aria-label="Kembalikan sudut pandang dan pembesaran" onClick={() => { scene.current?.resetView(); setZoom(1); }}><RotateCcw size={13} /></button>
        <span />
        <button type="button" aria-label="Lihat dari atas" onClick={() => scene.current?.tilt(.18)}><ArrowUp size={14} /></button>
        <button type="button" aria-label="Lihat dari samping" onClick={() => scene.current?.tilt(-.18)}><ArrowDown size={14} /></button>
        <span />
        <button type="button" aria-label="Perkecil kantor" disabled={zoom <= .6} onClick={() => setZoom(value => Math.max(.6, value - .2))}><Minus size={15} /></button>
        <button type="button" aria-label="Perbesar kantor" disabled={zoom >= 2.6} onClick={() => setZoom(value => Math.min(2.6, value + .2))}><Plus size={15} /></button>
        <span /><button type="button" aria-pressed={autoFocus} aria-label="Auto fokus ke tugas penting" title="Auto fokus ke tugas penting" onClick={() => setAutoFocus(value => !value)}><LocateFixed size={15} /></button>
        <button type="button" aria-pressed={wide} aria-label="Perluas panggung kantor" title="Perluas panggung" onClick={() => setWide(value => !value)}><MoveVertical size={15} /></button>
        <button type="button" aria-pressed={fullscreen} aria-label="Layar penuh kantor 3D" title={fullscreen ? "Keluar dari layar penuh" : "Layar penuh"} onClick={() => void toggleFullscreen()}>{fullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button>
        <button type="button" aria-pressed={follow} aria-label="Ikuti agen yang dipilih" onClick={() => setFollow(value => !value)}><Crosshair size={15} /></button>
        <button type="button" aria-pressed={bubbles} aria-label="Tampilkan bubble percakapan" onClick={() => setBubbles(value => !value)}><MessageCircle size={15} /></button>
        <button type="button" aria-label={lighting === "auto" ? "Pencahayaan otomatis, ubah ke siang" : lighting === "day" ? "Pencahayaan siang, ubah ke malam" : "Pencahayaan malam, ubah ke otomatis"} onClick={() => setLighting(value => value === "auto" ? "day" : value === "day" ? "night" : "auto")}>{night ? <Moon size={15} /> : <Sun size={15} />}</button></div>}
    </div>
    <div className="officeDioramaFooter"><span><Radio size={13} />{status.fresh ? "Aktivitas mengikuti antrean sistem" : "Menunggu pembaruan aktivitas"}</span></div>
    {chosen && department ? <div className="officePersonDetail"><span style={{ background: chosen.color }}>{chosen.name.charAt(0)}</span><div><strong>{chosen.name} <small>{department.name}</small></strong><p>{chosenWork.work[0] ? `${chosenWork.work[0].stage} · ${chosenWork.work[0].title}` : chosenWork.detail}</p></div><span>{officeWorkLabel[chosenWork.state]}</span></div> : null}
  </div>;
}
