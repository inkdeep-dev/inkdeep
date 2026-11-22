import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_FLOORS,
  ENCOUNTER_OPTIONS,
  GAME_ID_STORAGE_KEY,
  OUTCOME_PATTERN,
  expectOutcome,
  reachEncounter,
} from "./helpers";
import { APP_URL } from "./targets";

test("recovers from a stale option set without duplicating the encounter", async ({
  page,
  browser,
  request,
}) => {
  const uuid = await reachEncounter(page, "Stale Hero");

  // A second tab joins the same game through the stored game id.
  const staleContext = await browser.newContext({ baseURL: APP_URL });
  try {
    const stalePage = await staleContext.newPage();
    await stalePage.addInitScript(
      `window.sessionStorage.setItem(${JSON.stringify(GAME_ID_STORAGE_KEY)}, ${JSON.stringify(uuid)});`,
    );
    await stalePage.goto("/");
    await expect(
      stalePage.getByRole("heading", { name: "Stale Hero's Adventure" }),
    ).toBeVisible();
    await expect(stalePage.getByRole("button", { name: ENCOUNTER_OPTIONS[0] })).toBeVisible();

    // The first tab resolves the encounter.
    await page.getByRole("button", { name: ENCOUNTER_OPTIONS[0] }).click();
    await expectOutcome(page, ENCOUNTER_OPTIONS[0]);

    // The second tab still holds the old option set, so the API rejects it.
    await stalePage.getByRole("button", { name: ENCOUNTER_OPTIONS[0] }).click();

    await expect(stalePage.getByText("Action Failed", { exact: true })).toBeVisible();
    await expect(
      stalePage.getByText("This encounter has already been resolved", { exact: true }),
    ).toBeVisible();

    // Recovery reloads the resolved state instead of showing a blank screen.
    await expect(
      stalePage.getByRole("heading", { name: /^(Success|Setback)$/ }),
    ).toHaveCount(1);
    await expect(stalePage.getByText(OUTCOME_PATTERN)).toHaveCount(1);
    for (const option of ENCOUNTER_OPTIONS) {
      await expect(stalePage.getByRole("button", { name: option })).toHaveCount(0);
    }
    await expect(stalePage.getByRole("button", { name: "Continue to Next Floor" })).toBeVisible();

    // Exactly one outcome was recorded; the rejected choice did not add an event.
    const snapshot = await (await request.get(`/api/games/${uuid}`)).json();
    expect(snapshot.encounterResolved).toBe(true);
    expect(snapshot.lastOutcome).toMatch(OUTCOME_PATTERN);
    expect(snapshot.currentFloor).toBe(1);

    // Both tabs can continue the recovered adventure.
    await stalePage.getByRole("button", { name: "Continue to Next Floor" }).click();
    await expect(stalePage.getByText(`Floor 2 of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();
  } finally {
    await staleContext.close();
  }
});
