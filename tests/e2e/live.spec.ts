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
    probabilities: {},
    speech,
    timings_ms: { decision: 250, dialogue: 120, speech: 900 },
    finished: false,
    ...changes,
  };
}

type Reply = { status?: number; json: unknown };

async function openLive(page: Page, replies: Reply[]) {
  const sent: any[] = [];
  await page.route(TURNS, (route) => route.fulfill({ json: { available: true } }));
  let id = 0;
  let state: any;
  await page.route("**/api/sessions", (route) => {
    state = { id: String(++id), version: 0, mood: "Frustrated", finished: false,
      history: [{ speaker: "customer", text: turns[0].speech }] };
    return route.fulfill({ status: 201, json: state });
  });
  await page.route("**/api/sessions/*", (route) => route.fulfill({ json: state }));
  await page.route("**/api/sessions/*/turns", async (route) => {
    const body = route.request().postDataJSON();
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
  await page.getByRole("button", { name: "Live conversation" }).click();
  return sent;
}

async function reply(page: Page, text: string) {
  await page.getByLabel("Your reply").fill(text);
  await page.getByRole("button", { name: "Send reply" }).click();
}

test("holds a live conversation until the customer is relieved", async ({ page }) => {
  const sent = await openLive(page, [
    { json: turn() },
    { json: turn({ text: "धन्यवाद।", previous_mood: "Neutral", mood: "Relieved", finished: true }) },
  ]);
  await expect(page.getByRole("status")).toHaveText("Rohan · Frustrated");
  await expect(page.getByRole("log")).toContainText(turns[0].speech);
  await expect(page.getByText("Delivery status: With the courier, no confirmed delivery date")).toBeVisible();

  await page.getByRole("button", { name: "Fill in a sample reply" }).click();
  await expect(page.getByLabel("Your reply")).toHaveValue(turns[0].reply);
  await page.getByRole("button", { name: "Send reply" }).click();
  await expect(page.getByRole("status")).toHaveText("Rohan · Neutral");
  await expect(page.getByText("Mood 0.3 s · Reply 0.1 s · Voice 0.9 s")).toBeVisible();
  await expect(page.locator("audio")).toHaveAttribute("src", "data:audio/wav;base64,UklGRg==");
  await expect(page.getByLabel("Your reply")).toHaveValue("");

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

test("keeps the learner's text after a failure so they can retry", async ({ page }) => {
  const sent = await openLive(page, [
    { status: 502, json: { detail: "The live turn failed. Try again." } },
    { json: turn() },
  ]);
  await reply(page, "Sorry");
  await expect(page.getByText("The live turn failed. Try again.")).toBeVisible();
  await expect(page.getByLabel("Your reply")).toHaveValue("Sorry");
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
  await page.getByLabel("Your reply").fill("   ");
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
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Scripted preview");
  await expect(page.getByRole("button", { name: "Send reply" })).toHaveCount(0);
  await page.getByRole("button", { name: "Scripted preview" }).click();
  await expect(page.getByRole("button", { name: /Use sample reply/ })).toBeEnabled();
  expect(sent).toHaveLength(1);
});
