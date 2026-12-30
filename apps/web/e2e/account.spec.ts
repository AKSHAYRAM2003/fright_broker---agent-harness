import { expect, test } from "@playwright/test";
import { code, newEmail, open, PASSWORD, signIn, signUp } from "./helpers";

test("the dashboard needs a sign-in, and a wrong password is refused", async ({ page }) => {
  await page.goto("/dashboard");
  await expect(page).toHaveURL(/\/login/);
  await signIn(page, newEmail(), "not the password");
  await expect(page.locator("form").first()).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("a dispatcher joins with a link that works once", async ({ page, browser }) => {
  await signUp(page);
  await open(page, "Team & Rules");
  const email = newEmail();
  await page.getByLabel("Name", { exact: true }).fill("Dev Dispatcher");
  await page.getByRole("textbox", { name: "Email" }).fill(email);
  await page.getByRole("button", { name: /add/i }).last().click();
  const link = await page.getByLabel("Link to pass on").inputValue();
  await expect(page.getByText("Has not joined yet")).toBeVisible();

  const theirs = await (await browser.newContext()).newPage();
  await theirs.goto(link);
  await theirs.getByLabel("New password").fill("their own password");
  await theirs.getByRole("button", { name: "Save password" }).click();
  await expect(theirs.getByText("Your password is saved")).toBeVisible();
  await signIn(theirs, email, "their own password");
  await expect(theirs).toHaveURL(/\/dashboard/);
  await open(theirs, "Team & Rules");
  await expect(theirs.getByText("Tess Owner")).toBeVisible();
  await expect(theirs.getByText("Add a dispatcher")).toBeHidden();

  await theirs.goto("about:blank");
  await theirs.goto(link);
  await theirs.getByLabel("New password").fill("somebody else tries");
  await theirs.getByRole("button", { name: "Save password" }).click();
  await expect(theirs.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
});

test("two steps: set up, needed at sign-in, and a recovery code works once", async ({ page }) => {
  const email = await signUp(page);
  await open(page, "Team & Rules");
  await page.getByLabel("Your current password").fill(PASSWORD);
  await page.getByRole("button", { name: "Set up two steps" }).click();
  await expect(page.getByAltText("QR code for your authenticator app")).toBeVisible();
  const key = await page.locator("span.font-mono").last().innerText();
  await page.getByLabel("Code from the app").fill(code(key));
  await page.getByRole("button", { name: "Turn on" }).click();
  await expect(page.getByText("Two steps are on.")).toBeVisible();
  const recovery = await page.locator("ul.font-mono li").first().innerText();
  await page.getByRole("button", { name: "I have written them down" }).click();

  const again = async (typed: string) => {
    await page.context().clearCookies();
    await signIn(page, email);
    await page.locator("#code").fill(typed);
    await page.locator('form button[type="submit"]').click();
  };
  await again("000000");
  await expect(page.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
  await again(code(key, 1)); // the code from before was used already
  await expect(page).toHaveURL(/\/dashboard/);
  await again(recovery);
  await expect(page).toHaveURL(/\/dashboard/);
  await again(recovery);
  await expect(page.getByRole("alert").filter({ hasText: /./ }).first()).toBeVisible();
  await expect(page).toHaveURL(/\/login/);
});

test("changing the password", async ({ page }) => {
  const email = await signUp(page);
  await open(page, "Team & Rules");
  await page.getByLabel("Old password").fill(PASSWORD);
  await page.getByLabel("New password").fill("another long password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Your password is changed.")).toBeVisible();
  await page.context().clearCookies();
  await signIn(page, email, "another long password");
  await expect(page).toHaveURL(/\/dashboard/);
});

test("a forgotten password without an email service tells people whom to ask", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await page.getByRole("textbox", { name: "Email" }).fill(newEmail());
  await page.getByRole("button", { name: "Send me a link" }).click();
  await expect(page.getByText("does not send emails yet")).toBeVisible();
});

test("a connected WhatsApp number: the state, the limit and disconnecting", async ({ page }) => {
  await signUp(page);
  // Meta is not reachable from a test, so the service's answers are played back. tests/integration/test_api_whatsapp.py checks the service itself.
  const sent: string[] = [];
  await page.route("**/api/whatsapp", async (route) => {
    const method = route.request().method();
    if (method !== "GET") sent.push(`${method} ${route.request().postData() ?? ""}`);
    await route.fulfill({
      json: { state: "connected", possible: true, number: "+91 98000 00000", name: "Test Freight", connected_at: "2026-12-25T06:00:00+00:00", only: ["+919811100000"],
        templates: [{ name: "hf_rate_request", status: "APPROVED" }, { name: "hf_message_waiting", status: "PENDING" }] },
    });
  });
  await open(page, "Team & Rules");
  await expect(page.getByText("+91 98000 00000")).toBeVisible();
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await expect(page.getByText("Meta is checking")).toBeVisible();
  await page.getByLabel("Only these phone numbers").fill("");
  await page.getByRole("button", { name: "Save list" }).click();
  await page.getByRole("button", { name: "Disconnect" }).click();
  expect(sent.filter((s) => s.startsWith("DELETE"))).toEqual([]); // asks first
  await page.getByRole("button", { name: "Yes, stop using this number" }).click();
  await expect.poll(() => sent).toEqual(['PATCH {"only":[]}', "DELETE "]);
});
