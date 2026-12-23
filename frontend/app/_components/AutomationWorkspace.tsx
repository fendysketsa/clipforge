import type { ReactNode } from "react";
import type { AutoViralScheduleStatus, TikTokUploadJob, YouTubeUploadJob } from "../../types/clip.type";
import { CronActivity } from "./CronActivity";
import { UploadQueuePanel } from "./UploadQueuePanel";

type AutomationWorkspaceProps = {
  office: ReactNode;
  schedule: AutoViralScheduleStatus | null;
  receivedAt: number | null;
  refreshFailed: boolean;
  youtube: YouTubeUploadJob[];
  tiktok: TikTokUploadJob[];
};

export function AutomationWorkspace({ office, schedule, receivedAt, refreshFailed, youtube, tiktok }: AutomationWorkspaceProps) {
  return (
    <div className="studioAutomation">
      {office}
      <details className="officeSystemDetails">
        <summary>Jadwal produksi & antrean platform</summary>
        <CronActivity schedule={schedule} receivedAt={receivedAt} refreshFailed={refreshFailed} />
        <UploadQueuePanel youtube={youtube} tiktok={tiktok} />
      </details>
    </div>
  );
}
