import type { AutoViralScheduleStatus, TikTokUploadJob, YouTubeUploadJob } from "../../types/clip.type";
import { CronActivity } from "./CronActivity";
import { UploadQueuePanel } from "./UploadQueuePanel";

type AutomationWorkspaceProps = {
  schedule: AutoViralScheduleStatus | null;
  receivedAt: number | null;
  refreshFailed: boolean;
  youtube: YouTubeUploadJob[];
  tiktok: TikTokUploadJob[];
};

export function AutomationWorkspace({ schedule, receivedAt, refreshFailed, youtube, tiktok }: AutomationWorkspaceProps) {
  return (
    <div className="studioAutomation">
      <CronActivity schedule={schedule} receivedAt={receivedAt} refreshFailed={refreshFailed} />
      <UploadQueuePanel youtube={youtube} tiktok={tiktok} />
    </div>
  );
}
