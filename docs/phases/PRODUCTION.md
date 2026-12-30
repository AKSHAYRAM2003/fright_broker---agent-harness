# Production work: everything that needed no money

Reference for what was built from the [production plan](../PRODUCTION_PLAN.md), how the hard parts were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md), sections 13, 14, 16, 21 and 22.

**Date:** 25 December 2026
**Status:** built and passing on this computer. **Never yet used with the real Meta, a rented server, a real email service or a real customer.**

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests | 1,074 of 1,074. Encrypted: 1,060 passed, 1 skipped | The rules hold, also with every file encrypted |
| Whole loads, scripted agent | 36 of 36, three of them new | The harness is right. Says nothing about the AI model |
| Language and media cases, scripted | 28 of 28 and 10 of 10 | Same |
| Browser tests, new | 14 of 14, computer and phone size | Sign-in, two steps, invite link, a whole booking, rejecting, pausing, the website |
| Server setup in Docker | https, safety headers and all pages work; about 170 MB of memory | It can be deployed |
| Losing the server, on purpose | Data deleted, then restored from the copies in 3.5 seconds with the last change | The copies are real |

The WhatsApp tests use a stand-in for Meta's servers.

## What was built

| Part | What it does | Where |
|---|---|---|
| Real WhatsApp in the main app | Each broker connects their own number on the dashboard. One address receives for all | `harness/api/whatsapp.py`, `harness/channels/account.py` |
| Templates | Reaches people who have not written for 24 hours | `harness/channels/templates.py`, `harness/runtime/window.py` |
| STOP and START | Someone who writes STOP gets nothing more | `harness/runtime/window.py` |
| Sign-in | Invite links, password reset, email confirmation, a second step, limits for each network address | `harness/api/accounts.py`, `twostep.py` |
| Server | Docker setup with https, continuous copies, restore | `deploy/`, [runbook](../RUNBOOK.md) |
| Status address | An outside monitor can see that something is wrong | `GET /api/status` |
| Website | Your design, without another company's text, logos, customers or certificates. "Book a demo" is really saved | `apps/web/src/components/` |
| Browser tests | Run on every pull request, with a test of the server setup | `apps/web/e2e/`, `.github/workflows/tests.yml` |

## How the hard problems were solved

### 1. An approved price must arrive word for word

Meta's templates cannot carry free text. So a rate request goes out whole as a template, but a price or booking **waits**. A short template asks the person to reply, and the exact approved text goes out when they do.

### 2. "OK" must not accept a price nobody has seen

The person's "OK" only opens the chat. Without care, the agent could read it as "yes" to a price sent a second later. The app remembers which reply released a message, and refuses a booking based on it.

### 3. A made-up message must never lead to a real one

Test loads must be closed before a number is connected. After that nothing can be simulated for that broker, even if the number is disconnected.

### 4. The copies kept deleted people's data

The copying program held the database open in a way that stopped the app from wiping a deleted person's last traces. It now restarts twice a day, and copies are kept for 72 hours. A test found the name absent from a restored copy.

### 5. Google's font could freeze our pages

Six browser tests failed once, though our server had answered in about 0.1 seconds: Google's icon font never arrived, and the page waited for it. The 14 icons in use now come from our own server (11 KB). Pages ask nobody else for anything, and a test checks that.

### 6. A stuck agent looks alive

A program can run and do nothing. If one round of work takes over 15 minutes, the agent counts as stopped, and the status address says so.

## Still open

- Money and decisions: [the list](../WAITING_FOR_MONEY.md).
- The real AI has passed 31 of 31 loads **once**, without voice. The goal is five rounds in a row.
- Meta may refuse or change the wording of the templates.
- Messages the broker types on their own phone, on the same number, are not handled yet.
- The new checks have not run on GitHub yet.
- No independent security review has been done.
- Some landing photos came from another site and show other companies' vehicles.
