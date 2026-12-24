# HappyFreight: Product Requirements

An AI agent that runs a small Indian freight broker's loads over WhatsApp, while the broker keeps control of the money.

**Status labels:** **Built** means it works and is tested on simulated WhatsApp. **Planned** means it does not exist yet. No broker uses the product yet, and the agent has not been run with a real AI model.

Related: [Architecture](ARCHITECTURE.md) (how it works), [Specs](SPECS.md) (exact rules).

## 1. Problem

A two-person brokerage runs on WhatsApp, phone calls and Excel. For every load someone must read a messy message, ask for what is missing, message transporters one by one, chase replies, compare prices, work out the margin and confirm. That causes:

- slow quotes: 45–90 minutes per enquiry
- margin lost to arithmetic and unclear terms
- a ceiling of about 5–8 active loads per person

These figures are our starting assumptions. Check them with real brokers during the pilot.

## 2. Product idea

**Software for the broker, WhatsApp for everyone else.** Shippers, transporters and drivers install nothing.

The product is an agent, not a chat box or a message parser. It owns a load until there is a booking worth approving: it decides what to do next, waits, wakes up when someone replies or a reminder is due, and asks the broker when money is involved.

| The agent does by itself | The broker decides | Nobody can bypass |
|---|---|---|
| Reads enquiries and replies in mixed languages | Bookings | Margin floor: ₹2,500 and 5% |
| Asks shippers for missing details | Counter-offers | Prices must exist in a real message |
| Requests rates, chases silent transporters | Prices sent to shippers | Vehicle weight limits |
| Compares quotes, proposes one | Anything the agent escalates | Load stages in order |

## 3. Users

| User | Uses | Needs |
|---|---|---|
| Broker owner (customer) | Dashboard | More loads, protected margin, private contacts |
| Dispatcher | Dashboard, phone | Less chasing, only the decisions that matter |
| Transporter | WhatsApp only | Clear requests, quick confirmation, their own language |
| Driver | WhatsApp only | Pickup point, simple photo upload |
| Shipper | WhatsApp only | Fast price, no surprises |

## 4. Main flow

1. A shipper writes: *"Pharma load Peenya to Bhiwandi 6 Jan, budget 52k"*.
2. The agent saves what is there and asks for weight and truck type.
3. It picks transporters who serve the lane and requests rates.
4. One replies *"ok will check"*. That is not a price, so the agent asks again.
5. Another replies *"46k final"*. The agent saves ₹46,000 and compares.
6. The broker gets a card: price, margin, original message, warnings, and the exact messages that will go out.
7. The broker approves. The trip is saved and both sides are told, once.

Try it: `uv run python -m harness.cli`

## 5. Requirements

### Built

| ID | Requirement |
|---|---|
| R1 | The agent chooses its own next step from a fixed set of tools |
| R2 | Missing details are asked for; transporters are not contacted until route, weight and vehicle are known |
| R3 | A reply without a price is never treated as a quote. Per-tonne prices are not saved as totals |
| R4 | Rate requests go only to verified transporters in the broker's own list |
| R5 | At most two follow-ups to one person without a reply, then the broker is told |
| R6 | Bookings, counter-offers and customer prices need the broker's approval |
| R7 | An approval covers exactly what the card shows. A new message or changed detail expires it |
| R8 | Below-margin bookings need a second, explicit override |
| R9 | Automatic messages with prices, margin, phone numbers, other parties' names or booking promises are blocked |
| R10 | The agent sends nothing between 9pm and 8am IST. Messages the broker approves go at once |
| R11 | After a crash nothing is sent or booked twice |
| R12 | If the AI is down, the load waits and the broker is told |
| R13 | The broker can message the agent, resume a held load and cancel a load |
| R14 | Every step is in a log that cannot be edited through the app |

R9 catches known patterns, not every possible wording. See [Architecture, limits](ARCHITECTURE.md#known-limits).

### Planned, in order

| Phase | What | Done when |
|---|---|---|
| **1. Prove the AI** | Run scenarios, language and media cases on 2–3 models | One model passes all 32 scenarios in 5 runs in a row and saves no wrong value |
| **2. Connect the dashboard** ✅ | API, sign-in, real cards replacing demo data | A broker can approve, reject, override and message the agent on screen |
| **3. Real WhatsApp pilot** | WhatsApp Business API, Postgres, 2–3 friendly brokers | 50 real loads with no wrong price and no duplicate booking |
| **4. After booking** (built, not proven on a real model) | Vehicle papers check, driver details, trip milestones, delay alerts | No driver is assigned on expired papers |
| **5. Delivery and money** (built, not proven on a real model) | Delivery-proof photo checks, payment reminders | A clean delivery closes within 2 hours |
| **Later** | Negotiating within broker-set limits | Only after pilot data shows it is safe |

## 6. Measures

| Measure | Today (assumed) | Target |
|---|---|---|
| First rate request sent | 45–90 min to a quote | Quote in under 15 min |
| Active loads per person | 5–8 | 25–40 |
| Wrong prices or weights approved | Unknown | 0 |
| Bookings without approval | Not applicable | 0, always |
| Broker accepts the agent's proposal | Not applicable | Over 70% in the pilot |
| AI cost per load | Not applicable | Measure in phase 1, then set a limit |

## 7. Not doing

Holding or moving money, GPS hardware, a public load marketplace, sharing any broker's data with another, or AI phone calls that negotiate.

## 8. Risks

| Risk | Response |
|---|---|
| The AI misreads a message | The original text is on the card; prices and weights must appear in it |
| Someone tries to trick the AI | Money actions need the broker, whatever the AI believes |
| WhatsApp rules or cost | Meta limits general-purpose AI assistants on its business platform; ours is a business's own operations, but confirm this, message templates and Indian pricing with Meta before phase 3 |
| Customer messages pass through an AI gateway | Phone numbers are hidden; request providers that do not store data; tell brokers |
| Brokers do not trust it | Start with every price approved; widen only with evidence |

## 9. Must fix before any public launch

**Done:** the landing page copied from happyrobot.ai is gone, with its customer logos, case studies, images, fonts, styles and logo. The new page is original, says the product is in early testing, and shows one made-up load marked as an example. `/privacy` shows the privacy policy.

**Still to do:**

- Add a real privacy contact address in `apps/web/src/lib/site.ts` and `docs/privacy-policy.html`. Until then `/privacy` says none is published.
- Have the owner confirm the claims on the page and the privacy policy.
- Set `NEXT_PUBLIC_SITE_URL` to the real address.
- Update the page when the product changes, above all "early testing, practice loads only" and what happens after a booking.
- Finish phase 3A in [Phases](PHASES.md), apart from what is already built there.
