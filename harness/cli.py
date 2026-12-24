"""Run a load in the terminal with simulated WhatsApp. Nothing real is ever sent.

  python -m harness.cli             scripted demo, no AI and no key needed
  python -m harness.cli --reject    the same, but the broker says no
  python -m harness.cli --live      you play everyone; a real model runs the load (uses your key and costs money)
"""
import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .backup import BackupError, refuse_unfinished
from .channels.simulated import SimulatedWhatsApp
from .memory import stops
from .memory.directory import add_transporter, seed_transporters
from .memory.lock import AlreadyRunning, only_one
from .memory.store import Store, normalize_phone
from .model.base import Media
from .model.router import router_from_env
from .model.scripted import ScriptedModel, call, say
from .policy.approvals import ApprovalError
from .runtime.harness import Harness
from .settings import ROOT, load_env
from .tools import mcp

SHIPPER = "+919000011111"
HELP = """Type as anyone:
  shipper: <message>       TR_01: <message>
  approve AP1              approve AP1 override
  shipper: @note.ogg       TR_01: @slip.jpg <caption>      sends a voice note or photo
  reject AP1 <reason>      tell L1 <instruction for the agent>
  note <lasting rule>      forget N1     notes
  status                   resume L1     quit
  pause                    resume-all    stops all sending and the AI, then carries on
  delete-person SH_1       removes someone's data for good, when they ask for it"""
FILES = {".ogg": ("voice", "audio/ogg"), ".mp3": ("voice", "audio/mpeg"), ".m4a": ("voice", "audio/mp4"), ".wav": ("voice", "audio/wav"),
         ".jpg": ("image", "image/jpeg"), ".jpeg": ("image", "image/jpeg"), ".png": ("image", "image/png"), ".webp": ("image", "image/webp")}


def show(h: Harness, shown: set):
    for card in h.pending_approvals():
        if card["id"] in shown:
            continue
        shown.add(card["id"])
        f = card["facts"]
        print(f"\n  ┌ NEEDS YOUR APPROVAL · {card['id']} · {card['tool']}")
        for key in ("transporter", "quoted_in", "quoted", "amount", "charges", "customer_rate", "margin", "margin_pct", "advance", "vehicle_number", "driver_name", "driver_phone", "papers"):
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


def attachment(text: str):
    """'@slip.jpg total rate' -> (Media, 'total rate')"""
    if not text.startswith("@"):
        return None, text
    name, _, caption = text[1:].partition(" ")
    path = Path(name).expanduser()
    if path.suffix.lower() not in FILES:
        raise ValueError(f"Use one of these file types: {', '.join(FILES)}")
    kind, mime = FILES[path.suffix.lower()]
    return Media(kind, mime, path.read_bytes()), caption


def build(model, db, clock=lambda: datetime.now(timezone.utc), tools=(), problems=()):
    store = Store(db, clock)
    seed_transporters(store)

    def on_send(phone, text):
        c = store.row("SELECT * FROM contacts WHERE phone=?", phone)
        print(f"\n  → {c['business_name'] or 'Shipper'}: {text}")
    return Harness(store, model, SimulatedWhatsApp(on_send), clock, more_tools=tools, tool_problems=problems)


def demo(reject: bool):
    model = ScriptedModel([
        call("record_load_details", message_id="M1", origin="Peenya, Bengaluru", destination="Bhiwandi", material="Pharma", pickup="6 Jan, 2 PM", shipper_rate=52000),
        call("ask_shipper", text="Namaste ji! How many tonnes is it, and which truck do you need (32ft MXL, 10 wheeler)?"), say("Waiting for the shipper."),
        call("record_load_details", message_id="M3", weight_tonnes=14, vehicle="CONTAINER_32_MXL"), call("find_transporters"),
        call("send_rate_request", transporter_ids=["TR_01", "TR_03"]), call("schedule_follow_up", minutes=30, reason="Chase silent transporters"), say("Waiting for rates."),
        call("follow_up_transporter", transporter_id="TR_03", text="Namaste ji, please share your total rate in full digits."), say("No price in that reply."),
        call("record_quote", message_id="M8", amount=46000, tolls_included=True), say("Patil may still give a price."),
        call("compare_quotes"), call("book_transporter", quote_id="Q1"), say("Waiting for the broker."),
        call("escalate_to_broker", reason="You rejected Sharma's ₹46,000. Patil has not given a price yet. Shall I keep looking or ask Sharma for less?"), say("Done."),
    ])
    now = datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)
    h, shown = build(model, ":memory:", lambda: now), set()
    print("SCRIPTED DEMO: the agent's choices are pre-written; every check, approval and message is real harness code.")
    for who, phone, text in [("Shipper", SHIPPER, "Pharma load Peenya to Bhiwandi 6 Jan 2 PM, budget 52k"), ("Shipper", SHIPPER, "14 ton, 32ft MXL"),
                             ("Patil", "+919448034567", "ok ji will check and tell"), ("Sharma", "+919845012345", "46k final, tolls included")]:
        print(f"\n  ← {who}: {text}")
        load = h.receive(phone, text)
        h.run()
        show(h, shown)
    now += timedelta(minutes=30)
    print("\n  30 MINUTES LATER: the time for other prices is over")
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


def command(h: Harness, line: str, help_text: str, simulate: bool = False):
    """One line typed by the broker. With `simulate`, the broker can also write as anyone else."""
    verb, _, rest = line.partition(" ")
    try:
        if verb == "status":
            if stop := stops.paused(h.store):
                print(f"  PAUSED by {stop['by']} at {stop['at']}. Type resume-all to carry on.")
            for l in h.store.rows("SELECT * FROM loads"):
                print(f"  {l['id']} {l['status']} {l['origin']} → {l['destination']} tokens {l['tokens_used']:,} cost ${h.usage(l['id'])['cost']:.4f} {l['held'] or ''}")
        elif verb == "pause":
            h.pause_all()
            print("  PAUSED. Nothing is sent and the AI does not run. New messages are still saved. Type resume-all to carry on.")
        elif verb == "resume-all":
            h.resume_all()
            print("  Running again. Messages that were waiting now go out.")
        elif verb == "delete-person" and rest:
            who, sure = rest.removesuffix(" yes").strip(), rest.endswith(" yes")
            contact = h.store.contact(who.upper()) or h.store.row("SELECT * FROM contacts WHERE phone=?", normalize_phone(who))
            if not contact:
                print("  No such person.")
            elif not sure:
                print(f"  This removes the name, number, messages and recordings of {contact['id']} ({contact['business_name'] or contact['contact_name'] or 'no name'}) for good.\n"
                      f"  To go ahead, type: delete-person {contact['id']} yes")
            else:
                h.delete_person(contact["id"])
                if h.store.contact(contact["id"])["deleted_at"]:  # otherwise an alert says why not
                    print(f"  {contact['id']} was deleted. Older backups still have them until those are replaced.")
        elif verb == "note" and rest:
            print(f"  Saved as {h.add_note(rest)}.")
        elif verb == "forget":
            h.remove_note(rest.strip())
        elif verb == "notes":
            for n in h.notes():
                print(f"  {n['id']} {n['text']}")
        elif verb == "approve":
            h.decide(rest.split()[0], True, override="override" in rest)
        elif verb == "reject":
            approval_id, _, note = rest.partition(" ")
            h.decide(approval_id, False, note=note)
        elif verb == "transporter":
            phone, lanes, name = rest.split(maxsplit=2)
            print(f"  Added as {add_transporter(h.store, phone, name, lanes.split(','))}.")
        elif verb in ("tell", "resume"):
            load_id, _, text = rest.partition(" ")
            if not h.store.load(load_id):
                print("  No such load.")
            elif verb == "tell":
                h.tell_agent(load_id, text)
            else:
                h.resume_load(load_id)
        elif simulate and ":" in line:
            who, _, text = line.partition(":")
            contact = None if who.lower() == "shipper" else h.store.contact(who.strip().upper())
            if who.lower() != "shipper" and not contact:
                print("  No such person.")
            else:
                media, text = attachment(text.strip())
                h.receive(contact["phone"] if contact else SHIPPER, text, media=media)
        else:
            print(help_text)
    except (ApprovalError, IndexError, ValueError, OSError) as e:
        print(f"  {e or help_text}")


def live(db):
    model, (tools, problems) = router_from_env(load_env()), mcp.from_file()
    print("\n".join([f"LIVE MODEL {model.chat[0].name}. Each message uses paid tokens. WhatsApp is simulated.", *model.skipped, HELP]))
    h, shown = build(model, db, tools=tools, problems=problems), set()
    while True:
        h.run()
        show(h, shown)
        try:
            line = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return
        if line == "quit":
            return
        command(h, line, HELP, simulate=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reject", action="store_true")
    p.add_argument("--live", action="store_true")
    p.add_argument("--db", default=str(ROOT / "data" / "live.db"), help="where --live saves its state")
    a = p.parse_args()
    if not a.live:
        return demo(a.reject)
    try:
        with only_one(a.db):
            refuse_unfinished(Path(a.db).parent)
            live(a.db)
    except (ValueError, AlreadyRunning, BackupError) as e:
        p.exit(2, f"{e}\n")


if __name__ == "__main__":
    main()
