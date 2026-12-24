class SimulatedWhatsApp:
    """Keeps messages in memory instead of sending them."""

    def __init__(self, on_send=None):
        self.sent: list[dict] = []
        self.on_send = on_send

    def send(self, phone: str, text: str, key: str) -> str:
        self.sent.append({"phone": phone, "text": text, "key": key})
        if self.on_send:
            self.on_send(phone, text)
        return f"sim.{key}"
