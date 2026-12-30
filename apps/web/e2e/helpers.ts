import { createHmac, randomUUID } from "node:crypto";
import { expect, type Page } from "@playwright/test";

export const PASSWORD = "a long test password";
export const newEmail = () => `${randomUUID()}@example.com`;

/** Every test gets its own new business, so tests never see each other's data. */
export async function signUp(page: Page) {
  const email = newEmail();
  await page.goto("/signup");
  await page.locator('input[name="business"], #business').fill("Test Freight");
  await page.locator("#name").fill("Tess Owner");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(PASSWORD);
  await page.locator('form button[type="submit"]').click();
  await expect(page).toHaveURL(/\/dashboard/);
  return email;
}

export async function signIn(page: Page, email: string, password = PASSWORD) {
  await page.goto("/login");
  await page.locator("#email").fill(email);
  await page.locator("#password").fill(password);
  await page.locator('form button[type="submit"]').click();
}

export const open = (page: Page, view: string) => page.getByRole("button", { name: view }).first().click();

/** A message from a shipper or transporter, as if it came on WhatsApp. */
export async function message(page: Page, text: string, from?: string) {
  await page.getByRole("button", { name: "Send a test message" }).first().click();
  const dialog = page.getByRole("dialog");
  if (from) await dialog.getByLabel("Who is writing?").selectOption({ label: `${from} (transporter)` });
  await dialog.getByLabel("Message").fill(text);
  await dialog.getByRole("button", { name: "Send", exact: true }).click();
  await expect(dialog).toBeHidden();
}

export async function addTransporter(page: Page, name: string, phone: string) {
  await open(page, "Transporters");
  await page.getByRole("button", { name: "Add" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Business name").fill(name);
  await dialog.getByLabel("Contact person").fill("Ravi");
  await dialog.getByLabel("WhatsApp number").fill(phone);
  await dialog.getByLabel("Routes they serve").fill("BLR-BHW");
  await dialog.locator('button[type="submit"]').click();
  await expect(dialog).toBeHidden();
}

/** What an authenticator app shows now, or `steps` half-minutes from now. */
export function code(key: string, steps = 0) {
  const bits = [...key.replace(/[\s=]/g, "")].map((c) => "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567".indexOf(c).toString(2).padStart(5, "0")).join("");
  const secret = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
  const time = Buffer.alloc(8);
  time.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + steps));
  const hash = createHmac("sha1", secret).update(time).digest();
  return String((hash.readUInt32BE(hash[19] & 15) & 0x7fffffff) % 1_000_000).padStart(6, "0");
}

/** Fails a test when the page logs an error, for example something the security rules of the site blocked. */
export function watch(page: Page) {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && !m.text().includes("401") && errors.push(m.text()));
  return errors;
}
