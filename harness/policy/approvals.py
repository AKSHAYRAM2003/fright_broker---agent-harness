"""Broker approvals. An approval covers exactly the facts on the card, and nothing else.

The model can only *request* one. Deciding is done by the broker through Harness.decide, which is not a tool.
"""
from ..domain.schemas import LoadStatus
from ..domain.stages import move
from ..sensors.numbers import redact_phones


NOT_FOR_THE_AGENT = {"remind_shipper"}  # decided cards the agent has nothing to do with


class ApprovalError(Exception):
    pass


def request(store, load_id: str, tool: str, args: dict, proposal) -> dict:
    """Saves the card. Returns what to tell the model."""
    for old in store.rows("SELECT * FROM approvals WHERE load_id=? AND tool=? ORDER BY rowid", load_id, tool):
        if old["facts"] == proposal.facts and old["status"] == "pending":
            return {"ok": True, "status": "already waiting for the broker", "approval_id": old["id"]}
        if old["facts"] == proposal.facts and old["status"] == "rejected":
            return {"ok": False, "error": "The broker already rejected exactly this. Do something different or escalate."}
        if old["status"] == "pending":
            _close(store, old, "expired", "replaced by a newer request")
    approval_id = store.next_id("AP")
    store.insert("approvals", id=approval_id, load_id=load_id, tool=tool, args=args, facts=proposal.facts, warnings=proposal.warnings,
                 needs_override=int(proposal.needs_override), created_at=store.now())
    store.event(load_id, "approval_requested", approval_id=approval_id, tool=tool, facts=proposal.facts, warnings=proposal.warnings)
    if tool == "book_transporter" and store.load(load_id)["status"] == LoadStatus.QUOTES_RECEIVED.value:
        move(store, load_id, LoadStatus.PENDING_BROKER_APPROVAL)
    return {"ok": True, "status": "waiting for the broker; nothing has been sent or booked", "approval_id": approval_id}


def _close(store, approval: dict, status: str, note: str):
    store.update("approvals", "id", approval["id"], status=status, note=note)
    store.event(approval["load_id"], f"approval_{status}", approval_id=approval["id"], note=note)


def close_all(store, load_id: str, note: str):
    for card in store.rows("SELECT * FROM approvals WHERE load_id=? AND status='pending'", load_id):
        _close(store, card, "expired", note)
    settle_stage(store, load_id)


def settle_stage(store, load_id: str):
    """Leave 'pending approval' once no booking card is open."""
    if store.load(load_id)["status"] != LoadStatus.PENDING_BROKER_APPROVAL.value:
        return
    if store.row("SELECT 1 FROM approvals WHERE load_id=? AND tool='book_transporter' AND status='pending'", load_id):
        return
    move(store, load_id, LoadStatus.RFQ_DISPATCHED)
    if store.quotes(load_id, "open"):
        move(store, load_id, LoadStatus.QUOTES_RECEIVED)


def expire_stale(store, registry, load_id: str) -> list[str]:
    """Expires every open card whose facts are no longer what the broker was shown."""
    expired = []
    for card in store.rows("SELECT * FROM approvals WHERE load_id=? AND status='pending'", load_id):
        if registry.current_facts(store, load_id, card["tool"], card["args"]) != card["facts"]:
            _close(store, card, "expired", "the details or messages changed after this card was made." + registry.why_not(store, load_id, card["tool"], card["args"]))
            expired.append(card["id"])
    settle_stage(store, load_id)
    return expired


def decide(store, registry, approval_id: str, approve: bool, override: bool, note: str):
    who = store.actor and store.actor["name"]
    with store.tx():
        card = store.row("SELECT * FROM approvals WHERE id=?", approval_id)
        if not card:
            raise ApprovalError(f"No approval {approval_id}.")
        load_id = card["load_id"]
        expired = expire_stale(store, registry, load_id)
        if approval_id in expired and card["tool"] not in NOT_FOR_THE_AGENT:
            store.wake(load_id, "approval_expired", {"approval_id": approval_id, "tool": card["tool"]})
    # The expiry above is saved even though the decision is refused.
    with store.tx():
        card = store.row("SELECT * FROM approvals WHERE id=?", approval_id)
        if card["status"] != "pending":
            raise ApprovalError(f"{approval_id} is no longer open: {card['status']}. {card['note'] or ''}".strip())
        if not approve:
            _close(store, card, "rejected", note)
            store.update("approvals", "id", approval_id, decided_by=who)
            if card["tool"] == "book_transporter":
                store.update("quotes", "id", card["args"]["quote_id"], status="rejected")
            settle_stage(store, load_id)
            if card["tool"] not in NOT_FOR_THE_AGENT:
                store.wake(load_id, "broker_decision", {"approval_id": approval_id, "tool": card["tool"], "decision": "rejected", "note": redact_phones(note)})
            return
        if card["needs_override"] and not override:
            raise ApprovalError("This is below your margin limit. Approve again with override if you really want it. " + " ".join(card["warnings"]))
        _close(store, card, "executed", note)
        store.update("approvals", "id", approval_id, decided_by=who)
        registry.execute_approved(store, card)
        # Any other open card was made before this decision, so the broker should see it afresh.
        close_all(store, load_id, f"you approved {approval_id} after this card was made")
        if card["tool"] not in {"book_transporter", *NOT_FOR_THE_AGENT}:
            store.wake(load_id, "broker_decision", {"approval_id": approval_id, "tool": card["tool"], "decision": "approved and sent", "note": redact_phones(note)})
