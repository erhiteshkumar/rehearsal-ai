import { useState, type FormEvent, type ReactNode } from "react";
import { card, Icon, primary, secondary } from "./ui";

type Work = { title: string; organisation: string | null; period: string | null; details: string | null };
export type Resume = { summary: string | null; skills: string[]; work: Work[]; projects: Work[]; education: string[] };
export type Job = { title: string; requirements: { text: string; must_have: boolean }[] };
export type Draft = { resume: Resume; job: Job };

const MAX_REQUIREMENTS = 10;
const field = "mt-1 block w-full rounded-lg border border-edge bg-white p-3";
const small = "min-h-11 cursor-pointer font-semibold text-brand underline underline-offset-4";
const heading = "font-display text-xl font-semibold";

const list = (text: string, separator: string | RegExp) => text.split(separator).map((item) => item.trim()).filter(Boolean);

/** Let the learner correct what was read before it is scored. */
export default function Details({ resume, job, busy, error, onCheck, onRestart }: {
  resume: Resume; job: Job; busy: boolean; error: ReactNode; onCheck: (draft: Draft) => void; onRestart: () => void;
}) {
  const [summary, setSummary] = useState(resume.summary ?? "");
  const [skills, setSkills] = useState(resume.skills.join(", "));
  const [education, setEducation] = useState(resume.education.join("\n"));
  const [work, setWork] = useState(resume.work);
  const [projects, setProjects] = useState(resume.projects);
  const [title, setTitle] = useState(job.title);
  const [requirements, setRequirements] = useState(job.requirements);

  const asked = requirements.filter(({ text }) => text.trim());
  const update = (index: number, change: Partial<Job["requirements"][number]>) =>
    setRequirements(requirements.map((item, at) => (at === index ? { ...item, ...change } : item)));
  const tidy = (items: Work[]) => items.filter((item) => item.title.trim()).map((item) => ({ ...item, details: item.details?.trim() || null }));

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy || !asked.length) return;
    onCheck({
      resume: {
        summary: summary.trim() || null, skills: list(skills, /[,\n]/).slice(0, 40).map((skill) => skill.slice(0, 160)),
        education: list(education, "\n").slice(0, 8).map((item) => item.slice(0, 160)), work: tidy(work), projects: tidy(projects),
      },
      job: { title: title.trim(), requirements: asked },
    });
  }

  return (
    <form onSubmit={submit} aria-label="Check your details" className="mt-8">
      <h2 className="font-display text-2xl font-bold tracking-tight">Check your details</h2>
      <p className="mt-1 text-muted">AI can misread a resume. Correct anything that is wrong, because the match and the interview use these details.</p>
      <div className="mt-5 grid gap-6 lg:grid-cols-2">
        <section aria-label="From your resume" className={`min-w-0 space-y-4 ${card}`}>
          <h3 className={heading}>From your resume</h3>
          <label className="block font-semibold">Summary
            <textarea rows={3} maxLength={600} value={summary} onChange={(event) => setSummary(event.target.value)} className={`${field} font-normal`} />
          </label>
          <label className="block font-semibold">Skills, separated by commas
            <textarea rows={2} value={skills} onChange={(event) => setSkills(event.target.value)} className={`${field} font-normal`} />
          </label>
          <WorkList name="Job" items={work} onChange={setWork} />
          <WorkList name="Project" items={projects} onChange={setProjects} />
          <label className="block font-semibold">Education, one per line
            <textarea rows={2} value={education} onChange={(event) => setEducation(event.target.value)} className={`${field} font-normal`} />
          </label>
        </section>

        <section aria-label="What the job asks for" className={`min-w-0 self-start ${card}`}>
          <h3 className={heading}>What the job asks for</h3>
          <label className="mt-4 block font-semibold">Job title
            <input required maxLength={160} value={title} onChange={(event) => setTitle(event.target.value)} className={`${field} font-normal`} />
          </label>
          <ol className="mt-4 space-y-4">
            {requirements.map(({ text, must_have: must }, index) => (
              <li key={index} className="border-t border-line pt-3">
                <label className="block text-sm font-semibold">Requirement {index + 1}
                  <input maxLength={160} value={text} onChange={(event) => update(index, { text: event.target.value })} className={`${field} text-base font-normal`} />
                </label>
                <div className="mt-1 flex flex-wrap items-center justify-between gap-3">
                  <label className="flex min-h-11 items-center gap-2">
                    <input type="checkbox" checked={must} onChange={(event) => update(index, { must_have: event.target.checked })} className="size-5 accent-brand" />
                    Must have
                  </label>
                  <button type="button" aria-label={`Remove requirement ${index + 1}`} className={small}
                    onClick={() => setRequirements(requirements.filter((_, at) => at !== index))}>Remove</button>
                </div>
              </li>
            ))}
          </ol>
          {requirements.length < MAX_REQUIREMENTS && (
            <button type="button" className={`mt-3 ${secondary}`} onClick={() => setRequirements([...requirements, { text: "", must_have: true }])}>Add a requirement</button>
          )}
          {!asked.length && <p className="mt-3 text-danger">Add at least one requirement.</p>}
        </section>
      </div>
      {error}
      <div className="mt-6 flex flex-wrap gap-3">
        <button type="submit" disabled={busy || !asked.length} className={primary}>
          {busy ? <><Icon name="spinner" />Checking…</> : "Check my match"}
        </button>
        <button type="button" disabled={busy} onClick={onRestart} className={secondary}>Start over</button>
      </div>
    </form>
  );
}

function WorkList({ name, items, onChange }: { name: string; items: Work[]; onChange: (items: Work[]) => void }) {
  const update = (index: number, change: Partial<Work>) => onChange(items.map((item, at) => (at === index ? { ...item, ...change } : item)));
  return items.map((item, index) => {
    const label = `${name} ${index + 1}`;
    const where = [item.organisation, item.period].filter(Boolean).join(", ");
    return (
      <fieldset key={index} className="rounded-lg border border-line p-4">
        <legend className="px-1 font-semibold">{label}</legend>
        {where && <p className="text-sm break-words text-muted">{where}</p>}
        <input aria-label={`${label} title`} maxLength={160} value={item.title} onChange={(event) => update(index, { title: event.target.value })} className={field} />
        <textarea aria-label={`${label} details`} rows={3} maxLength={600} value={item.details ?? ""} onChange={(event) => update(index, { details: event.target.value })} className={field} />
        <button type="button" aria-label={`Remove ${label.toLowerCase()}`} onClick={() => onChange(items.filter((_, at) => at !== index))} className={small}>Remove</button>
      </fieldset>
    );
  });
}
