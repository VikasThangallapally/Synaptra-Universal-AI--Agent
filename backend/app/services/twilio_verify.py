import logging

from twilio.base.exceptions import TwilioException
from twilio.rest import Client

from app.config import get_settings


logger = logging.getLogger(__name__)


class OTPProviderError(RuntimeError):
    pass


def _verify_service():
    settings = get_settings()
    if not all(
        (
            settings.twilio_account_sid,
            settings.twilio_auth_token,
            settings.twilio_verify_service_sid,
        )
    ):
        raise OTPProviderError("Twilio Verify is not configured")
    client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
    return client.verify.v2.services(settings.twilio_verify_service_sid)


def send_sms_verification(phone_number: str) -> None:
    try:
        verification = _verify_service().verifications.create(
            to=phone_number,
            channel="sms",
        )
    except TwilioException as exc:
        logger.error("Twilio Verify could not send an SMS (%s)", type(exc).__name__)
        raise OTPProviderError("Twilio Verify could not send an SMS") from exc
    if verification.status != "pending":
        raise OTPProviderError("Twilio Verify did not start an SMS verification")


def check_sms_verification(phone_number: str, code: str) -> bool:
    try:
        verification = _verify_service().verification_checks.create(
            to=phone_number,
            code=code,
        )
    except TwilioException as exc:
        logger.error("Twilio Verify could not check an SMS code (%s)", type(exc).__name__)
        raise OTPProviderError("Twilio Verify could not check the code") from exc
    return verification.status == "approved"
