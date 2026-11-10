"""SMS na WhatsApp kupitia NextSMS — kuwaarifu watumiaji kwenye simu zao.

Inatumia REST API ya NextSMS v2 (https://messaging-service.co.tz).
Ikiwa NEXTSMS_API_TOKEN haijawekwa → SMS/WhatsApp hazitumi (haivunjiki).

Mfano wa .env:
    NEXTSMS_API_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxx
    NEXTSMS_SENDER_ID=KUBADPORTAL
    NEXTSMS_WHATSAPP_ACCOUNT=KubadilishanaWA   # tupu = WhatsApp imezimwa
"""
import logging

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

_BASE = "https://messaging-service.co.tz"
_SMS_ENDPOINT = f"{_BASE}/api/sms/v2/text/single"
_WA_ENDPOINT  = f"{_BASE}/api/whatsapp/v2/text/single"
_TIMEOUT = 10.0


def sms_enabled() -> bool:
    return bool(settings.nextsms_api_token.strip())


def whatsapp_enabled() -> bool:
    return bool(settings.nextsms_api_token.strip()) and bool(settings.nextsms_whatsapp_account.strip())


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.nextsms_api_token.strip()}",
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def _normalize_phone(phone: str) -> str | None:
    """Geuza namba kuwa format ya NextSMS: 255XXXXXXXXX (bila +)."""
    digits = phone.strip().replace(" ", "").replace("-", "")
    if digits.startswith("+255"):
        digits = digits[1:]
    elif digits.startswith("0") and len(digits) == 10:
        digits = "255" + digits[1:]
    if not digits.startswith("255") or len(digits) != 12:
        return None
    return digits


def send_sms(phone: str, message: str) -> bool:
    """Tuma SMS ya internet moja kwa namba ya Tanzania."""
    if not sms_enabled():
        logger.info("SMS imezimwa — skip kwa %s", phone)
        return False
    if not message or not phone:
        return False

    number = _normalize_phone(phone)
    if not number:
        logger.warning("SMS skip — namba si sahihi: %s", phone)
        return False

    body = {
        "from": settings.nextsms_sender_id.strip() or "NEXTSMS",
        "to": number,
        "text": message[:160],
    }
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.post(_SMS_ENDPOINT, json=body, headers=_headers())

        if resp.status_code != 200:
            logger.warning("NextSMS HTTP %s → %s (to %s)", resp.status_code, resp.text[:200], number)
            return False

        messages = resp.json().get("messages", [])
        if not messages:
            logger.warning("NextSMS jibu tupu kwa %s", number)
            return False

        status = messages[0].get("status", {})
        if status.get("groupName") == "REJECTED":
            logger.warning("NextSMS REJECTED → %s: %s", number, status.get("name"))
            return False

        logger.info("SMS ✓ → %s (%s)", number, status.get("name", "PENDING"))
        return True

    except Exception as e:
        logger.exception("SMS error → %s: %s", number, e)
        return False


def send_whatsapp(phone: str, template: str, params: list[str]) -> bool:
    """Tuma WhatsApp template message kupitia NextSMS.

    Inahitaji:
    - NEXTSMS_WHATSAPP_ACCOUNT imewekwa kwenye .env
    - Template imeidhinishwa na Meta kwenye NextSMS dashboard
    - params = orodha ya maneno ya kujaza kwenye {{1}}, {{2}}, ...
    """
    if not whatsapp_enabled():
        logger.info("WhatsApp imezimwa — skip kwa %s", phone)
        return False
    if not phone or not template:
        return False

    number = _normalize_phone(phone)
    if not number:
        logger.warning("WhatsApp skip — namba si sahihi: %s", phone)
        return False

    body = {
        "account": settings.nextsms_whatsapp_account.strip(),
        "template": template,
        "to": [int(number)],
        "personalisation": [{f"param{i+1}": v for i, v in enumerate(params)}],
    }
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.post(_WA_ENDPOINT, json=body, headers=_headers())

        if resp.status_code != 200:
            logger.warning("WhatsApp HTTP %s → %s (to %s)", resp.status_code, resp.text[:200], number)
            return False

        messages = resp.json().get("messages", [])
        if not messages:
            return False

        status = messages[0].get("status", {})
        if status.get("groupName") == "REJECTED":
            logger.warning("WhatsApp REJECTED → %s: %s", number, status.get("name"))
            return False

        logger.info("WhatsApp ✓ → %s (%s)", number, status.get("name", "PENDING"))
        return True

    except Exception as e:
        logger.exception("WhatsApp error → %s: %s", number, e)
        return False


def notify_user(phone: str, sms_text: str, wa_template: str = "", wa_params: list[str] | None = None) -> None:
    """Tuma SMS ya internet NA WhatsApp kwa wakati mmoja.

    SMS inatumwa daima (ikiwa token ipo).
    WhatsApp inatumwa ikiwa NEXTSMS_WHATSAPP_ACCOUNT na template zimewekwa.
    """
    send_sms(phone, sms_text)
    if wa_template:
        send_whatsapp(phone, wa_template, wa_params or [])


def send_bulk_sms(phones: list[str], message: str) -> int:
    """Tuma SMS kwa watu wengi (batches za 500)."""
    if not sms_enabled() or not phones or not message:
        return 0

    numbers = [n for p in phones if (n := _normalize_phone(p)) is not None]
    if not numbers:
        return 0

    sent = 0
    batch_size = 500
    sender = settings.nextsms_sender_id.strip() or "NEXTSMS"

    for i in range(0, len(numbers), batch_size):
        batch = numbers[i : i + batch_size]
        body = {"from": sender, "to": batch, "text": message[:160]}
        try:
            with httpx.Client(timeout=_TIMEOUT) as client:
                resp = client.post(_SMS_ENDPOINT, json=body, headers=_headers())

            if resp.status_code != 200:
                logger.warning("NextSMS bulk HTTP %s (batch %d)", resp.status_code, i)
                continue

            for m in resp.json().get("messages", []):
                if m.get("status", {}).get("groupName") != "REJECTED":
                    sent += 1

        except Exception as e:
            logger.exception("NextSMS bulk error (batch %d): %s", i, e)

    return sent
