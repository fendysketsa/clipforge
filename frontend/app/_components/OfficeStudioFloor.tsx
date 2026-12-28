"use client";
import { useEffect, useState } from "react";
import { Pause, Play } from "lucide-react";
import { officeActivityStatus, officeAgentWork, officeWorkLabel, type AIOfficeSnapshot } from "../../lib/aiOffice";
import { Office3DFloor } from "./OfficeLivingFloor";
import { useOfficeRuntime } from "./OfficeRuntimeProvider";

export function OfficeStudioFloor({ snapshot, now, refreshFailed, selected, onSelect }: {
  snapshot: AIOfficeSnapshot; now: number; refreshFailed: boolean; selected: string; onSelect: (value: string) => void;
}) {
  const { enabled, setEnabled } = useOfficeRuntime();
  const [paused, setPaused] = useState(false), [visible, setVisible] = useState(true), [reduced, setReduced] = useState(false);
  const [motionRequested, setMotionRequested] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => { setVisible(!document.hidden); setReduced(media.matches); };
    update(); document.addEventListener("visibilitychange", update); media.addEventListener("change", update);
    return () => { document.removeEventListener("visibilitychange", update); media.removeEventListener("change", update); };
  }, []);
  const motionPaused = !enabled || paused || reduced && !motionRequested;
  const animate = snapshot.enabled && officeActivityStatus(snapshot, now, refreshFailed).fresh && visible && !motionPaused;
  return <section className="officeFloor" id="office-floor" aria-labelledby="office-floor-title" data-motion={animate ? "live" : "paused"}>
    <header className="officeSectionHead"><h2 id="office-floor-title">Denah kantor 3D</h2><button type="button" className="officeQuietButton" aria-pressed={motionPaused} title="Jeda tampilan; pekerjaan server tetap berjalan." onClick={() => {
      if (motionPaused) { setEnabled(true); setMotionRequested(true); setPaused(false); }
      else setPaused(true);
    }}>{motionPaused ? <Play size={13} /> : <Pause size={13} />}{motionPaused ? "Aktifkan gerak" : "Jeda gerak"}</button></header>
    <Office3DFloor snapshot={snapshot} now={now} refreshFailed={refreshFailed} selected={selected} onSelect={onSelect} animate={animate} />
    <div className="officeFloorRooms" role="group" aria-label="Pilih bagian">{snapshot.departments.map(department => {
      const row=officeAgentWork(snapshot,department.id,now,refreshFailed);
      const primary = row.work[0];
      const progress = primary?.state === "running" && primary.progress_percent != null ? Math.round(primary.progress_percent) : null;
      return <button type="button" className={`officeRoom is-${row.state}`} key={department.id} data-department={department.id} data-stage={primary?.stage_key || undefined} aria-pressed={selected===department.id} onClick={()=>onSelect(selected===department.id ? "all":department.id)}><strong><i aria-hidden="true" />{department.name}</strong><span>{officeWorkLabel[row.state]}{row.running_count ? ` · ${row.running_count}` : row.queued_count ? ` · ${row.queued_count}` : ""}{row.blocked_count ? ` · ${row.blocked_count} tertahan` : ""}</span>{progress != null ? <i className="officeRoomMeter"><i style={{ width: `${progress}%` }} /></i> : null}</button>;
    })}</div>
  </section>;
}
