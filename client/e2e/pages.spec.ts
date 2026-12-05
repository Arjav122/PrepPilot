import { expect, test, type Page } from "@playwright/test";
import { expectAccessible, PASSWORD, register } from "./helpers";

/** Phone, tablet and desktop width: nothing may stick out sideways, and axe finds no problem. */
async function checkWidths(page: Page): Promise<void> {
  for (const width of [375, 768, 1280]) {
    await page.setViewportSize({ width, height: 800 });
    const extra = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(extra, `${page.url()} is ${extra}px too wide at ${width}px`).toBeLessThanOrEqual(0);
    await expectAccessible(page);
  }
}

const PUBLIC = [
  ["/", /interview/i],
  ["/login", "Welcome back"],
  ["/register", "Create your account"],
  ["/forgot", "Forgot your password?"],
  ["/no-such-page", "This page does not exist"],
] as const;

test("public pages", async ({ page }) => {
  for (const [path, heading] of PUBLIC) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await checkWidths(page);
  }
});

test("app pages that the journeys do not visit", async ({ page }) => {
  const email = await register(page, "Kabir Shah");
  for (const [path, heading] of [
    ["/app/history", "All interviews"],
    ["/app/questions", "Important questions"],
    ["/app/quizzes", "Quizzes"],
    ["/app/setup", "New interview"],
  ] as const) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    await checkWidths(page);
  }

  // Log out and back in with the keyboard alone.
  await page.context().clearCookies();
  await page.evaluate(() => localStorage.clear());
  await page.goto("/login");
  const field = page.getByLabel("Email");
  for (
    let presses = 0;
    presses < 15 && !(await field.evaluate((e) => e === document.activeElement));
    presses++
  ) {
    await page.keyboard.press("Tab");
  }
  await expect(field).toBeFocused();
  await page.keyboard.type(email);
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Password")).toBeFocused();
  await page.keyboard.type(PASSWORD);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { name: "Dashboard", level: 1 })).toBeVisible();
});
