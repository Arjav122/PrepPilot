import { expect, test } from "@playwright/test";
import { expectAccessible, register } from "./helpers";

const JOB = `Backend Engineer
We are looking for someone who enjoys building reliable services.
Requirements: Python, SQL, REST APIs, Kubernetes and Docker.
Nice to have: Kafka, Machine Learning.`;

const ANSWER =
  "I built Campus Cart with FastAPI and PostgreSQL. Orders need transactions, so two buyers can " +
  "never get the same item, and an index on the product title keeps the search fast.";

test("sign up, upload, match, interview, report", async ({ page }) => {
  await register(page);
  await expectAccessible(page); // the empty dashboard

  // Resume and job
  await page.goto("/app/setup");
  await page.locator('input[type="file"]').setInputFiles(`${import.meta.dirname}/resume.pdf`);
  await expect(page.getByRole("combobox", { name: "Your resume" })).toHaveValue(/.+/);
  await page.getByLabel("Paste a job description").fill(JOB);
  await page.getByRole("button", { name: "Use this job" }).click();
  await expect(page.getByRole("heading", { name: "Match with this job" })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Match: \d+ of 100$/ })).toBeVisible();
  await expectAccessible(page);

  // A short interview of our own mix
  await page.getByRole("radio", { name: /Your own mix/ }).check({ force: true });
  await page.getByRole("combobox", { name: "Questions" }).selectOption("3");
  await page.getByRole("button", { name: "Start the interview" }).click();
  await expect(page).toHaveURL(/\/app\/interview\//);

  const answer = page.getByRole("textbox", { name: "Your answer" });
  const report = page.getByRole("link", { name: "See your report" });
  for (let turn = 0; turn < 10 && !(await report.isVisible()); turn++) {
    await answer.fill(ANSWER);
    await page.getByRole("button", { name: "Send answer" }).click();
    await expect(page.getByRole("heading", { name: /of 10 points/ })).toBeVisible();
    if (turn === 0) await expectAccessible(page); // question, answer and feedback
    if (await report.isVisible()) break;
    await page.getByRole("button", { name: "Next question" }).click();
  }

  await report.click();
  await expect(page.getByRole("heading", { name: "Interview report" })).toBeVisible();
  await expect(page.getByRole("img", { name: /^Overall score: \d+ of 100$/ })).toBeVisible();
  await expectAccessible(page);

  await page.goto("/app");
  await expect(page.getByRole("heading", { name: "Last interviews" })).toBeVisible();
  await expectAccessible(page);
});
