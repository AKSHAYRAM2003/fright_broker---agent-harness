# HappyFreight: Specs

Exact behaviour of the agent harness. Everything in sections 1–8 is **built**; the tests named are in `tests/`. Section 9 is **planned**.

## 1. Tools

Arguments are checked against a schema; unknown fields are refused. Every call returns `{"ok": true, …}` or `{"ok": false, "error": "why"}` and is logged.

| Tool | Permission | Arguments | Refused when |
|---|---|---|---|
| `get_load` | auto | none | never |
| `record_load_details` | auto | `message_id`, any of `origin`, `destination`, `weight_tonnes`, `vehicle`, `material`, `pickup`, `shipper_rate` | message is not from this load's shipper; weight or rate is not in it; too heavy for the vehicle; rates already requested |
| `ask_shipper` | auto | `text` | fails the message check (section 3) |
| `find_transporters` | auto | none | route unknown |
| `send_rate_request` | auto | `transporter_ids` | details missing; not a verified contact; over 8 per load. Already-asked ones are skipped |
| `follow_up_transporter` | auto | `transporter_id`, `text` | never asked for a rate; fails the message check |
| `record_quote` | auto | `message_id`, `amount`, `charges`, `tolls_included` | see section 2 |
| `compare_quotes` | auto | none | never |
| `schedule_follow_up` | auto | `minutes` (5–2880), `reason` | 5 already waiting |
| `escalate_to_broker` | auto | `reason` | never |
| `send_counter_offer` | **ask** | `quote_id`, `amount` | not lower than the quote; quote not open |
| `send_customer_quote` | **ask** | `amount` | details missing |
| `book_transporter` | **ask** | `quote_id` | quote not open; no customer rate |
| anything else | **deny** | | always |

Permissions live in `harness/policy/permissions.py`. A new tool is denied until it is listed there.

## 2. Prices

1. The amount must be written in the named message, in digits. Understood: `46000`, `46,000`, `1,25,000`, `₹`/`Rs`, `46k`, `46.5k`, `48 hazaar/हजार/ಸಾವಿರ`, `1.2 lakh`, and Hindi or Kannada digits.
2. Phone numbers, vehicle numbers, dates and weights are not prices.
3. Messages giving a per-tonne rate are refused; the agent must ask for the total.
4. The sender must be a transporter on this load, identified by phone number.
5. If the same transporter sent a newer price, only the newest can be used. It replaces their earlier quote.
6. One message gives at most one quote.

Margin = customer rate − transporter price − charges. Safe means at least **₹2,500 and 5%**. Payment split: 70% advance, 1% TDS.

## 3. Automatic messages

Blocked if the text has: an amount of money, a private price from this load, a phone number, words about margin or commission, a booking or price promise, or the other party's name.

Also blocked: a repeat of a message still unanswered, and a third message in a row to someone who has not replied (the broker is told).

Between 21:00 and 08:00 IST they are saved and sent at 08:00. Messages the broker approves are sent at once.

## 4. Approvals

```
pending ─┬─ approved → executed
         ├─ rejected
         └─ expired
```

A card stores: the facts, warnings, whether an override is needed, and **the exact messages that will be sent**.

- **Checked again on approval.** If any fact differs, it expires and nothing happens. Facts include price, transporter, customer rate, route, vehicle, and the newest message from each side.
- **Expires** when either side writes, details change, a newer card replaces it, another card on the load is approved, or the load is cancelled.
- **Below the margin floor**, approval without `override` is refused and the card stays open.
- **Rejecting a booking** closes that quote for good. The same request cannot be made again.
- **Warnings** cover low margin, margin over 30%, tolls extra or unknown, vehicle papers not checked, and a shipper who has not clearly accepted the price.
- **Approving a booking** in one transaction: trip saved, stage changed, reminders and unsent agent messages cancelled, confirmations queued.

## 5. Wake-ups

| Kind | Cause |
|---|---|
| `message` | someone wrote |
| `broker_decision` | card approved or rejected (not after a booking) |
| `approval_expired` | broker tried to approve an outdated card |
| `broker_message` | broker gave an instruction. Never counts as approval |
| `timer` | reminder due |

Events due together are handled in one turn. A repeated WhatsApp delivery with the same ID is ignored.

**Matching a message to a load.** Shipper: their open load, otherwise a new one. Transporter: the one load they were asked about or booked on. If none or several, the broker is told. An unknown number is treated as a new shipper.

## 6. Limits

| Limit | Value | When reached |
|---|---|---|
| Model calls per wake-up | 12 | load held, broker told |
| Tokens per load | 200,000 | load held, broker told. Checked before each call, so the last call may go over |
| Messages in a row without a reply | 2 | refused, broker told |
| Transporters per load | 8 | refused |
| Reminders waiting | 5 | refused |

Defaults are in `harness/policy/limits.py`.

## 7. Failures

| Failure | Result |
|---|---|
| Gateway down, bad key, empty or cut-off answer | Load waits, broker told once, retry after 5, 10, 20, 40, 60 min |
| Invalid tool arguments | Error goes back to the model |
| Message definitely not delivered | Marked failed, broker told |
| App stopped while sending | Marked unknown, not re-sent, broker told |
| Bug inside the app | That load is held and the broker told; others continue |

## 8. Acceptance tests

| Rule | Test |
|---|---|
| No booking without approval, and only once | `test_booking_waits_for_broker_then_happens_once` |
| Changed facts expire a card | `test_changed_price_expires_the_approval`, `test_unread_new_message_from_that_transporter_blocks_approval` |
| Low margin needs override | `test_low_margin_needs_explicit_override` |
| No invented, zero or per-tonne price | `test_invented_or_unusable_prices_are_never_saved` |
| No margin leak | `test_margin_leak_is_blocked_before_sending` |
| Endless loop and budget stop | `test_endless_loop_is_stopped_and_broker_told`, `test_token_budget_stops_the_load` |
| Identity from phone | `test_identity_comes_from_phone_not_text` |
| Model sees no phone numbers | `test_model_never_sees_phone_numbers` |
| Restart keeps one booking | `test_restart_during_pending_approval_gives_one_booking` |
| Crash never repeats a send | `test_crash_while_sending_is_not_resent` |
| Outage waits and recovers | `test_model_outage_waits_alerts_once_and_recovers` |

**Scenarios** (`evals/scenarios.py`) check outcomes, not steps, so the same nine run offline or on a real model:

```bash
uv run python evals/run_scenarios.py
```

A model is ready for the pilot when it passes all nine in five runs in a row.

**Language cases** (`evals/run_language.py`) currently score the old rules-only parser: 15 of 17. It cuts off some Kannada city names. An earlier 17 of 17 did not check city names or cargo.

## 9. Planned

**Language cases on a real model.** Feed each case through the agent and compare the saved load. English spellings of Hindi and Kannada names are already in the dataset.

**Dashboard API** (a small FastAPI service over the existing `Harness` methods):

| Request | Method behind it |
|---|---|
| `GET /loads`, `GET /loads/{id}` | store reads |
| `GET /approvals`, `GET /alerts` | `pending_approvals()`, `alerts()` |
| `POST /approvals/{id}/decision` | `decide()` |
| `POST /loads/{id}/messages` | `tell_agent()` |
| `POST /loads/{id}/resume`, `/cancel` | `resume_load()`, `cancel_load()` |
| `POST /webhooks/whatsapp` | `receive()`, after checking Meta's signature |

Sign-in is required before any of these is reachable from outside one machine; decisions must record who made them.

**After booking.** `DRIVER_ASSIGNED` needs an active registration, fitness, permit and insurance. The check exists in `harness/domain/compliance.py`; a real data source does not. `POD_VERIFIED` needs a stamp confidence above 0.80 and no unresolved damage notes.
