# Phase 3A: Ready for real data (the parts that need no hosting)

Reference for what was built, how the hard problems were solved, and what is still unproven. Exact rules are in [Specs](../SPECS.md), sections 6, 14, 15 and 16.

**Date:** 24 December 2026. Automatic backups, encryption and error alerts added on 25 December
**Status:** built and passing on this computer, with scripted and practice agents and simulated WhatsApp. No real person's data has been through any of it.

## Results

| Check | Result | What it proves |
|---|---|---|
| Automated tests, 25 December | 998 of 998, and again with every broker's file encrypted, except the 14 that need a plain file to start | Encryption changes nothing else |
| By hand, 25 December | Works | Plain data encrypted at a restart with nothing readable left; a missing second disk is shown |
| Automated tests, 24 December | 417 of 417 | The rules hold, including interruptions and two things at once |
| Whole-load scenarios, scripted agent | 19 of 19 | Unchanged by this phase |
| Language and price cases, always-correct agent | 28 of 28 | Unchanged by this phase |
| Voice and photo cases, correct readings | 10 of 10 | Unchanged by this phase |
| Dashboard production build, types and lint | Pass | It can be built |
| By hand in a browser | Works | Sign-up with a wrong and a right code, pause, resume, deleting a shipper |

## What was built

| Part | What it does | Where |
|---|---|---|
| Stop switch | Pauses all sending and AI for one business | `harness/memory/stops.py` |
| Daily AI limit | 2,000,000 tokens or $5 a day for each broker | `stops.py`, `harness/policy/limits.py` |
| Backups | Create, list, check, restore | `harness/backup.py` |
| Delete one person's data | On request, by the owner | `harness/memory/erase.py` |
| Invite codes | New businesses join only with one | `harness/invite.py`, `harness/api/accounts.py` |
| Automatic backups | One a day, and a second copy in `BACKUP_TO` | `harness/autobackup.py` |
| Encryption | Everything that can name a person, with `DATA_KEY` | `harness/memory/vault.py` |
| Error alerts | Backups, disk, stopped agent; a list of errors without personal data | `harness/errors.py`, `harness/api/system.py` |
| Dashboard | Pause button and banner, AI use, deletion, history | `harness/api/safety.py`, `apps/web/src/components/dashboard/Safety.tsx` |

## How the hard problems were solved

### 1. A pause must hold at the last moment

- The check is inside the database statement that claims a message for sending. A pause cannot fall between looking and sending.
- If the model is thinking when someone pauses, its answer is saved but its tools do not run until resuming.
- Messages held back until night wait for 8am, unless a person approved them.

### 2. Free models cost nothing but can still run away

- Tokens are limited as well as dollars.
- Answers that were cut off or empty are thrown away but were paid for, so they count.

### 3. A backup is worth nothing until it has been restored

- SQLite's own online copy gives one moment in time while the app writes. Every file has a checksum and is checked for damage.
- Restore takes the same locks as the app, so neither can start while the other runs. It saves today's data first.
- If a restore is interrupted, the app will not start on half of it. Running it again finishes it.

### 4. Deleting someone from a log that cannot be changed

- Unlocking, changing and locking again is one transaction. Another connection never sees the log open, and an error undoes all of it.
- The worker does it between two steps, so nothing in progress can write the name back.
- Free text about the person is removed unless its kind is known to be safe. A record type added later is therefore cleaned, not missed.
- A test lists every table, and fails when a new one has not been thought about.
- Tests search the raw database files for the name, number and words.

### 5. Invites and practice

- The code is used up in the same step that makes the account, so two people cannot share it, and a mistake in the form does not waste it.
- Practice mode needs no code: it runs only on this computer, with no real data and no AI cost.

### 6. Encryption must not break searching (25 December)

- The app finds people by phone number. With ordinary encryption the same number looks different each time and cannot be found, so the same value is always encrypted the same way (AES-SIV).
- Names and numbers are also in messages, photos, the agent's history and the log. So all of that is encrypted, not only the contact list.
- Running every existing test again with encryption on found a real mistake: one search was missed, and payment reminders came back at every restart. A test now looks for such searches in the code.

### 7. A backup that stops quietly (25 December)

- Failures are shown to the owner until they are fixed, and two days without a good backup is a problem of its own.
- A second copy counts only after it has been read back.

## What is not proven or not finished

- **Without `DATA_KEY` nothing is encrypted**, and without `BACKUP_TO` the backups are on the same disk. Both are your choice in `.env`.
- **Backups made before the key are not encrypted**, and older ones hold deleted people until 14 newer ones replace them.
- **Deletion finds other people's mentions by name and number.** Nicknames and misspellings can stay.
- **A booked person can be deleted only after delivery or cancelling.**
- **The dollar limit is only as right as the price the provider reports.** It has not been compared with a real bill.
- **If the app or computer is off, nobody is told.** That needs something outside it, with hosting.
- **The WhatsApp test program makes no backups by itself.** It does encrypt its file when there is a key.
- **The team's own names and emails** in `accounts.db` are not encrypted.
- Still to do in 3A: hosting, Postgres, and password reset by email.

## Try it

```bash
uv run python -m harness.api --practice
```

```bash
npm --prefix apps/web run dev -- -p 3005
```

Open http://localhost:3005/dashboard and press **Pause everything**. AI use and deletion are under **Team and rules**. To see the invite field, start the service without `--practice` (needs a key) and run `uv run python -m harness.invite`.
