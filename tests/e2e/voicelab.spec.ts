import { expect, test, type Page } from "@playwright/test";

// Saved clips and votes are faked, so these tests need no recordings.
function wav(seconds = 0.3) {
  const size = seconds * 32000;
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

const voice = { attempts: 2, clips: 2, details: 2, character_error: 0.05, median_ms: 900, slowest_ms: 1500 };
const line = { intent: "Neutral", text: "मेरा order ID RH-2048 है।" };
const cases = (ids: string[]) => ids.map((id) => ({ ...line, id, details: ["RH-2048"], results: {
  Flash: { transcript: "मेरा order ID RH-2084 है।", changed: ["RH-2048"] }, Beta: { transcript: line.text, changed: [] } } }));
const voices = [{ ...voice, label: "Flash", details_kept: 1, word_error: 0.125 }, { ...voice, label: "Beta", details_kept: 2, word_error: 0 }];
const lab = {
  language: "hi-IN",
  languages: ["hi-IN"],
  votes_until_reveal: 0,
  rounds: [
    { id: "plain", made: "2026-12-25", voices, cases: cases(["one", "two"]), votes: { Flash: 3, Beta: 4, Tie: 1 } },
    { id: "mood", made: "2026-12-26", voices, cases: cases(["angry"]), votes: { Flash: 0, Beta: 0, Tie: 0, Neither: 0 } },
  ],
  pairs: [
    ...["one", "two"].map((id) => ({ ...line, id, round: "plain", vote: null as unknown })),
    { ...line, id: "angry", round: "mood", intent: "Frustrated", vote: null as unknown },
  ],
};

const voted = (id: string, vote: unknown) => ({ ...lab, pairs: lab.pairs.map((pair) => (pair.id === id ? { ...pair, vote } : pair)) });

async function open(page: Page, json: unknown = lab) {
  await page.route("**/api/scenarios/delayed-order/turns", (route) => route.fulfill({ json: { available: false, samples: 0 } }));
  await page.route("**/api/voicelab?*", (route) => route.fulfill({ json }));
  await page.route("**/api/voicelab/clips/**", (route) => route.fulfill({ body: wav(), contentType: "audio/wav" }));
  await page.goto("/");
  await page.getByRole("button", { name: "VoiceLab" }).click();
}

async function listen(page: Page) {
  await expect(page.getByRole("button", { name: "Play both voices" })).toBeEnabled();
  for (const player of await page.locator("audio").all()) {
    await player.evaluate((audio: HTMLAudioElement) => audio.play());
  }
}

test("compares two hidden voices and reveals them after a vote", async ({ page }) => {
  const sent: unknown[] = [];
  let failed = false;
  await page.route("**/api/voicelab/votes", (route) => {
    if (!failed) {
      failed = true;
      return route.fulfill({ status: 500, body: "" });
    }
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: voted("one", { a: "Beta", b: "Flash", choice: "a" }) });
  });
  await open(page);
  const blind = page.getByRole("region", { name: "Blind comparison" });
  await expect(blind).toContainText("Pair 1 of 3");
  await expect(blind).not.toContainText(/Flash|Beta/);
  await expect(page.locator("audio")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "I prefer Voice A" })).toBeDisabled();
  await listen(page);
  await page.getByRole("button", { name: "I prefer Voice A" }).click();
  await expect(blind.getByRole("alert")).toContainText("Your vote was not saved.");
  await page.getByRole("button", { name: "I prefer Voice A" }).click();
  await expect(blind.getByRole("heading", { name: "Voice A was Beta" })).toBeVisible();
  await expect(blind.getByRole("heading", { name: "Voice B was Flash" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Default settings" }).getByRole("definition").nth(1)).toHaveText("4");
  expect(sent).toEqual([{ pair: "one", choice: "a" }]);
  await page.getByRole("button", { name: "Next pair" }).click();
  await expect(blind).toContainText("Pair 2 of 3");
  await expect(page.getByRole("button", { name: "I prefer Voice A" })).toBeDisabled();
});

test("asks about mood and records when neither voice had it", async ({ page }) => {
  const done = { a: null, b: null, choice: "tie" };
  const hidden = { ...lab, votes_until_reveal: 1, rounds: lab.rounds.map((round) => ({ ...round, votes: null })),
    pairs: lab.pairs.map((pair) => (pair.round === "plain" ? { ...pair, vote: done } : pair)) };
  await page.route("**/api/voicelab/votes", (route) => {
    expect(route.request().postDataJSON()).toEqual({ pair: "angry", choice: "neither" });
    return route.fulfill({ json: voted("angry", { a: "Flash", b: "Beta", choice: "neither" }) });
  });
  await open(page, hidden);
  await expect(page.getByText("Hidden until you finish the mood pairs")).toHaveCount(2);
  await expect(page.getByText("The names are out")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Which voice sounds more frustrated?" })).toBeVisible();
  await expect(page.locator("audio")).toHaveCount(2);
  await listen(page);
  await page.getByRole("button", { name: "Neither did" }).click();
  await expect(page.getByText("You chose: Neither did")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Voice A was Flash" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Your choices" })).toContainText("Beta 0, both equally 0 and neither 1");
});

test("keeps names hidden after a vote until the mood pairs are done", async ({ page }) => {
  const hidden = { ...lab, votes_until_reveal: 3, rounds: lab.rounds.map((round) => ({ ...round, votes: null })) };
  await page.route("**/api/voicelab/votes", (route) => route.fulfill({
    json: { ...hidden, votes_until_reveal: 2, pairs: voted("one", { a: null, b: null, choice: "b" }).pairs } }));
  await open(page, hidden);
  await expect(page.locator("audio")).toHaveCount(2);
  await listen(page);
  await page.getByRole("button", { name: "I prefer Voice B" }).click();
  const blind = page.getByRole("region", { name: "Blind comparison" });
  await expect(blind).toContainText("Pair 2 of 3");
  await expect(blind.getByText("Voice names appear after 2 more mood pairs.")).toBeVisible();
  await expect(blind).not.toContainText(/Flash|Beta/);
  // This listener used the players, so nothing plays by itself.
  await expect(page.getByRole("button", { name: "Play both voices" })).toBeEnabled();
  expect(await page.locator("audio").evaluateAll((all) => all.every((audio) => (audio as HTMLAudioElement).paused))).toBe(true);
});

test("plays both voices in turn, so each vote takes one tap", async ({ page }) => {
  const pairs = ["one", "two", "three"].map((id) => ({ ...line, id, round: "mood", intent: "Frustrated", vote: null as unknown }));
  const view = (done: number) => ({ ...lab, votes_until_reveal: 3 - done, rounds: [], pairs: pairs.map((pair, index) =>
    (index < done ? { ...pair, vote: { choice: "a", a: done === 3 ? "Beta" : null, b: done === 3 ? "Flash" : null } } : pair)) });
  const sent: string[] = [];
  await page.route("**/api/voicelab/votes", (route) => {
    sent.push(route.request().postDataJSON().pair);
    return route.fulfill({ json: view(sent.length) });
  });
  await open(page, view(0));
  await page.evaluate(() => {
    const log: string[] = ((window as any).played = []);
    document.addEventListener("play", (event) => log.push((event.target as HTMLElement).getAttribute("aria-label")!.slice(6, 7)), true);
  });
  const blind = page.getByRole("region", { name: "Blind comparison" });
  const vote = page.getByRole("button", { name: "Voice A", exact: true });
  await page.getByRole("button", { name: "Play both voices" }).click();
  await vote.click(); // Waits until both have been heard.
  await expect(blind).toContainText("Pair 2 of 3");
  await expect(blind.getByRole("heading", { level: 2 })).toBeFocused();
  await expect(vote).toBeDisabled();
  await vote.click();
  await expect(blind).toContainText("Pair 3 of 3");
  await vote.click();
  // The names are out, so stay and show them.
  await expect(blind.getByRole("heading", { name: "Voice A was Beta" })).toBeVisible();
  await expect(blind).toContainText("Pair 3 of 3");
  expect(sent).toEqual(["one", "two", "three"]);
  expect(await page.evaluate(() => (window as any).played.join(""))).toBe("ABABAB");
});

test("opens from a shared link", async ({ page }) => {
  await open(page);
  await page.goto("/#voicelab");
  await page.reload();
  await expect(page.getByRole("heading", { name: "VoiceLab", exact: true })).toBeVisible();
});

test("lets a listener choose a language, share it and vote in it", async ({ page }) => {
  const tamil = { ...lab, language: "ta-IN", rounds: [], pairs: [{ ...line, id: "ta-refund", text: "போதும்!", round: "mood", intent: "Frustrated", vote: null }] };
  const pick = (view: object) => ({ ...view, languages: ["hi-IN", "ta-IN"] });
  const sent: unknown[] = [];
  await open(page);
  await page.route("**/api/voicelab?*", (route) => route.fulfill({ json: pick(route.request().url().includes("ta-IN") ? tamil : lab) }));
  await page.route("**/api/voicelab/votes", (route) => {
    sent.push(route.request().postDataJSON());
    return route.fulfill({ json: pick({ ...tamil, pairs: [{ ...tamil.pairs[0], vote: { a: "Beta", b: "Flash", choice: "a" } }] }) });
  });
  await page.reload();
  const menu = page.getByRole("combobox", { name: "VoiceLab language" });
  const blind = page.getByRole("region", { name: "Blind comparison" });
  await expect(blind).toContainText("Pair 1 of 3");
  await menu.click();
  await page.getByRole("option", { name: "Tamil" }).click();
  await expect(blind).toContainText("போதும்!");
  await expect(page).toHaveURL(/#voicelab\/ta-IN$/);
  await page.reload();
  await expect(menu).toHaveText("Tamil");
  await expect(page.locator("audio")).toHaveCount(2);
  await listen(page);
  await page.getByRole("button", { name: "Voice A", exact: true }).click();
  await expect(blind.getByRole("heading", { name: "Voice A was Beta" })).toBeVisible();
  expect(sent).toEqual([{ pair: "ta-refund", choice: "a" }]);
  await menu.click();
  await page.getByRole("option", { name: "Hindi + Hinglish" }).click();
  await expect(blind).toContainText("Pair 1 of 3");
  await expect(page).toHaveURL(/#voicelab$/);
});

test("shows measured results with changed details", async ({ page }) => {
  await open(page);
  const results = page.getByRole("region", { name: "Default settings" });
  await expect(results.getByRole("row", { name: /Amounts, IDs and dates kept/ })).toContainText("1 of 22 of 2");
  await expect(results.getByRole("row", { name: /Words changed/ })).toContainText("12.5%0.0%");
  await results.getByText("What Saaras heard, line by line").click();
  await expect(results.getByText("Not heard as written: RH-2048").first()).toBeVisible();
});

test("explains missing recordings and a failed load", async ({ page }) => {
  await open(page, { ...lab, languages: [], rounds: [], pairs: [] });
  await expect(page.getByText("No recordings yet")).toBeVisible();
  await page.unroute("**/api/voicelab?*");
  await page.route("**/api/voicelab?*", (route) => route.fulfill({ status: 500, json: { detail: "x" } }));
  await page.getByRole("button", { name: "Scripted preview" }).click();
  await page.getByRole("button", { name: "VoiceLab" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("VoiceLab could not be loaded.");
});

test("fits a phone screen", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await open(page);
  await expect(page.locator("audio")).toHaveCount(2);
  await page.getByText("What Saaras heard, line by line").first().click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  for (const box of await page.getByRole("button").all()) expect((await box.boundingBox())!.height).toBeGreaterThanOrEqual(44);
});
