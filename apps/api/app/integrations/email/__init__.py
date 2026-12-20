"""Outgoing email over SMTP. Synchronous, because only background workers send it."""

import smtplib
import ssl
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader

from app.core.config import Settings

TIMEOUT_SECONDS = 15
# For Celery tasks that send email: try again for about ten minutes when the server fails.
EMAIL_TASK_OPTIONS: dict[str, Any] = {
    "ignore_result": True,
    "autoretry_for": (smtplib.SMTPException, OSError),
    "retry_backoff": 10,
    "max_retries": 6,
}

_templates = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True
)


@dataclass(frozen=True, slots=True)
class Email:
    """What to say. The layout is the same for every message."""

    to: str
    subject: str
    paragraphs: tuple[str, ...]
    action_label: str
    action_url: str
    footnote: str


def send_email(settings: Settings, email: Email) -> None:
    message = render_email(settings, email)
    context = ssl.create_default_context()
    server: smtplib.SMTP
    if settings.smtp_security == "tls":
        server = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS, context=context
        )
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT_SECONDS)
    with server:
        if settings.smtp_security == "starttls":
            server.starttls(context=context)
        if settings.smtp_username and settings.smtp_password:
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)


def render_email(settings: Settings, email: Email) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = email.subject
    message["From"] = Address(settings.app_name, addr_spec=settings.email_from)
    message["To"] = email.to
    text = [*email.paragraphs, f"{email.action_label}:\n{email.action_url}", email.footnote]
    message.set_content("\n\n".join(text) + "\n")
    html = _templates.get_template("layout.html").render(app_name=settings.app_name, email=email)
    message.add_alternative(html, subtype="html")
    return message
