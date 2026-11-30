"use client";
import { useEffect, useState } from "react";
import { getAIOffice } from "../../lib/apiClient";
import type { AIOfficeSnapshot } from "../../lib/aiOffice";
import { Office3DFloor } from "../_components/OfficeLivingFloor";
import { createPollingTask } from "../../lib/pollTask";

/** Distraction-free full-page view of the realtime AI Office floor. */
export default function OfficePage() {
  const [snapshot, setSnapshot] = useState<AIOfficeSnapshot | null>(null);
  const [now, setNow] = useState(Date.now);
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState("all");
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    const poll = createPollingTask(async current => {
      try {
        const value = await getAIOffice();
        if (current()) { setSnapshot(value); setFailed(false); setNow(Date.now()); }
      } catch { if (current()) { setFailed(true); setNow(Date.now()); } }
    }, () => !document.hidden);
    const visibility = () => { setVisible(!document.hidden); void poll.run(); };
    visibility();
    window.addEventListener("focus", poll.run);
    document.addEventListener("visibilitychange", visibility);
    const timer = window.setInterval(poll.run, 5_000);
    const clock = window.setInterval(() => setNow(Date.now()), 1_000);
    return () => {
      poll.stop(); window.clearInterval(timer); window.clearInterval(clock);
      window.removeEventListener("focus", poll.run);
      document.removeEventListener("visibilitychange", visibility);
    };
  }, []);
  return <main className="officeFullPage">
    {snapshot ? <Office3DFloor snapshot={snapshot} now={now} refreshFailed={failed}
      selected={selected} onSelect={setSelected} animate={visible} /> :
      <div className="officeFloorLoading"><strong>{failed ? "Kantor belum dapat dihubungi" : "Menyiapkan ruangan & tim Anda"}</strong></div>}
  </main>;
}
