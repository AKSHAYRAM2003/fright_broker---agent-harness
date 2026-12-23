"""Run a load in the terminal with simulated WhatsApp. Nothing real is ever sent.

  python -m harness.cli             scripted demo, no AI and no key needed
  python -m harness.cli --reject    the same, but the broker says no
  python -m harness.cli --live      you play everyone; a real model runs the load (uses your key and costs money)
"""
import argparse
from datetime import datetime, timezone

from .channels.simulated import SimulatedWhatsApp
from .memory.directory import seed_transporters
from .memory.store import Store
from .model.gateway import GatewayModel, settings_from_env
from .model.scripted import ScriptedModel, call, say
from .policy.approvals import ApprovalError
from .runtime.harness import Harness
from .settings import ROOT, load_env

SHIPPER = "+919000011111"
HELP = """Type as anyone:
  shipper: <message>       TR_01: <message>
  approve AP1              approve AP1 override
  reject AP1 <reason>      tell L1 <instruction for the agent>
  status                   resume L1     quit"""


def show(h: Harness, shown: set):
    for card in h.pending_approvals():
        if card["id"] in shown:
            continue
        shown.add(card["id"])
        f = card["facts"]
        print(f"\n  ┌ NEEDS YOUR APPROVAL · {card['id']} · {card['tool']}")
        for key in ("transporter", "quoted_in", "quoted", "amount", "charges", "customer_rate", "margin", "margin_pct", "advance"):
            if f.get(key) not in (None, 0):
                print(f"  │ {key.replace('_', ' ')}: {f[key]}")
        for m in f["messages"]:
            print(f"  │ will send to {m['to']}: {m['text']}")
        for w in card["warnings"]:
            print(f"  │ ⚠ {w}")
        print("  └")
    for a in h.alerts():
        if ("alert", a["seq"]) not in shown:
            shown.add(("alert", a["seq"]))
            print(f"\n  ! For you: {a['reason']}")


def build(model, db, clock=lambda: datetime.now(timezone.utc)):
    store = Store(db, clock)
    seed_transporters(store)

    def on_send(phone, text):
        c = store.row("SELECT * FROM contacts WHERE phone=?", phone)
        print(f"\n  → {c['business_name'] or 'Shipper'}: {text}")
    return Harness(store, model, SimulatedWhatsApp(on_send), clock)


def demo(reject: bool):
    model = ScriptedModel([
        call("record_load_details", message_id="M1", origin="Peenya, Bengaluru", destination="Bhiwandi", material="Pharma", pickup="6 Jan, 2 PM", shipper_rate=52000),
        call("ask_shipper", text="Namaste ji! How many tonnes is it, and which truck do you need (32ft MXL, 10 wheeler)?"), say("Waiting for the shipper."),
        call("record_load_details", message_id="M3", weight_tonnes=14, vehicle="CONTAINER_32_MXL"), call("find_transporters"),
        call("send_rate_request", transporter_ids=["TR_01", "TR_03"]), call("schedule_follow_up", minutes=30, reason="Chase silent transporters"), say("Waiting for rates."),
        call("follow_up_transporter", transporter_id="TR_03", text="Namaste ji, please share your total rate in full digits."), say("No price in that reply."),
        call("record_quote", message_id="M8", amount=46000, tolls_included=True), call("compare_quotes"), call("book_transporter", quote_id="Q1"), say("Waiting for the broker."),
        call("escalate_to_broker", reason="You rejected Sharma's ₹46,000. Patil has not given a price yet. Shall I keep looking or ask Sharma for less?"), say("Done."),
    ])
    clock = lambda: datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)
    h, shown = build(model, ":memory:", clock), set()
    print("SCRIPTED DEMO: the agent's choices are pre-written; every check, approval and message is real harness code.")
    for who, phone, text in [("Shipper", SHIPPER, "Pharma load Peenya to Bhiwandi 6 Jan 2 PM, budget 52k"), ("Shipper", SHIPPER, "14 ton, 32ft MXL"),
                             ("Patil", "+919448034567", "ok ji will check and tell"), ("Sharma", "+919845012345", "46k final, tolls included")]:
        print(f"\n  ← {who}: {text}")
        load = h.receive(phone, text)
        h.run()
        show(h, shown)
    card = h.pending_approvals()[0]
    print(f"\n  BROKER: {'rejects' if reject else 'approves'} {card['id']}")
    h.decide(card["id"], approve=not reject, note="Too expensive" if reject else "")
    h.run()
    show(h, shown)
    trip = h.store.trip(load)
    print(f"\n  Load {load}: {h.store.load(load)['status']}. " + (f"Trip {trip['id']} saved, margin ₹{trip['terms']['margin']:,.0f}." if trip else "Nothing booked."))
    print(f"  Audit log: {len(h.store.events(load))} entries.")


def live(db):
    s = settings_from_env(load_env())
    print(f"LIVE MODEL {s['name']} via {s['base_url']}. Each message uses paid tokens. WhatsApp is simulated.\n{HELP}")
    h, shown = build(GatewayModel(**s), db), set()
    while True:
        h.run()
        show(h, shown)
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        verb, _, rest = line.partition(" ")
        try:
            if verb == "quit":
                return
            if verb == "status":
                for l in h.store.rows("SELECT * FROM loads"):
                    print(f"  {l['id']} {l['status']} {l['origin']} → {l['destination']} tokens {l['tokens_used']} {l['held'] or ''}")
            elif verb == "approve":
                h.decide(rest.split()[0], True, override="override" in rest)
            elif verb == "reject":
                approval_id, _, note = rest.partition(" ")
                h.decide(approval_id, False, note=note)
            elif verb in ("tell", "resume"):
                load_id, _, text = rest.partition(" ")
                if not h.store.load(load_id):
                    print("  No such load.")
                elif verb == "tell":
                    h.tell_agent(load_id, text)
                else:
                    h.resume_load(load_id)
            elif ":" in line:
                who, _, text = line.partition(":")
                contact = None if who.lower() == "shipper" else h.store.contact(who.strip().upper())
                if who.lower() != "shipper" and not contact:
                    print("  No such person.")
                else:
                    h.receive(contact["phone"] if contact else SHIPPER, text.strip())
            else:
                print(HELP)
        except (ApprovalError, IndexError, ValueError) as e:
            print(f"  {e or HELP}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reject", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--db", default=str(ROOT / "data" / "live.db"), help="where --live saves its state")
    a = p.parse_args()
    if not a.live:
        return demo(a.reject)
    try:
        live(a.db)
    except ValueError as e:
        p.exit(2, f"{e}\n")


if __name__ == "__main__":
    main()
