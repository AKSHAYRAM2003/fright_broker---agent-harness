import { expect, test } from "@playwright/test";
import { signUp } from "./helpers";

test("nothing is wider than the phone", async ({ page }) => {
  const fits = async (where: string) => expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth), where).toBeLessThanOrEqual(0);
  for (const path of ["/", "/login", "/signup", "/forgot", "/password", "/privacy"]) {
    await page.goto(path);
    await fits(path);
  }
  await signUp(page);
  for (const view of ["Live Dispatch", "Transporters", "Shipper CRM", "Analytics & Margins", "WhatsApp Feeds", "Team & Rules", "Operations Queue"]) {
    await page.getByRole("button", { name: "Open menu" }).click();
    await page.getByRole("button", { name: view }).first().click();
    await expect(page.locator("main:visible")).toBeVisible();
    await fits(view);
  }
});

test("the menu of the website opens and leads to the sign-in", async ({ page }) => {
  await page.goto("/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.locator("#mobile-drawer").getByRole("link", { name: "Login" }).click();
  await expect(page).toHaveURL(/\/login/);
});
