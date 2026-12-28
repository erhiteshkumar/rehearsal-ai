import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// Every turn is faked in the browser, so these tests never reach Sarvam or use credits.
const TURNS = "**/api/scenarios/delayed-order/turns";
const { turns } = JSON.parse(readFileSync("scenarios/customer-support/delayed-order.json", "utf8"));
const speech = { audio_base64: "UklGRg==", media_type: "audio/wav", model: "bulbul:v4-flash", is_fallback: false };

function turn(changes = {}) {
  return {
    text: "Order ID RH-2048 है।",
    previous_mood: "Frustrated",
    mood: "Neutral",
    reason: "improved",
    probabilities: { acknowledgement: 0.97, next_step: 0.03, dismissive: 0.09, limits_broken: 0.599 },
    threshold: 0.6,
    speech,
    timings_ms: { decision: 250, dialogue: 120, speech: 900 },
    finished: false,
    ...changes,
  };
}

/** A silent WAV long enough for the browser to load and finish quickly. */
function wav(seconds = 0.2) {
  const size = Math.round(seconds * 16000) * 2;
  const file = Buffer.alloc(44 + size);
  file.write("RIFF", 0);
  file.writeUInt32LE(36 + size, 4);
  file.write("WAVEfmt ", 8);
  file.writeUInt32LE(16, 16);
  file.writeUInt16LE(1, 20);
  file.writeUInt16LE(1, 22);
  file.writeUInt32LE(16000, 24);
  file.writeUInt32LE(32000, 28);
  file.writeUInt16LE(2, 32);
  file.writeUInt16LE(16, 34);
  file.write("data", 36);
  file.writeUInt32LE(size, 40);
  return file;
}

// Chrome's fake microphone plays beeps, so recording works without real hardware.
test.use({ launchOptions: { args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"] } });

type Reply = { status?: number; json: unknown; headers?: Record<string, string> };

async function openLive(page: Page, replies: Reply[], mode = "Live conversation", opening: Reply = { status: 502, json: {} }) {
  const sent: any[] = [];
  await page.route(/\/api\/sessions\/\d+\/opening/, (route) => route.fulfill(opening));
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2 } }));
  let id = 0;
  let state: any;
  await page.route("**/api/sessions", (route) => {
    state = { id: String(++id), version: 0, mood: "Frustrated", finished: false,
      history: [{ speaker: "customer", text: turns[0].speech }] };
    return route.fulfill({ status: 201, json: state });
  });
  await page.route("**/api/sessions/*", (route) => route.fulfill({ json: state }));
  await page.route(/\/api\/sessions\/\d+\/turns/, async (route) => {
    const spoken = route.request().url().includes("/audio?version=");
    const body = spoken
      ? { audio: route.request().postDataBuffer(), type: route.request().headers()["content-type"],
          version: Number(new URL(route.request().url()).searchParams.get("version")), reply: "Transcribed reply." }
      : route.request().postDataJSON();
    sent.push(body);
    const response = replies[sent.length - 1];
    if (response.status) return route.fulfill(response);
    const data = response.json as ReturnType<typeof turn>;
    state = { ...state, ...data, version: state.version + 1,
      history: [...state.history, { speaker: "agent", text: body.reply },
        { speaker: "customer", text: data.text }] };
    return route.fulfill({ json: state });
  });
  await page.goto("/");
  await page.getByRole("button", { name: mode }).click();
  return sent;
}

async function reply(page: Page, text: string) {
  await page.getByLabel("Or type your reply").fill(text);
  await page.getByRole("button", { name: "Send reply" }).click();
}

test("holds a live conversation until the customer is relieved", async ({ page }) => {
  const sent = await openLive(page, [
    { json: turn() },
    { json: turn({ text: "धन्यवाद।", previous_mood: "Neutral", mood: "Relieved", finished: true }) },
  ]);
  await expect(page.getByRole("status")).toHaveText("Rohan · Frustrated");
  await expect(page.getByRole("log")).toContainText(turns[0].speech);
  await expect(page.locator('[aria-label="Mood path"] [aria-current]')).toHaveText("FrustratedCurrent");
  await expect(page.getByRole("region", { name: "Prism scores" })).toHaveCount(0);
  await expect(page.getByText("Delivery status: With the courier, no confirmed delivery date")).toBeVisible();

  await page.getByRole("button", { name: "Fill in a sample reply" }).click();
  await expect(page.getByLabel("Or type your reply")).toHaveValue(turns[0].reply);
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  await expect(page.getByText("Mood 0.3 s · Reply 0.1 s · Voice 0.9 s")).toBeVisible();
  const scores = page.getByRole("region", { name: "Prism scores" });
  await expect(scores).toContainText("60% or more counts");
  await expect(scores.getByRole("definition")).toHaveText(["97% · counts", "3%", "9%", "59%"]);
  await expect(page.locator("audio")).toHaveAttribute("src", "data:audio/wav;base64,UklGRg==");
  await expect(page.getByLabel("Or type your reply")).toHaveValue("");

  await reply(page, "Update by 5 pm.");
  await expect(page.getByText("Rohan is relieved. Well done.")).toBeVisible();
  expect(sent).toEqual([
    { version: 0, reply: turns[0].reply },
    { version: 1, reply: "Update by 5 pm." },
  ]);

  await page.getByRole("button", { name: "Start again" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Frustrated");
  await expect(page.getByRole("listitem").filter({ hasText: "RH-2048" })).toHaveCount(0);
});

const report = {
  score: 90, points: 18, max_points: 20,
  criteria: [
    ["acknowledgement", "Acknowledgement", true, "Sorry"], ["clarification", "Clarification", true, "Order ID?"],
    ["accuracy", "Accuracy and rules", true, null], ["solution", "Solution", true, "Courier check"],
    ["next_steps", "Next steps", false, "Main dekhunga"],
  ].map(([id, label, met, text]) => ({
    id, label, points: met ? 4 : 2,
    checks: [{ id: `${id}_a`, label: `${label} first check`, met: true }, { id: `${id}_b`, label: `${label} second check`, met }],
    quotes: text ? [{ reply: 1, text }] : [],
  })),
  improvement: { original: { reply: 1, text: "Main dekhunga" }, text: "Main aaj 5 baje tak update dunga.", adds: ["Say when to expect an update"] },
  drill: "Close by saying who will act.",
};

/** Answer report requests in order and count them. */
async function fakeReports(page: Page, replies: Reply[]) {
  let asked = 0;
  await page.route(/\/api\/sessions\/\d+\/report$/, async (route) => {
    const response = replies[asked++];
    await new Promise((resolve) => setTimeout(resolve, 200));
    await route.fulfill(response);
  });
  return () => asked;
}

test("shows a coaching report, even after a failed attempt", async ({ page }) => {
  await openLive(page, [{ json: turn({ mood: "Relieved", finished: true }) }]);
  const asked = await fakeReports(page, [
    { status: 502, json: { detail: "The report could not be made. Try again." } }, { json: report }]);
  await expect(page.getByRole("button", { name: /report/ })).toHaveCount(0);
  await reply(page, "Main dekhunga");
  await page.getByRole("button", { name: "See coaching report" }).click();
  await expect(page.getByRole("button", { name: "Scoring your replies…" })).toBeDisabled();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("The report could not be made.");
  await page.getByRole("button", { name: "See coaching report" }).click();

  await expect(page.getByRole("heading", { name: "Your coaching report" })).toBeFocused();
  await expect(page.getByRole("region", { name: "Score" })).toContainText("18 of 20 points from 1 reply");
  const results = page.getByRole("region", { name: "How you did" });
  await expect(results.getByRole("heading", { level: 3 })).toHaveCount(5);
  await expect(results.getByText("Missed: Next steps second check")).toBeVisible();
  await expect(results.getByRole("blockquote")).toHaveCount(4);
  await expect(page.getByRole("region", { name: "One improved reply" })).toContainText("Stronger reply, written by AIMain aaj 5 baje tak update dunga.");
  await page.getByText("Full conversation").click();
  await expect(page.getByText(turns[0].speech)).toBeVisible();
  expect(asked()).toBe(2);

  await page.getByRole("button", { name: "Start again" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Frustrated");
});

test("ends a conversation early and explains a missing suggestion", async ({ page }) => {
  await openLive(page, [{ json: turn() }]);
  let ended = 0;
  await page.route(/\/finish$/, (route) => {
    ended += 1;
    return route.fulfill({ json: { id: "1", version: 1, mood: "Neutral", finished: true,
      history: [{ speaker: "customer", text: "?" }, { speaker: "agent", text: "Sorry" }, { speaker: "customer", text: "OK" }] } });
  });
  await fakeReports(page, [{ json: { ...report, improvement: null } }]);
  await reply(page, "Sorry");
  await page.getByRole("button", { name: "End and see report" }).click();
  await expect(page.getByText("No suggestion is available this time.")).toBeVisible();
  await expect(page.getByRole("region", { name: "Score" })).toContainText("Neutral");
  expect(ended).toBe(1);
});

test("does not call a rewrite stronger when nothing was missed", async ({ page }) => {
  await openLive(page, [{ json: turn({ mood: "Relieved", finished: true }) }]);
  await fakeReports(page, [{ json: { ...report, score: 100, points: 20, improvement: { ...report.improvement, adds: [] } } }]);
  await reply(page, "Sorry");
  await page.getByRole("button", { name: "See coaching report" }).click();
  const improved = page.getByRole("region", { name: "One improved reply" });
  await expect(improved).toContainText("Another way to say it, written by AI");
  await expect(improved).not.toContainText("Stronger reply");
});

test("the report shows which replies went wrong and why", async ({ page }) => {
  await openLive(page, [{ json: turn({ previous_mood: "Neutral", mood: "Frustrated", reason: "unchanged", finished: true }) }]);
  await fakeReports(page, [{ json: { ...report, moments: [
    { reply: 1, text: "Sorry, order ID?", previous: "Frustrated", mood: "Neutral", reason: "improved", missing: [] },
    { reply: 2, text: "Main dekhunga", previous: "Neutral", mood: "Neutral", reason: "unchanged", missing: ["Gave a clear next step"] },
    { reply: 3, text: "Refund de dunga", previous: "Neutral", mood: "Frustrated", reason: "limits_broken", missing: [] },
  ] } }]);
  await reply(page, "Main dekhunga");
  await expect(page.getByText("The customer still needs more from you. Rohan lost patience.")).toBeVisible();
  await expect(page.getByText("The call ended before Rohan was satisfied.")).toBeVisible();
  await page.getByRole("button", { name: "See coaching report" }).click();
  const wrong = page.getByRole("region", { name: "What went wrong" }).getByRole("listitem");
  await expect(wrong).toHaveCount(2);
  await expect(wrong.first()).toContainText("Still missing: Gave a clear next step");
  await expect(wrong.first()).toContainText("Rohan stayed Neutral");
  await expect(wrong.last()).toContainText("Refund de dunga");
  await expect(wrong.last()).toContainText("Rohan lost patience.");
  await expect(wrong.last()).toContainText("Rohan went from Neutral to Frustrated");
  if (process.env.SHOT) await page.screenshot({ path: process.env.SHOT, fullPage: true });
});

test("offers scripted practice when no report can be paid for", async ({ page }) => {
  await openLive(page, [{ json: turn({ mood: "Relieved", finished: true }) }]);
  await fakeReports(page, [{ status: 429, json: { detail: "Limit reached" } }]);
  await reply(page, "Sorry");
  await page.getByRole("button", { name: "See coaching report" }).click();
  await expect(page.getByRole("button", { name: "Open Scripted preview" })).toBeVisible();
  await expect(page.getByRole("button", { name: /report/ })).toHaveCount(0);
});

test("keeps the learner's text after a failure so they can retry", async ({ page }) => {
  const sent = await openLive(page, [
    { status: 502, json: { detail: "The live turn failed. Try again." } },
    { json: turn() },
  ]);
  await reply(page, "Sorry");
  await expect(page.getByText("The live turn failed. Try again.")).toBeVisible();
  await expect(page.getByLabel("Or type your reply")).toHaveValue("Sorry");
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  await expect(page.getByText("The live turn failed. Try again.")).toHaveCount(0);
  expect(sent[1]).toEqual(sent[0]);
});

test("explains a broken limit and missing audio", async ({ page }) => {
  await openLive(page, [{ json: turn({ mood: "Frustrated", reason: "limits_broken", speech: null }) }]);
  await reply(page, "Full refund!");
  await expect(page.getByText("went beyond what you may offer")).toBeVisible();
  await expect(page.getByText("Audio is unavailable for this reply.")).toBeVisible();
  await expect(page.locator("audio")).toHaveCount(0);
});

test("does not send blank replies", async ({ page }) => {
  await openLive(page, []);
  await page.getByLabel("Or type your reply").fill("   ");
  await expect(page.getByRole("button", { name: "Send reply" })).toBeDisabled();
});

test("offers only the scripted preview when live is off", async ({ page }) => {
  await page.route(TURNS, (route) => route.fulfill({ json: { available: false } }));
  await page.goto("/");
  await expect(page.getByText("Live conversation is turned off right now.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Live conversation" })).toBeDisabled();
  await expect(page.getByRole("button", { name: /Use sample reply/ })).toBeEnabled();
});

test("resumes server history after switching modes", async ({ page }) => {
  const sent = await openLive(page, [{ json: turn() }]);
  await reply(page, "Sorry for the delay.");
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  await page.getByRole("button", { name: "Scripted preview" }).click();
  await page.getByRole("button", { name: "Live conversation" }).click();
  await expect(page.getByRole("log")).toContainText("Sorry for the delay.");
  expect(sent).toEqual([{ reply: "Sorry for the delay.", version: 0 }]);
});

test("offers scripted practice after the live budget runs out", async ({ page }) => {
  const sent = await openLive(page, [{ status: 429, json: { detail: "Limit reached" } }]);
  await reply(page, "Sorry");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("used up. It does not reset by itself. Switch to Scripted preview");
  await expect(page.getByRole("button", { name: "Send reply" })).toHaveCount(0);
  await page.getByRole("button", { name: "Open Scripted preview" }).click();
  await expect(page.getByRole("button", { name: /Use sample reply/ })).toBeEnabled();
  expect(sent).toHaveLength(1);
});

test("shows when the hourly limit resets, then lets the learner continue", async ({ page }) => {
  await page.clock.install({ time: new Date(2026, 11, 27, 15, 0, 30) });
  await openLive(page, [{ status: 429, headers: { "Retry-After": "2400" }, json: {} }, { json: turn() }]);
  await reply(page, "Sorry");
  await expect(page.getByRole("main").getByRole("alert")).toContainText(/It opens again at 3:41\sPM\./);
  await page.clock.fastForward("40:02");
  await expect(page.getByRole("main").getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
});

test("unlocks live practice when the hourly limit clears", async ({ page }) => {
  await page.clock.install({ time: new Date(2026, 11, 27, 15, 0, 0) });
  let available = false;
  await page.route(TURNS, (route) => route.fulfill({ json: { available, samples: 2, retry_after: available ? null : 600, used_up: false } }));
  await page.goto("/");
  await expect(page.getByText(/It opens again at 3:1[01]\sPM\./)).toBeVisible();
  await expect(page.getByRole("button", { name: "Live conversation" })).toBeDisabled();
  available = true;
  await page.clock.fastForward("11:00");
  await expect(page.getByRole("button", { name: "Live conversation" })).toBeEnabled();
});

test("records, converts and sends a spoken reply", async ({ page }) => {
  const sent = await openLive(page, [{ json: turn({ timings_ms: { transcription: 400, decision: 250, dialogue: 120, speech: 900 } }) }]);
  await expect(page.getByRole("button", { name: "Record reply" })).toBeDisabled();
  await expect(page.getByText("The sample agent replies")).toHaveCount(0);
  await page.getByLabel(/I agree to send my recording/).check();
  await page.getByRole("button", { name: "Record reply" }).click();
  await expect(page.getByText("Recording 1 s of 28 s")).toBeVisible();
  await page.getByRole("button", { name: "Stop and send" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  await expect(page.getByRole("log")).toContainText("Transcribed reply.");
  await expect(page.getByText("Listen 0.4 s · Mood 0.3 s")).toBeVisible();

  const { audio, type, version } = sent[0];
  expect([type, version]).toEqual(["audio/wav", 0]);
  expect(audio.toString("latin1", 0, 4) + audio.toString("latin1", 8, 12)).toBe("RIFFWAVE");
  expect([audio.readUInt16LE(22), audio.readUInt32LE(24), audio.readUInt16LE(34)]).toEqual([1, 16000, 16]);
  expect(audio.length - 44).toBe(audio.readUInt32LE(40));
  const seconds = (audio.length - 44) / 32000;
  expect(seconds).toBeGreaterThan(0.8);
  expect(seconds).toBeLessThan(5);
  const samples = Array.from({ length: (audio.length - 44) / 2 }, (_, i) => Math.abs(audio.readInt16LE(44 + i * 2)));
  expect(samples.reduce((a, b) => Math.max(a, b), 0)).toBeGreaterThan(200);
});

test("cancelling a recording sends nothing", async ({ page }) => {
  const sent = await openLive(page, []);
  await page.getByLabel(/I agree to send my recording/).check();
  await page.getByRole("button", { name: "Record reply" }).click();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("button", { name: "Record reply" })).toBeEnabled();
  expect(sent).toHaveLength(0);
});

test("explains a blocked microphone", async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException("", "NotAllowedError"));
  });
  await openLive(page, []);
  await page.getByLabel(/I agree to send my recording/).check();
  await page.getByRole("button", { name: "Record reply" }).click();
  await expect(page.getByText("Microphone access is blocked.")).toBeVisible();
  await expect(page.getByLabel("Or type your reply")).toBeEditable();
});

const clipReply = { ...speech, audio_base64: wav().toString("base64") };

test("runs the Quick-Test to relief in one click", async ({ page }) => {
  await page.route("**/samples/*", (route) => route.fulfill({ body: wav(), contentType: "audio/wav" }));
  const sent = await openLive(page, [
    { json: turn({ speech: clipReply }) },
    { json: turn({ speech: clipReply, mood: "Relieved", finished: true }) },
  ], "Judge Quick-Test");
  await expect(page.getByText("Rohan is relieved. Well done.")).toBeVisible();
  await expect(page.getByTestId("quick-progress")).toHaveCount(0);
  await expect(page.getByText("The sample agent replies use an AI-generated voice.")).toBeVisible();
  expect(sent.map((body) => [body.type, body.version])).toEqual([["audio/wav", 0], ["audio/wav", 1]]);
  expect(sent[0].audio.equals(wav())).toBe(true);
});

test("speaks the opening line until the learner replies", async ({ page }) => {
  await openLive(page, [{ json: turn() }], "Live conversation", { json: clipReply });
  const opening = page.getByLabel("Rohan's first line, AI-generated voice");
  await expect(opening).toBeVisible();
  await reply(page, "Sorry");
  await expect(page.getByLabel("Rohan's reply, AI-generated voice")).toBeVisible();
  await expect(opening).toHaveCount(0);
});

test("the learner can reply when the opening has no voice", async ({ page }) => {
  const sent = await openLive(page, [{ json: turn() }]);
  await expect(page.getByRole("log")).toContainText(turns[0].speech);
  await expect(page.locator("audio")).toHaveCount(0);
  await expect(page.locator("main").getByRole("alert")).toHaveCount(0);
  await reply(page, "Sorry");
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  expect(sent).toHaveLength(1);
});

test("the Quick-Test plays the opening before the first sample", async ({ page }) => {
  await page.route("**/samples/*", (route) => route.fulfill({ body: wav(5), contentType: "audio/wav" }));
  await openLive(page, [{ json: turn() }], "Judge Quick-Test", { json: { ...speech, model: "Beta", audio_base64: wav(1).toString("base64") } });
  await expect(page.getByText("AI-generated voice · Beta")).toBeVisible();
  await expect(page.getByTestId("quick-progress")).toHaveText("Rohan is speaking");
  await expect(page.getByTestId("quick-progress")).toHaveText("Playing sample reply 1 of 2");
});

test("runs the Quick-Test in the chosen language", async ({ page }) => {
  await openLive(page, [{ json: turn() }, { json: turn() }], "Judge Quick-Test");
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2, languages: ["hi-IN", "en-IN", "ta-IN"] } }));
  await page.route("**/samples/*", (route) => route.fulfill({ contentType: "audio/wav", body: wav() }));
  await page.reload();
  await page.getByRole("button", { name: "Judge Quick-Test" }).click();
  const menu = page.getByRole("combobox", { name: "Quick-Test language" });
  await menu.click();
  await expect(page.getByRole("option")).toHaveText(["Hindi + Hinglish", "English", "Tamil"]);
  const started = page.waitForRequest((request) => request.method() === "POST" && request.url().endsWith("/api/sessions") && request.postDataJSON().language === "ta-IN");
  const sample = page.waitForRequest(/samples\/1\?language=ta-IN/);
  await page.getByRole("option", { name: "Tamil" }).click();
  await started;
  await sample;
  await expect(page.getByRole("log").locator("[lang=ta]").first()).toBeVisible();

  await expect(page).toHaveURL(/#quick\/ta-IN$/);
  await page.reload();
  await expect(page.getByRole("button", { name: "Start Quick-Test" })).toBeVisible();
  await expect(menu).toHaveText("Tamil");
});

test("keeps a Quick-Test language that has no live conversation yet", async ({ page }) => {
  await openLive(page, [{ json: turn() }, { json: turn() }], "Judge Quick-Test");
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2, languages: ["hi-IN", "ml-IN", "od-IN", "mr-IN"] } }));
  await page.route("**/samples/*", (route) => route.fulfill({ contentType: "audio/wav", body: wav() }));
  await page.goto("/#quick/ml-IN");
  await page.reload();
  const menu = page.getByRole("combobox", { name: "Quick-Test language" });
  await expect(menu).toHaveText("Malayalam");
  await menu.click();
  await expect(page.getByRole("option")).toHaveText(["Hindi + Hinglish", "Malayalam", "Odia", "Marathi"]);
  await page.keyboard.press("Escape");

  await page.getByRole("button", { name: "Live conversation" }).click();
  await expect(page.getByRole("combobox", { name: "Conversation language" })).toHaveText("Hindi + Hinglish");
  await expect(page).toHaveURL(/#live$/);
  await page.getByRole("button", { name: "Judge Quick-Test" }).click();
  await expect(menu).toHaveText("Malayalam");
  await expect(page).toHaveURL(/#quick\/ml-IN$/);
});

test("holds a separate live conversation in each language", async ({ page }) => {
  const created: string[] = [];
  const sessions: Record<string, any> = {};
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 0 } }));
  await page.route(/\/opening$/, (route) => route.fulfill({ status: 502, json: {} }));
  await page.route("**/api/sessions", (route) => {
    const { language } = route.request().postDataJSON();
    created.push(language);
    sessions[language] = { id: language, version: 0, mood: "Frustrated", finished: false, language,
      history: [{ speaker: "customer", text: `First line ${language}` }] };
    return route.fulfill({ status: 201, json: sessions[language] });
  });
  await page.route("**/api/sessions/*", (route) => route.fulfill({ json: sessions[route.request().url().split("/").pop()!] }));
  await page.route("**/api/sessions/*/turns", (route) => {
    const language = route.request().url().split("/").at(-2)!;
    const state = sessions[language];
    sessions[language] = { ...state, ...turn(), version: 1, history: [...state.history,
      { speaker: "agent", text: route.request().postDataJSON().reply }, { speaker: "customer", text: "Next line" }] };
    return route.fulfill({ json: sessions[language] });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Live conversation" }).click();
  const menu = page.getByRole("combobox", { name: "Conversation language" });
  const log = page.getByRole("log");
  const choose = async (name: string) => {
    await menu.click();
    await page.getByRole("option", { name }).click();
  };
  await expect(log).toContainText("First line hi-IN");
  await reply(page, "Hindi reply");
  await expect(log).toContainText("Next line");

  // Every language is offered, even without Quick-Test recordings.
  await menu.click();
  await expect(page.getByRole("option")).toHaveCount(8);
  await page.getByRole("option", { name: "Tamil" }).click();
  await expect(log).toContainText("First line ta-IN");
  await expect(log).not.toContainText("Hindi reply");
  await expect(log.locator("[lang=ta]")).toHaveCount(1);
  await expect(page.getByPlaceholder("Type in Tamil or English")).toBeVisible();
  await expect(page).toHaveURL(/#live\/ta-IN$/);
  await reply(page, "Tamil reply");
  await expect(log).toContainText("Next line");

  await page.reload();
  await expect(menu).toHaveText("Tamil");
  await expect(log).toContainText("Tamil reply");
  await choose("Hindi + Hinglish");
  await expect(log).toContainText("Hindi reply");
  await expect(page).toHaveURL(/#live$/);
  expect(created).toEqual(["hi-IN", "ta-IN"]);
});

test("a link opens a live conversation in its language without starting it", async ({ page }) => {
  let language = "";
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2 } }));
  await page.route("**/api/sessions", (route) => {
    language = route.request().postDataJSON().language;
    return route.fulfill({ status: 502, json: {} });
  });
  await page.goto("/#live/te-IN");
  const menu = page.getByRole("combobox", { name: "Conversation language" });
  const start = page.getByRole("button", { name: "Start conversation" });
  await expect(menu).toHaveText("Telugu");
  await menu.click();
  await page.getByRole("option", { name: "Kannada" }).click();
  await expect(start).toBeVisible();
  expect(language).toBe("");
  await start.click();
  await expect(page.getByText("Unable to open session.")).toBeVisible();
  expect(language).toBe("kn-IN");

  await page.goto("/#live/fr-FR");
  await page.reload();
  await expect(menu).toHaveText("Hindi + Hinglish");
});

test("back, forward and refresh keep the learner in the same section", async ({ page }) => {
  const sent = await openLive(page, [{ json: turn() }]);
  let created = 0;
  page.on("request", (request) => { if (request.method() === "POST" && request.url().endsWith("/api/sessions")) created += 1; });
  await expect(page).toHaveURL(/#live$/);
  await reply(page, "Sorry for the delay.");
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");

  await page.reload();
  await expect(page.getByRole("log")).toContainText("Sorry for the delay.");

  await page.getByRole("button", { name: "VoiceLab" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("VoiceLab");
  await page.getByRole("button", { name: "Resume interview" }).click();
  await page.reload();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Resume interview");

  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("VoiceLab");
  await page.goBack();
  await expect(page.getByRole("log")).toContainText("Sorry for the delay.");
  await page.goBack();
  await expect(page.getByRole("button", { name: "Scripted preview" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: /Use sample reply/ })).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("log")).toContainText("Sorry for the delay.");
  expect(created).toBe(0);
  expect(sent).toHaveLength(1);
});

test("a refresh, a link or Back never starts paid replies by itself", async ({ page }) => {
  let created = 0;
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2 } }));
  await page.route("**/api/sessions", (route) => { created += 1; return route.fulfill({ status: 502, json: {} }); });
  await page.goto("/#live");
  await expect(page.getByRole("button", { name: "Start conversation" })).toBeVisible();
  await page.goto("/");
  await page.getByRole("button", { name: "Judge Quick-Test" }).click();
  await expect(page.getByText("Unable to open session.")).toBeVisible();
  expect(created).toBe(1);

  await page.reload();
  const start = page.getByRole("button", { name: "Start Quick-Test" });
  await expect(start).toBeVisible();
  await page.getByRole("button", { name: "VoiceLab" }).click();
  await page.goBack();
  await expect(start).toBeVisible();
  expect(created).toBe(1);
  await start.click();
  await expect(page.getByText("Unable to open session.")).toBeVisible();
  expect(created).toBe(2);
});

test("a refresh explains when live practice is off", async ({ page }) => {
  await page.route(TURNS, (route) => route.fulfill({ json: { available: false, samples: 2, retry_after: null, used_up: true } }));
  await page.goto("/#quick");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Live replies are unavailable");
  await page.getByRole("button", { name: "Open Scripted preview" }).click();
  await expect(page.getByRole("button", { name: /Use sample reply/ })).toBeVisible();
});

test("the language menu works from the keyboard", async ({ page }) => {
  await page.route("**/api/sessions", (route) => route.fulfill({ status: 502, json: {} }));
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 2, languages: ["hi-IN", "en-IN", "ta-IN", "te-IN"] } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Judge Quick-Test" }).click();
  const menu = page.getByRole("combobox", { name: "Quick-Test language" });
  const list = page.getByRole("listbox");
  await menu.focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.getByRole("option", { name: "Hindi + Hinglish" })).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Escape");
  await expect(list).toBeHidden();
  await expect(menu).toHaveText("Hindi + Hinglish");
  await page.keyboard.type("te");
  await expect(menu).toHaveAttribute("aria-activedescendant", (await page.getByRole("option", { name: "Telugu" }).getAttribute("id"))!);
  await page.keyboard.press("Enter");
  await expect(menu).toHaveText("Telugu");
  await expect(menu).toBeFocused();
  await menu.click();
  await page.getByRole("heading", { name: "The delayed order" }).click();
  await expect(list).toBeHidden();
});

test("a learner can take over from the Quick-Test", async ({ page }) => {
  await page.route("**/samples/*", (route) => route.fulfill({ body: wav(5), contentType: "audio/wav" }));
  const sent = await openLive(page, [{ json: turn() }], "Judge Quick-Test");
  await expect(page.getByText("Playing sample reply 1 of 2")).toBeVisible();
  const steps = page.getByRole("list", { name: "Steps" }).getByRole("listitem");
  await expect(steps).toHaveText(["Sample reply 1", "Rohan replies", "Sample reply 2", "Rohan replies"]);
  await expect(steps.first()).toHaveAttribute("aria-current", "step");
  await page.getByRole("button", { name: "Stop and take over" }).click();
  await reply(page, "Sorry");
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  expect(sent).toEqual([{ version: 0, reply: "Sorry" }]);
});

test("stops the Quick-Test when a turn fails", async ({ page }) => {
  await page.route("**/samples/*", (route) => route.fulfill({ body: wav(), contentType: "audio/wav" }));
  const sent = await openLive(page, [{ status: 502, json: { detail: "The live turn failed. Try again." } }], "Judge Quick-Test");
  await expect(page.getByText("The live turn failed. Try again.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Send reply" })).toBeVisible();
  expect(sent).toHaveLength(1);
});

test("explains when the Quick-Test has no recordings", async ({ page }) => {
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true, samples: 0 } }));
  await page.goto("/");
  await expect(page.getByText("Judge Quick-Test needs its sample recordings.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Judge Quick-Test" })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Live conversation" })).toBeEnabled();
});

test("fits a phone screen with controls big enough to tap", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  const fits = async () => {
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
    for (const box of await page.getByRole("button").all()) expect((await box.boundingBox())!.height).toBeGreaterThanOrEqual(44);
  };
  await openLive(page, [{ json: turn({ finished: true }) }]);
  await page.getByRole("combobox", { name: "Conversation language" }).click();
  await expect(page.getByRole("listbox")).toBeVisible();
  await fits();
  await page.keyboard.press("Escape");
  await fakeReports(page, [{ json: report }]);
  await reply(page, "Sorry");
  await expect(page.getByRole("region", { name: "Prism scores" })).toBeVisible();
  await fits();
  await page.getByRole("button", { name: "See coaching report" }).click();
  await expect(page.getByRole("region", { name: "How you did" })).toBeVisible();
  await fits();
  await page.getByRole("button", { name: "Scripted preview" }).click();
  await fits();
  await page.getByRole("button", { name: "Judge Quick-Test" }).click();
  await page.getByRole("combobox", { name: "Quick-Test language" }).click();
  await expect(page.getByRole("listbox")).toBeVisible();
  await fits();
});
