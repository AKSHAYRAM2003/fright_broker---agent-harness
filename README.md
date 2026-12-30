# HappyFreight

An AI agent that runs a small Indian freight broker's loads over WhatsApp. It asks, chases and compares by itself; the broker approves anything involving money.

**Status:** the agent, the dashboard, real WhatsApp and the server setup are built and tested here. A low-cost AI model passed 31 of 31 test loads once, without voice. Not yet used with a real WhatsApp number, a rented server or a real broker: see [what is waiting](docs/WAITING_FOR_MONEY.md).

## Try it

Needs [uv](https://docs.astral.sh/uv/) and Node.

```bash
uv sync
uv run python -m harness.cli            # a full load, no key needed
uv run python -m harness.cli --reject   # the broker says no
```

With a real model, copy `.env.example` to `.env`, add a key, then play every role yourself. This uses paid tokens:

```bash
uv run python -m harness.keys set openrouter --copied    # copy the key first; or experiential; `remove` switches one off
```

```bash
uv run python -m harness.cli --live
```

### Dashboard

Start the agent service, then the website in a second terminal:

```bash
uv run python -m harness.api --practice
```

```bash
npm --prefix apps/web ci
```

```bash
npm --prefix apps/web run dev -- -p 3005
```

Open http://localhost:3005/signup, create an account, add a transporter, then use **Send a test message** to play the shipper and the transporter. The practice agent follows fixed rules and is not AI. With a key in `.env`, leave out `--practice` to use the real model; that uses paid tokens, and a new business then needs an invite code from `uv run python -m harness.invite`. WhatsApp is simulated until you [connect a number](docs/WHATSAPP.md). To put it on a server, see the [runbook](docs/RUNBOOK.md).

Forgotten password (add `--data data/practice` for a practice account):

```bash
uv run python -m harness.api.accounts reset you@example.com
```

### Look after the data

```bash
uv run python -m harness.backup create    # also: list, check, restore <name>
```

With a real model the app also makes one copy a day by itself, and a second one in `BACKUP_TO` if you set it. Add `--data data/practice` for practice data. See [Specs](docs/SPECS.md), sections 15 and 16, also for deleting one person's data.

## Check it

```bash
uv run pytest
uv run python evals/run_scenarios.py
uv run python evals/run_language.py
uv run python evals/run_media.py
HARNESS_API=http://127.0.0.1:8110 npm --prefix apps/web run build && npm --prefix apps/web test    # in a real browser, needs Chrome
```

These run offline and are free. Add `--live` to test the models in `.env`: it shows the estimated cost first and runs only with `--yes`.

## Read

- [User flow](docs/USER_FLOW.md)
- [Product requirements](docs/PRD.md)
- [Implementation phases](docs/PHASES.md)
- [Real WhatsApp, for testing](docs/WHATSAPP.md)
- [What each phase built](docs/phases/)
- [Architecture](docs/ARCHITECTURE.md)
- [Specs](docs/SPECS.md)
- [Rules for coding agents](AGENTS.md)
