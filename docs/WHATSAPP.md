# Real WhatsApp

**Status:** tested against a stand-in for Meta's servers. No real message has arrived yet.

There are two ways. Use the dashboard. The test program below it is older and approves in the terminal.

## On the dashboard

Whoever runs the service, once:

1. Create an app with WhatsApp in [Meta for Developers](https://developers.facebook.com/apps).
2. Put `WHATSAPP_APP_SECRET` (App settings → Basic), `WHATSAPP_VERIFY_TOKEN` (long random text you make up) and `DATA_KEY` in `.env`, and restart.
3. In Meta's webhook settings enter `https://<your address>/webhooks/whatsapp` and the verify token. Subscribe to **messages**.

Each broker's owner:

1. Close the test loads.
2. Under **Team & Rules → WhatsApp**, enter the number ID, the account ID and a system user token from Meta. Paste them only there, never in a chat.
3. To try it safely, list your own phones, so nobody else can be reached.
4. Meta reviews two templates. Until both are approved, only people who wrote in the last 24 hours can be reached. **Check again** asks Meta.

The rules for templates, STOP and connecting are in [Specs](SPECS.md), section 13.

## The test program

Runs the agent **only with phone numbers you list**. Use it with your own phones and colleagues, not customers.

### Set up

1. In [Meta for Developers](https://developers.facebook.com/apps), create an app with WhatsApp. Meta gives a free test number.
2. Put these in `.env`. Never paste them in chat.

| Setting | Where to find it |
|---|---|
| `WHATSAPP_TOKEN` | WhatsApp → API setup. The first one expires quickly; a system user token lasts |
| `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp → API setup |
| `WHATSAPP_APP_SECRET` | App settings → Basic |
| `WHATSAPP_VERIFY_TOKEN` | Any long random text you make up |
| `WHATSAPP_ALLOWED_NUMBERS` | Your test phones with country code, separated by commas |

3. Start it. This sends real messages and uses paid AI tokens:

```bash
uv run python -m harness.serve
```

4. It listens on this computer only, at port 8088. Use an https tunnel to that port, and enter `https://<tunnel>/webhooks/whatsapp` and your verify token in Meta's webhook settings. Subscribe to **messages**.

### Try a load

1. Add a transporter **before** they first write. An unknown number is treated as a shipper:
   `transporter +919800000000 BLR-BHW Test Carriers`
2. Have that transporter's phone send "hello". WhatsApp allows free text only for 24 hours after someone writes.
3. From another listed phone, send a load enquiry.
4. Approve the card in the terminal: `approve AP1`.

## What we took from wacrm

[wacrm](https://github.com/ArnasDon/wacrm) is an open-source WhatsApp CRM (MIT licence) built on Next.js and Supabase. We did not add the app itself: it has its own database, login and AI replies, and those replies would skip our approval rules. We studied how it handles WhatsApp and wrote our own version in `harness/channels/whatsapp.py`.

| Idea from wacrm | Here |
|---|---|
| Check Meta's signature on the exact bytes; refuse everything if no secret is set | Same, and several secrets are allowed |
| Meta repeats deliveries; handle each message once | Same. Also saved **before** we answer Meta, so a crash loses nothing |
| Download media only from Meta's own hosts, with a size limit | Same, and redirects are refused |
| Delivery reports only move forward | Same |
| Explain Meta's error codes in plain words | A short list; other codes are shown as numbers |
| Senders may have a username and no phone number | The broker is told; the message is not used |
| Swipe replies point to the original message | Used to find the right load |

Changed on purpose:

- wacrm uses API version 21, which expires in January 2027. We use version 26.
- Each message carries our own ID, which Meta returns in delivery reports. That settles "was it sent?" after a crash or timeout.

**Worth borrowing later:** its shared inbox and contact screens as design references for phase 2B.

## Stop, delete, back up

Type `pause` to stop all sending and the AI, and `resume-all` to carry on. `delete-person <number>` removes one person's data, after asking. `uv run python -m harness.backup create --data data` copies everything.

## Not done

- Messages the broker sends by hand from their own phone on the same number.
- A connection button from Meta, which needs their approval as a Tech Provider.
- PDFs, videos and stickers. The agent is told one arrived but cannot open it.
- Senders who hide their phone number.
- Real customers: see the [production plan](PRODUCTION_PLAN.md).
