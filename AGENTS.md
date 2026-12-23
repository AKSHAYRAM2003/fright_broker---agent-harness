# Working in this repo

- `harness/` is the agent (Python), `apps/web/` the dashboard (Next.js; read `apps/web/AGENTS.md` first), `evals/` and `tests/` prove it.
- Run `uv run pytest` before and after a change. Write the failing test first.

## Rules that must stay true

- The model acts only through `harness/tools/`. Every tool goes through `ToolRegistry.call`.
- New tools are denied until listed in `harness/policy/permissions.py`. Anything that commits money or promises a price is `ASK`.
- Never expose `Harness.decide` to the model.
- Only the worker (`harness/api/worker.py`) runs the agent or sends. API requests save, then wake it.
- Choose the broker's data from the signed-in session, never from the request.
- Enforce a rule in code. A sentence in `harness/prompts/agent.md` is only a hint.
- Save an effect and its result in one `store.tx()`.
- Never send phone numbers to the model.
- `harness/domain/` stays free of AI, tools and storage choices.
- `harness/baseline/` is frozen. Do not build on it.

When behaviour changes, update `docs/SPECS.md` and add a scenario to `evals/scenarios.py`.
