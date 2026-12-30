import { expect, test } from "@playwright/test";
import { addTransporter, message, open, signUp, watch } from "./helpers";

test("a load goes from the first message to a booking, and only with the broker's yes", async ({ page }) => {
  const errors = watch(page);
  await signUp(page);
  await addTransporter(page, "Patil Roadlines", "+91 98000 12345");
  await open(page, "Operations Queue");
  await message(page, "Need 32ft MXL from Peenya to Bhiwandi tomorrow 2 PM, 14 MT pharma. Rate 52k.");
  await open(page, "WhatsApp Feeds");
  await expect(page.getByText("Patil Roadlines").first()).toBeVisible(); // the agent asked them for a price
  await message(page, "46k final, tolls included", "Patil Roadlines");
  await open(page, "Operations Queue");
  const book = page.getByRole("button", { name: "Book and send" });
  await expect(book).toBeVisible();
  await expect(page.getByText("₹46,000").first()).toBeVisible();
  await book.click();
  await expect(book).toBeHidden();
  await expect(page.getByText(/booked/i).first()).toBeVisible();
  await page.reload();
  await open(page, "Operations Queue");
  await expect(page.getByText(/booked/i).first()).toBeVisible();
  await expect(book).toBeHidden();
  expect(errors).toEqual([]);
});

test("saying no books nothing, and the stop switch holds everything until it is released", async ({ page }) => {
  await signUp(page);
  await addTransporter(page, "Patil Roadlines", "+91 98000 12345");
  await open(page, "Operations Queue");
  await message(page, "Need 32ft MXL from Peenya to Bhiwandi tomorrow 2 PM, 14 MT pharma. Rate 52k.");
  await open(page, "WhatsApp Feeds");
  await expect(page.getByText("Patil Roadlines").first()).toBeVisible();
  await message(page, "46k final, tolls included", "Patil Roadlines");
  await open(page, "Operations Queue");
  const book = page.getByRole("button", { name: "Book and send" });
  await expect(book).toBeVisible();
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await page.getByLabel("Why not?").fill("Too expensive");
  await page.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(book).toBeHidden();
  const { loads } = await (await page.request.get("/api/desk")).json();
  expect(loads).toHaveLength(1);
  expect(loads[0].booked).toBeNull();

  await page.getByRole("button", { name: "Pause everything" }).click();
  await expect(page.getByText("Everything is paused")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Everything is paused")).toBeVisible();
  await page.getByRole("button", { name: /resume|start again|carry on/i }).first().click();
  await expect(page.getByText("Everything is paused")).toBeHidden();
});
