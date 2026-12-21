import { severityLabel, stageLabel, statusLabel } from "@/lib/format";
import type { AlertStatus, IncidentStatus, Severity, Stage } from "@/lib/types";

import { cx } from "./cx";

const TEXT: Record<Severity, string> = {
  critical: "text-critical",
  high: "text-high",
  medium: "text-medium",
  low: "text-low",
};
const TINT: Record<Severity, string> = {
  critical: "bg-critical-bg",
  high: "bg-high-bg",
  medium: "bg-medium-bg",
  low: "bg-low-bg",
};
export const FILL: Record<Severity, string> = {
  critical: "bg-fill-critical",
  high: "bg-fill-high",
  medium: "bg-fill-medium",
  low: "bg-fill-low",
};

/** Each level has its own shape: diamond, triangle, square, ring. */
export function SeverityMark({ severity, className }: { severity: Severity; className?: string }) {
  const shape = {
    critical: <path d="M5 0 10 5 5 10 0 5Z" fill="currentColor" />,
    high: <path d="M5 .8 9.8 9.2H.2Z" fill="currentColor" />,
    medium: <path d="M1.2 1.2h7.6v7.6H1.2Z" fill="currentColor" />,
    low: <circle cx="5" cy="5" r="3.4" fill="none" stroke="currentColor" strokeWidth="1.6" />,
  }[severity];
  return (
    <svg
      viewBox="0 0 10 10"
      aria-hidden="true"
      data-shape={severity}
      className={cx("size-2.5 shrink-0", TEXT[severity], className)}
    >
      {shape}
    </svg>
  );
}

export function SeverityBadge({ severity, tint = false }: { severity: Severity; tint?: boolean }) {
  return (
    <span
      className={cx(
        "inline-flex items-center gap-1.5 text-label font-medium whitespace-nowrap",
        TEXT[severity],
        tint && cx("rounded px-1.5 py-0.5", TINT[severity]),
      )}
    >
      <SeverityMark severity={severity} />
      {severityLabel[severity]}
    </span>
  );
}

const STATUS: Record<AlertStatus, { text: string; dot: string }> = {
  open: { text: "text-open", dot: "border-open bg-transparent" },
  investigating: { text: "text-investigating", dot: "border-investigating bg-investigating" },
  resolved: { text: "text-resolved", dot: "border-resolved bg-resolved" },
  false_positive: { text: "text-false-positive", dot: "border-false-positive bg-transparent border-dashed" },
};

export function StatusBadge({ status }: { status: AlertStatus | IncidentStatus }) {
  return (
    <span className={cx("inline-flex items-center gap-1.5 text-label whitespace-nowrap", STATUS[status].text)}>
      <span aria-hidden="true" className={cx("size-2 shrink-0 rounded-full border", STATUS[status].dot)} />
      {statusLabel[status]}
    </span>
  );
}

const STAGES: Stage[] = ["recon", "access", "compromise", "impact"];

/** The way an attack progresses; steps not reached stay empty. */
export function StageTrack({ stage, compact }: { stage: Stage; compact?: boolean }) {
  const reached = STAGES.indexOf(stage);
  if (compact) {
    return (
      <span className="inline-flex items-center gap-2 text-label">
        <span aria-hidden="true" className="flex gap-0.5">
          {STAGES.map((s, i) => (
            <span key={s} className={cx("h-2 w-3.5", i <= reached ? "bg-ink-2" : "border border-line-strong")} />
          ))}
        </span>
        {stageLabel[stage]}
      </span>
    );
  }
  return (
    <ol className="grid grid-cols-4 gap-0.5" aria-label={`Stage reached: ${stageLabel[stage]}`}>
      {STAGES.map((s, i) => (
        <li key={s}>
          <span className={cx("block h-1.5", i <= reached ? "bg-ink-2" : "border border-line-strong")} />
          <span className={cx("mt-1.5 block text-label", i === reached ? "font-medium text-ink" : "text-ink-2")}>
            {stageLabel[s]}
            {i === reached && <span className="font-normal text-ink-2"> · reached</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

/** Risk on a 0 to 100 line. The number carries the meaning; the bar makes rows comparable. */
export function RiskBar({ score, className }: { score: number; className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-2", className)}>
      <span className="num w-6 text-right text-table">{Math.round(score)}</span>
      <span aria-hidden="true" className="relative h-1.5 w-20 bg-line">
        <span
          className="absolute inset-y-0 left-0 bg-ink-2"
          style={{ width: `${Math.max(0, Math.min(100, score))}%` }}
        />
      </span>
    </span>
  );
}
