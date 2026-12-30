"""Outgoing email over SMTP."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

from app.config import settings

log = logging.getLogger("nexscholar.email")


def _deliver(msg: EmailMessage) -> None:
    tls = ssl.create_default_context()
    if settings.smtp_port == 465:
        server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15, context=tls)
    else:
        server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
    with server:
        if settings.smtp_port != 465 and settings.smtp_starttls:
            server.starttls(context=tls)
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.send_message(msg)


async def send(to: str, subject: str, body: str) -> str:
    """Send a plain-text message. Returns 'sent', 'failed' or 'not_configured'; never raises."""
    if not settings.smtp_configured:
        if settings.environment == "development":
            log.warning("SMTP is not configured. Development copy for %s: %s\n%s", to, subject, body)
        return "not_configured"
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.email_from, to, subject
    msg.set_content(body)
    try:
        await run_in_threadpool(_deliver, msg)
    except (OSError, smtplib.SMTPException):
        log.exception("could not send email")
        return "failed"
    return "sent"
