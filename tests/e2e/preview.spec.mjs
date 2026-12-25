import { test, expect } from "@playwright/test";

test("same-origin health check and scripted conversation", async ({ page, request }) => {
  const health = await request.get("/api/health");
  expect(await health.json()).toEqual({ status: "ok", service: "rehearsal-ai" });
  const scenario = await (await request.get("/api/scenarios/delayed-order")).json();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(scenario.title);
  for (const turn of scenario.turns) {
    await expect(page.getByText("Customer · " + turn.mood)).toBeVisible();
    await expect(page.locator("blockquote")).toContainText(turn.message);
    await expect(page.getByText(turn.hint)).toBeVisible();
    if (turn.reply) await expect(page.getByText(turn.reply)).toBeVisible();
    await page.getByRole("button", { name: turn.reply ? /Use sample reply/ : /Restart/ }).click();
  }
  await expect(page.getByText("Customer · Frustrated")).toBeVisible();
});
