"""SMS kupitia Africa's Talking Bulk API.

Endpoint: POST https://api.africastalking.com/version1/messaging/bulk
Headers: apiKey, Content-Type: application/json
Body (JSON): username, message, senderId, phoneNumbers (list)

Env vars:
    AT_USERNAME=Kubdportal
    AT_API_KEY=atsk_xxx...
    AT_SENDER_ID=KUBADPORTAL
"""
import logging

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = 15.0
_MAX_PER_REQUEST = 100
_BULK_ENDPOINT = "https://api.africastalking.com/version1/messaging/bulk"


def sms_enabled() -> bool:
    return bool(settings.at_api_key.strip()) and bool(settings.at_username.strip())


def _headers() -> dict:
    return {
        "apiKey": settings.at_api_key.strip(),
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _normalize_phone(phone: str) -> str | None:
    """Geuza namba kuwa +255XXXXXXXXX."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) == 10 and digits.startswith("0"):
        digits = "255" + digits[1:]
    elif len(digits) == 9:
        digits = "255" + digits
    if len(digits) != 12 or not digits.startswith("255"):
        return None
    return "+" + digits


def _post_bulk(numbers: list[str], message: str) -> httpx.Response | None:
    if not numbers or not message:
        return None
    body = {
        "username": settings.at_username.strip(),
        "message": message[:480],
        "phoneNumbers": numbers,
    }
    sender = settings.at_sender_id.strip()
    if sender:
        body["senderId"] = sender

    with httpx.Client(timeout=_TIMEOUT) as client:
        return client.post(_BULK_ENDPOINT, json=body, headers=_headers())


def _count_sent(resp: httpx.Response, label: str) -> int:
    if resp.status_code not in (200, 201):
        logger.warning("AT %s HTTP %s → %s", label, resp.status_code, resp.text[:300])
        return 0
    payload = resp.json().get("SMSMessageData", {})
    sent = 0
    for r in payload.get("Recipients", []):
        code = r.get("statusCode")
        if code in (100, 101, 102) or r.get("status") == "Success":
            sent += 1
        else:
            logger.warning("AT %s imekataliwa → %s: statusCode=%s status=%s",
                           label, r.get("number"), code, r.get("status"))
    if sent == 0:
        logger.warning("AT %s haikutuma: %s", label, payload.get("Message"))
    else:
        logger.info("AT %s: %s", label, payload.get("Message", f"sent {sent}"))
    return sent


def send_sms(phone: str, message: str, limit: int = 480) -> bool:
    """Tuma SMS moja."""
    if not sms_enabled():
        logger.info("SMS imezimwa — skip kwa %s", phone)
        return False
    number = _normalize_phone(phone)
    if not number:
        logger.warning("SMS skip — namba si sahihi: %s", phone)
        return False
    try:
        resp = _post_bulk([number], message[:limit])
        return resp is not None and _count_sent(resp, "SMS") > 0
    except Exception as e:
        logger.exception("SMS error → %s: %s", number, e)
        return False


def send_bulk_sms(phones: list[str], message: str) -> int:
    """Tuma SMS kwa watu wengi (makundi ya 100)."""
    if not sms_enabled() or not phones or not message:
        return 0
    numbers = [n for p in phones if (n := _normalize_phone(p)) is not None]
    if not numbers:
        return 0
    sent = 0
    for i in range(0, len(numbers), _MAX_PER_REQUEST):
        batch = numbers[i: i + _MAX_PER_REQUEST]
        try:
            resp = _post_bulk(batch, message)
            if resp is None:
                continue
            sent += _count_sent(resp, f"bulk batch {i // _MAX_PER_REQUEST + 1}")
        except Exception as e:
            logger.exception("AT bulk error (batch %d): %s", i, e)
    return sent


def get_at_balance() -> float | None:
    """Rudisha salio la AT account (USD). None kama imeshindikana."""
    if not sms_enabled():
        return None
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://api.africastalking.com/version1/user",
                params={"username": settings.at_username.strip()},
                headers=_headers(),
            )
            if resp.status_code == 200:
                balance_str = resp.json().get("UserData", {}).get("balance", "")
                # Format: "USD -14.0000" or "KES 100.00"
                parts = balance_str.strip().split()
                if parts:
                    return float(parts[-1])
    except Exception as e:
        logger.warning("AT balance check imeshindikana: %s", e)
    return None


def notify_user(phone: str, sms_text: str, wa_template: str = "", wa_params: list[str] | None = None) -> None:
    send_sms(phone, sms_text)
