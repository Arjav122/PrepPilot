import { expect, test } from "@playwright/test";
import { expectAccessible, register } from "./helpers";

test("daily practice: answer a question and see the feedback", async ({ page }) => {
  await register(page, "Ravi Kumar");
  await page.goto("/app/practice");
  await expect(page.getByRole("heading", { name: "Today's practice" })).toBeVisible();
  const questions = page.getByRole("navigation", { name: "Questions" }).getByRole("button");
  await expect(questions).toHaveCount(5);
  await expectAccessible(page);

  await page
    .getByRole("textbox", { name: "Your answer" })
    .fill("An index is a sorted structure, usually a B-tree, so a lookup reads a few pages.");
  await page.getByRole("button", { name: "Check my answer" }).click();
  await expect(page.getByRole("heading", { name: /of 10 points/ })).toBeVisible();
  await expect(questions.first()).toHaveAccessibleName(/answered/);
  await expectAccessible(page);

  // The answer counts after a reload too.
  await page.reload();
  await expect(questions.first()).toHaveAccessibleName(/answered/);
});
