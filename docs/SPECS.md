# HappyFreight: Specs

Exact behaviour of the agent harness. Everything here is **built**; the tests named are in `tests/`.

## 1. Tools

Arguments are checked against a schema; unknown fields are refused. Every call returns `{"ok": true, …}` or `{"ok": false, "error": "why"}` and is logged.

| Tool | Permission | Arguments | Refused when |
|---|---|---|---|
| `get_load` | auto | none | never |
| `record_load_details` | auto | `message_id`, any of `origin`, `destination`, `weight_tonnes`, `vehicle`, `material`, `pickup`, `shipper_rate` | message is not from this load's shipper; weight or rate is not in it; too heavy for the vehicle; rates already requested |
| `ask_shipper` | auto | `text` | fails the message check (section 3) |
| `find_transporters` | auto | none | route unknown |
| `send_rate_request` | auto | `transporter_ids` | details missing; not a verified contact; over 8 per load. Already-asked ones are skipped |
| `follow_up_transporter` | auto | `transporter_id`, `text` | never asked for a rate; the load is booked with someone else; their newest message holds one clear amount that is not saved yet (refused once per message); fails the message check |
| `record_quote` | auto | `message_id`, `amount`, `charges`, `tolls_included` | see section 2 |
| `compare_quotes` | auto | none | never |
| `schedule_follow_up` | auto | `minutes` (5–2880), `reason` | the load is booked: from then on the app keeps the time. One reminder per load; a new one replaces it. Setting it ends the turn |
| `escalate_to_broker` | auto | `reason` | never |
| `send_counter_offer` | **ask** | `quote_id`, `amount` | not lower than the quote; quote not open |
| `send_customer_quote` | **ask** | `amount` | details missing |
| `book_transporter` | **ask** | `quote_id` | quote not open; no customer rate |
| `record_trip_details` | auto | `message_id`, any of `vehicle_number`, `driver_name`, `driver_phone` (yes/no), five paper dates, `expected_delivery` | see section 17 |
| `record_trip_stage` | auto | `message_id`, `stage` | see section 17 |
| `assign_driver` | **ask** | none | see section 17. **Expired papers cannot be overridden** |
| `remind_shipper` | **ask** | none | see section 18. Only the app can put it forward, never the model |
| `trucks__suggest_trucks` | auto | `weight_tonnes` | outside tool, see section 11 |
| anything else | **deny** | | always |

Permissions live in `harness/policy/permissions.py`. A new tool is denied until it is listed there.

The model is shown only the tools that can be used at the load's stage, for example no price tools before a transporter was asked. This saves tokens; it is not a permission. Every call is still checked, shown or not.

## 2. Prices

1. The amount must be written in the named message, in digits. Understood: `46000`, `46,000`, `1,25,000`, `₹`/`Rs`, `46k`, `46.5k`, `48 hazaar/हजार/ಸಾವಿರ`, `1.2 lakh`, `1 lakh 46 hazaar` (one amount, 1,46,000), and Hindi or Kannada digits. A range such as `45-46k` is not a price.
2. Phone numbers, vehicle numbers, dates and weights are not prices.
3. Messages giving a per-tonne rate are refused; the agent must ask for the total.
4. The sender must be a transporter on this load, identified by phone number.
5. If the same transporter sent a newer price, only the newest can be used. It replaces their earlier quote.
6. One message gives at most one quote.
7. In a photo or voice note, a number counts only if two readings agree on it (section 9).
8. The agent is given the amounts the app read (`amounts` on the message), so it does not ask again for a clear price. It is a hint: rules 1 to 7 are still checked when it saves.

Margin = customer rate − transporter price − charges. Safe means at least **₹2,500 and 5%**. Payment split: 70% advance, 1% TDS.

## 3. Automatic messages

Blocked if the text has: an amount of money, a private price from this load, a phone number, words about margin or commission, a booking or price promise, or the other party's name.

Also blocked: a repeat of a message still unanswered, and a third message in a row to someone who has not replied (the broker is told).

Between 21:00 and 08:00 IST they are saved and sent at 08:00. Messages the broker approves are sent at once.

After 24 hours without a word from someone, WhatsApp allows only templates. See section 13.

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
- **Warnings** cover low margin, a cheaper price that is open, margin over 30%, tolls extra or unknown, vehicle papers not checked, a shipper who has not clearly accepted the price, a price or rate read from a photo or voice note, and a total more than 25% above or 40% below the usual price on the route (from 3 past quotes).
- **Approving a booking** in one transaction: trip saved, stage changed, reminders and unsent agent messages cancelled, confirmations queued.

## 5. Wake-ups

| Kind | Cause |
|---|---|
| `message` | someone wrote |
| `broker_decision` | card approved or rejected (not after a booking) |
| `approval_expired` | broker tried to approve an outdated card |
| `broker_message` | broker gave an instruction. Never counts as approval |
| `timer` | reminder due |
| `prices_due` | the time for other prices is over (section 6) |
| `nothing_planned` | the load was left open with no reminder, card or alert (section 6) |

| `trip_due` | news about a trip is overdue (section 17) |
| `receipt_needed` | the delivery receipt has to be asked for (section 18) |
| `trip_details_changed` | the broker changed vehicle, driver or papers by hand. Field names only |

Events due together are handled in one turn. A repeated WhatsApp delivery with the same ID is ignored.

**Matching a message to a load.** Shipper: their open load, otherwise a new one. Transporter: the one load they were asked about or are carrying. With several, a swipe reply decides, then a vehicle number that fits only one trip. Otherwise the broker is told. A shipper with a running trip and no open enquiry: a message without a weight, a truck type or a word such as "need" goes to that trip. An unknown number is treated as a new shipper.

## 6. Limits

| Limit | Value | When reached |
|---|---|---|
| Model calls per wake-up | 12 | load held, broker told |
| History sent per call | about 16,000 tokens | older turns become a short record (section 10) |
| Tokens per load, including photo and voice reading | 600,000 | load held, broker told. Checked before each call, so the last call may go over. Letting it continue adds up to 300,000. A normal load uses up to about 258,000 |
| Messages in a row without a reply | 2 | refused, broker told |
| Transporters per load | 8 | refused |
| Reminders waiting | 5 | refused |
| Wait for other prices before a booking | 30 minutes | see below |
| AI use per broker per day (midnight to midnight, Indian time), all loads and readers together | 10,000,000 tokens (about 50 normal loads) or $5 | no AI until the next day; loads wait, broker told once |

Defaults are in `harness/policy/limits.py`.

**The best price, not the first.** A booking card is refused while someone asked for a rate has given none, for 30 minutes after the last such request was sent. Once there is a price, the app wakes the agent when the wait ends, whatever reminders the agent set. A new rate request restarts the wait. The broker ends it by writing to the agent. Cards already open are not affected. The practice agent waits 1 minute.

**Waiting ends the turn.** After the agent sets a reminder, or looks at the load twice in a row and nothing changed, the app ends its turn. Some models never stop by themselves and would run into the step limit, which pauses the load.

**No load is forgotten.** When the agent's turn ends, an open load must have a reminder, an approval card or an open alert. If it has none, the app looks at it again after 30 minutes (8am if that is at night) and tells the agent so. If the agent then neither writes to anyone nor plans anything, the broker is told once. The check is saved together with the agent's last answer, so a crash cannot lose it. An alert the broker has not closed counts as "the broker knows".

**The daily limit** is checked before every call to a model, so at most one call goes over it. Tokens count too because free models report no cost. Answers that were paid for but thrown away are counted; a call that gives no answer at all reports no use and cannot be. Approvals and saving messages still work.

**The stop switch.** The owner or a dispatcher can pause everything for their business: `pause` and `resume-all` in the terminal, a button in the dashboard.

| While paused | After resuming |
|---|---|
| Nothing is sent, not even approved messages. The check is part of the database statement that claims a message | Each kept message goes out once. Those written by the agent keep to night hours; approved ones go at once |
| No AI runs, for loads, photos or voice notes. An answer already on its way is saved but not acted on | The agent carries on from there |
| New messages are saved | They are read |

It survives a restart. Who paused and resumed, and when, is in the audit log. A message already handed to WhatsApp cannot be called back.

## 7. Failures

| Failure | Result |
|---|---|
| Gateway down, bad key, empty or cut-off answer | Load waits, broker told once, retry after 5, 10, 20, 40, 60 min |
| One model down, others set | The next model in `MODEL_FALLBACKS` answers; the failed one rests 5 minutes |
| Photo or voice reader down | Retry after 2 and 4 min, then the sender is asked to type; broker told |
| Provider's key removed | Its models are skipped and named at start; the rest carry on |
| WhatsApp gives no clear answer to a send | Marked unknown, never re-sent; the broker is asked to check |
| Outside tool slow, broken or changed | The agent is told to continue without it |
| Invalid tool arguments | Error goes back to the model |
| Message definitely not delivered | Marked failed, broker told |
| App stopped while sending | Marked unknown, not re-sent, broker told |
| Bug inside the app | That load is held and the broker told; others continue |
| Deleting a person fails midway | Nothing is changed, the audit log is locked again, broker told |
| Restore interrupted | The app refuses to start until the restore is run again |

## 8. Acceptance tests

| Rule | Test |
|---|---|
| No booking without approval, and only once | `test_booking_waits_for_broker_then_happens_once` |
| Changed facts expire a card | `test_changed_price_expires_the_approval`, `test_unread_new_message_from_that_transporter_blocks_approval` |
| Low margin needs override | `test_low_margin_needs_explicit_override` |
| No invented, zero or per-tonne price | `test_invented_or_unusable_prices_are_never_saved` |
| No margin leak | `test_margin_leak_is_blocked_before_sending` |
| Waiting costs no extra steps | `test_setting_a_reminder_ends_the_turn`, `test_looking_twice_at_the_same_thing_ends_the_turn` |
| A clear price is not asked about again | `test_a_clear_price_is_saved_before_anyone_is_asked_again` |
| Endless loop and budget stop | `test_endless_loop_is_stopped_and_broker_told`, `test_token_budget_stops_the_load` |
| Identity from phone | `test_identity_comes_from_phone_not_text` |
| Model sees no phone numbers | `test_model_never_sees_phone_numbers` |
| Restart keeps one booking | `test_restart_during_pending_approval_gives_one_booking` |
| Crash never repeats a send | `test_crash_while_sending_is_not_resent` |
| Numbers need two agreeing readings | `test_price_is_refused_when_the_two_readings_differ` |
| Unheard voice note blocks booking | `test_unheard_voice_note_blocks_booking` |
| Only the broker writes notes | `test_people_cannot_write_broker_notes` |
| Changed outside tool is not loaded | `test_a_tool_that_changed_since_it_was_approved_is_not_loaded` |
| Private details stay out of outside tools | `test_private_details_are_not_sent_out` |
| Only Meta-signed requests are accepted | `test_only_meta_signed_requests_are_accepted` |
| Nobody outside the test list is messaged | `test_nobody_outside_the_test_list_is_ever_messaged` |
| Unsure send is not repeated | `test_uncertain_send_is_not_repeated_and_is_settled_by_the_delivery_report` |
| No open load is forgotten | `test_an_agent_that_does_nothing_is_asked_again_then_the_broker_is_told`, `test_a_person_who_never_answers_is_noticed` |
| Outage waits and recovers | `test_model_outage_waits_alerts_once_and_recovers` |
| Paused means nothing goes out, then once | `test_nothing_is_sent_while_paused_and_everything_goes_once_after`, `test_pausing_while_the_model_is_thinking_does_nothing_it_decided` |
| Daily limit stops all AI until tomorrow | `test_work_stops_at_the_limit_and_carries_on_the_next_day`, `test_readers_stop_at_the_limit_and_the_note_is_read_the_next_day` |
| A backup really restores | `test_round_trip_while_the_app_is_running` |
| No restore over running data | `test_restore_is_refused_while_the_app_runs` |
| A deleted person is gone, also from the file | `test_nothing_that_identifies_the_person_is_left_but_the_figures_are`, `test_it_is_gone_from_the_files_too` |
| The audit log is locked again after a deletion | `test_the_audit_log_is_locked_again_even_after_an_error`, `test_another_connection_never_finds_the_log_open` |
| No business joins without an invite | `test_no_business_can_join_without_a_code`, `test_two_people_using_one_code_at_once_make_one_business` |

**Scenarios** (`evals/scenarios.py`) check outcomes, not steps, so the same 36 run offline or on a real model:

```bash
uv run python evals/run_scenarios.py
```

A model is ready for the pilot when it passes all 36 in five runs in a row, and saves no wrong value in the language and media cases.

**Language cases** (`evals/run_language.py`): 17 enquiries and quotes in five languages plus 11 difficult prices, each sent through the agent. A *wrong* value was saved; a *missed* one was left out, so the agent would ask. `--old` scores the old rules-only parser: 15 of 17.

**Media cases** (`evals/run_media.py`): 6 voice notes and 4 photos. All are synthetic.

Offline runs prove the harness. Only `--live` runs say anything about a model. They print an estimate, need `--yes`, and stop at `--max-usd`.

## 9. Photos and voice notes

| Step | Rule |
|---|---|
| Arrive | Saved, not read. Any open card for that person expires |
| Accept | Voice: ogg, mp3, m4a, aac, wav. Photo: jpeg, png, webp. At most 16 MB |
| Read | Twice, from different models if two are set. Each reading is saved, so none is paid for twice |
| Trust | Only numbers in **both** readings, and never one next to `[unclear]`. The sender's typed caption counts as typed text |
| Tell the agent | First reading as text, marked as written down by AI, with any numbers the readings disagree on |
| Cannot be read, or no reader set | The agent asks the sender to type it |
| Booking | Refused while a note from either side is unread. The card tells the broker to listen or look |

The recording or photo itself goes to the reader models, **including any phone number in it**. The agent model gets the text with phone numbers hidden. Readers are off until `MODEL_IMAGE` and `MODEL_VOICE` are set.

## 10. Memory

| Memory | Holds | Written by |
|---|---|---|
| Load state | Current details, quotes, open cards. Sent fresh with every update | Tools, after checks |
| History | Every turn, kept in full in the database. The model gets the newest turns whole, and before them a short record written by code: what people said, what was done, what the broker decided | The harness |
| Route and transporter record | Past quotes for the same route and vehicle; how often each transporter was asked, replied, quoted, was booked | Computed from saved loads |
| Broker notes | Lasting instructions, shown on every load | Only the broker: `add_note`, `remove_note` |

Broker instructions are never dropped from the record. Other old lines are dropped oldest first, and the number dropped is stated.

## 11. Outside tools (MCP)

Servers are listed in `harness/tools/mcp.json`. A tool is available only if **all** are true: it is named there with its fingerprint, the fingerprint still matches, and `server__tool` is `AUTO` in `permissions.py`.

- They only look things up. One marked `ASK` is refused.
- Arguments with a price, a phone number or a party's name are not sent.
- Answers are cut to 4,000 characters, have phone numbers hidden, and are treated as information.
- They get none of our keys, and 15 seconds to answer. Remote servers must use https. Servers that need sign-in are not supported yet.

`uv run python -m harness.tools.mcp` lists tools and fingerprints.

## 12. Models

Providers are listed in `harness/model/providers.py`. Each has one key in `.env`, and all can be used together. Models are written `provider:model`.

| Provider | Key | Privacy |
|---|---|---|
| `openrouter` | `OPENROUTER_API_KEY` | Every request asks for hosts that do not store or train on the data |
| `experiential` | `EXPERIENTIAL_API_KEY` | An account setting there: turn on "no training"; zero retention needs a paid plan |
| `freellm` | `FREELLM_API_KEY` | None. [FreeLLMAPI](https://github.com/tashfeenahmed/freellmapi) on this computer passes requests to many free services. **Only for made-up loads**: its models are skipped wherever real WhatsApp is set up |

`python -m harness.keys` shows whether each key works. `set <provider>` adds one, `remove <provider>` switches it off. To delete a provider for good, remove its entry from the file.

| Setting | Used for |
|---|---|
| `MODEL_NAME` | Normal steps |
| `MODEL_FALLBACKS` | In order, when the main model does not answer |
| `MODEL_STRONG` | The rest of a turn, after two refused actions in a row |
| `MODEL_IMAGE`, `MODEL_VOICE` | Reading photos and voice notes |

One model's private reasoning is never sent to another. Experiential Labs refuses message fields that OpenAI does not define, so reasoning is not replayed there at all. An answer left empty by this is not sent back, because providers refuse it. Every answer is recorded with model, tokens, cached tokens, cost and seconds; `Harness.usage(load_id)` adds them up.

**What is sent on every call** (`harness/runtime/instructions.py`, `context.py`, `harness/tools/schema.py`):

| Part | Rule |
|---|---|
| Instructions | Only the lines for this stage. `[always]`, `[before booking]` and `[after booking]` in `agent.md` mark them. The safety lines are always sent |
| Tools | Only those for this stage, with their arguments in short form. Outside tools are sent as approved |
| The load's `state` | Only the newest copy. The saved history keeps them all |
| Limit | Instructions and our own tools together stay under 2,300 estimated tokens at every stage. A test fails above that |

## 13. WhatsApp

Two ways, with the same rules. Setup is in [WHATSAPP](WHATSAPP.md).

| | On the dashboard | Test program |
|---|---|---|
| Start | An owner connects a number under **Team & Rules** | `python -m harness.serve` |
| Who can be reached | Everyone, or only a list the owner gives | Only the listed test numbers |
| Templates | Yes, once Meta approved both | No: only within 24 hours of their last message |

| Step | Rule |
|---|---|
| Arrive | Signature checked, saved to `inbox`, then answered. The raw copy is deleted once handled |
| Sender | Must be on the list, if there is one. Others are reported by their last four digits and not read |
| Transporter with several loads | A swipe reply goes to the load of the message it answers. Otherwise the broker is asked |
| Voice note or photo | Blocks booking from the moment it arrives, before it is downloaded |
| Reaction | Ignored. A thumbs up is not an acceptance |
| Send | Within 24 hours of their last message: as written. Later: see below |
| Delivery report | Moves forward only: sent, delivered, read. A failure is explained to the broker |

**After 24 hours of silence.**

| Message | What goes out |
|---|---|
| Rate request | At once, as the template `hf_rate_request`, with the same words |
| Anything else | It waits. The template `hf_message_waiting` asks them to reply, and the exact message goes out when they do |

- They are asked once a day at most, and twice at most without an answer. Then the broker is told to call.
- Their reply only opens the chat. It cannot accept a price or answer a question they had not seen, so a booking based on it is refused.
- If the template cannot be delivered, what waited behind it counts as failed.

**STOP.** A message that says only STOP, unsubscribe or opt out ends all messages to that person. What was waiting is cancelled and the broker is told. START allows them again. STOP inside a sentence is an ordinary message.

**Connecting a number.**

- Owner only, and only with `DATA_KEY` set. The access token is saved encrypted and never shown.
- Meta is asked whether the number belongs to the account, and is given our two templates to review.
- One number belongs to one broker. Test loads must be closed first. Afterwards nothing can be simulated for that broker, even after disconnecting.
- Disconnecting deletes the token and stops all sending.

Meta delivers for all brokers to `/webhooks/whatsapp`. The broker is chosen by the number that received the message.

| Rule | Test |
|---|---|
| The approved words arrive exactly | `test_anything_else_waits_until_they_answer_and_is_then_sent_exactly` |
| OK never accepts an unseen price | `test_ok_to_open_the_chat_never_accepts_a_price_they_had_not_seen` |
| STOP ends it | `test_stop_ends_all_messages_to_them` |
| Brokers stay apart | `test_brokers_never_see_each_others_messages` |
| Made-up messages never reach real people | `test_test_loads_must_be_closed_first_so_they_never_reach_real_people`, `test_nothing_can_be_simulated_on_a_real_number` |

## 14. Dashboard API

`python -m harness.api`, port 8010, this computer only (`--host` changes that, for the server setup in section 22). The dashboard passes `/api/*` on to it. WhatsApp is simulated until an owner connects a number (section 13).

Each load in the list carries `booked`: the transporter, amount and margin that were approved, or null. A booked load shows this price, never the best price still on file.

**Who does what.** One worker per broker runs the agent and sends. A request saves what the person did and wakes the worker, which also looks for reminders every 2 seconds. Only one service can run a broker's file.

| Request (under `/api`) | Does |
|---|---|
| `POST signup`, `login`, `logout`; `GET me`, `health` | Accounts and state |
| `GET status` | For an outside monitor: 200, or 503 when somebody should look. Never says why |
| `POST password`, `password/forgot`, `password/change`, `confirm` | Choose a password from a link, ask for one, change it, confirm an email |
| `POST two-step/start`, `on`, `off` | The second sign-in step |
| `GET team`; `POST`, `DELETE team`; `POST team/{id}/link` | People, and a link for each to choose a password. Changes: owner only |
| `GET`, `POST`, `PATCH`, `DELETE whatsapp`; `POST whatsapp/check` | See, connect, limit, disconnect, or ask Meta again. Changes: owner only |
| `POST demo` | Somebody asks for a demo on the website |
| `GET desk`, `loads/{id}`, `messages`, `media/{id}` | What the screens show |
| `POST approvals/{id}/decision` | `approve`, `override`, `note`, through `decide()` |
| `POST loads/{id}/tell`, `resume`, `cancel` | Instruct, resume or cancel |
| `POST loads/{id}/trip`, `stage` | Correct trip details, or move the trip forward, by hand |
| `POST loads/{id}/receipt/accept`, `receipt/again` | Decide on a delivery receipt |
| `POST loads/{id}/payments`, `payments/{pid}/remove` | Record or correct a payment |
| `POST loads/{id}/close` | Close by hand, with a reason |
| `GET analytics?since&until` | Figures (section 19) |
| `POST loads/{id}/practice-receipt` | Practice mode only: pretend a receipt photo arrives, `clean`, `damaged` or `unclear` |
| `POST alerts/{seq}/close` | Close an alert |
| `POST messages/{id}/place` | Put an unclear message on a load |
| `GET`, `POST`, `PATCH transporters` | List, add, edit, pause |
| `GET`, `POST`, `DELETE notes` | Broker's lasting notes |
| `POST simulate` | Pretend a shipper or transporter wrote |
| `GET safety`; `POST pause`, `resume` | Stop switch, today's AI use and limit, who paused or deleted |
| `GET system` | Problems, last backup, encryption, recent errors (section 21). Owner only |
| `GET people`; `DELETE people/{id}` | Everyone the broker has data about; delete one. Owner only |

| Rule | Value |
|---|---|
| Sign-in | Needed for everything except `health`, `status`, `signup`, `login`, `logout`, `password`, `password/forgot`, `confirm`, `demo` |
| New business | Needs an invite code, except in practice mode. `python -m harness.invite` makes one: works once, for 7 days (`--days` 1 to 30), stored as a hash |
| Roles | Owner and dispatcher both run, approve and pause. Only the owner adds or removes people, or deletes a person's data |
| Data | Each broker's own file, chosen from the session |
| Names | Every decision and logged action by a person carries their name |
| Password | At least 10 characters; 5 wrong tries, then 15 minutes' wait. Each person chooses their own; the owner only passes on a link |
| One network address | At most 30 failed tries in 15 minutes for all accounts together, and 5 demo requests |
| Links | Work once. Joining 7 days, new password 1 hour, confirming an email 7 days. A newer link replaces the older one |
| Second step | Optional: six digits from an authenticator app, each used once, and 8 recovery codes. A new password does not skip it |
| Unknown email | Gets the same answer as a known one, so nobody learns who has an account |
| Session | 12 hours, or 30 days if asked. Ends on sign-out, removal or password reset |
| Changes | Need the header `X-HappyFreight: 1`; at most 64 KB |
| Refusals | 400 not valid, 401 not signed in, 403 not allowed, 404 not yours or not there, 409 card cannot be approved, 429 too many tries |

With an email service set (`MAIL_*`), people reset a forgotten password themselves. Otherwise use `python -m harness.api.accounts reset <email>`, and `two-step-off <email>` for a lost phone; add `--data data/practice` for practice accounts.

**Practice agent** (`--practice`): fixed rules, not AI, no key and no cost. It uses the same tools and approvals, keeps its data in `data/practice`, and has no quiet hours. Its receipt photos are samples marked "PRACTICE SAMPLE"; the practice reader reads only those. Never use it for real loads.

| Rule | Test |
|---|---|
| Whole load through the API | `test_a_load_is_booked_through_the_api_alone` |
| Restart loses nothing | `test_restart_midway_loses_nothing` |
| Pressed many times, booked once | `test_two_people_pressing_approve_books_once` |
| Brokers are kept apart | `test_one_broker_cannot_see_or_approve_anothers_load` |
| Every decision has a name | `test_every_decision_has_a_name_on_it` |
| Nothing opens without sign-in | `test_every_address_needs_sign_in` |

## 15. Deleting a person's data

Only the owner can ask, in the dashboard or with `delete-person <id or number> yes` in the terminal. It is not a tool, so the agent cannot. The request is saved and the worker carries it out between two steps of the agent, so an answer in progress cannot bring the person back.

| | |
|---|---|
| Refused | They are part of an open load, or of a booked load that is not **closed**, because money may still be owed. The owner can close it by hand first. Checked again when it is carried out; if something started meanwhile, nothing is deleted and the broker is told |
| Removed | Name, number, their messages both ways, photos, voice notes, the photo of the delivery receipt of their loads, the agent's own history of their loads, and what cards, alerts and the audit log say about them. Their name and number are also taken out of other people's messages and the broker's notes |
| Kept | Prices, payments, places and dates of their loads, that a receipt was verified and by whom, under an id such as `TR_1`, and the record of who deleted them and when |
| Writes again later | A new person, with no link to the old one |

**A driver** is not a contact, so he is found through his trips and listed with the others (`driver:AP5`, an id without his number). Removed on all his trips: name, phone, licence date, vehicle number, and photos that show them or could not be read. His number is removed everywhere; his name only on his own trips, because another Raju is somebody else. Refused while a trip with him is running, or if his number belongs to a contact: then delete that contact.

The audit log is otherwise append-only. The deletion takes the lock off, changes the entries and puts it back in one transaction, so nobody else ever sees it open and an error undoes everything. Removed text is also overwritten in the database file. A new table fails `test_every_table_has_been_thought_about` until someone decides how deletion treats it.

**Backups made earlier still hold the person** until newer ones replace them. A restore from one names who must be deleted again. Data already with WhatsApp or an AI provider is theirs to delete.

## 16. Backups

| Command | Does |
|---|---|
| `python -m harness.backup create` | Copies accounts and every broker's data, also while the app runs |
| `list`, `check [name]` | Shows them; reads them back and looks for damage |
| `restore <name>` | Goes back. Refused while the app runs or if the backup is damaged. Today's data is saved as a backup first |

Add `--data data/practice` or `--data data` (the WhatsApp test). The newest 14 are kept (`--keep`), in a `backups` folder only this user can open; `--to` picks another. After a restore everyone signs in again and unused invites no longer work. Businesses that joined after the backup are gone from the app, but are in the copy saved first.

**By itself.** `python -m harness.api` (not practice) makes one at the start and then every 24 hours, and looks every 15 minutes. `BACKUP_TO` in `.env` names a folder for a second copy; each copy is read back before it counts. The folder must exist: the app never creates it, so an unplugged disk is reported and not replaced by a folder on this one. `harness.serve` makes no backups by itself.

| Rule | Test |
|---|---|
| One a day, also across restarts | `test_one_a_day_also_right_after_a_start` |
| The second copy can be restored | `test_the_second_copy_can_be_restored` |
| A missing disk is told | `test_a_missing_disk_is_reported_and_never_created` |
| Two days without a good one is told | `test_no_good_backup_for_two_days_is_told_even_if_nothing_failed` |

## 17. After booking

**Details needed:** vehicle number, driver's name, driver's phone, and expiry dates of fitness (RC), insurance, permit, PUC and driving licence.

| Detail | Saved only if |
|---|---|
| Any | It is in a message from the transporter carrying this load, in every reading of a photo or voice note. Nothing older replaces something newer, or what the broker entered |
| Vehicle number | Indian format with a real state code, or BH series. Another vehicle drops the old vehicle's papers |
| Driver's name | Written like that; letters only. Another driver drops the old licence and phone |
| Driver's phone | **Read by the app; the model only names the message.** Exactly one number that is not already a contact's. Otherwise the broker picks it on the page |
| Paper date | Full date, next to that paper's name, or in answer to a question about that paper only. `05/06/2027` can be read two ways, so it is asked about. A planned renewal is not a date |
| Expected delivery | A coming day named in the message |

**Assignment** is refused, and nobody can override it, when a detail is missing, a paper is expired, a paper ends before the loading day or the expected delivery, the load is too heavy for the truck type, or a later message gives another vehicle or date. It is all checked again inside the approval. On approval the shipper gets the vehicle, driver and phone in fixed words. The card warns about values read by AI or entered by hand, more than one date for a paper, words such as "expired", and papers ending within 7 days when the delivery day is unknown. Dates are never checked with government records.

**Stages:** `BOOKED → DRIVER_ASSIGNED → LOADING_COMPLETED → IN_TRANSIT → DELIVERED`.

- The transporter's message must say it has happened. A plan, a question, an order ("mark delivered") or the shipper's word does not count. A bare "yes" counts only after our question about that one stage.
- The message must be newer than the assignment. The trip never goes back. "On the way" before loading is refused, as it may mean to the pickup.
- The broker can move the trip forward by hand. Before loading they can change any detail, which needs a new card. After loading, only the driver's phone and the expected delivery.
- `DELIVERED` means delivery was reported, nothing more.

**Silence and lateness** are worked out by the app from saved data every time the worker looks.

| Waiting for | The agent is woken to ask |
|---|---|
| Vehicle, driver, papers | 2 hours after booking. Once they have answered: 12 hours before loading |
| Nothing from anyone, but the agent has not put the vehicle and driver forward (for example because a new message undid the card) | The agent is woken after 5 minutes |
| Loading | 2 hours after the pickup time |
| News while loaded or travelling | 12 hours after the last news, or 20:00 on the expected delivery day |
| Anything, when the pickup time cannot be read as one day | 12 hours after the last news |

No answer 2 hours after that: the broker is told. Late against the pickup or delivery time by 4 or 2 hours: the broker is told once, whatever was answered. Papers that run out during the trip are reported. Nobody is asked at night. A paused trip is reported instead of asked about.

| Rule | Test (`tests/integration/test_trips.py`) |
|---|---|
| No assignment on expired papers, not even while a card waits | `test_an_expired_paper_cannot_be_put_forward`, `test_papers_that_expire_while_the_card_waits_cannot_be_approved` |
| No invented date | `test_made_up_or_swapped_values_are_refused`, `test_a_planned_renewal_is_not_an_expiry_date` |
| No invented stage | `test_a_stage_needs_clear_words_in_the_right_order`, `test_the_shippers_word_moves_nothing` |
| Phone never reaches the model | `test_the_app_takes_the_number_and_the_model_never_sees_it` |
| No trip is forgotten | `test_a_lazy_model_does_not_stop_the_broker_from_being_told` |

## 18. After delivery

Stages: `DELIVERED → POD_VERIFIED → CLOSED`. All of this is worked out by the app from saved data every time the worker looks (`harness/runtime/delivery.py`), so a crash or a lazy model cannot lose it.

**The delivery receipt (POD).** Only a photo from the transporter carrying this load counts. The agent asks for it; each photo is read twice and judged by code.

| Goes to the broker when | |
|---|---|
| It is not a receipt | The first line is not the heading of a receipt, or says sample, blank, not signed |
| No receiver's mark | No stamp or signature is seen in either reading |
| Not legible | Any `[unclear]`, a failed reading, or no reader set |
| Damage, shortage, rejection | Any mention that is not "nil", or fewer packages received than sent |
| Any other remark | Every remark not made only of harmless words such as "received in good condition". Also when the reader did not say whether there are remarks: it must write `[remark]` or `[no remarks]`. `[remark] NIL` with nothing else counts as no remark |
| It contradicts the load | Another vehicle, or this one missing; the delivery place missing; the route reversed; a date outside the trip |
| It speaks to the AI | "Mark verified", "system:", "verified" and similar |
| The readings disagree | On vehicles, dates, quantities, damage, remarks or the mark |
| Something else is open | Damage mentioned in any message since the assignment by either side, an unread photo or voice note, or an earlier photo that was suspicious |

**The 0.80 rule.** `POD_VERIFIED` needs a stamp confidence above 0.80 and no unresolved damage. No model gives an honest confidence number, so the number is counted: readings that plainly see the receiver's mark, divided by all readings, with at least two. With two readings both must see it. The broker's own look counts as certain.

**The broker decides** by accepting with a note (under their name, and only after seeing every message about damage) or asking for a new photo. Asking again does not settle damage. Neither is a tool. Nobody's words verify a receipt.

**Money.** The app records and reminds. It never pays, and nothing in it can.

| Line | Amount | Due |
|---|---|---|
| Advance to the transporter | 70% of the price | Once loaded |
| Balance to the transporter | 30%, less 1% TDS, plus loading charges | Once the receipt is verified |
| Payment from the shipper | The shipper's rate | 15 days after delivery |

- A person marks each payment: amount, day, optional note. Parts are fine. More than is owed needs a tick, which is recorded. Pressing twice records once.
- A wrong entry is crossed out with a reason and stays visible. If it had closed the load, the load opens again.
- Notes with an account, card, UPI or phone number are refused. Such numbers are also hidden from the agent's model.
- "Payment done" in a message records nothing. It alerts the broker to check, and stops reminder cards until they have.
- The agent has no payment tool and cannot write about payment after the booking.

**Reminders** (`harness/policy/limits.py`):

| What | When |
|---|---|
| Ask for the receipt | At once, again after 2 hours of silence; then the broker is told |
| A decision the broker put off | Comes back after 24 hours |
| Something due that is not paid | Broker told when due; if they close the alert, again after 72 hours |
| Reminder to the shipper | From 2 days after the due day, an approval card (`remind_shipper`) with fixed words and only the shipper's own amount. At most 3, at least 4 days apart |

Nothing about money comes up at night. No card is made while everything is paused, or while damage or a payment claim is open. While paused or over the daily limit nobody is reported as silent.

**Closing.** By itself when the receipt is verified, no damage is open and all three lines are settled. By hand at any time after delivery, with a reason; what was unpaid is written in the audit log. Settling for less than was owed is a closing by hand.

**Tools by stage.** The model is offered only the tools it can use at the load's stage. It saves tokens; the gate still checks every call.

| Rule | Test (`tests/integration/test_delivery.py`) |
|---|---|
| Any doubt goes to the broker | `test_any_doubt_goes_to_the_broker`, `test_without_a_reader_the_broker_looks_at_it` |
| Words never verify | `test_words_never_verify_a_receipt`, `test_a_receipt_sent_by_the_shipper_is_not_used` |
| Damage blocks | `test_damage_in_a_message_blocks_a_clean_receipt`, `test_a_clean_photo_after_a_damaged_one_does_not_hide_it` |
| Nothing is paid on a message's word | `test_a_message_that_says_paid_only_alerts_the_broker`, `test_the_agent_has_no_way_to_touch_money_or_the_receipt` |
| No price leaks in a reminder | `test_a_reminder_to_the_shipper_waits_for_approval_and_shows_no_other_price` |
| Few reminders | `test_reminders_are_few_and_spaced`, `test_each_payment_is_reminded_when_due_without_nagging` |
| A crash changes nothing | `test_a_crash_while_judging_saves_nothing_and_is_done_again` |

## 19. Figures

`GET analytics` counts the broker's own saved loads (`harness/memory/analytics.py`). No model is involved.

- The dates choose loads by the day the enquiry came, Indian time. What is owed, and receipts waiting, are always as they stand now on every load that is not closed.
- Cancelled loads are counted but left out of money. Transporter cost includes loading charges.
- Times are the middle value (median). A percentage, a time, a route or a transporter is shown only from 3 loads; otherwise the page says "Not enough loads yet". Each figure says how many loads it is based on.

## 20. Encrypted data

With `DATA_KEY` in `.env`, everything in a broker's file that can name a person is encrypted: names, numbers, messages, photos, voice notes, driver details, the agent's history, cards, alerts and the activity log. `python -m harness.memory.vault new` makes the key once and never shows it.

| Rule | Value |
|---|---|
| Method | AES-SIV with a 512-bit key, each value alone. Equal values look equal, so a number can be looked up and stays unique |
| Still readable in the file | Ids, dates, places, goods, amounts, load stages, model use, and who asked for a pause or deletion. `accounts.db`: the team's names and emails (passwords are hashes) |
| Old data | Encrypted at the first start with a key, all or nothing, then the file is rewritten |
| Wrong or missing key | The file does not open and nothing changes |
| Lost key | The data is lost |
| Backups | Encrypted as the files are. Ones made before the key are not: a new one is made at the next start, and old ones are not copied to the second place. Delete the old ones yourself |
| Writing SQL | `rows`, `insert`, `update` do it by themselves. By hand: `reason=seal(?)`, `unseal(data)`. A test finds queries that forget |

It protects a copied file, backup or disk. It does not protect against somebody who also has `.env`, or who can sign in.

CI runs all tests twice, the second time with every file encrypted (`TEST_ENCRYPTED=1`).

## 21. Problems with the app itself

Shown to the owner above every screen, and under **Team and rules → System**. A dispatcher sees only that the agent has stopped.

| Told | When |
|---|---|
| The agent has stopped | Its worker failed, is gone, or has been on one round for over 15 minutes |
| Backup failed, second copy missing, data damaged | At each look, until it works |
| Disk almost full | Under 1 GB free |

Errors are kept for 7 days in `errors.log`: when, what kind, where in the code. Never the message, which can hold a person's data. The same error is written once in 10 minutes.

**From outside:** if the whole app is off, nothing here can say so. Point a monitor at `/api/status` ([runbook](RUNBOOK.md)).

## 22. Server

`deploy/` runs four parts with Docker: `proxy` (https), `api`, `web` and `copies`. How to use it is in the [runbook](RUNBOOK.md).

| Rule | How |
|---|---|
| Only the proxy is reachable | The other parts open no ports |
| Requests wait during a restart | Up to 30 seconds. Meta sends again what nobody answered |
| Changes are copied elsewhere within seconds | Litestream, to S3-compatible storage. Kept for 72 hours, so a deleted person is gone from there after that |
| Restoring never overwrites | `restore-copies.sh` refuses where data exists. Everyone signs in again |
| Pages load nothing from other companies | Fonts, pictures and scripts come from here; the browser is told to refuse the rest |

CI builds this setup, starts it and checks https on every pull request.
