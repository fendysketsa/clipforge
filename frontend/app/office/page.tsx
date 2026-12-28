import type { Metadata } from "next";
import { ArrowLeft, Building2 } from "lucide-react";
import { AIOfficePanel } from "../_components/AIOfficePanel";
import { ThemeSwitch } from "../_components/ThemeSwitch";

export const metadata: Metadata = {
  title: "Kantor AI · ClipForge Studio",
  description: "Denah 3D dan aktivitas tim produksi RYUUNDY.",
};

export default function OfficePage() {
  return (
    <div className="officeWorkspace">
      <a className="studioSkipLink" href="#office-content">Lewati ke konten</a>
      <header className="officeMasthead">
        <div className="officeMastheadInner">
          <a className="officeStudioBack" href="/#overview"><ArrowLeft size={16} /> Kembali ke Studio</a>
          <span className="officeMastheadIdentity"><Building2 size={16} /> RYUUNDY <span>Studio</span></span>
          <ThemeSwitch />
        </div>
      </header>
      <main className="officeWorkspaceContent" id="office-content" tabIndex={-1}>
        <AIOfficePanel />
      </main>
    </div>
  );
}
