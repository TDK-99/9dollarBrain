"""Provider-agnostic e-mail sending over SMTP (adapted from SnapplAI's smtp.py).

Configuration comes from the environment, already loaded by the caller:
    SMTP_HOST      default smtp.gmail.com
    SMTP_PORT      default 465 (implicit SSL); any other port uses STARTTLS (e.g. 587)
    SMTP_USER      sender address and login (required)
    SMTP_PASSWORD  password or app password (required)
    SMTP_TO        recipient, default SMTP_USER (send to yourself)
"""

import os
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

SSL_PORT = 465


@dataclass(frozen=True)
class Attachment:
    filename: str
    content: bytes
    maintype: str = "application"
    subtype: str = "octet-stream"


def smtp_settings() -> dict:
    """Read the SMTP settings; raise naming the missing keys, never their values."""
    missing = [key for key in ("SMTP_USER", "SMTP_PASSWORD") if not os.getenv(key)]
    if missing:
        raise RuntimeError(f"Missing environment variable(s): {', '.join(missing)}")
    user = os.environ["SMTP_USER"]
    return {
        "host": os.getenv("SMTP_HOST") or "smtp.gmail.com",
        "port": int(os.getenv("SMTP_PORT") or SSL_PORT),
        "user": user,
        "password": os.environ["SMTP_PASSWORD"],
        "to": os.getenv("SMTP_TO") or user,
    }


def send_email(subject: str, body: str, attachments: list[Attachment] | None = None) -> str:
    """Send a plain-text e-mail with optional attachments; return the recipient.

    Errors are raised to the caller, not swallowed.
    """
    settings = smtp_settings()
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings["user"]
    msg["To"] = settings["to"]
    msg.set_content(body)
    for attachment in attachments or []:
        msg.add_attachment(
            attachment.content,
            maintype=attachment.maintype,
            subtype=attachment.subtype,
            filename=attachment.filename,
        )

    if settings["port"] == SSL_PORT:
        with smtplib.SMTP_SSL(settings["host"], settings["port"]) as server:
            server.login(settings["user"], settings["password"])
            server.send_message(msg)
    else:
        with smtplib.SMTP(settings["host"], settings["port"]) as server:
            server.starttls()
            server.login(settings["user"], settings["password"])
            server.send_message(msg)
    return settings["to"]
