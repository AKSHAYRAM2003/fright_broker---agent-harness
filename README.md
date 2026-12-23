# HappyFreight

An AI agent that runs a small Indian freight broker's loads over WhatsApp. It asks, chases and compares by itself; the broker approves anything involving money.

**Status:** the agent core works on simulated WhatsApp with a scripted model. The dashboard is still a separate demo.

## Try it

Needs [uv](https://docs.astral.sh/uv/) and Node.

```bash
uv sync
uv run python -m harness.cli            # a full load, no key needed
uv run python -m harness.cli --reject   # the broker says no
```

With a real model, copy `.env.example` to `.env`, fill it in, then play every role yourself. This uses paid tokens:

```bash
uv run python -m harness.cli --live
```

Dashboard demo, at http://localhost:3005/dashboard:

```bash
npm --prefix apps/web ci
npm --prefix apps/web run dev -- -p 3005
```

## Check it

```bash
uv run pytest
uv run python evals/run_scenarios.py
uv run python evals/run_language.py     # old rules-only parser; 2 known failures
```

## Read

- [User flow](docs/USER_FLOW.md)
- [Product requirements](docs/PRD.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Specs](docs/SPECS.md)
- [Rules for coding agents](AGENTS.md)
