import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings


logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    pass


def send_password_reset_code(email: str, code: str) -> None:
    settings = get_settings()
    if not all(
        (
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
        )
    ):
        raise EmailDeliveryError("SMTP is not configured")

    message = EmailMessage()
    message["Subject"] = "Your Synaptra password reset code"
    message["From"] = settings.smtp_from_email
    message["To"] = email
    message.set_content(
        f"Your Synaptra password reset code is {code}. "
        f"It expires in {settings.password_reset_code_ttl_minutes} minutes."
    )

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)
    except (smtplib.SMTPException, TimeoutError, OSError) as exc:
        logger.error("SMTP could not deliver password reset email (%s)", type(exc).__name__)
        raise EmailDeliveryError("SMTP could not deliver the reset code") from exc
