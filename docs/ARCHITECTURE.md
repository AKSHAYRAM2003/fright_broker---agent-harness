# HappyFreight: Architecture

## 1. What a harness is

**Agent = Model + Harness.** The model decides what to do next. The harness is everything else: the tools it may use, what it is told, the rules it cannot break, what is remembered, and how we know it works.

A wrapper sends a prompt and shows the answer. A harness gives the model a job, lets it act, checks every action and feeds mistakes back.

| Principle | Here |
|---|---|
| **Guide before, check after** | Instructions and typed tools steer the model; sensors check each action and return the reason if it fails |
| **Prefer code to AI for checks** | Margin, stages, limits and price checks are ordinary code: same answer every time |
| **Give risky actions their own tool** | `book_transporter` can be stopped and shown to a person; a general "do anything" tool could not |
| **Keep state outside the model** | The database is the truth, so any step can be interrupted and resumed |
| **Use people where judgement matters** | The broker sees money decisions, not every message |
| **Every failure improves the harness** | A mistake becomes a new check and a new eval scenario |
| **Keep it small** | One agent, one loop. Add agents only when evals show one is not enough |

Sources: [Harness engineering (martinfowler.com)](https://www.martinfowler.com/articles/harness-engineering.html), [Effective harnesses for long-running agents (Anthropic)](https://anthropic.com/engineering/effective-harnesses-for-long-running-agents), [Harness design patterns (Claude)](https://claude.com/resources/articles/harnessing-claudes-intelligence).

## 2. The loop

```mermaid
flowchart TD
    A[Message · broker decision · reminder] --> B[(Wake-up saved)]
    B --> C[Context: instructions + history + current load state]
    C --> D{Model}
    D -->|ends its turn| Z[Sleep until next wake-up]
    D -->|calls a tool| E{Permission}
    E -->|not listed| X[Denied, reason returned]
    E -->|auto| F[Checks: arguments, stage, real numbers, leaks, limits]
    E -->|ask| F
    F -->|fails| X
    F -->|auto, passes| G[Effect + result saved together]
    F -->|ask, passes| H[Approval card saved]
    X --> C
    G --> C
    H --> C
    H -.-> I{{Broker}}
    I -->|approves| J[Facts checked again, then done once]
    I -->|rejects| B
```

- **One agent per load.** Text the model writes outside a tool call is a private note. It has no way to act except tools.
- **Asking for approval does not block.** The model is told "waiting". On approval, the harness carries out the saved action itself; the model is not asked to repeat it, so it cannot change it.
- **The approval function is not a tool.** Only the app can call it.

## 3. Parts

| Folder | Job |
|---|---|
| `harness/runtime/` | The loop, instructions for each stage, context, photo and voice reading, wake-ups, message routing, sending, watching trips, receipts and payments |
| `harness/tools/` | The 13 freight tools, 3 trip tools, the payment reminder only the app can put forward, outside tools through MCP, and the single gate they all pass through |
| `harness/mcp_servers/` | Our own MCP server: which trucks can carry a weight |
| `harness/policy/` | Who may do what, limits, approvals |
| `harness/sensors/` | Real-number check, leak check, Indian language number reading, judging a delivery receipt |
| `harness/domain/` | Stages, margin, weight limits, what is owed, rate-request template. No AI |
| `harness/memory/` | SQLite store, transporter directory, route and transporter history, receipts and payments, figures, the stop switch and daily limit, deleting a person or a driver |
| `harness/model/` | Gateway adapter, model routing, a scripted fake for tests, and the practice agent |
| `harness/channels/` | Where messages go: simulated WhatsApp, or the real one for test numbers |
| `harness/api/` | Dashboard API, sign-in, and the worker that runs the agent for each broker |
| `harness/backup.py`, `invite.py` | Commands for whoever runs the service: copy and restore data, let a business sign up |
| `harness/serve.py` | Receives WhatsApp's requests and runs the agent, with approvals in the terminal |
| `harness/prompts/` | The agent's instructions |
| `harness/baseline/` | The old rules-only version, kept to compare against. The agent does not use it |
| `evals/` | Full-load scenarios, language, price and media cases |
| `apps/web/` | Next.js landing page, sign-in and the live dashboard |

`domain` must never import from `runtime`, `tools` or `model`.

## 4. Load stages

```mermaid
stateDiagram-v2
    [*] --> INQUIRY_RECEIVED
    INQUIRY_RECEIVED --> INQUIRY_INCOMPLETE: details missing
    INQUIRY_INCOMPLETE --> INQUIRY_RECEIVED: details complete
    INQUIRY_RECEIVED --> RFQ_DISPATCHED: rates requested
    RFQ_DISPATCHED --> QUOTES_RECEIVED: real price recorded
    QUOTES_RECEIVED --> PENDING_BROKER_APPROVAL: booking card created
    PENDING_BROKER_APPROVAL --> RFQ_DISPATCHED: rejected or expired
    PENDING_BROKER_APPROVAL --> BOOKED: broker approves
    BOOKED --> DRIVER_ASSIGNED: papers valid, broker approves
    DRIVER_ASSIGNED --> BOOKED: broker changes vehicle, driver or papers
    DRIVER_ASSIGNED --> LOADING_COMPLETED: transporter reports
    LOADING_COMPLETED --> IN_TRANSIT: transporter reports
    IN_TRANSIT --> DELIVERED: transporter reports
    DELIVERED --> POD_VERIFIED: clean receipt, or broker accepts
    DELIVERED --> CLOSED: broker closes by hand
    POD_VERIFIED --> CLOSED: all paid, or broker closes by hand
    CLOSED --> POD_VERIFIED: a payment was a mistake
```

The allowed moves are in code for every stage. After `DELIVERED` the agent only asks for the receipt; code judges it, and people decide on doubts and money. Any stage before `IN_TRANSIT` can be cancelled.

## 5. Surviving a crash

| Moment | What happens |
|---|---|
| After the model replies | Reply is saved first; unfinished tool calls run after restart |
| During a tool | Effect and result are one transaction: both or neither |
| While sending | Marked "sending" first. After a crash it is **not** re-sent; the broker is asked to check |
| Approval waiting | It is a saved row; a restart changes nothing |
| Judging a receipt, recording a payment, closing | One transaction each. What is due is worked out again from saved data, never kept as a reminder that could be lost |
| Paused | Read from the database in the same step that claims a message, so a restart or a second program cannot get round it |
| Deleting a person | All of it or nothing, including unlocking and locking the audit log |
| Double approval | One trip per load and one per approval, enforced by the database |

Choosing "maybe not sent, ask a person" over "maybe sent twice" is deliberate: two booking messages can mean two trucks.

## 6. Model access

The adapter speaks the OpenAI-compatible chat format that both OpenRouter and Experiential Labs offer. Each provider is one entry in `model/providers.py` and one key in `.env`; they can run side by side and cover each other's outages.

- On OpenRouter, every request asks for providers that support tools and do not collect data.
- On Experiential Labs, data retention is an account setting. Turn on "no training", and zero retention if your plan has it, before using real messages.
- Cut-off, empty or failed answers are never used. The load waits 5, 10, 20… up to 60 minutes and retries.
- The agent model sees names and IDs, not phone numbers. Photos and recordings go whole to the reader models, so a number inside one is seen by them.
- Which model answers is decided by plain rules in `model/router.py`, not by another model. See [Specs](SPECS.md), section 12.

**Why our own loop** and not a framework or hosted agent: pausing for approval, resuming after a restart and logging every step are the product, and a hosted service would tie us to one vendor. The cost is that we maintain about 200 lines of loop.

## 7. Privacy and tenants

- **Built:** one database file per broker, chosen from the signed-in person, so no query can mix two brokers. Accounts are in a separate file. Decisions carry a name. The audit log rejects edits and deletes, with one exception: deleting a person at their request (`harness/memory/erase.py`, `erase_driver.py`), which only the owner can start.
- **Planned with hosting (3A):** Postgres with row-level security, encrypted contact details, automatic backups on another machine.

```mermaid
flowchart LR
    B[Browser] -->|/api| N[Next.js] --> A[API: checks who, saves what they did]
    A --> D[(Broker's database)]
    A -.->|wakes| W[Worker: runs the agent, sends]
    D <--> W
```

Only the worker acts, so a page request can never cause a second send.
- No broker's data is used to train anything or shown to another broker.

## 8. Known limits

- **Only tested with scripted and practice models.** The rules are proven; the AI's judgement is not yet.
- **The leak check uses patterns.** An unusual wording could pass. Approval, not this check, is what protects money.
- **Two readings can agree and both be wrong**, especially with one reader model. The card tells the broker to listen.
- **"Real number" means the number is in the message**, not that it was understood correctly. The card shows the original text.
- **Prices typed in words** ("pachaas hazaar") or short form ("46 final") are not accepted; the agent must ask for digits.
- **A transporter with two loads:** a reply is matched if they swipe-reply to our message or name one trip's vehicle. Otherwise it goes to the broker.
- **Paper dates are the transporter's word.** No government record is checked, and a photo is not checked for forgery.
- **A receipt is judged from what the reader wrote down.** If both readings miss a damage remark or see a stamp that is not there, it is verified wrongly. No real model has been measured on receipts, and a forged receipt is not detected.
- **Damage and "paid" in messages are found by known words** in English, Hindi and Kannada. On a receipt it is stricter: any remark that is not plainly harmless goes to the broker. An odd wording can be missed; a harmless one can bring in the broker.
- **Payments are what a person typed.** No bank is asked.
- **A payment reminder may not arrive** on real WhatsApp if the shipper has not written in 24 hours. The card says so.
- **Progress is read from known phrases** in English, Hindi and Kannada. An unusual wording is asked about again.
- **A shipper with an open enquiry:** new messages join that load.
- **Quotes do not expire with time** yet.
- **Deleting a person finds names and numbers by pattern.** A nickname, a misspelt name or a description of them in somebody else's message can stay. Everything they wrote themselves goes.
- **Older backups still hold deleted people** until they are replaced, and backups run only when someone runs the command.
- **The daily limit can be passed by one call**, and calls that never answer are not counted.
- **Approved messages held by a pause go out as soon as it ends**, also at night: a person decided both.
- **One worker** per database file, enforced by a lock. This limits the service to one computer.
