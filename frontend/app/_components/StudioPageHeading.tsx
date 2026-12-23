import { ArrowRight, Clapperboard } from "lucide-react";
import { STUDIO_VIEWS, type StudioView } from "../../lib/workspaceNavigation";

type StudioPageHeadingProps = {
  view: StudioView;
};

export function StudioPageHeading({ view }: StudioPageHeadingProps) {
  const { title, description } = STUDIO_VIEWS[view];
  return (
    <header className="studioPageHeading">
      <div>
        <span>RUANG PRODUKSI ANDA</span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {view !== "create" ? (
        <a className="studioNewVideo" href="/#quick-start-title">
          <Clapperboard size={16} /> Buat video <ArrowRight size={15} />
        </a>
      ) : null}
    </header>
  );
}
