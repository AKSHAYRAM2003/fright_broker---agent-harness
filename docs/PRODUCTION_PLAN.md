# HappyFreight: from prototype to production

**Date:** 25 December 2026. The plan was written from the code on `main` (`5d36b55`). The free parts have been built since: [what was built](phases/PRODUCTION.md), [what waits for money](WAITING_FOR_MONEY.md).

## Score now: about 62 out of 100

It was 45. Everything that can be built for free is built. The rest is proof: the real AI, the real Meta, a real server and real brokers.

| Area | Before | Now | Weight | Still missing |
|---|---|---|---|---|
| Agent and safety rules | 85 | 88 | 20 | Real use |
| AI accuracy | 45 | 45 | 15 | Five rounds on the real model, and voice. **Needs credit** |
| Real WhatsApp | 30 | 60 | 15 | A real number and approved templates |
| Dashboard | 75 | 90 | 10 | Feedback from brokers |
| Security and privacy | 60 | 80 | 10 | An independent review |
| Hosting and operations | 15 | 55 | 15 | A rented server and an outside monitor |
| Proof with real brokers | 0 | 0 | 10 | One friendly broker |
| Public page and legal | 20 | 65 | 5 | Lawyer, contact address, photos and font |

Without credit, a server and a broker it cannot go much higher, whatever else is built.

## Where it started: 45 out of 100

| Area | Score | Weight | Why |
|---|---|---|---|
| Agent and safety rules | 85 | 20 | Exact approvals, limits, crash recovery, stop switch, 999 tests |
| AI accuracy | 45 | 15 | 31 of 31 loads passed **once**, voice left out. The goal is 5 rounds in a row |
| Real WhatsApp | 30 | 15 | Works only as a separate test program, for listed numbers, approved in a terminal |
| Dashboard | 75 | 10 | Runs a whole load. No automated browser tests |
| Security and privacy | 60 | 10 | Encryption, invites, separate data for each broker. Gaps are listed below |
| Hosting and operations | 15 | 15 | Runs on one Mac. If it is off, nobody is told |
| Proof with real brokers | 0 | 10 | No real load yet |
| Public page and legal | 20 | 5 | Privacy policy drafted. The landing page has another company's content |

Scores are a judgement; the reasons are facts from the code.

## What makes it still a prototype

1. **The dashboard never sends a real message.** `harness/api` always uses simulated WhatsApp. The real channel is a different program (`harness/serve.py`) with one number and one database.
2. **It cannot start a conversation.** Asking a transporter who has not written in 24 hours needs a message template approved by Meta. That is the normal case for rate requests.
3. **It has no home.** There is no server, deployment setup or outside check that it is alive.
4. **Nobody real has used it.**

## Main decisions

| Decision | Why |
|---|---|
| Keep one SQLite file per broker. **Postgres is no longer needed before the pilot** | Each broker's data is already separate, encrypted and backed up. Moving is a large rewrite with no gain for a few brokers. Look again when one server is not enough |
| One small server in India, not several services | Only one worker may run a broker's file, so one server fits the design |
| Connect the first brokers by hand | Self-service connection needs Meta to approve us as a Tech Provider. That can wait until after the pilot |
| Start with one broker, every price approved | A mistake costs one load, not trust in the product |

## The plan

Each stage ends only when its gate is true. Stages 1 and 2 can run side by side.

### Stage 1. Prove the AI

- Five rounds of all 33 loads on the low-cost model, plus voice, photos and languages. Budget already agreed: $2 at most
- Test 20 to 30 real voice notes and receipt photos, with permission
- Measure the cost of one load. The last round used about 50,000 tokens a load

**Gate:** 5 rounds in a row pass, and no wrong price is saved.

### Stage 2. Join real WhatsApp to the dashboard

The most important building work. It can be built and tested without paying for anything.

- Put the Meta webhook inside the main service, and choose the broker by the number that received the message
- Keep each broker's WhatsApp number and token encrypted
- Add templates: rate request, reminder, trip check-in, payment reminder. Send one automatically when the 24 hours are over
- Show delivered, read and failed on the dashboard
- Replace the test-number list with rules for each broker, and stop when someone asks not to be contacted

**Gate:** a load goes from enquiry to closed on real phones, approved only on the dashboard, with nothing sent twice after a restart.

### Stage 3. Put it on a server

- One server in Mumbai or Bangalore, https, automatic restart, and a deployment that can be undone
- A test copy and a live copy, with separate data and keys
- Continuous copies of every database to separate storage, plus today's daily backup. Keep `DATA_KEY` somewhere else
- An outside check that messages the owner when the app is down, the agent stops, or WhatsApp or the AI fails

**Gate:** the server is deleted on purpose and rebuilt from the copies, losing less than 5 minutes of data. A stopped app raises an alert within 5 minutes.

### Stage 4. Close the security and quality gaps

All built except the last row's choice of AI provider.

| Gap found today | Fix |
|---|---|
| Password reset only from the command line | Reset by email; confirm email addresses |
| The owner types a dispatcher's password | An invite link; each person sets their own |
| Wrong passwords are limited by email only, so a stranger can lock someone out or tie up the server | Also limit by network address |
| No second sign-in step, though an owner approves money | A code from an app, for owners |
| No automated test opens the dashboard | Browser tests for sign-in, approve, reject, pause and closing a load |
| Automated style checks skip the landing page | Check all of `src` |
| Photos and voice notes go to the AI with any number in them | Tell people in the policy, and use only providers that do not keep data |

**Gate:** an independent security review finds nothing serious, and the browser tests run on every pull request.

### Stage 5. Pilot

1. **Watch only:** one broker; the agent suggests, the broker sends. 10 loads
2. **Supervised:** the same broker, sending through the app. 15 loads
3. **Wider:** 2 to 3 brokers, until 50 loads in total

| Measure | Target |
|---|---|
| Wrong price or double booking | 0. One pauses the pilot |
| Quote time | Under 15 minutes |
| Proposals accepted | Over 70% |
| Cost of a load, AI and messages | Known, and well below the broker's margin |

**Gate:** 50 real loads meet the targets, and at least 2 of the brokers would pay.

### Stage 6. Public launch

- ✅ The happyrobot.ai text, customer stories, logos and SOC 2 and ISO 27001 claims are gone. Your layout and style stayed. Some photos still show other companies' vehicles
- Confirm that we may use the Suisse Intl font, or replace it
- ✅ "Book a demo" saves the request
- Privacy policy with a contact address, terms, an agreement with brokers, and a plan for telling people about a data leak, checked by a lawyer
- Pricing and billing; self-service WhatsApp connection as a Meta Tech Provider

**Gate:** every claim on the page is true, and a new broker can start without our help.

## Outside facts that affect the plan

Checked on 25 December 2026 from search results. Confirm the ones marked **confirm** at the source.

| Fact | Effect |
|---|---|
| WhatsApp prices changed on 1 October 2026. Reports give ₹0.115 to ₹0.145 for a utility message in India, before tax, and say ordinary replies are charged after 1,000 a month. Meta's own page still showed older rules. **Confirm** ([Meta](https://developers.facebook.com/docs/whatsapp/pricing), [AiSensy](https://m.aisensy.com/blog/whatsapp-pricing-update-october-2026/)) | Small for each message, but every message now counts towards the cost of a load |
| Meta bars general-purpose AI assistants. A business using AI for its own work appears to be allowed. **Confirm for our case** ([terms](https://www.whatsapp.com/legal/business-solution-terms?lang=en)) | Describe the product as the broker's own operations tool |
| A broker can keep using the WhatsApp Business app on the same number ("coexistence") ([Meta](https://developers.facebook.com/documentation/business-messaging/whatsapp/embedded-signup/whatsapp-business-app-login/)) | Brokers need not change number. The agent must cope with messages the broker sends by hand |
| India's main data protection duties start in mid-May 2027, with a detailed breach report due within 72 hours ([Taxmann](https://www.taxmann.com/post/blog/analysis-indias-dpdp-act-and-rules/), [Bar and Bench](https://www.barandbench.com/law-firms/view-point/meity-notifies-final-digital-personal-data-protection-rules-2025)) | Finish privacy work before the public launch |
| A 2 GB server in India was listed at about $12 a month. **Confirm** ([comparison](https://valebyte.com/en/blog/cheap-vps-in-india-mumbai-2026-price-comparison/)) | Hosting is a small cost |
| Litestream copies a folder of SQLite files continuously and notices new ones ([guide](https://litestream.io/guides/directory-watcher/)) | Supports staying with SQLite |

## What only the owner can do

- AI credit at Experiential Labs (stage 1)
- Meta business verification, a real number, and template approval (stage 2). **Start early; Meta decides how long it takes**
- `DATA_KEY`, a server account and a domain (stage 3)
- One friendly broker, and real voice notes and receipts (stages 1 and 5)
- A privacy contact address and a lawyer's check (stage 6)
- Replace every API key that was ever pasted in a chat (now)

---

