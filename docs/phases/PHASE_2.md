# Phase 2: Connect the dashboard

Reference for what was built, how the hard problems were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md), section 14.

**Date:** 23 December 2026
**Status:** built and passing on this computer, with the practice agent and simulated WhatsApp. No real AI model or real WhatsApp message has been through the dashboard.

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests | 322 of 322 | The rules hold; 26 of them go through the API |
| Whole-load scenarios, scripted agent | 18 of 18 | Two new: a transporter the broker has just added, and a shipper who goes quiet |
| Language and price cases, always-correct agent | 28 of 28 | Unchanged by this phase |
| Voice and photo cases, correct readings | 10 of 10 | Unchanged by this phase |
| Dashboard production build, types and lint | Pass | It can be built |
| Full load by hand in the browser | Works | Enquiry, price, approval by a dispatcher, booking |
| Service stopped while a card was open | Nothing lost | Same card after restart, booked once |
| Tests on every push | Written, **not run yet** | Runs first when the branch is pushed |

## What was built

| Part | What it does | Where |
|---|---|---|
| API | 25 addresses the dashboard uses | `harness/api/app.py`, `views.py` |
| Worker | Runs the agent in the background, one per broker | `harness/api/worker.py` |
| Sign-in | Owners, dispatchers, sessions | `harness/api/accounts.py` |
| Practice agent | Follows fixed rules so the app can be tried free, without a key. **Not AI** | `harness/model/practice.py` |
| New agent-core actions | Add, edit and pause transporters; close an alert; put an unclear message on a load | `harness/runtime/harness.py`, `harness/memory/directory.py` |
| Dashboard | Loads, approval card, messages, transporters, team and rules, test messages | `apps/web/src/components/dashboard/` |
| Tests on every push | Tests, offline evals, dashboard lint and build | `.github/workflows/tests.yml` |

Removed: all demo loads, the fake WhatsApp feed, Shipper CRM, Analytics, and figures that were not real.

## How the hard problems were solved

### 1. Two parts of the app must not act at once

If the web request and the background agent could both send, a customer could get two booking messages.

- Only the worker runs the agent and sends. A request saves what the person did, then wakes the worker.
- A lock on each broker's file stops a second copy of the service. The system frees it even after a crash.
- Six approvals of one card at the same moment give one booking (`test_two_people_pressing_approve_books_once`).

### 2. The card on screen can be out of date

A new price may arrive while the broker is reading.

- The server compares the facts again when Approve is pressed. An old card is refused with the reason.
- A replaced card cannot be approved for its first 1.2 seconds, so a click meant for the old one does nothing.
- The page stays on the load being read when a more urgent one arrives.

### 3. One broker must never see another's loads

- Each broker has a separate database file. The file is chosen from the signed-in person, never from the request.
- A test walks through every address without signing in, and another tries one broker's load and card from a second broker's account.

### 4. Every decision needs a name

- The name comes from the session, not the page. It is saved with the decision and with each entry in the audit log.

### 5. Signing in safely

| Risk | Answer |
|---|---|
| Stolen account file | Passwords stored as scrypt hashes, session keys as SHA-256 hashes |
| Page script reads the session | Cookie is hidden from scripts, and sent only over https when https is used |
| Another website acts for the broker | Changes need a header other sites cannot add |
| Password guessing | 5 wrong tries, then 15 minutes' wait |
| Someone leaves | The owner removes them; their sessions end at once |

### 6. Bugs found while testing

| Bug | Effect | Fix |
|---|---|---|
| A transporter added by the broker had no rating, which failed a check | They could never be asked for a price. Demo data had hidden this | "Not rated yet" is allowed and shown; new scenario |
| Missing contact name | Greeted as "None Ji" | Uses the business name |
| Load cancelled while the AI was answering or failing | Could still act, or leave an alert behind | Checked before each step |
| Tax held back was not on the card | Advance and balance did not add up to the price | Shown as its own amount |
| The agent could stop without a reminder, card or alert | The load stood still for days and nobody knew | The app checks at the end of every turn, asks the agent again after 30 minutes, then tells the broker |
| Password reset looked in the wrong folder | "No such account" | Uses the app's folder |

## What is not proven or not finished

- **AI accuracy is still unknown.** Phase 1's real-model runs are waiting for a key.
- **WhatsApp is simulated in the dashboard.** The test version of real WhatsApp is still a separate program.
- **This computer only.** Anyone who can reach the sign-up page can make an account, so hosting must wait for phase 3A.
- Wrong tries are counted per email, so someone could keep an owner locked out by guessing.
- Forgotten passwords are reset with a command, not by email.
- Vehicle papers are not checked. The card says so.
- Next.js 16.4.1 has published security issues rated moderate, fixed in 16.5.3. Update before hosting.
- The landing page is still copied from happyrobot.ai and must be replaced before launch.

## Try it

```bash
uv run python -m harness.api --practice
```

```bash
npm --prefix apps/web run dev -- -p 3005
```

Open http://localhost:3005/signup, add a transporter for `BLR-BHW`, then use **Send a test message**.
