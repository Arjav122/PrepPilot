import { expect, test } from "@playwright/test";
import { expectAccessible, PASSWORD, register } from "./helpers";

test("delete my account, then the login fails", async ({ page }) => {
  const email = await register(page, "Meera Iyer");
  await page.goto("/app/settings");
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("button", { name: "Delete my account" }).click();
  const dialog = page.getByRole("alertdialog");
  const remove = dialog.getByRole("button", { name: "Delete everything" });
  await expect(remove).toBeDisabled(); // until the word is typed
  await expectAccessible(page);
  await dialog.getByLabel('Type "delete" to confirm').fill("delete");
  await remove.click();
  await expect(page.getByText("Your account and all its data are deleted")).toBeVisible();

  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("alert")).toContainText("Incorrect email or password");
  await expect(page).toHaveURL(/\/login$/);
});
