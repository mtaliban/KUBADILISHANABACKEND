"""SMS kupitia Africa's Talking — kuwaarifu watumiaji kwenye simu zao.

Inatumia REST API ya Africa's Talking v1:
    POST https://api.africastalking.com/version1/messaging
    header: apiKey
    body (form): username, to, message, from

Ikiwa AT_API_KEY haijawekwa → SMS hazitumi (haivunjiki).

Mfano wa .env:
    AT_USERNAME=Kubdportal
    AT_API_KEY=atsk_xxxxxxxxxxxxxxxxxxxxxxxx
    AT_SENDER_ID=KUBADPORTAL
    AT_BASE_URL=https://api.africastalking.com
"""
import logging

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = 15.0
_MAX_PER_REQUEST = 100  # AT inakubali namba nyingi kwa ombi moja (comma-separated)
_DEFAULT_BASE = "https://api.africastalking.com"


def sms_enabled() -> bool:
    return bool(settings.at_api_key.strip()) and bool(settings.at_username.strip())


def _endpoint() -> str:
    base = (settings.at_base_url.strip() or _DEFAULT_BASE).rstrip("/")
    return f"{base}/version1/messaging"


def _headers() -> dict:
    return {
        "apiKey": settings.at_api_key.strip(),
        "Accept": "application/json",
        "Content-Type": "application/x-www-form-urlencoded",
    }


def _normalize_phone(phone: str) -> str | None:
    """Geuza namba kuwa format ya Africa's Talking: +255XXXXXXXXX."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10 and digits.startswith("0"):
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    if len(digits) != 12 or not digits.startswith("255"):
        return None
    return "+" + digits


def _post(numbers: list[str], message: str, limit: int = 160) -> httpx.Response | None:
    if not numbers or not message:
        return None

    data = {
        "username": settings.at_username.strip(),
        "to": ",".join(numbers),
        "message": message[:limit],
    }
    sender = settings.at_sender_id.strip()
    if sender:
        # Bila `from`, AT hurejesha 401 bandia kwenye akaunti za Tanzania.
        data["from"] = sender

    with httpx.Client(timeout=_TIMEOUT) as client:
        return client.post(_endpoint(), data=data, headers=_headers())


def _count_sent(resp: httpx.Response, label: str) -> int:
    # AT hurudisha 201 kwa SMS iliyopokelewa, 200 kwa baadhi ya kesi.
    if resp.status_code not in (200, 201):
        logger.warning("AT %s HTTP %s → %s", label, resp.status_code, resp.text[:200])
        return 0

    payload = resp.json().get("SMSMessageData", {})
    sent = 0
    for recipient in payload.get("Recipients", []):
        if recipient.get("statusCode") == 100 or recipient.get("status") == "Success":
            sent += 1
        else:
            logger.warning(
                "AT %s imekataliwa → %s: %s",
                label,
                recipient.get("number"),
                recipient.get("status"),
            )
    if sent == 0:
        logger.warning("AT %s haikutuma: %s", label, payload.get("Message"))
    return sent


def send_sms(phone: str, message: str, limit: int = 160) -> bool:
    """Tuma SMS moja kwa namba ya Tanzania (`limit` = urefu wa maandishi)."""
    if not sms_enabled():
        logger.info("SMS imezimwa — skip kwa %s", phone)
        return False
    if not message or not phone:
        return False

    number = _normalize_phone(phone)
    if not number:
        logger.warning("SMS skip — namba si sahihi: %s", phone)
        return False

    try:
        resp = _post([number], message, limit)
        if resp is None:
            return False
        return _count_sent(resp, "SMS") > 0
    except Exception as e:
        logger.exception("SMS error → %s: %s", number, e)
        return False


def notify_user(phone: str, sms_text: str, wa_template: str = "", wa_params: list[str] | None = None) -> None:
    """Mwasilishe ujumbe kwa mtumiaji kwa SMS.

    WhatsApp haitumiki kwa sasa. Parameters za WhatsApp zinabaki kwa
    backward compatibility, lakini hazitumiki.
    """
    send_sms(phone, sms_text)


def send_bulk_sms(phones: list[str], message: str) -> int:
    """Tuma SMS kwa watu wengi (makundi ya 100 kwa ombi moja)."""
    if not sms_enabled() or not phones or not message:
        return 0

    numbers = [n for p in phones if (n := _normalize_phone(p)) is not None]
    if not numbers:
        return 0

    sent = 0
    for i in range(0, len(numbers), _MAX_PER_REQUEST):
        batch = numbers[i : i + _MAX_PER_REQUEST]
        try:
            resp = _post(batch, message)
            if resp is None:
                continue
            sent += _count_sent(resp, f"bulk batch {i}")
        except Exception as e:
            logger.exception("AT bulk error (batch %d): %s", i, e)

    return sent
