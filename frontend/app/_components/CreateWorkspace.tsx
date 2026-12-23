import type { ReactNode } from "react";
import { ClipFlowSteps, type ClipFlowStepsProps } from "./ClipFlowSteps";

type CreateWorkspaceProps = {
  hidden: boolean;
  flow: ClipFlowStepsProps;
  source: ReactNode;
  status: ReactNode;
  settings: ReactNode;
};

export function CreateWorkspace({ hidden, flow, source, status, settings }: CreateWorkspaceProps) {
  return (
    <div className="studioCreateColumns" hidden={hidden}>
      <div className="studioCreateFlow">
        <ClipFlowSteps {...flow} />
      </div>
      <div className="studioCreateMain">{source}</div>
      <aside className="studioCreateAside">
        {status}
        {settings}
      </aside>
    </div>
  );
}
