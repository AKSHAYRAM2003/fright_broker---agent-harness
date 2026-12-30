"""Sends the few emails the app needs, through any mail provider. Without MAIL_HOST and SITE_URL in .env none are sent.

  MAIL_HOST=smtp.example.com   MAIL_PORT=587   MAIL_USER=...   MAIL_PASSWORD=...   MAIL_FROM=HappyFreight <hello@example.com>
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Callable, Optional

log = logging.getLogger("harness.mail")


def from_env(env) -> Optional[Callable[[str, str, str], None]]:
    host, sender, site = env.get("MAIL_HOST"), env.get("MAIL_FROM"), env.get("SITE_URL")
    if not (host and sender and site):
        return None
    port = int(env.get("MAIL_PORT") or 587)

    def send(to: str, subject: str, text: str):
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = sender, to, subject
        m.set_content(text)
        try:
            secure = ssl.create_default_context()
            with (smtplib.SMTP_SSL(host, port, timeout=20, context=secure) if port == 465 else smtplib.SMTP(host, port, timeout=20)) as s:
                if port != 465:
                    s.starttls(context=secure)
                if env.get("MAIL_USER"):
                    s.login(env["MAIL_USER"], env.get("MAIL_PASSWORD", ""))
                s.send_message(m)
        except (OSError, smtplib.SMTPException) as e:
            log.error("an email could not be sent: %s", type(e).__name__)  # never to whom: that is a person's data
    return send
