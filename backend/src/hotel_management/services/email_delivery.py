import smtplib
from email.message import EmailMessage

from hotel_management.core.config import Settings


class EmailDeliveryUnavailable(Exception):
    pass


def send_email_message(message: EmailMessage, settings: Settings) -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise EmailDeliveryUnavailable("SMTP delivery is not configured.")
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password or "")
            smtp.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        smtp.ehlo()
        smtp.starttls()
        smtp.ehlo()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password or "")
        smtp.send_message(message)
