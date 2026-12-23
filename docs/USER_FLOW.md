# HappyFreight: User Flow

How one load moves from a WhatsApp message to a booked truck. The example is the real output of `uv run python -m harness.cli`.

**Today:** this flow runs on simulated WhatsApp with a scripted model. The broker's dashboard is still a separate demo.

## Who uses what

| Person | Uses | Does |
|---|---|---|
| Shipper | WhatsApp | Sends the load, answers questions |
| Transporter | WhatsApp | Sends a price |
| Broker | Dashboard (terminal for now) | Approves, rejects or messages the agent |
| Agent | Works in the background | Everything in between |

## The flow

```mermaid
flowchart TD
    A[Shipper sends a load on WhatsApp] --> B{Route, weight and truck known?}
    B -->|No| C[Agent asks the shipper] --> B
    B -->|Yes| D[Agent requests rates from transporters on that route]
    D --> E{Reply has a real price?}
    E -->|No, or no reply| F[Agent follows up, at most twice] --> E
    F -->|Still nothing| G[Agent alerts the broker]
    E -->|Yes| H[Agent saves and compares prices]
    H --> I[Approval card for the broker]
    I -->|Approve| J[Trip saved, both sides told once]
    I -->|Reject| K[Nothing booked, agent asks what to do next]
    I -->|Price or details changed| L[Card expires, agent checks again] --> H
```

## Step by step

| # | What happens | Example |
|---|---|---|
| 1 | Shipper sends a load | "Pharma load Peenya to Bhiwandi 6 Jan 2 PM, budget 52k" |
| 2 | Agent asks for what is missing | "How many tonnes is it, and which truck do you need?" |
| 3 | Shipper answers | "14 ton, 32ft MXL" |
| 4 | Agent requests rates | Sent to Sharma and Patil, who serve this route |
| 5 | A reply without a price is not a quote | Patil: "ok ji will check and tell". The agent asks for the full rate |
| 6 | A real price is saved | Sharma: "46k final, tolls included" becomes ₹46,000 |
| 7 | Broker gets an approval card | See below |
| 8 | Broker decides | Approve, reject, or tell the agent something else |
| 9 | If approved, the load is booked | Sharma and the shipper each get one confirmation |

## What the broker sees

- Transporter and price: Sharma Road Carriers, ₹46,000
- The original message: "46k final, tolls included"
- Customer rate and margin: ₹52,000, so ₹6,000 (11.54%)
- Advance to pay: ₹32,200
- The exact messages that will be sent
- Warnings: vehicle papers have not been checked

## When the broker is needed

| Always asks first | Alerts the broker |
|---|---|
| Booking a transporter | Someone has not replied after two messages |
| Sending a counter-offer | A message cannot be matched to one load |
| Sending a price to the shipper | The AI is down, or a limit is reached |

A booking below the margin floor (₹2,500 and 5%) needs a second, explicit confirmation.

## After booking (planned)

Vehicle papers and driver details → loading → trip updates and delay alerts → delivery-proof photo → payment reminders.

More: [PRD](PRD.md) · [Specs](SPECS.md) · [Architecture](ARCHITECTURE.md)
