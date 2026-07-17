import { expect, test } from "@playwright/test";

test("desktop console navigation and layout", async ({ page }, testInfo) => {
  test.skip(
    testInfo.project.name !== "desktop",
    "desktop-only visual coverage",
  );
  await page.goto("/");
  await expect(page).toHaveTitle("TechRAG Console");
  await expect(page.getByText("TechRAG", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth);

  await page.getByRole("button", { name: "问答" }).click();
  await expect(
    page.getByRole("heading", { name: "技术文档问答" }),
  ).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("desktop-chat.png"),
    fullPage: true,
  });
  await page.screenshot({
    path: "../docs/screenshots/console-chat.png",
    fullPage: true,
  });

  await page.getByRole("button", { name: "观测与评测" }).click();
  await page.getByRole("button", { name: "Eval" }).click();
  await expect(page.getByText("132 cases · 13 docs · 78 chunks")).toBeVisible();
  await expect(page.getByText("Hybrid", { exact: true }).first()).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("desktop-eval.png"),
    fullPage: true,
  });
  await page.screenshot({
    path: "../docs/screenshots/console-evaluation.png",
    fullPage: true,
  });
});

test("mobile console has usable navigation", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "mobile", "mobile-only visual coverage");
  await page.goto("/");
  await expect(page.getByLabel("打开导航")).toBeVisible();
  await page.getByLabel("打开导航").click();
  await expect(
    page.getByRole("button", { name: "文档", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "问答", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "技术文档问答" }),
  ).toBeVisible();
  await expect
    .poll(() =>
      page
        .locator(".sidebar")
        .evaluate((element) => element.getBoundingClientRect().right),
    )
    .toBeLessThanOrEqual(0);
  const dimensions = await page.evaluate(() => ({
    clientWidth: document.documentElement.clientWidth,
    scrollWidth: document.documentElement.scrollWidth,
  }));
  expect(dimensions.scrollWidth).toBeLessThanOrEqual(dimensions.clientWidth);
  await page.screenshot({
    path: testInfo.outputPath("mobile-chat.png"),
    fullPage: true,
    animations: "disabled",
  });
});
