# HappyFreight: Implementation Phases

How to get from today's agent core to real brokers using the product. Phase numbers match the roadmap in the [PRD](PRD.md).

A phase is finished only when its **done when** line is true. Size is relative: S, M or L.

## Where we are

| Works today | Missing |
|---|---|
| Agent runs a load from enquiry to delivered ([phase 4](phases/PHASE_4.md)), then receipt, payments and closing ([phase 5](phases/PHASE_5.md)) | A free AI model passed 18 of the 19 loads up to booking, once. Trips and receipts are not proven on a real model |
| Voice notes, photos, memory, model routing, MCP tools ([phase 1](phases/PHASE_1.md)) | Voice notes and languages not measured on real models |
| Approvals, limits, crash recovery, audit log, stop switch, daily AI limit, backups, data deletion, invites ([phase 3A](phases/PHASE_3A.md)) | Server setup is ready and tested here ([runbook](RUNBOOK.md)), not yet on a rented server |
| Live dashboard, API, background worker, sign-in ([phase 2](phases/PHASE_2.md)) | Not used with a real model or real WhatsApp |
| Simulated WhatsApp; real WhatsApp code for test numbers | No real message has arrived yet. Templates are built, not yet approved by Meta |
| 1,074 tests (run again with encryption on), 36 scenarios, 14 browser tests, 28 language and price cases, 10 media cases, run on every pull request | Photos of real delivery receipts to measure the reader with |

## Order

```mermaid
flowchart LR
    P1[1. Prove the AI] --> P3
    P2A[2A. API and worker] --> P2B[2B. Live dashboard] --> P2C[2C. Sign-in] --> P3[3. WhatsApp pilot]
    P3 --> P4[4. After booking] --> P5[5. Delivery and money]
```

Phases 1 and 2 do not depend on each other. Phase 1 needs a working AI key.

## Phase 1: Prove the AI (M)

**Status:** built and passing offline. **Not finished:** on 24 December 2026 the free DeepSeek model passed 18 of the 19 loads up to booking in one round; the voice note failed. The 7 trip loads stalled when the free daily allowance ran out, so they do not count yet. Details in [PHASE_1](phases/PHASE_1.md).

**Goal:** know which model is good enough, and what a load costs.

- ✅ Model routing with fallback; cost and time recorded per load
- ✅ Context that stays small, and memory of routes, transporters and broker notes
- ✅ Voice notes and photos; outside tools through MCP
- ✅ Evals for whole loads, languages, difficult prices and media, with repeated runs
- ✅ OpenRouter and Experiential Labs side by side, each removable
- Run them on 2–3 models
- Turn each failure into a better check, tool message or instruction

**Needs from you:** an OpenRouter or Experiential Labs key in `.env`, and approval of the cost estimate.
**Done when:** one model passes all 33 scenarios in 5 runs in a row, and no wrong value is saved in the language and media cases.

## Phase 2: Connect the dashboard

**Status:** built and tested on one computer with the practice agent. Details in [PHASE_2](phases/PHASE_2.md).

### ✅ 2A. API and worker (M)

**Goal:** the agent runs continuously and other programs can talk to it.

- Small FastAPI service over the existing `Harness` methods: loads, approvals, alerts, messages
- One background worker per database that wakes the agent for messages and reminders
- New harness methods: add and edit transporters, close an alert
- Local simulator endpoint to send messages as a shipper or transporter
- Run tests on every push

Listens on this machine only until hosting is ready (3A).
**Done when:** a full load can be booked through the API alone, and restarting the service midway loses nothing.

### ✅ 2B. Live dashboard (L)

**Goal:** the broker works from real data.

- Replace demo data in this order: action queue, load details, WhatsApp feed, transporters
- Approval card shows the original message, margin, warnings and exact outgoing messages
- Approve, reject, override, message the agent, resume and cancel
- Hide Shipper CRM and Analytics until they have real content
- Remove figures and claims that are not real

**Done when:** a broker can run a load from enquiry to booking on screen, and no demo data is left.

### ✅ 2C. Sign-in (M)

**Goal:** only the right broker sees and approves loads.

- Real accounts for owner and dispatcher, replacing the simulated login
- Each account opens only its own broker's data
- Every approval records who made it

**Done when:** tests show one broker cannot read or approve another's load, and every decision has a name on it.

## Phase 3: Real WhatsApp pilot

### 3A. Ready for real data (M)

**Status:** the parts that need no hosting are built. Details in [PHASE_3A](phases/PHASE_3A.md).

- One encrypted file for each broker. Postgres is not needed before the pilot
- ✅ Backups with a tested restore, a daily AI limit, a stop switch
- ✅ Deleting one person's data, sign-up by invite only, Next.js 16.5.3
- ✅ Encrypted contact details, automatic backups with a second copy, error alerts on the dashboard
- ✅ Server setup, a status address for an outside monitor, password reset by email, a second sign-in step
- A rented server and a monitor

### 3B. WhatsApp (M)

- ✅ Early test version: sending, receiving, media, signature checks, delivery status, reply matching ([guide](WHATSAPP.md))
- Try it with a real Meta account
- ✅ Message templates, STOP, and connecting a number on the dashboard. Meta still has to approve the templates
- ✅ The test-number list is optional for a number connected on the dashboard

**Needs from you:** a Meta business account and phone number. Confirm the AI rules, templates and Indian pricing with Meta **early**, because approval can take time.

### 3C. Pilot (L)

- 2–3 friendly brokers; watch every load at first
- Compare quote time and margin with how they work today

**Done when:** 50 real loads with no wrong price and no duplicate booking.

The current order of work is in the [production plan](PRODUCTION_PLAN.md), what was built for it in [PRODUCTION](phases/PRODUCTION.md), and what waits for money in [this list](WAITING_FOR_MONEY.md).

## Phase 4: After booking (L)

**Status:** built and passing offline; not proven on a real model. Details in [PHASE_4](phases/PHASE_4.md).

- ✅ Collect vehicle number, papers and driver details over WhatsApp
- ✅ Block a driver whose papers have expired
- ✅ Trip updates: loaded, on the way, delivered
- ✅ Alert the broker when a truck is late or silent

**Done when:** no driver can be assigned on expired papers, and every pilot trip shows its current stage.

## Phase 5: Delivery and money (L)

**Status:** built and passing offline; no real model has read a receipt, and the 2 hours are not measured. Details in [PHASE_5](phases/PHASE_5.md).

- Read delivery-proof photos; unclear or damaged ones go to the broker
- Reminders for advance, balance and shipper payment
- Real analytics from finished loads

The app reminds and records. It never moves money.
**Done when:** a clean delivery closes within 2 hours.

## Later

More languages, and negotiating within limits the broker sets. Start these only if pilot data supports them.

## Rules for every phase

- Write the failing test first; all tests and scenarios pass before merging
- Anything involving money still needs the broker
- Update [Specs](SPECS.md) when behaviour changes
- One branch and pull request per part
- End with a reference document in [phases/](phases/): what was built, how the hard problems were solved, and what is not proven
