# Phase 4: After booking

Reference for what was built, how the hard problems were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md), section 15.

**Date:** 24 December 2026
**Status:** built and passing on this computer, with scripted and practice agents and simulated WhatsApp. No real AI model has run a trip.

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests | 543 of 543 | The rules hold; 334 before this phase |
| Whole-load scenarios, scripted agent | 26 of 26 | Seven new, all after booking |
| Language and price cases, always-correct agent | 28 of 28 | Unchanged by this phase |
| Voice and photo cases, correct readings | 10 of 10 | Unchanged by this phase |
| Dashboard build and types | Pass | It can be built |
| A trip in the browser, practice agent | Works | Booking, expired insurance refused, corrected by hand, approved, delivered |

## What was built

| Part | What it does | Where |
|---|---|---|
| Paper rules | Vehicle number formats; expired, ending too early, too heavy | `harness/domain/papers.py` |
| Reading messages | Dates, vehicle numbers, which paper a date is for, what has happened | `harness/sensors/documents.py` |
| Trip facts | Each detail with the message or person it came from | `harness/memory/trips.py` |
| Agent's actions | Save details, ask for the assignment, save progress | `harness/tools/trip.py` |
| Watching | Which trip a message is about, silence, lateness, changes by hand | `harness/runtime/trips.py` |
| Dashboard | Progress line, details and where each came from, corrections, assignment card | `apps/web/src/components/dashboard/TripCard.tsx` |

Old data files open as before. Trips booked earlier are watched from the first start.

## How the hard problems were solved

### 1. Expired papers

- Code refuses, not the prompt. There is no override, and the check runs again inside the approval.
- "Valid" means until the end of the trip: today, the loading day, or the expected delivery, whichever is last.
- The broker can enter a date by hand, under their name. An expired one still blocks.

### 2. Dates that are not certain

- `05/06/2027` is either 5 June or 6 May, so it is never used. The agent asks for the month as a word.
- A date counts only for the paper it is written beside. Swapping two dates of the same message is refused.
- "Expired, will renew on 5 March" gives no date.

### 3. The driver's phone, which the AI must not see

- The agent only says "message M7 has it". The app reads the number from the original.
- With two new numbers, or only one that belongs to a known contact, none is saved. The broker picks on the page.
- Phone hiding was widened to numbers split in unusual ways, landlines, and notes the broker types when deciding.

### 4. Progress nobody can make up

- The words must be in the transporter's own message, sent after the assignment. Plans, questions and orders do not count.
- "On the way" before loading is refused: the truck may be going to the pickup.

### 5. Silence

- What is due is worked out from saved data each time, not from a reminder that could be lost.
- If the agent does nothing when woken, the broker is still told.

### 6. Bugs found while testing

| Bug | Effect | Fix |
|---|---|---|
| A correction by the broker could be undone from the newest message | An old date would return | What a person entered wins over every message up to then |
| "Will renew on 5 March" was saved as an expiry date | An expired paper could look valid | Refused |
| A paper sent for one truck could be kept for another | Wrong truck's insurance on the card | Refused when the message names another vehicle, or two |
| A message from before the assignment could move the trip | "Loaded" about another trip would count | Must be newer than the assignment |

## What is not proven or not finished

- **AI accuracy is unknown.** No real model has run these steps.
- **Dates are the transporter's word.** No government record is checked. A false date or an edited photo is only as good as the broker's look at it.
- **A photo goes whole to the photo reader**, including any phone number printed on it. The agent never gets the number.
- **"Tomorrow" is not read as a pickup day.** Such trips use the 12-hour timer and get no "late" alert for loading.
- A driver who writes from his own number is treated as a new shipper.
- Progress phrases are a fixed list. An unusual one is asked about again.
- The terminal program cannot change trip details by hand; the dashboard can.
- `DELIVERED` is only a report. Proof of delivery and payments are phase 5.

## Try it

Start the practice app as in [Phase 2](PHASE_2.md), book a load, then send this as the transporter:

> KA01AB1234, driver Raju 98860 55555. Fitness 10 Mar 2027, insurance 15 Apr 2027, permit 20 May 2027, PUC 25 Jun 2027, driving licence 30 Jul 2030

Approve the card, then send `loaded`, `truck has left` and `delivered`.
