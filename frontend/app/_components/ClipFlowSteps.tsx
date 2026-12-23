import { ArrowRight, Check } from "lucide-react";

export type ClipFlowStepsProps = {
  sourceReady: boolean;
  processing: boolean;
  resultsReady: boolean;
  uploadsReady: boolean;
};

const STEPS = [
  { key: "source", label: "Pilih sumber", detail: "YouTube, artikel, atau cerita", href: "/#quick-start-title" },
  { key: "settings", label: "Atur clip", detail: "Durasi, caption, kualitas", href: "/#production-settings" },
  { key: "queue", label: "Antrekan", detail: "Scan lalu render", href: "/#active-process" },
  { key: "results", label: "Tinjau hasil", detail: "Periksa dan unduh clip", href: "/#results" },
  { key: "upload", label: "Upload", detail: "Facebook, TikTok, YouTube", href: "/#automation" },
] as const;

export function ClipFlowSteps({ sourceReady, processing, resultsReady, uploadsReady }: ClipFlowStepsProps) {
  const done = [sourceReady, sourceReady, processing || resultsReady, resultsReady, uploadsReady];
  const currentIndex = done.findIndex((value) => !value);
  return (
    <nav className="clipFlow" aria-label="Alur pembuatan video clip">
      {STEPS.map((step, index) => {
        const complete = done[index];
        const current = index === currentIndex;
        return (
          <a
            key={step.key}
            href={step.href}
            className={`clipFlowStep${complete ? " isComplete" : ""}${current ? " isCurrent" : ""}`}
            aria-current={current ? "step" : undefined}
          >
            <span className="clipFlowIndex">{complete ? <Check size={13} /> : index + 1}</span>
            <span className="clipFlowCopy"><strong>{step.label}</strong><small>{step.detail}</small></span>
            {index < STEPS.length - 1 ? <ArrowRight className="clipFlowArrow" size={14} /> : null}
          </a>
        );
      })}
    </nav>
  );
}
