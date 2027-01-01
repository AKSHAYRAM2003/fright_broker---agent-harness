"""The agent loop. Everything it needs to continue is in the database, so it can stop at any point and resume."""
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Optional

from ..channels.base import ChannelError, MaybeSent
from ..domain.schemas import LoadStatus
from ..domain.stages import AFTER, IN_PROGRESS, OPEN, SOURCING, move
from ..memory import erase, stops
from ..memory.store import normalize_phone
from ..model.base import Media, ModelError
from ..policy import approvals
from ..policy.limits import IST, Limits
from ..sensors.evidence import for_model, typed
from ..sensors.numbers import redact_phones
from ..tools.freight import TOOLS, snapshot
from ..tools.payment import PAYMENT_TOOLS
from ..tools.registry import ToolRegistry
from ..tools.trip import TRIP_TOOLS
from . import delivery, trips, window
from .context import fit
from .instructions import instructions
from .media import NAMES, read_waiting


class Harness:
    def __init__(self, store, model, channel, clock, limits: Limits = Limits(), more_tools=(), tool_problems=(), worker: bool = True):
        """With `worker=False` it only saves what a person did. The one worker for this database sends messages and runs the agent."""
        self.worker = worker
        self.store, self.model, self.channel, self.clock, self.limits = store, model, channel, clock, limits
        self.registry = ToolRegistry([*TOOLS, *TRIP_TOOLS, *PAYMENT_TOOLS, *more_tools], limits)
        for problem in tool_problems:
            store.alert(None, "tool", f"An outside tool is switched off. {problem}")
        if worker:
            self._recover_sends()

    # --- things that happen to the harness ------------------------------
    def receive(self, phone: str, text: str, external_id: Optional[str] = None, name: Optional[str] = None,
                media: Optional[Media] = None, reply_to: Optional[str] = None) -> Optional[str]:
        """A WhatsApp message arrived. The sender is whoever owns the phone number, whatever the text claims.

        A photo or voice note is only saved here. It is read in `run`, and the agent is woken once there is text.
        `reply_to` is the channel's id of our message they answered, which tells apart two loads with the same transporter."""
        s, phone = self.store, normalize_phone(phone)
        with s.tx():
            if external_id and (seen := s.row("SELECT * FROM messages WHERE external_id=seal(?)", external_id)):
                return seen["load_id"]
            contact = s.row("SELECT * FROM contacts WHERE phone=seal(?)", phone)
            if not contact:
                s.insert("contacts", id=s.next_id("SH_"), kind="shipper", phone=phone, contact_name=name)
                contact = s.row("SELECT * FROM contacts WHERE phone=seal(?)", phone)
            load_id = self._route(contact, reply_to, text, media)
            message_id = s.next_id("M")
            s.insert("messages", id=message_id, load_id=load_id, contact_id=contact["id"], direction="in", text=text, external_id=external_id,
                     status="received", created_at=s.now())
            s.event(load_id, "message_received", message_id=message_id, sender=contact["id"], text=text, media=media and media.kind)
            if media:
                s.insert("media", message_id=message_id, load_id=load_id, kind=media.kind, mime=media.mime, content=media.content, remote_id=media.remote_id, caption=text)
            released = window.replied(s, contact["id"], message_id, text)
            if load_id is None:
                s.alert(None, "unmatched_message", self._unmatched(message_id))
                return None
            approvals.expire_stale(s, self.registry, load_id)
            if not media:
                note = {"note": f"Your {', '.join(released)} could reach them only now, so this message is not an answer to that."} if released else {}
                s.wake(load_id, "message", {"message_id": message_id, "from": contact["id"], "sender_type": contact["kind"], "message_text": redact_phones(text), **for_model(typed(text)), **note})
            return load_id

    def _unmatched(self, message_id: str) -> str:
        m, media = self.store.message(message_id), self.store.media(message_id)
        what = f"sent a {NAMES[media['kind']]}" if media else f"wrote “{m['text']}”"
        who = self.store.contact(m["contact_id"])
        return f"{who['business_name'] or who['contact_name'] or 'A shipper'} {what} ({message_id}) but it does not clearly belong to one load."

    def place_message(self, message_id: str, load_id: str):
        """The broker says which load a message is about."""
        s = self.store
        with s.tx():
            m, reason = s.message(message_id), None
            if not m or m["direction"] != "in" or m["load_id"]:
                raise ValueError("That message is already on a load.")
            if not s.may_belong(m["contact_id"], load_id):
                raise ValueError("That person is not part of this load.")
            reason, media = self._unmatched(message_id), s.media(message_id)
            s.update("messages", "id", message_id, load_id=load_id)
            s.update("media", "message_id", message_id, load_id=load_id)
            s.db.execute("UPDATE alerts SET status='resolved' WHERE kind='unmatched_message' AND reason=seal(?)", (reason,))
            s.event(load_id, "message_placed", message_id=message_id)
            approvals.expire_stale(s, self.registry, load_id)
            if not media or media["status"] != "waiting":
                contact = s.contact(m["contact_id"])
                s.wake(load_id, "message", {"message_id": message_id, "from": contact["id"], "sender_type": contact["kind"], "message_text": redact_phones(m["text"]), **for_model(s.evidence(m))})

    def close_alert(self, seq: int) -> bool:
        with self.store.tx():
            alert = self.store.row("SELECT * FROM alerts WHERE seq=? AND status='open'", seq)
            if alert:
                self.store.update("alerts", "seq", seq, status="closed")
                self.store.event(alert["load_id"], "alert_closed", alert=alert["kind"], reason=alert["reason"])
            return bool(alert)

    def decide(self, approval_id: str, approve: bool, override: bool = False, note: str = ""):
        """The broker's decision. Called by the app for a signed-in broker, never by the model."""
        approvals.decide(self.store, self.registry, approval_id, approve, override, note)
        self._flush()

    def tell_agent(self, load_id: str, text: str):
        """The broker gives the agent an instruction. It never counts as an approval."""
        with self.store.tx():
            self.store.event(load_id, "broker_message", text=text)
            self.store.wake(load_id, "broker_message", {"text": redact_phones(text)})

    def resume_load(self, load_id: str):
        """The broker lets a held load continue, with half a load's AI budget more if it had run out."""
        with self.store.tx():
            load = self.store.load(load_id)
            if load["status"] in (LoadStatus.CANCELLED.value, LoadStatus.CLOSED.value):
                raise ValueError(f"{load_id} was {load['status'].lower()}.")
            self.store.update("loads", "id", load_id, held=None, retry_at=None, token_budget=max(self.budget(load), load["tokens_used"] + self.limits.tokens_per_load // 2))
            self.store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind IN ('held','model')", (load_id,))
            self.store.event(load_id, "load_resumed")

    def cancel_load(self, load_id: str, note: str = ""):
        """The broker drops a load. Nobody is messaged."""
        with self.store.tx():
            status = self.store.load(load_id)["status"]
            if status in {LoadStatus.IN_TRANSIT.value, LoadStatus.CLOSED.value, *AFTER}:
                raise ValueError("This load is closed." if status == LoadStatus.CLOSED.value else "The goods are already on the way or delivered, so this load cannot be cancelled." + (" You can close it." if status in AFTER else ""))
            move(self.store, load_id, LoadStatus.CANCELLED)
            approvals.close_all(self.store, load_id, "the load was cancelled")
            self.store.stop_waiting(load_id)
            self.store.db.execute("UPDATE messages SET status='cancelled' WHERE load_id=? AND direction='out' AND status IN ('queued','waiting')", (load_id,))
            self.store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind='waiting_reply'", (load_id,))
            self.store.update("loads", "id", load_id, held="Cancelled by the broker.")
            self.store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND status='open'", (load_id,))
            self.store.event(load_id, "load_cancelled", note=note)

    def pause_all(self):
        """The stop switch. Nothing is sent and no AI runs for this broker until someone resumes; everything else is still saved."""
        stops.pause(self.store)

    def resume_all(self):
        stops.resume(self.store, self.limits)

    def delete_person(self, contact_id: str):
        """The owner removes someone's data at their request. Refused while they have an open load or trip. Done by the worker, moments later."""
        erase.request(self.store, contact_id)
        if self.worker:
            erase.process(self.store)

    def pending_approvals(self) -> list[dict]:
        return self.store.rows("SELECT * FROM approvals WHERE status='pending' ORDER BY rowid")

    def alerts(self) -> list[dict]:
        return self.store.rows("SELECT * FROM alerts WHERE status='open' ORDER BY seq")

    def add_note(self, text: str) -> str:
        """A lasting instruction from the broker, shown to the agent on every load. Not a tool: nobody else can write one."""
        with self.store.tx():
            note_id = self.store.next_id("N")
            self.store.insert("notes", id=note_id, text=text, created_at=self.store.now())
            self.store.event(None, "note_added", note_id=note_id, text=text)
        return note_id

    def remove_note(self, note_id: str):
        with self.store.tx():
            self.store.update("notes", "id", note_id, removed_at=self.store.now())
            self.store.event(None, "note_removed", note_id=note_id)

    def notes(self) -> list[dict]:
        return self.store.notes()

    def usage(self, load_id: str) -> dict:
        """What the AI used on one load. Cost is in US dollars, as reported by the gateway."""
        rows = self.store.rows("SELECT * FROM model_calls WHERE load_id=?", load_id)
        total = lambda key: sum(r[key] or 0 for r in rows)
        return {"calls": len(rows), "tokens": total("tokens"), "cached": total("cached"), "cost": float(total("cost")), "seconds": float(total("seconds")),
                "models": dict(Counter(r["model"] for r in rows))}

    def run(self):
        """Do everything that is due now, then return."""
        self._flush()
        erase.process(self.store)
        read_waiting(self)
        delivery.watch(self)
        trips.watch(self)
        while load_id := self._next_load():
            try:
                self._wake_and_run(load_id)
            except Exception as e:  # a bug must stop this load only, and be visible
                self.crashed(load_id, e)
            delivery.watch(self)  # the agent may just have saved that the load is delivered
            self._flush()
            erase.process(self.store)

    # --- routing --------------------------------------------------------
    def _route(self, contact: dict, reply_to: Optional[str], text: str = "", media: Optional[Media] = None) -> Optional[str]:
        s = self.store
        if contact["kind"] == "shipper":
            about_trip, trip_load = trips.of_shipper(s, contact["id"], text, media, reply_to)
            if about_trip:
                return trip_load
            for load in s.rows("SELECT * FROM loads WHERE shipper_id=? ORDER BY rowid DESC", contact["id"]):
                if load["status"] in OPEN:
                    return load["id"]
            load_id = s.next_id("L")
            s.insert("loads", id=load_id, shipper_id=contact["id"], status=LoadStatus.INQUIRY_RECEIVED.value, created_at=s.now())
            s.event(load_id, "load_created", shipper_id=contact["id"])
            return load_id
        mine = [l["id"] for l in s.rows("SELECT * FROM loads ORDER BY rowid") if
                (l["status"] in SOURCING and contact["id"] in s.asked_transporters(l["id"]))
                or (l["status"] in IN_PROGRESS and s.trip(l["id"])["transporter_id"] == contact["id"])]
        return trips.of_transporter(s, contact["id"], mine, text, reply_to, media)

    # --- the loop -------------------------------------------------------
    @staticmethod
    def _unfinished(transcript: list[dict]) -> bool:
        return bool(transcript) and (transcript[-1]["role"] != "assistant" or bool(transcript[-1].get("tool_calls")))

    def _next_load(self) -> Optional[str]:
        if stops.ai_stopped(self.store, self.limits):
            return None
        now = self.store.now()
        for load in self.store.rows("SELECT * FROM loads WHERE held IS NULL AND status!='CLOSED' AND (retry_at IS NULL OR retry_at<=?) ORDER BY rowid", now):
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
            if self.store.load(load_id)["held"]:  # the broker cancelled it while the model was thinking
                return
            if not self._finish_tool_calls(load_id):
                return
            if self._only_waiting(load_id):
                with self.store.tx():
                    self.store.append_transcript(load_id, {"role": "assistant", "content": "Waiting."})
                    self._never_forget(load_id)
                return
            load = self.store.load(load_id)
            if load["tokens_used"] >= self.budget(load):
                return self.hold(load_id, "This load used up its AI budget.")
            if stops.ai_stopped(self.store, self.limits):
                return
            messages = [{"role": "system", "content": instructions(load["status"])}, *fit(self.store.transcript(load_id), self.limits.context_tokens)]
            try:
                reply = self.model.complete(messages, self.registry.schemas(load["status"]))
            except ModelError as e:
                with self.store.tx():
                    self.store.model_used(load_id, "agent", *e.wasted)
                return self._model_failed(load, str(e))
            with self.store.tx():
                self.store.append_transcript(load_id, reply.message)
                self.store.model_used(load_id, "agent", reply)
                self.store.update("loads", "id", load_id, failures=0, retry_at=None)
                if load["failures"]:
                    self.store.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind='model'", (load_id,))
                if not reply.message.get("tool_calls"):
                    self._never_forget(load_id)
        if self._finish_tool_calls(load_id):
            self.hold(load_id, f"The agent took {self.limits.steps_per_wake} steps without finishing.")

    def _only_waiting(self, load_id: str) -> bool:
        """Whether the last step left nothing to do now: it set a reminder, or looked at the load again and saw no change.

        Some models never stop by themselves here; they look again and again until the step limit pauses the load."""
        steps, results = [], {}
        for m in reversed(self.store.transcript(load_id)):
            if m["role"] == "user" or len(steps) == 2:
                break
            if m["role"] == "tool":
                results[m["tool_call_id"]] = json.loads(m["content"])
            elif m.get("tool_calls"):
                steps.append([(c["function"]["name"], results[c["id"]]) for c in m["tool_calls"]])
        if not steps or not all(r["ok"] for _, r in steps[0]):
            return False
        return any(name == "schedule_follow_up" for name, _ in steps[0]) or (len(steps) == 2 and steps[0] == steps[1] and {name for name, _ in steps[0]} == {"get_load"})

    def _never_forget(self, load_id: str):
        """The turn is over. An open load needs a reminder, a card or an alert waiting; otherwise nothing would ever wake it again.

        Such a load is looked at once more a little later. If the agent then does nothing at all, the broker is told.
        """
        s, load = self.store, self.store.load(load_id)
        if load["held"] or load["status"] not in OPEN:
            return
        if (s.row("SELECT 1 FROM wakeups WHERE load_id=? AND kind!='nothing_planned' AND status='pending'", load_id)
                or s.row("SELECT 1 FROM approvals WHERE load_id=? AND status='pending'", load_id)
                or s.row("SELECT 1 FROM alerts WHERE load_id=? AND kind!='forgotten' AND status='open'", load_id)):
            s.db.execute("UPDATE wakeups SET status='cancelled' WHERE load_id=? AND kind='nothing_planned' AND status='pending'", (load_id,))
            s.db.execute("UPDATE alerts SET status='resolved' WHERE load_id=? AND kind='forgotten' AND status='open'", (load_id,))
            return
        if s.row("SELECT 1 FROM wakeups WHERE load_id=? AND kind='nothing_planned' AND status='pending'", load_id):
            return
        update = json.loads(next(m for m in reversed(s.transcript(load_id)) if m["role"] == "user")["content"])
        if any(e["kind"] == "nothing_planned" for e in update.get("events", [])):
            asked = s.row("SELECT due_at FROM wakeups WHERE load_id=? AND kind='nothing_planned' AND status='done' ORDER BY seq DESC", load_id)
            if not s.row("SELECT 1 FROM messages WHERE load_id=? AND direction='out' AND created_at>=?", load_id, asked["due_at"]):
                return s.alert(load_id, "forgotten", "The agent has nothing planned for this load, so it is standing still. Tell the agent what to do next, or cancel the load.")
        due = self.limits.send_time(self.clock() + timedelta(minutes=self.limits.check_after_minutes))
        s.wake(load_id, "nothing_planned", {"reason": "This load is open but has no reminder, approval card or alert. Take the next step, set a reminder, or tell the broker."},
               due.astimezone(timezone.utc).isoformat(timespec="seconds"))

    def _finish_tool_calls(self, load_id: str) -> bool:
        """Runs tool calls that have no result yet. False when the model has ended its turn, or sending is paused; then they run after resuming.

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
                if stops.paused(self.store):
                    return False
                name, args = c["function"]["name"], c["function"]["arguments"]
                # An outside tool changes nothing here, so it runs first: a slow one must not lock the database.
                answer = self.registry.call(self.store, load_id, name, args) if self.registry.is_outside(name) else None
                with self.store.tx():
                    result = answer or self.registry.call(self.store, load_id, name, args)
                    self.store.append_transcript(load_id, {"role": "tool", "tool_call_id": c["id"], "content": json.dumps(result, ensure_ascii=False)})
                    approvals.expire_stale(self.store, self.registry, load_id)
            return True
        return False

    def budget(self, load: dict) -> int:
        return load["token_budget"] or self.limits.tokens_per_load

    def hold(self, load_id: str, reason: str):
        with self.store.tx():
            if self.store.load(load_id)["held"]:
                return
            self.store.update("loads", "id", load_id, held=reason)
            self.store.alert(load_id, "held", reason + " It is paused until you resume it.")

    def crashed(self, load_id: str, e: Exception):
        self.store.event(load_id, "internal_error", error=repr(e))
        self.hold(load_id, f"Something went wrong inside the app ({type(e).__name__}).")

    def _model_failed(self, load: dict, reason: str):
        failures = load["failures"] + 1
        wait = min(5 * 2 ** (failures - 1), 60)
        with self.store.tx():
            if self.store.load(load["id"])["held"]:
                return
            retry = self.clock() + timedelta(minutes=wait)
            self.store.update("loads", "id", load["id"], failures=failures, retry_at=retry.isoformat(timespec="seconds"))
            self.store.event(load["id"], "model_failed", reason=reason, retry_in_minutes=wait)
            if failures == 1:
                self.store.alert(load["id"], "model", f"The AI is not available, so this load is waiting. It will retry by itself. {reason}")

    # --- sending --------------------------------------------------------
    def _flush(self):
        if not self.worker:
            return
        s, held = self.store, False
        for m in s.rows("SELECT * FROM messages WHERE direction='out' AND status='queued' AND send_after<=? ORDER BY seq", s.now()):
            now = self.clock()
            if m["kind"] != "approved" and (due := self.limits.send_time(now)) > now:  # held back until night fell
                s.update("messages", "id", m["id"], send_after=due.astimezone(timezone.utc).isoformat(timespec="seconds"))
                continue
            # Saved first: a crash from here on is never re-sent. A message cancelled or paused a moment ago is left alone.
            if not s.db.execute(f"UPDATE messages SET status='sending' WHERE id=? AND status='queued' AND {stops.NOT_PAUSED}", (m["id"],)).rowcount:
                continue
            try:
                contact = s.contact(m["contact_id"])
                if contact["opted_out"]:
                    raise ChannelError("They asked not to be contacted on WhatsApp. Please call them.")
                day = getattr(self.channel, "reply_window", None)
                if not day or window.is_open(s, contact["id"], day):
                    sent_as = self.channel.send(contact["phone"], m["text"], m["id"])
                elif not getattr(self.channel, "templates", False):
                    raise ChannelError(window.CLOSED)
                elif m["template"]:
                    sent_as = self.channel.send_template(contact["phone"], m["template"]["name"], m["template"]["params"], m["id"])
                else:
                    with s.tx():
                        window.hold(s, m, self.channel.business, self.limits)
                    held = True
                    continue
            except MaybeSent as e:
                with s.tx():
                    self._unsure(m, str(e))
                continue
            except ChannelError as e:
                with s.tx():
                    s.update("messages", "id", m["id"], status="failed")
                    if m["kind"] == "opener":
                        window.not_asked(s, m)
                    s.alert(m["load_id"], "send_failed", f"Message {m['id']} to {m['contact_id']} was not delivered: {e}")
                continue
            with s.tx():
                s.update("messages", "id", m["id"], status="sent", external_id=sent_as)
                s.event(m["load_id"], "message_sent", message_id=m["id"])
        if held:
            self._flush()  # the request to reply, which was just written

    def _recover_sends(self):
        s = self.store
        with s.tx():
            for m in s.rows("SELECT * FROM messages WHERE status='sending'"):
                self._unsure(m, "The app stopped while sending.")

    def _unsure(self, m: dict, why: str):
        self.store.update("messages", "id", m["id"], status="unknown")
        self.store.alert(m["load_id"], "send_unknown", f"{why} Message {m['id']} to {m['contact_id']} may not have gone out. Check WhatsApp before sending it again.")
