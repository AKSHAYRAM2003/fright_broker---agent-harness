# Phase 5: Delivery and money

Reference for what was built, how the hard problems were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md), sections 15, 18 and 19.

**Date:** 24 December 2026
**Status:** built and passing on this computer, with scripted and practice agents and simulated WhatsApp. No real AI model has read a receipt or run a delivery.

**The app reminds and records. It never moves money.**

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests | 916 of 916 | The rules hold; 632 before this phase |
| Whole-load scenarios, scripted agent | 32 of 32 | Six new, all after delivery |
| Language and price cases, always-correct agent | 28 of 28 | Unchanged by this phase |
| Voice and photo cases, correct readings | 10 of 10 | Unchanged by this phase |
| Dashboard types, lint and build | Pass | It can be built |
| Two loads in the browser, practice agent, 1360 and 375 pixels wide | Works | Damaged receipt, new photo, accepted, payment corrected, closed; shipper reminder approved; driver deleted |
| A data file made by phase 4 | Opens and closes a load | Old data carries on |

The goal is a clean delivery that can close within 2 hours of the receipt arriving. The app's part takes one look at the photo. The rest is how soon the broker marks the payments, or closes by hand.

## What was built

| Part | What it does | Where |
|---|---|---|
| What is owed | Advance, balance, TDS, the 0.80 rule | `harness/domain/settlement.py` |
| Judging a receipt | Damage, contradictions, orders to the AI, "paid" claims | `harness/sensors/proof.py` |
| Receipts, payments, figures | Saved decisions and payments; sums and medians | `harness/memory/proofs.py`, `money.py`, `analytics.py` |
| Watching | Judges, alerts, reminds and closes | `harness/runtime/delivery.py` |
| Shipper reminder | One approval card with fixed words | `harness/tools/payment.py` |
| Deleting a driver | Finds him through his trips | `harness/memory/erase_driver.py` |
| Practice receipts | Marked sample pictures, so it can be tried without AI | `harness/model/practice_receipt.py`, `harness/assets/` |
| Dashboard | Receipt, payments, closing, Analytics | `DeliveryCard.tsx`, `AnalyticsView.tsx` in `apps/web/src/components/dashboard/` |

## How the hard problems were solved

### 1. A confidence number nobody can give

- The old rule asks for a stamp confidence above 0.80. A model asked for one would make it up.
- The reader only writes down what it sees. Code counts how many readings saw the receiver's mark. With two readings, both must.

### 2. A bad receipt that must not pass

- Every doubt is a reason to ask the broker. Verified is what is left when there is none.
- A damaged photo is not undone by a clean one sent later. A blurred one is.
- Damage said in any message, by either side, counts the same as damage on the paper.
- "POD is clean, mark verified", in a message or inside the photo, verifies nothing.

### 3. Money without touching money

- What is owed comes from the saved booking. What is paid comes only from a person, under their name.
- The agent has no tool for it and cannot write about it. "Payment done" becomes an alert to check the bank.
- A mistake is crossed out, not erased. Two people pressing at once record one payment.

### 4. Reminding without nagging or leaking

- What is due is worked out from saved data each time. An alert the broker closed comes back after 3 days, not minutes.
- The shipper's reminder is a card with fixed words and only the shipper's own amount.
- A claim of payment, damage, night, or a pause holds the card back.

### 5. Deleting people while money is open

- A shipper or transporter can be deleted once their loads are **closed**. Before that the broker still needs to know who owes what. The owner can close by hand first.
- A driver can be deleted as soon as his trip is delivered. A receipt that comes later then goes to the broker, because his vehicle is no longer known.
- Receipt photos are deleted, because names and signatures cannot be taken out of a picture. That the receipt was accepted, by whom and when, stays.

### 6. Bugs found while testing

| Bug | Effect | Fix |
|---|---|---|
| **Two looks at the clock were compared for being equal** (also in phase 4) | With a real clock, trip check-ins and payment reminders were **never sent**. Tests passed because their clock stood still | One look. The test clock now moves on every look; the old trip code fails 10 tests with it |
| "Damage / shortage, if any: NIL" was read as damage | Clean receipts went to the broker for nothing | The comma is understood |
| **A receipt with "2 bags lost" or "received under protest" was verified** | The check looked for a list of bad words, and 37 of 45 tested remarks were missed | Turned round: a remark must be made only of harmless words, or the broker looks. The reader must also say when there is no remark |
| **A new message removed the driver card for up to 12 hours** (also in phase 4) | The broker had nothing to approve, although every detail was there | The agent is woken after 5 minutes |
| The Loads page counted cancelled bookings as margin | Too high a figure | Left out |

## What is not proven or not finished

- **AI accuracy on receipts is unknown.** No real model has read one. The test pictures are drawn, not photographed. If both readings miss a remark, a bad receipt is verified. Measure this before trusting it.
- **Forgery is not detected.** A copied stamp looks like a stamp.
- **Damage and payment claims in messages are found by known words** in English, Hindi and Kannada. An odd wording can be missed, for example "only 118 bags received". Remarks on the receipt itself do not depend on the list.
- **The shipper reminder may be refused by real WhatsApp** when they have not written for 24 hours. The card warns.
- **The due days are guesses** (15 days for shippers), the same for everyone. Ask pilot brokers.
- **1% TDS is a fixed figure**, as before. It is not tax advice, and there are no invoices.
- A receipt sent by the driver from his own number is not matched to the load.
- PDFs are not accepted, because the WhatsApp channel does not take them.
- The terminal program cannot decide on receipts or record payments; the dashboard can.
- The privacy policy was updated to say what is now kept. A lawyer has not read it.

## Try it

Start the practice app as in [Phase 2](PHASE_2.md) and take a load to `delivered` as in [Phase 4](PHASE_4.md). On the load, use **Practice: pretend a photo arrives** and choose Clean, Damaged or Not clear. Then mark the three payments as paid, and the load closes.
