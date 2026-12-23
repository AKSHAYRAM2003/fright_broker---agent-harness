"""The agent loop. Everything it needs to continue is in the database, so it can stop at any point and resume."""
import json
from datetime import timedelta
from pathlib import Path
from typing import Optional

from ..channels.base import ChannelError
from ..domain.schemas import LoadStatus
from ..domain.stages import OPEN, SOURCING, move
from ..memory.store import normalize_phone
from ..model.base import ModelError
from ..policy import approvals
from ..policy.limits import IST, Limits
from ..sensors.numbers import redact_phones
from ..tools.freight import TOOLS, snapshot
from ..tools.registry import ToolRegistry

PROMPT = (Path(__file__).parent.parent / "prompts" / "agent.md").read_text(encoding="utf-8")


class Harness:
    def __init__(self, store, model, channel, clock, limits: Limits = Limits()):
        self.store, self.model, self.channel, self.clock, self.limits = store, model, channel, clock, limits
        self.registry = ToolRegistry(TOOLS, limits)
        self._recover_sends()

    # --- things that happen to the harness ------------------------------
    def receive(self, phone: str, text: str, external_id: Optional[str] = None, name: Optional[str] = None) -> Optional[str]:
        """A WhatsApp message arrived. The sender is whoever owns the phone number, whatever the text claims."""
        s, phone = self.store, normalize_phone(phone)
        with s.tx():
            if external_id and (seen := s.row("SELECT * FROM messages WHERE external_id=?", external_id)):
                return seen["load_id"]
            contact = s.row("SELECT * FROM contacts WHERE phone=?", phone)
            if not contact:
                s.insert("contacts", id=s.next_id("SH_"), kind="shipper", phone=phone, contact_name=name)
                contact = s.row("SELECT * FROM contacts WHERE phone=?", phone)
            load_id = self._route(contact)
            message_id = s.next_id("M")
            s.insert("messages", id=message_id, load_id=load_id, contact_id=contact["id"], direction="in", text=text, external_id=external_id,
                     status="received", created_at=s.now())
            s.event(load_id, "message_received", message_id=message_id, sender=contact["id"], text=text)
            if load_id is None:
                s.alert(None, "unmatched_message", f"{contact['business_name']} wrote “{text}” but it does not clearly belong to one load.")
                return None
            approvals.expire_stale(s, self.registry, load_id)
            s.wake(load_id, "message", {"message_id": message_id, "from": contact["id"], "sender_type": contact["kind"], "message_text": redact_phones(text)})
            return load_id

    def decide(self, approval_id: str, approve: bool, override: bool = False, note: str = ""):
        """The broker's decision. Called by the app for a signed-in broker, never by the model."""
        approvals.decide(self.store, self.registry, approval_id, approve, override, note)
        self._flush()

    def tell_agent(self, load_id: str, text: str):
        """The broker gives the agent an instruction. It never counts as an approval."""
        with self.store.tx():
            self.store.event(load_id, "broker_message", text=text)
            self.store.wake(load_id, "broker_message", {"text": redact_phones(text)})

    def resume_load(self, load_id: str, extra_tokens: int = 100_000):
        """The broker lets a held load continue."""
        with self.store.tx():
            load = self.store.load(load_id)
            if load["status"] == LoadStatus.CANCELLED.value:
                raise ValueError(f"{load_id} was cancelled.")
            self.store.update("loads", "id", load_id, held=None, retry_at=None, token_budget=max(self._budget(load), load["tokens_used"] + extra_tokens))
            self.store.event(load_id, "load_resumed")

    def cancel_load(self, load_id: str, note: str = ""):
        """The broker drops a load. Nobody is messaged."""
        with self.store.tx():
            move(self.store, load_id, LoadStatus.CANCELLED)
            approvals.close_all(self.store, load_id, "the load was cancelled")
            self.store.stop_waiting(load_id)
            self.store.update("loads", "id", load_id, held="Cancelled by the broker.")
            self.store.event(load_id, "load_cancelled", note=note)

    def pending_approvals(self) -> list[dict]:
        return self.store.rows("SELECT * FROM approvals WHERE status='pending' ORDER BY rowid")

    def alerts(self) -> list[dict]:
        return self.store.rows("SELECT * FROM alerts WHERE status='open' ORDER BY seq")

    def run(self):
        """Do everything that is due now, then return."""
        self._flush()
        while load_id := self._next_load():
            try:
                self._wake_and_run(load_id)
            except Exception as e:  # a bug must stop this load only, and be visible
                self.store.event(load_id, "internal_error", error=repr(e))
                self._hold(load_id, f"Something went wrong inside the app ({type(e).__name__}).")
            self._flush()

    # --- routing --------------------------------------------------------
    def _route(self, contact: dict) -> Optional[str]:
        s = self.store
        if contact["kind"] == "shipper":
            for load in s.rows("SELECT * FROM loads WHERE shipper_id=? ORDER BY rowid DESC", contact["id"]):
                if load["status"] in OPEN:
                    return load["id"]
            load_id = s.next_id("L")
            s.insert("loads", id=load_id, shipper_id=contact["id"], status=LoadStatus.INQUIRY_RECEIVED.value, created_at=s.now())
            s.event(load_id, "load_created", shipper_id=contact["id"])
            return load_id
        mine = [l["id"] for l in s.rows("SELECT * FROM loads ORDER BY rowid") if
                (l["status"] in SOURCING and contact["id"] in s.asked_transporters(l["id"]))
                or (l["status"] == LoadStatus.BOOKED.value and s.trip(l["id"])["transporter_id"] == contact["id"])]
        return mine[0] if len(mine) == 1 else None

    # --- the loop -------------------------------------------------------
    @staticmethod
    def _unfinished(transcript: list[dict]) -> bool:
        return bool(transcript) and (transcript[-1]["role"] != "assistant" or bool(transcript[-1].get("tool_calls")))

    def _next_load(self) -> Optional[str]:
        now = self.store.now()
        for load in self.store.rows("SELECT * FROM loads WHERE held IS NULL AND (retry_at IS NULL OR retry_at<=?) ORDER BY rowid", now):
            due = self.store.row("SELECT 1 FROM wakeups WHERE load_id=? AND status='pending' AND due_at<=?", load["id"], now)
            if due or self._unfinished(self.store.transcript(load["id"])):
                return load["id"]
        return None

    def _wake_and_run(self, load_id: str):
        # New events wait until an interrupted turn has finished, so tool calls and results stay together.
        if self._unfinished(self.store.transcript(load_id)):
            self._turn(load_id)
            return
        with self.store.tx():
            due = self.store.rows("SELECT * FROM wakeups WHERE load_id=? AND status='pending' AND due_at<=? ORDER BY seq", load_id, self.store.now())
            update = {"time": self.clock().astimezone(IST).strftime("%a %d %b %Y, %I:%M %p IST"),
                      "events": [{"kind": w["kind"], **w["data"]} for w in due], "state": snapshot(self.store, load_id)}
            self.store.append_transcript(load_id, {"role": "user", "content": json.dumps(update, ensure_ascii=False)})
            for w in due:
                self.store.update("wakeups", "seq", w["seq"], status="done")
        self._turn(load_id)

    def _turn(self, load_id: str):
        for _ in range(self.limits.steps_per_wake):
            if not self._finish_tool_calls(load_id):
                return
            load = self.store.load(load_id)
            if load["tokens_used"] >= self._budget(load):
                return self._hold(load_id, "This load used up its AI budget.")
            messages = [{"role": "system", "content": PROMPT}, *self.store.transcript(load_id)]
            try:
                reply = self.model.complete(messages, self.registry.schemas())
            except ModelError as e:
                return self._model_failed(load, str(e))
            with self.store.tx():
                self.store.append_transcript(load_id, reply.message)
                self.store.update("loads", "id", load_id, tokens_used=load["tokens_used"] + reply.tokens, failures=0, retry_at=None)
                if load["failures"]:
                    self.store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind='model'", (load_id,))
        if self._finish_tool_calls(load_id):
            self._hold(load_id, f"The agent took {self.limits.steps_per_wake} steps without finishing.")

    def _finish_tool_calls(self, load_id: str) -> bool:
        """Runs tool calls that have no result yet. False when the model has ended its turn.

        Each effect is saved in the same transaction as its result, so a crash can neither repeat nor lose one.
        """
        transcript = self.store.transcript(load_id)
        answered = set()
        for message in reversed(transcript):
            if message["role"] == "tool":
                answered.add(message["tool_call_id"])
                continue
            if message["role"] == "user":
                return True
            if not message.get("tool_calls"):
                return False
            for c in message["tool_calls"]:
                if c["id"] in answered:
                    continue
                with self.store.tx():
                    result = self.registry.call(self.store, load_id, c["function"]["name"], c["function"]["arguments"])
                    self.store.append_transcript(load_id, {"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result, ensure_ascii=False)})
                    approvals.expire_stale(self.store, self.registry, load_id)
            return True
        return False

    def _budget(self, load: dict) -> int:
        return load["token_budget"] or self.limits.tokens_per_load

    def _hold(self, load_id: str, reason: str):
        with self.store.tx():
            self.store.update("loads", "id", load_id, held=reason)
            self.store.alert(load_id, "held", reason + " It is paused until you resume it.")

    def _model_failed(self, load: dict, reason: str):
        failures = load["failures"] + 1
        wait = min(5 * 2 ** (failures - 1), 60)
        with self.store.tx():
            retry = self.clock() + timedelta(minutes=wait)
            self.store.update("loads", "id", load["id"], failures=failures, retry_at=retry.isoformat(timespec="seconds"))
            self.store.event(load["id"], "model_failed", reason=reason, retry_in_minutes=wait)
            if failures == 1:
                self.store.alert(load["id"], "model", f"The AI is not available, so this load is waiting. It will retry by itself. {reason}")

    # --- sending --------------------------------------------------------
    def _flush(self):
        s = self.store
        for m in s.rows("SELECT * FROM messages WHERE direction='out' AND status='queued' AND send_after<=? ORDER BY seq", s.now()):
            s.update("messages", "id", m["id"], status="sending")  # saved first: a crash from here on is never re-sent
            try:
                self.channel.send(s.contact(m["contact_id"])["phone"], m["text"], m["id"])
            except ChannelError as e:
                with s.tx():
                    s.update("messages", "id", m["id"], status="failed")
                    s.alert(m["load_id"], "send_failed", f"Message {m['id']} to {m['contact_id']} was not delivered: {e}")
                continue
            with s.tx():
                s.update("messages", "id", m["id"], status="sent")
                s.event(m["load_id"], "message_sent", message_id=m["id"])

    def _recover_sends(self):
        s = self.store
        with s.tx():
            for m in s.rows("SELECT * FROM messages WHERE status='sending'"):
                s.update("messages", "id", m["id"], status="unknown")
                s.alert(m["load_id"], "send_unknown", f"The app stopped while sending {m['id']} to {m['contact_id']}. Check WhatsApp before sending it again.")
