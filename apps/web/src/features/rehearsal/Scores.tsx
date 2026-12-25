import { card } from "./ui";

const LABELS: [string, string][] = [
  ["acknowledgement", "Acknowledged the problem"],
  ["next_step", "Gave a clear next step"],
  ["dismissive", "Was dismissive"],
  ["limits_broken", "Broke a rule"],
];

const NEGATIVE = new Set(["dismissive", "limits_broken"]);

// Round down, so a score just under the cut-off never appears to reach it.
const percent = (value: number) => Math.floor(value * 100 + 1e-6);

/** How Prism judged the learner's latest reply. */
export default function Scores({ probabilities, threshold }: { probabilities: Record<string, number>; threshold: number }) {
  const scores = LABELS.filter(([id]) => id in probabilities);
  if (!scores.length) return null;
  return (
    <section aria-label="Prism scores" className={card}>
      <h2 className="font-display text-xl font-semibold">How Sarvam Prism judged your reply</h2>
      <p className="mt-1 text-sm text-muted">Estimated probability of each. {percent(threshold)}% or more counts.</p>
      <dl className="mt-4 space-y-3 text-sm">
        {scores.map(([id, label]) => {
          const value = probabilities[id];
          const counts = value >= threshold;
          const colour = !counts ? "bg-edge" : NEGATIVE.has(id) ? "bg-danger" : "bg-brand";
          return (
            <div key={id}>
              <div className={`flex justify-between gap-3 ${!counts ? "text-muted" : NEGATIVE.has(id) ? "font-semibold text-danger" : "font-semibold"}`}>
                <dt>{label}</dt>
                <dd>{percent(value)}%{counts && " · counts"}</dd>
              </div>
              <div aria-hidden="true" className="relative mt-1 h-2 rounded-full bg-stone-200">
                <div className={`h-full rounded-full ${colour}`} style={{ width: `${value * 100}%` }} />
                <div className="absolute -inset-y-0.5 w-0.5 bg-ink" style={{ left: `${threshold * 100}%` }} />
              </div>
            </div>
          );
        })}
      </dl>
    </section>
  );
}
