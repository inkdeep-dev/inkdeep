import { expect, test } from "@playwright/test";

import {
  DEFAULT_MAX_FLOORS,
  ENCOUNTER_OPTIONS,
  chooseCharacter,
  createGame,
  expectNoHorizontalOverflow,
  expectOutcome,
  ownActionInput,
} from "./helpers";

test.use({ viewport: { width: 390, height: 844 } });

test("mobile smoke: setup and one action stay reachable at 390x844", async ({ page }) => {
  await createGame(page, "Mobile Hero");
  await chooseCharacter(page, 0, "Mobile Hero");
  await expectNoHorizontalOverflow(page);

  // Playwright resolves the actionability checks (scrolled into view, not
  // covered by another element) before interacting with each control.
  const suggestedAction = page.getByRole("button", { name: ENCOUNTER_OPTIONS[1] });
  await expect(suggestedAction).toBeInViewport();

  // A three-line hero blurb plus three suggested actions make the encounter
  // card taller than a phone screen, so the free-form field is reached by
  // scrolling instead of sitting fully above the fold.
  const input = ownActionInput(page);
  await input.scrollIntoViewIfNeeded();
  await expect(input).toBeInViewport();
  await input.fill("Feel for a loose stone in the mortar");
  await expect(input).toHaveValue("Feel for a loose stone in the mortar");
  await input.fill("");

  const act = page.getByRole("button", { name: "Act" });
  await expect(act).toBeDisabled();

  await suggestedAction.click();
  await expectOutcome(page, ENCOUNTER_OPTIONS[1]);

  const nextFloor = page.getByRole("button", { name: "Continue to Next Floor" });
  await nextFloor.scrollIntoViewIfNeeded();
  await expect(nextFloor).toBeInViewport();
  await nextFloor.click();

  // Floor two is a story encounter: the free-form box replaces the options.
  await expect(page.getByText(`Floor 2 of ${DEFAULT_MAX_FLOORS}`)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Story Encounter" })).toBeVisible();
  await expect(ownActionInput(page)).toBeEnabled();
  await expectNoHorizontalOverflow(page);

  // The hero sheet stays collapsed on small screens so the encounter and its
  // options get the vertical space, and both sections open from one toggle.
  const statList = page.locator('dl[aria-label="Ability scores"]');
  await expect(statList).toBeHidden();
  await page.getByText("Hero sheet").click();
  await expect(statList).toBeVisible();
  await expect(statList).toContainText("Strength");
  await expect(page.getByText(/^Inventory \(\d+\)$/)).toBeVisible();
  await expectNoHorizontalOverflow(page);
});
