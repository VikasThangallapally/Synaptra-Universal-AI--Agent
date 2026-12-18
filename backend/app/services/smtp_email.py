import logging
import smtplib
from email.message import EmailMessage

from app.config import get_settings


logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    def __init__(self, public_detail: str, log_detail: str | None = None):
        super().__init__(public_detail)
        self.public_detail = public_detail
        self.log_detail = log_detail or public_detail


def send_password_reset_code(email: str, code: str) -> None:
    settings = get_settings()
    if not all(
        (
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
        )
    ):
        raise EmailDeliveryError(
            "Gmail SMTP is not configured.",
            "SMTP username, password, or from address is missing",
        )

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
    except smtplib.SMTPAuthenticationError as exc:
        logger.error("Gmail SMTP authentication failed (%s)", type(exc).__name__)
        raise EmailDeliveryError(
            "Gmail rejected the SMTP credentials. Use a Gmail app password.",
            f"SMTP authentication failed: {type(exc).__name__}",
        ) from exc
    except smtplib.SMTPRecipientsRefused as exc:
        logger.error("Gmail SMTP rejected the recipient (%s)", type(exc).__name__)
        raise EmailDeliveryError(
            "The recipient email address was rejected.",
            f"SMTP recipient refused: {type(exc).__name__}",
        ) from exc
    except (smtplib.SMTPConnectError, TimeoutError, OSError) as exc:
        logger.error("Could not connect to Gmail SMTP (%s)", type(exc).__name__)
        raise EmailDeliveryError(
            "Could not connect to Gmail SMTP.",
            f"SMTP connection failed: {type(exc).__name__}",
        ) from exc
    except smtplib.SMTPException as exc:
        logger.error("Gmail SMTP delivery failed (%s)", type(exc).__name__)
        raise EmailDeliveryError(
            "Gmail SMTP could not deliver the reset code.",
            f"SMTP delivery failed: {type(exc).__name__}",
        ) from exc


def test_smtp_connection() -> str:
    settings = get_settings()
    if not all(
        (
            settings.smtp_username,
            settings.smtp_password,
            settings.smtp_from_email,
        )
    ):
        raise EmailDeliveryError(
            "Gmail SMTP is not configured.",
            "SMTP username, password, or from address is missing",
        )
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            smtp.login(settings.smtp_username, settings.smtp_password)
        return "authenticated"
    except smtplib.SMTPAuthenticationError as exc:
        raise EmailDeliveryError(
            "Gmail rejected the SMTP credentials.",
            f"SMTP authentication failed: {type(exc).__name__}",
        ) from exc
    except (smtplib.SMTPConnectError, TimeoutError, OSError) as exc:
        raise EmailDeliveryError(
            "Could not connect to Gmail SMTP.",
            f"SMTP connection failed: {type(exc).__name__}",
        ) from exc
    except smtplib.SMTPException as exc:
        raise EmailDeliveryError(
            "Gmail SMTP authentication could not be completed.",
            f"SMTP test failed: {type(exc).__name__}",
        ) from exc
