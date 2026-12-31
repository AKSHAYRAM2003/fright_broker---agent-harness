# Runbook: putting HappyFreight on a server and keeping it well

Everything runs on one small server with Docker. Tried on a Mac on 25 December 2026; not yet on a rented server.

| Part | What it does |
|---|---|
| `proxy` | The only part reachable from the internet. Gets the https certificate by itself. |
| `api` | The agent, the accounts and the data. |
| `web` | The website and dashboard. |
| `copies` | Copies every change to storage in another place within seconds. Optional. |

All four together used about 170 MB of memory with one broker. A server with 2 GB is a comfortable start; pick one in India.

## First start

1. Point the domain's DNS at the server. Open ports 80 and 443 only, plus SSH for yourself.
2. Install Docker, get the code, and make the settings:

   ```bash
   cp deploy/.env.example deploy/.env && chmod 600 deploy/.env
   ```

3. Fill in `deploy/.env`: the domain, AI keys and models, `DATA_KEY`, Meta's app secret and verify token.
   **Keep a copy of `DATA_KEY` away from the server.** Without it nobody can read the data again, not even from backups.
4. Start:

   ```bash
   docker compose -f deploy/compose.yml --env-file deploy/.env up -d --build
   ```

   Add `--profile offsite` before `up` once the `COPIES_` settings are filled in.
5. Make an invite code for the first broker:

   ```bash
   docker compose -f deploy/compose.yml --env-file deploy/.env exec api python -m harness.invite
   ```

A test server is the same thing on another small server with its own `deploy/.env`, `MODE=--practice` and its own domain. Never copy real data to it.

## Watching it

Point a free outside monitor at `https://<domain>/api/status` every few minutes. It answers 200 when all is well and 503 when an agent stopped or hangs, the disk is nearly full, or backups fail. It never says what is wrong; the owner sees that on the dashboard, and you see it with:

```bash
docker compose -f deploy/compose.yml --env-file deploy/.env logs --tail 100 api
```

The parts restart by themselves after a crash or a reboot. The monitor does not watch `copies`, so look at its log once a week.

## New version

Try it on the test server first. Then on the live one get the new code and run the same `up -d --build` command. Requests wait during the restart (up to 30 seconds), and Meta sends a WhatsApp message again when nobody answered.

To go back, check out the previous version and run the command again.

## Getting data back

- **The server is gone.** Set up a new one with the same `DATA_KEY` and `COPIES_` settings, but do not start it. Run `sh deploy/restore-copies.sh`, then the start command it prints. Everybody has to sign in again. It refuses to run where data already exists. If it stops half way, for example because a download fails, the app will not start; run the same command again.
- **Somebody spoiled the data and you want yesterday's.** The daily backups are in the data folder. See `python -m harness.backup --help` inside `api`.

Practise the first one before the first real customer, and again every three months.

## People who cannot get in

Run these inside `api`, as with the invite code above. First make sure it is really them.

| Problem | Command |
|---|---|
| Forgot the password, no email service | `python -m harness.api.accounts reset <email>` |
| Lost the phone and the recovery codes | `python -m harness.api.accounts two-step-off <email>` |
| Who asked for a demo? | `python -m harness.api.accounts demos` |

## When something leaks

- **An AI key or Meta's secret:** make a new one at the provider, put it in `deploy/.env`, run the start command, then switch the old one off.
- **`DATA_KEY`:** the files must be encrypted again with a new key; stop and plan it, do not just change the line.
- **People's data:** write down when you learned of it and get legal advice the same day. Indian law can require telling the people and the authorities.
