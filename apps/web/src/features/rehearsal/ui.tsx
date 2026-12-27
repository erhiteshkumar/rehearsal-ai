import type { ReactNode } from "react";

const button = "inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-lg border px-5 py-2 font-semibold disabled:cursor-not-allowed disabled:border-edge disabled:bg-well disabled:text-muted";

export const primary = `${button} border-brand bg-brand text-white hover:bg-brand-deep`;
export const secondary = `${button} border-edge bg-white text-ink hover:bg-well`;
export const danger = `${button} border-danger bg-danger text-white hover:bg-red-800`;
export const card = "rounded-xl border border-line bg-white p-5";

const PATHS = {
  alert: "M12 7v6m0 3.5v.01M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  check: "m8 12.5 2.7 2.7L16 9.5M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  chevron: "m7 10 5 5 5-5",
  circle: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  level: "M8 12h8m5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z",
  lock: "M7 11V8a5 5 0 0 1 10 0v3M6 11h12v9H6z",
  mic: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3ZM6 11a6 6 0 0 0 12 0M12 17v4",
  muted: "M4 9.5v5h3.5L12 18V6L7.5 9.5H4Zm12 .5 4 4m0-4-4 4",
  spinner: "M12 3a9 9 0 1 0 9 9",
  stop: "M7 7h10v10H7z",
};

export type IconName = keyof typeof PATHS;

/** Decorative only: always put words beside it. */
export function Icon({ name, className = "" }: { name: IconName; className?: string }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"
      strokeLinejoin="round" className={`size-5 shrink-0 ${name === "spinner" ? "motion-safe:animate-spin" : ""} ${className}`}>
      <path d={PATHS[name]} />
    </svg>
  );
}

export function ErrorMessage({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="mt-4 flex items-start gap-3 rounded-lg border border-danger/30 bg-frustrated-wash px-4 py-3 font-medium text-danger">
      <Icon name="alert" className="mt-0.5" />
      <span>{children}</span>
    </p>
  );
}

export function ScoreRing({ score }: { score: number }) {
  return (
    <div className="relative size-32 shrink-0">
      <svg aria-hidden="true" viewBox="0 0 36 36" fill="none" strokeWidth="3" className="size-full -rotate-90">
        <circle cx="18" cy="18" r="16" className="stroke-stone-200" />
        {score > 0 && <circle cx="18" cy="18" r="16" pathLength="100"
          strokeDasharray={score < 100 ? `${score} 100` : undefined} className="stroke-brand" />}
      </svg>
      <p className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-display text-4xl font-bold">{score}</span>
        <span className="text-sm text-muted">out of 100</span>
      </p>
    </div>
  );
}

export function Title({ eyebrow, title, children }: { eyebrow: ReactNode; title: string; children: string }) {
  return (
    <>
      <div className="text-sm font-semibold text-brand">{eyebrow}</div>
      <h1 className="mt-2 font-display text-3xl font-bold tracking-tight sm:text-4xl">{title}</h1>
      <p className="mt-2 text-muted">{children}</p>
    </>
  );
}
