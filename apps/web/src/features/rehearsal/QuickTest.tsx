import { Icon, secondary } from "./ui";

export type Progress = { text: string; step: number };

/** Progress of the Judge Quick-Test. Each sample reply is one step and the customer's answer is the next. */
export default function QuickTest({ progress, samples, customer, onStop }: {
  progress: Progress; samples: number; customer: string; onStop: () => void;
}) {
  const steps = Array.from({ length: samples }, (_, index) => [`Sample reply ${index + 1}`, `${customer} replies`]).flat();
  return (
    <section aria-label="Quick-Test progress" className="mt-6 rounded-xl border border-brand bg-white p-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <p className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <strong className="font-display text-xl">Judge Quick-Test</strong>
          <span className="flex items-center gap-2">
            <Icon name="spinner" className="text-brand" />
            <span data-testid="quick-progress">{progress.text}</span>
          </span>
        </p>
        <button type="button" onClick={onStop} className={secondary}>Stop and take over</button>
      </div>
      <ol aria-label="Steps" className="mt-4 grid grid-cols-2 gap-2 text-sm font-medium lg:grid-cols-4">
        {steps.map((label, index) => {
          const done = index < progress.step;
          const current = index === progress.step;
          return (
            <li key={index} aria-current={current ? "step" : undefined}
              className={`flex items-center gap-2 rounded-lg border p-3 ${current ? "border-brand bg-relieved-wash font-semibold" : done ? "border-line bg-teal-50" : "border-line bg-well text-muted"}`}>
              <Icon name={done ? "check" : current ? "spinner" : "circle"} className={done || current ? "text-brand" : ""} />
              {label}
              {done && <span className="sr-only"> (done)</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
