import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// Every request is faked in the browser, so these tests never reach Sarvam or use credits.
const sample = JSON.parse(readFileSync("scenarios/job-interview/sample/interview.json", "utf8"));
const { playbook } = JSON.parse(readFileSync("scenarios/customer-support/delayed-order.json", "utf8"));
const stages = [
  { id: "screening", label: "HR screening", covers: ["Your background and interest in the role"] },
  { id: "technical", label: "Role skills", covers: ["Resolving customer issues by phone and chat"] },
  { id: "manager", label: "Hiring manager", covers: ["Decisions and results"] },
];
const matched = { id: "7", status: "ready", ...sample, stages };
const interviewer = {
  language: "en-IN",
  persona: { name: "Meera", role: "Recruiter", background: "" },
  facts: [], agent_limits: ["Answer the question you were asked."], turns: [],
  playbook: {
    ...playbook, character: "Interviewer",
    moods: { Frustrated: { label: "Unconvinced" }, Neutral: { label: "Interested" }, Relieved: { label: "Impressed" } },
    judgements: { ...playbook.judgements, next_step: { label: "Gave a specific example" } },
  },
};
const opening = { speaker: "customer", text: "Hi, I'm Meera. Please tell me about yourself." };
const resume = { name: "resume.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4 test") };
const JOB = "Customer success associate. Two years in support, and experience with Freshdesk.";

async function open(page: Page, live = true) {
  await page.route("**/api/scenarios/delayed-order/turns", (route) => route.fulfill({ json: { available: live, samples: 0 } }));
  await page.route("**/api/interviews/sample", (route) => route.fulfill({ json: { ...matched, id: "sample" } }));
  await page.goto("/#interview");
  await expect(page.getByRole("heading", { name: "Resume interview" })).toBeVisible();
}

/** Fill in the form. The resume takes `checks` polls to be read. */
async function send(page: Page, { checks = 1, jobStatus = 200 } = {}) {
  const uploads: { type?: string; url: string }[] = [];
  let seen = 0;
  let job: unknown = null;
  let failJob = jobStatus !== 200;
  await page.route(/\/api\/interviews\?/, (route) => {
    uploads.push({ type: route.request().headers()["content-type"], url: route.request().url() });
    return route.fulfill({ status: 201, json: { id: "7", status: "reading", resume: null, job: null, match: null, stages: [] } });
  });
  await page.route("**/api/interviews/7/job", (route) => {
    if (failJob) {
      failJob = false;
      return route.fulfill({ status: jobStatus, json: { detail: "The job requirements could not be read. Try again." } });
    }
    job = sample.job;
    return route.fulfill({ json: { id: "7", status: "reading", resume: null, job, match: null, stages: [] } });
  });
  await page.route("**/api/interviews/7", (route) => {
    seen += 1;
    const ready = seen >= checks;
    return route.fulfill({ json: { id: "7", status: ready ? "ready" : "reading", resume: ready ? sample.resume : null, job, match: null, stages: [] } });
  });
  await page.getByLabel("1. Upload your resume").setInputFiles(resume);
  await page.getByLabel("2. Paste the job requirements").fill(JOB);
  await page.getByLabel(/I agree to send my resume/).check();
  await page.getByRole("button", { name: "Read my resume" }).click();
  return uploads;
}

test("uploads a resume, corrects it and shows the match", async ({ page }) => {
  await open(page);
  const uploads = await send(page);
  await expect(page.getByText("Reading your details")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Check your details" })).toBeVisible({ timeout: 15000 });
  expect(uploads).toEqual([{ type: "application/pdf", url: expect.stringContaining("consent=yes") }]);

  let sent: any;
  await page.route("**/api/interviews/7/match", (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({ json: matched });
  });
  await page.getByLabel("Job 1 title").fill("Senior Support Specialist");
  await page.getByRole("button", { name: "Remove job 2" }).click();
  await page.getByLabel("Requirement 1", { exact: true }).fill("Three years in support");
  await page.getByRole("button", { name: "Remove requirement 7" }).click();
  await page.getByRole("button", { name: "Check my match" }).click();

  await expect(page.getByRole("region", { name: "Resume match" })).toContainText("79");
  expect(sent.resume.work.map((work: any) => work.title)).toEqual(["Senior Support Specialist"]);
  expect(sent.resume.skills).toEqual(sample.resume.skills);
  expect(sent.job.requirements).toHaveLength(6);
  expect(sent.job.requirements[0]).toEqual({ text: "Three years in support", must_have: true });
  await expect(page.getByText("not a hiring decision")).toBeVisible();
  await page.getByRole("button", { name: "Edit details" }).click();
  await expect(page.getByLabel("Job title")).toHaveValue("Customer Success Associate");
});

test("needs a file, a job and consent, and has no paste option for the resume", async ({ page }) => {
  await open(page);
  const button = page.getByRole("button", { name: "Read my resume" });
  await expect(page.getByRole("textbox")).toHaveCount(1); // Only the job requirements can be pasted.
  await page.getByLabel("2. Paste the job requirements").fill(JOB);
  await page.getByLabel("1. Upload your resume").setInputFiles(resume);
  await expect(button).toBeDisabled();
  await page.getByLabel(/I agree to send my resume/).check();
  await expect(button).toBeEnabled();
  await page.getByLabel("1. Upload your resume").setInputFiles({ ...resume, name: "resume.txt" });
  await expect(page.getByRole("alert").filter({ hasText: "Choose a PDF" })).toBeVisible();
  await expect(button).toBeDisabled();
});

test("lets the learner try the job requirements again", async ({ page }) => {
  await open(page);
  await send(page, { jobStatus: 502 });
  await expect(page.getByText("could not be read. Try again.")).toBeVisible();
  await page.getByRole("button", { name: "Read the job requirements" }).click();
  await expect(page.getByRole("heading", { name: "Check your details" })).toBeVisible({ timeout: 15000 });
});

test("explains an unreadable resume", async ({ page }) => {
  await open(page);
  await send(page);
  await page.route("**/api/interviews/7", (route) => route.fulfill({ json: { id: "7", status: "failed", resume: null, job: null, match: null, stages: [] } }));
  await expect(page.getByText("could not find any skills")).toBeVisible({ timeout: 15000 });
  await page.getByRole("button", { name: "Upload another file" }).click();
  await expect(page.getByLabel("1. Upload your resume")).toBeVisible();
});

test("shows the sample when live conversations are off", async ({ page }) => {
  await open(page, false);
  await expect(page.getByLabel("1. Upload your resume")).toBeDisabled();
  await page.getByRole("button", { name: "Use the sample resume" }).click();
  await expect(page.getByText("a made-up resume with a prepared result")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start HR screening" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Edit details" })).toHaveCount(0);
});

test("holds an interview, survives a reload and shows the report", async ({ page }) => {
  await open(page);
  await page.getByRole("button", { name: "Use the sample resume" }).click();
  let state: any = { id: "s1", version: 0, mood: "Frustrated", finished: false, history: [opening], scenario: interviewer };
  let chosen: any;
  await page.route("**/api/interviews/sample/sessions", (route) => {
    chosen = route.request().postDataJSON();
    return route.fulfill({ status: 201, json: state });
  });
  await page.route("**/api/sessions/s1", (route) => route.fulfill({ json: state }));
  await page.route("**/api/sessions/s1/turns", (route) => {
    state = { ...state, version: 1, mood: "Neutral", finished: true, history: [...state.history,
      { speaker: "agent", text: route.request().postDataJSON().reply }, { speaker: "customer", text: "Thank you for your time." }] };
    return route.fulfill({ json: { ...state, text: "Thank you for your time.", previous_mood: "Frustrated", reason: "improved",
      probabilities: { next_step: 0.9 }, threshold: 0.6, speech: null, timings_ms: {} } });
  });
  await page.route("**/api/sessions/s1/report", (route) => route.fulfill({ json: {
    score: 50, points: 10, max_points: 20, improvement: { original: { reply: 1, text: "I cut response time." }, text: "I cut response time. As a result, [what changed].", adds: ["Say what changed"] }, drill: "Prepare one story.", not_mentioned: ["Onboarding new customers"],
    criteria: [{ id: "relevance", label: "Relevance", points: 10, quotes: [], checks: [{ id: "a", label: "Answer the question asked", met: true }, { id: "b", label: "Link your answer to the role", met: false }] }],
  } }));

  await page.getByRole("button", { name: "Start Hiring manager" }).click();
  expect(chosen).toEqual({ stage: "manager" });
  await expect(page.getByRole("status")).toHaveText("Meera · Unconvinced");
  await expect(page.getByText("You are the candidate")).toBeVisible();
  await expect(page.getByRole("button", { name: "Fill in a sample reply" })).toHaveCount(0);

  await page.reload();
  await expect(page.getByRole("log")).toContainText("I'm Meera");
  await page.getByLabel("Or type your reply").fill("I cut response time to three hours.");
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status")).toHaveText("Meera · Interested");
  await expect(page.getByText("Gave a specific example")).toBeVisible();

  await page.getByRole("button", { name: "See coaching report" }).click();
  await expect(page.getByRole("region", { name: "Job requirements you did not mention" })).toContainText("Onboarding new customers");
  await expect(page.getByText("Fill in the blanks with what really happened")).toBeVisible();
  await page.getByRole("button", { name: "Choose another stage" }).click();
  await expect(page.getByRole("heading", { name: "Choose an interview stage" })).toBeVisible();
});

test("fits a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 780 });
  await open(page);
  const wide = () => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await wide()).toBe(0);
  await page.getByRole("button", { name: "Use the sample resume" }).click();
  await expect(page.getByRole("heading", { name: "Choose an interview stage" })).toBeVisible();
  expect(await wide()).toBe(0);
});
