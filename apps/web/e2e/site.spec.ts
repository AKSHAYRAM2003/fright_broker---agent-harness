import { expect, test } from "@playwright/test";
import { newEmail, watch } from "./helpers";

test("the website shows no borrowed names or invented results, and loads without errors", async ({ page }) => {
  const errors = watch(page);
  const missing: string[] = [];
  page.on("response", (r) => r.status() === 404 && missing.push(r.url()));
  const outside: string[] = [];
  page.on("request", (r) => !/^(http:\/\/127\.0\.0\.1|data:|blob:)/.test(r.url()) && outside.push(r.url()));
  await page.goto("/", { waitUntil: "networkidle" });
  const text = await page.locator("body").innerText();
  expect(text).not.toMatch(/happyrobot|happyfright|series c|soc 2|iso 27001|hipaa|140k|1,200\+|94%|vahan|fastag/i);
  expect(outside).toEqual([]); // a slow or curious third party cannot touch our pages
  expect(missing).toEqual([]);
  expect(errors).toEqual([]);
});

test("every link on the website leads somewhere", async ({ page }) => {
  await page.goto("/");
  const links = await page.locator("a[href]").evaluateAll((all) => [...new Set(all.map((a) => a.getAttribute("href")!))]);
  for (const link of links) {
    const [path, id] = link.split("#");
    if (path && path !== "/") expect((await page.request.get(path)).status(), link).toBe(200);
    if (id) expect(await page.locator(`[id="${id}"]`).count(), link).toBeGreaterThan(0);
  }
});

test("asking for a demo is really saved, and a mistake is explained", async ({ page }) => {
  await page.goto("/", { waitUntil: "networkidle" });
  const box = page.locator("#hero-email");
  const toast = page.locator("#hr-toast");
  await box.fill("nonsense");
  await page.locator(".hero-cta-btn").click();
  await expect(toast).toContainText("full email address or WhatsApp number");
  await expect(box).toHaveValue("nonsense");
  await box.fill(newEmail());
  const saved = page.waitForResponse("**/api/demo");
  await page.locator(".hero-cta-btn").click();
  expect((await saved).status()).toBe(200);
  await expect(toast).toContainText("We have your request");
  await expect(box).toHaveValue("");
});

test("pages carry the safety headers", async ({ request }) => {
  const headers = (await request.get("/login")).headers();
  expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(headers["x-content-type-options"]).toBe("nosniff");
  expect(headers["x-powered-by"]).toBeUndefined();
});
