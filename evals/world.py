"""A pretend day: one harness, simulated WhatsApp and a clock the test controls."""
from datetime import datetime, timedelta, timezone
from functools import cache

from harness.channels import templates
from harness.channels.simulated import SimulatedWhatsApp
from harness.memory.directory import seed_transporters
from harness.memory.store import Store
from harness.policy.limits import Limits
from harness.runtime.harness import Harness
from harness.tools import mcp

outside_tools = cache(mcp.from_file)


class RealRules(SimulatedWhatsApp):
    """Simulated, but with WhatsApp's own rule: after 24 hours of silence only templates may be sent."""
    reply_window, templates, business = timedelta(hours=24), True, "Asha Freight"

    def send_template(self, phone, name, params, key):
        self.sent.append({"phone": phone, "text": templates.render(name, params), "key": key, "template": name})
        return f"sim.{key}"


class World:
    def __init__(self, model, path, limits=Limits()):
        self.t = datetime(2026, 1, 5, 5, 30, tzinfo=timezone.utc)  # 11:00 IST
        self.model, self.path, self.limits, self.channel, self.h = model, path, limits, SimulatedWhatsApp(), None
        self.rejected = []
        self.restart()

    def restart(self):
        if self.h:
            self.h.store.close()
        store = Store(self.path, lambda: self.t)
        seed_transporters(store)
        tools, problems = outside_tools()
        self.h = Harness(store, self.model, self.channel, lambda: self.t, self.limits, tools, problems)

    def say(self, phone, text, media=None, reply_to=None):
        self.h.receive(phone, text, media=media, reply_to=reply_to)
        self.h.run()

    def wait(self, **kw):
        self.t += timedelta(**kw)
        self.h.run()

    def sent(self, phone):
        return [m["text"] for m in self.channel.sent if m["phone"] == phone]

    def quotes(self):
        return self.h.store.rows("SELECT * FROM quotes")

    def trip(self):
        return self.h.store.row("SELECT * FROM trips")

    def load(self):
        return self.h.store.row("SELECT * FROM loads ORDER BY rowid LIMIT 1")

    def stalled(self):
        return [a["reason"] for a in self.h.alerts() if a["kind"] in ("held", "model", "forgotten")]
