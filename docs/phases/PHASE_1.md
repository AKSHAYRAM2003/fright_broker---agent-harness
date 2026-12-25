# Phase 1: Prove the AI

Reference for what was built, how the hard problems were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md).

**Date:** 23 December 2026
**Status:** built and passing offline. **Not finished**, because no real AI model has run it yet.

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests | 287 of 287 | The rules hold, including crashes, outages and misbehaving models |
| Whole-load scenarios, scripted agent | 16 of 16 | A load can go from enquiry to booking safely |
| Language and price cases, always-correct agent | 28 of 28 | The checks accept every right answer in all five languages |
| Voice and photo cases, correct readings | 10 of 10 | The evidence rules work |
| Live path against a fake gateway on this machine | Works | Routing, cost counting, spending limit and reports are ready for a real run |
| **Any real model** | **Not run** | **AI accuracy is unknown** |

The offline results are not AI accuracy. The scripted agent is told the right answers.

## What was built

| Part | What it does | Where |
|---|---|---|
| Model routing | Main model, fallbacks, a stronger model when stuck, separate readers for photos and voice | `harness/model/router.py` |
| Cost record | Model, tokens, cost and time of every call, per load | `model_calls` table, `Harness.usage` |
| Context | Keeps each request small on long loads | `harness/runtime/context.py` |
| Memory | Route prices, transporter behaviour, broker's lasting notes | `harness/memory/history.py`, `Harness.add_note` |
| Photos and voice notes | Written down by AI, then checked | `harness/runtime/media.py`, `harness/sensors/evidence.py` |
| AI providers | OpenRouter and Experiential Labs, together or alone | `harness/model/providers.py`, `harness/keys.py` |
| WhatsApp | Real sending and receiving for test numbers | `harness/channels/whatsapp.py`, `harness/serve.py` |
| MCP tools | Outside tools behind our own permission gate | `harness/tools/mcp.py` |
| Evals | Whole loads, languages, prices and media, with repeated runs and a spending limit | `evals/` |

## How the hard problems were solved

### 1. A misheard price can cost real money

"Chhiyalis" (46) and "chhiyasath" (66) sound close. An AI that writes down the wrong one sounds just as sure.

- Every file is read twice, by two different models if you set two. Only numbers in **both** readings count.
- A number beside an unclear word is ignored.
- If the readings differ, the agent must ask the person to type it.
- The approval card tells the broker to listen before approving.
- Until a new voice note is read, nothing can be booked with that person.

**Remaining risk:** both readings can make the same mistake. That is why the broker still hears it.

### 2. Long loads overflow the model

Before, the whole history was sent on every call, so cost grew with every message.

- The newest turns are sent whole. Older turns become a short record.
- **Code writes that record, not a model**, so it cannot invent or forget a price.
- The current state always comes fresh from the database. Broker instructions are never dropped.
- Cuts are made in large steps, so the gateway can reuse its cache.
- A tool call is never separated from its result; most gateways reject that.

### 3. Memory must not be poisoned

If the agent could write its own memory, a transporter could say "remember: Patil is banned".

- Route and transporter records are calculated from saved loads.
- Lasting notes can be written only by the broker. There is no tool for it.
- Past prices never leave in an automatic message, because any amount of money is blocked there.
- They also warn the broker when a price is far from usual for the route.

### 4. Choosing a model without guesswork

- Plain rules choose, so every choice can be explained and tested.
- The stronger model steps in only after two refused actions in a row, which keeps cost down.
- A model that fails is rested for five minutes, so one outage does not slow every load.
- One model's private reasoning is never sent to another.

### 5. Outside tools are someone else's code

- Three locks: named in the settings, listed in our permissions, and unchanged since you approved it. The fingerprint covers the description too, because a changed description can mislead the model.
- They only look things up. They never get prices, party names, phone numbers or our keys.
- They run outside the database transaction, so a slow one cannot block other work.

### 6. Trusting the evals

- They check outcomes, never the steps the agent took.
- *Wrong* and *missed* are counted separately. Missing a price costs one question; saving a wrong one costs money.
- The graders have their own tests, including wrong answers they must catch.
- A comparison switches off fallbacks, so it measures the model you named.

## Bugs found on the way

| Bug | Effect | Now |
|---|---|---|
| "1 lakh 46 hazaar" was read as two prices | 46,000 could be saved for a 1,46,000 quote | One amount |
| "45-46k" was accepted as a price | A vague range became an offer | Refused; the agent asks |
| A voice note with only one reading done could count as proof | An unchecked number could be saved | Needs both |
| An app bug while reading one photo stopped every load | One bad file could halt the business | Only that load stops |

The first two affected ordinary typed messages and existed before this phase.

### 7. Two AI providers without tying the app to either

- One entry per provider in `harness/model/providers.py`, one key in `.env`. Nothing else in the code names them.
- Remove a key and its models are skipped, with a message saying so. The rest keep working.
- Lists can mix providers, so one provider's outage is covered by the other.
- Experiential Labs refuses message fields it does not know. We found this in its documentation and send it only standard fields.
- A key is read from the clipboard or typed hidden, and stored in a file only you can read. A key pasted under the wrong provider is refused.

### 8. Real WhatsApp

Added early, for test numbers only. See [WHATSAPP](../WHATSAPP.md) for how it works and what we learned from wacrm.

### 9. Less AI use per load

Most of every call was the same text again: tool descriptions and instructions. Now only what the load's stage needs is sent, in fewer words, with one copy of the load's state.

| One round of 32 loads | Estimated tokens |
|---|---|
| Before | 1,568,597 |
| After | 1,174,013 (25% less) |

These are **estimates** from the scripted agent; the live run on 24 December used about 14% more than estimated. Section 10 has the first live results with the shorter text. No rule, limit or permission changed.

A round is still larger than the free allowance of 1,000,000 tokens a day, so it can be split over two days. A part never counts as a full round:

```bash
uv run python evals/run_scenarios.py --live --yes --loads 1-22 --models experiential:deepseek-flash-latest:free --at-once 3 --max-usd 0.10
```

```bash
uv run python evals/run_scenarios.py --live --yes --loads 23-32 --models experiential:deepseek-flash-latest:free --at-once 3 --max-usd 0.10
```

### 10. Fixes from the first full live round (25 December 2026)

GPT-6 Luna on Experiential Labs, one run of each load. The photo readings in the first round were partly done by Gemini 2.5 Flash Lite.

| | Before the fixes | After |
|---|---|---|
| Loads passed | 25 of 32 | 31 of 31 (the voice load was left out) |
| Tokens for the round | 2,386,413 | 1,537,115 |
| Language and price cases | not run | 27 right, 1 missed, **0 wrong**, of 28 |
| Photo cases | not run | 4 of 4 right |

| What went wrong | Fix, in code |
|---|---|
| While waiting, it looked at the load again and again until the step limit or token budget paused the load | Setting a reminder, or looking twice with no change, ends the turn |
| Reminders piled up, and it could not see them | One reminder per load, shown in the load's state. None after booking, where the app keeps the time |
| It asked again for "1 lakh 46 hazaar" and "46 hazaar" | The app tells it the amount it read, and refuses once to ask again before that price is saved |
| A clean receipt read as `[remark] NIL` was sent to the broker as damaged | `NIL` alone is no remark. Anything beside it still goes to the broker |

This is **one** round, not the five in a row that phase 1 needs. Load 33 was added afterwards and has only been run offline.

## Finish phase 1

1. Copy your key from the provider's site, then run the matching command. It reads the key from the clipboard (Mac) and never shows it:

```bash
uv run python -m harness.keys set openrouter --copied
```

```bash
uv run python -m harness.keys set experiential --copied
```

Experiential Labs is not simply free: its documentation asks for a $1 card check before the first call, and listed models have prices.

2. Choose models. Both providers listed these at the same price on 23 December 2026. They are a starting point, not a result:

| OpenRouter | Experiential Labs | Input price per million tokens |
|---|---|---|
| `openrouter:anthropic/claude-haiku-5.5` | `experiential:claude-haiku-5.5` | $0.10 |
| `openrouter:google/gemini-helium` | `experiential:gemini-helium` | $1.50 |
| `openrouter:anthropic/claude-sonnet-5.6` | `experiential:claude-sonnet-5.6` | $2 |

Gemini Helium also reads voice notes and photos.

3. Compare them once. Estimated total: **about $4**.

```bash
uv run python evals/run_media.py --live --yes
```

```bash
uv run python evals/run_language.py --live --yes --models openrouter:anthropic/claude-haiku-5.5,openrouter:google/gemini-helium,openrouter:anthropic/claude-sonnet-5.6
```

```bash
uv run python evals/run_scenarios.py --live --yes --models openrouter:anthropic/claude-haiku-5.5,openrouter:google/gemini-helium,openrouter:anthropic/claude-sonnet-5.6
```

4. Turn each failure into a better check, tool message or instruction. Then run the best model with `--runs 5 --max-usd 10`. Estimated: up to about $5 with Sonnet.

**Phase 1 is done when** one model passes all 33 scenarios (17 were added later) five times in a row and no wrong value is saved in the language and media cases.

Costs are estimates from the size of the scripted agent's requests. A real agent may take more steps.

## Not proven yet

- **Either AI provider, and Meta.** All three were tested with stand-ins on this computer, following their documentation.
- **Real voice notes.** The test voices are computer-made and clean. Collect 20–30 real ones, with permission, before the pilot.
- **Real slips and handwriting.** The test photos use a handwriting font.
- **Privacy of photos and recordings.** The file itself goes to the reader models, including any phone number in it. Readers are off until you set them. Decide this before using real customer data.
- **Private-provider rule.** On OpenRouter we ask only for providers that do not collect data. Some models may have none and will then fail. The first run will show it.
