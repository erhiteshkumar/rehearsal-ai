import { Icon, type IconName } from "./ui";

// Ordered from worst to best, as in the emotion engine.
const MOODS: Record<string, { icon: IconName; colour: string }> = {
  Frustrated: { icon: "alert", colour: "border-frustrated bg-frustrated-wash text-frustrated" },
  Neutral: { icon: "level", colour: "border-neutral bg-neutral-wash text-neutral" },
  Relieved: { icon: "check", colour: "border-relieved bg-relieved-wash text-relieved" },
};

/** The name each mood shows, from the scenario's playbook. */
export type MoodNames = Record<string, { label: string }>;

export function MoodBadge({ mood, names }: { mood: string; names: MoodNames }) {
  const { icon, colour } = MOODS[mood];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full align-middle border px-3 py-1 font-medium ${colour}`}>
      <Icon name={icon} />{names[mood].label}
    </span>
  );
}

/** Where the character is on the way to the best mood. */
export function MoodPath({ mood, names }: { mood: string; names: MoodNames }) {
  return (
    <ol aria-label="Mood path" className="mt-4 grid grid-cols-3 gap-2 text-sm font-medium">
      {Object.entries(MOODS).map(([name, { icon, colour }]) => {
        const current = name === mood;
        return (
          <li key={name} aria-current={current ? "step" : undefined}
            className={`flex flex-col items-center gap-1 rounded-lg border px-1 py-2 text-center ${current ? colour : "border-line bg-well text-muted"}`}>
            <Icon name={current ? icon : "circle"} />
            {names[name].label}
            {current && <span className="font-semibold">Current</span>}
          </li>
        );
      })}
    </ol>
  );
}
