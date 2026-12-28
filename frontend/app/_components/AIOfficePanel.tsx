"use client";
import { useEffect, useState } from "react";
import { ArrowUpRight, CheckCheck, ChevronDown, Clock3, Loader2, Radio, RefreshCw, RotateCcw, Trash2, TriangleAlert } from "lucide-react";
import toast from "react-hot-toast";
import { API_BASE, decideAIOfficeYouTube, deleteAIOfficeReview, getAIOffice, getAIOfficeYouTubeDecisions, requestAIOfficeCheck, retryAIOfficeReview, type AIOfficeYouTubeDecision } from "../../lib/apiClient";
import { officeActivityStatus, officeAgentWork, officeEmoticon, officeIncidents, officeMoodLabel, officeTime, officeTodos, officeWorkLabel, type AIOfficeSnapshot } from "../../lib/aiOffice";
import { createPollingTask } from "../../lib/pollTask";
import { OfficeLiveDesk } from "./OfficeLiveDesk";
import { OfficeStudioFloor } from "./OfficeStudioFloor";

const WORK_PRIORITY = { running: 0, queued: 1, blocked: 2 };
const OFFICE_LINKS = [
  ["create", "Buat video"],
  ["results", "Hasil video"],
  ["history", "Riwayat produksi"],
  ["automation", "Jadwal produksi"],
  ["facebook", "Facebook Studio"],
  ["settings", "Koneksi platform"],
] as const;

export function AIOfficePanel() {
  const [snapshot, setSnapshot] = useState<AIOfficeSnapshot | null>(null);
  const [refreshFailed, setRefreshFailed] = useState(false), [requesting, setRequesting] = useState(false);
  const [reviewBusy, setReviewBusy] = useState("");
  const [decisions, setDecisions] = useState<AIOfficeYouTubeDecision[]>([]);
  const [decisionBusy, setDecisionBusy] = useState("");
  const [now, setNow] = useState(Date.now), [department, setDepartment] = useState("all");
  useEffect(() => {
    const poll = createPollingTask(async current => {
      const loadDecisions = getAIOfficeYouTubeDecisions().then(result => {
        if (current()) setDecisions(result);
      });
      const loadOffice = getAIOffice().then(result => {
        if (current()) {
          setSnapshot(result);
          setRefreshFailed(false);
          setNow(Date.now());
        }
      }).catch(() => {
        if (current()) setRefreshFailed(true);
      });
      await Promise.allSettled([loadOffice, loadDecisions]);
    }, () => !document.hidden);
    const refresh = () => {
      if (document.hidden) return;
      setNow(Date.now());
      void poll.run();
    };
    refresh();
    const timer = window.setInterval(refresh, 5_000);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      poll.stop();
      window.clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, []);
  const decide = async (row: AIOfficeYouTubeDecision, choice: "yes" | "no") => {
    if (decisionBusy) return;
    setDecisionBusy(row.id);
    try {
      await decideAIOfficeYouTube(row, choice);
      setDecisions(rows => rows.filter(item => item.id !== row.id));
      toast.success(choice === "yes" ? "Video masuk antrean YouTube." : "Video tidak dikirim ke YouTube.");
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Keputusan belum berhasil.");
    } finally {
      setDecisionBusy("");
    }
  };
  const check = async () => {
    if (requesting) return;
    setRequesting(true);
    try {
      const result = await requestAIOfficeCheck();
      if (result.accepted) toast.success(result.message); else toast.error(result.message);
      setSnapshot(await getAIOffice()); setRefreshFailed(false); setNow(Date.now());
    } catch (error) { toast.error(error instanceof Error ? error.message : "Pemeriksaan belum dapat dijalankan."); }
    finally { setRequesting(false); }
  };
  const actOnReview = async (jobId: string, action: "retry" | "delete") => {
    if (reviewBusy) return;
    setReviewBusy(jobId + action);
    try {
      const result = action === "retry" ? await retryAIOfficeReview(jobId) : await deleteAIOfficeReview(jobId);
      toast.success(action === "retry" && "message" in result ? String(result.message) : "Pekerjaan dihapus dari antrean.");
      setSnapshot(await getAIOffice()); setNow(Date.now());
    } catch (error) { toast.error(error instanceof Error ? error.message : "Aksi review belum berhasil."); }
    finally { setReviewBusy(""); }
  };
  const status = officeActivityStatus(snapshot, now, refreshFailed);
  const departments = snapshot?.departments || [];
  const activity = departments.map(row => officeAgentWork(snapshot,row.id,now,refreshFailed));
  const names = new Map(departments.map(row => [row.id,row.name]));
  const totals = activity.reduce((sum, row) => ({
    running: sum.running + row.running_count,
    queued: sum.queued + row.queued_count,
    blocked: sum.blocked + row.blocked_count,
  }), { running: 0, queued: 0, blocked: 0 });
  const work = activity.filter(row => department === "all" || row.id === department)
    .flatMap(row => row.work.map(item => ({ ...item, department: row.id })))
    .sort((a, b) => WORK_PRIORITY[a.state] - WORK_PRIORITY[b.state]);
  const incidents = officeIncidents(snapshot,"all",department);
  const todos = officeTodos(snapshot, department);
  const observed = snapshot?.control_version === 2 && snapshot.incident_observation_available;
  const statusLabel = refreshFailed ? "Sambungan terganggu"
    : snapshot && !snapshot.enabled ? "Pemantauan dijeda"
    : status.fresh ? "Terhubung"
    : snapshot ? "Menunggu pembaruan" : "Menghubungkan";
  const metrics = [
    ["Sedang bekerja", totals.running],
    ["Dalam antrean", totals.queued],
    ["Tertahan", totals.blocked],
  ] as const;
  return <section className="officeHQ" aria-labelledby="ai-office-title">
    <header className="officeHQHeading">
      <div>
        <span className="officeEyebrow">Operasional studio</span>
        <h1 id="ai-office-title">Kantor AI<span>.</span></h1>
        <p>Pantau pekerjaan tim, progres render, dan kendala yang perlu ditangani.</p>
      </div>
      <div className="officeHQActions">
        <div className={`officeHQStatus${!status.fresh || !snapshot?.enabled ? " is-stale" : ""}`} role="status">
          {status.fresh && snapshot?.enabled ? <Radio size={15} /> : <Clock3 size={15} />}
          {statusLabel}
        </div>
        <button className="officeCommand" type="button" disabled={requesting || !snapshot?.enabled} onClick={() => void check()}>
          {requesting ? <Loader2 size={15} className="spin" /> : <RefreshCw size={15} />}
          {requesting ? "Memeriksa…" : "Periksa sistem"}
        </button>
      </div>
    </header>
    <div className="officeSummary">
      <dl className="officeMetrics" aria-label="Ringkasan antrean">
        {metrics.map(([label, value]) => <div key={label}>
          <dt>{label}</dt><dd>{status.fresh ? value : "—"}</dd>
        </div>)}
      </dl>
      <div className="officeJumpLinks">
        {status.observedAt && <span>Diperbarui {officeTime(status.observedAt)}</span>}
        <nav aria-label="Bagian Kantor AI">
          <a href="#office-floor">Denah 3D</a>
          <a href="#office-work-title">Pekerjaan</a>
          <a href="#office-todo-title">To-do</a>
        </nav>
      </div>
    </div>
    {decisions.length > 0 && <section className="officeWorkBoard" aria-labelledby="office-youtube-decisions">
      <header className="officeSectionHead"><h2 id="office-youtube-decisions">Keputusan upload YouTube</h2></header>
      <ol className="officeWorkList">{decisions.map(row => <li className="officeDecisionRow" key={row.id}>
        <span className="officeWorkState"><Clock3 size={14} />{row.review.decision === "PASS_UPLOAD" ? "Siap diputuskan" : row.review.decision ? "Ditahan AI" : "Diperiksa AI"}</span>
        <div>
          <a href={API_BASE + row.clip_url} target="_blank" rel="noreferrer">{row.title}<ArrowUpRight size={12} /></a>
          <p>{row.target_channel} · {row.dry_run ? "Uji upload" : row.visibility}{row.publish_at ? ` · ${new Date(row.publish_at).toLocaleString("id-ID", { timeZone: "Asia/Jakarta" })} WIB` : ""}</p>
          {row.review.roles ? <details><summary>Catatan AI</summary>
            {(["editorial", "direksi", "presdireksi"] as const).map(role =>
              <p key={role}>{role === "editorial" ? "Editorial" : role === "direksi" ? "Direksi AI" : "Presdireksi AI"} · {row.review.roles?.[role].evidence}</p>)}
          </details> : row.review.reason && <p>{row.review.reason}</p>}
        </div>
        <span className="officeReviewActions">
          <button type="button" disabled={Boolean(decisionBusy) || row.review.decision !== "PASS_UPLOAD"} onClick={() => void decide(row, "yes")}>Ya, upload</button>
          <button type="button" disabled={Boolean(decisionBusy)} onClick={() => void decide(row, "no")}>Tidak</button>
        </span>
      </li>)}</ol>
    </section>}
    {snapshot?.departments.length ? <div className="officeWorkspaceGrid">
      <OfficeStudioFloor snapshot={snapshot} now={now} refreshFailed={refreshFailed} selected={department} onSelect={setDepartment} />
      <OfficeLiveDesk snapshot={snapshot} now={now} refreshFailed={refreshFailed} selected={department} onSelect={setDepartment} />
    </div> : <div id="office-floor" className="officeFloor officeFloorLoading" role="status">
      {refreshFailed ? <TriangleAlert size={22} /> : <Loader2 size={22} className="spin" />}
      <h2>{refreshFailed ? "Kantor belum dapat dihubungi" : snapshot ? "Belum ada bagian untuk ditampilkan" : "Menyiapkan kantor…"}</h2>
      {refreshFailed && <p>Sistem akan mencoba menyambung kembali.</p>}
    </div>}
    <nav className="officeWorkTools" aria-label="Alat kerja studio">
      {OFFICE_LINKS.map(([view, label]) => <a href={`/#${view}`} key={view}>{label} <ArrowUpRight size={14} /></a>)}
    </nav>
    <div className="officeWorkspaceDetails">
    <section className="officeWorkBoard" aria-labelledby="office-work-title"><header className="officeSectionHead"><h2 id="office-work-title">Antrean & pekerjaan{department !== "all" ? ` · ${names.get(department) || department}` : ""}</h2>{department !== "all" ? <button className="officeQuietButton" type="button" onClick={() => setDepartment("all")}>Semua bagian</button> : <span className="officeTotal">{status.fresh ? `${work.length} terlihat` : "Data belum mutakhir"}</span>}</header>
      {!status.fresh ? <p className="officeWorkEmpty">Status pekerjaan menunggu data antrean terbaru dari server.</p> : !work.length ? <p className="officeWorkEmpty"><CheckCheck size={16} />Tidak ada pekerjaan aktif pada pilihan ini.</p> : <ol className="officeWorkList">{work.slice(0,12).map(item => <li className={`is-${item.state}`} key={`${item.department}:${item.id}`} data-work-id={item.id} data-stage={item.stage_key || undefined}>
        <span className="officeWorkState">{item.state === "running" ? <Radio size={13} /> : item.state === "queued" ? <Clock3 size={13} /> : <TriangleAlert size={13} />}{officeWorkLabel[item.state]}</span>
        <div><a href={`/#${item.destination}`}>{item.title}<ArrowUpRight size={12} /></a><p>{names.get(item.department)}{item.platform ? ` · ${item.platform}` : ""} · {item.stage}</p>{item.job_id ? <small>Job {item.job_id.slice(0,8)}</small> : null}{item.state === "running" && item.progress_percent != null ? <span className="officeWorkMeter"><i style={{ width: `${Math.round(item.progress_percent)}%` }} /></span> : null}</div>
        <span className="officeWorkProgress">{item.state === "running" && item.progress_percent != null ? `${Math.round(item.progress_percent)}%` : "—"}</span>
      </li>)}</ol>}
      {work.length > 12 ? <a className="officeWorkMore" href="/#history">Lihat pekerjaan lainnya <ArrowUpRight size={13} /></a> : null}
    </section>
    <section className="officeTodoBoard" aria-labelledby="office-todo-title" data-todo-count={todos.length}>
      <header className="officeSectionHead"><h2 id="office-todo-title">To-do kantor{department !== "all" ? ` · ${names.get(department) || department}` : ""}</h2><span className="officeTotal">{todos.length} tercatat · {todos.filter(row => row.urgency === "urgent").length} mendesak</span></header>
      {!todos.length ? <p className="officeWorkEmpty"><CheckCheck size={16} />Belum ada to-do terbuka pada pilihan ini.</p> : <ol className="officeTodoList">{todos.slice(0,16).map(row => <li key={`${row.source}:${row.id}`} className={`is-${row.urgency}`} data-todo-source={row.source} data-urgency={row.urgency} data-mood={row.mood}>
        <span className="officeTodoMood" title={officeMoodLabel[row.mood]}>{officeEmoticon[row.mood]}</span>
        <div><h4>{row.title}</h4><p>{names.get(row.department) || row.department}{row.detail ? ` · ${row.detail}` : ""}</p></div>
        <span className="officeTodoUrgency">{row.urgency === "urgent" ? "SEGERA" : row.urgency === "normal" ? "Aktif" : "Siaga"}</span>
      </li>)}</ol>}
    </section>
    {incidents.length || !observed && snapshot ? <details className="officeIncidentBoard">
      <summary>
        <TriangleAlert size={16} />
        {observed ? `${incidents.length} kendala${incidents.some(row => row.state === "needs_operator") ? " · perlu diperiksa" : ""}${snapshot?.director?.active_repair ? " · pimpinan memperbaiki" : ""}` : "Status kendala belum tersedia"}
        <ChevronDown size={16} aria-hidden="true" />
      </summary>
      <ol className="officeIncidentList">{incidents.map(item => <li key={item.id}>
        <div className="officeIncidentMeta">{names.get(item.department)} · {item.state === "needs_operator" ? "Perlu keputusan Anda" : "Menunggu pemulihan"}</div>
        <h4>{item.title}</h4><p>{item.reason}</p>
        <a href={`/#${item.destination}`}>{item.destination === "settings" ? "Kelola koneksi" : "Lihat pekerjaan"}<ArrowUpRight size={12} /></a>
        {item.job_id && ["review_quality", "defer_manual_review"].includes(item.action) ? <span className="officeReviewActions">
          <button type="button" disabled={Boolean(reviewBusy)} onClick={() => void actOnReview(item.job_id!, "retry")}><RotateCcw size={12} />Ulangi beda pendekatan</button>
          <button type="button" disabled={Boolean(reviewBusy)} onClick={() => void actOnReview(item.job_id!, "delete")}><Trash2 size={12} />Hapus dari antrean</button>
        </span> : null}
      </li>)}</ol>
    </details> : null}
    </div>
  </section>;
}
