"""WhatsApp service (Africa's Talking) — ipo tayari lakini HAITUMIKI kwa sasa.

Matangazo na notifications zote hutumia SMS pekee. Moduli hii ipo kwa
matumizi ya baadaye na kwa tests zinazohakikisha WhatsApp haipeleki ujumbe.
"""
import httpx

from ..config import settings

_DEFAULT_WA_NUMBER = "+255627104501"


def wa_number() -> str:
    """Namba ya WhatsApp ya kampuni (Business number)."""
    return settings.at_wa_number or _DEFAULT_WA_NUMBER


def wa_enabled() -> bool:
    """Rudisha True ikiwa API key ya AT imewekwa."""
    return bool(settings.at_api_key)


def _normalise(phone: str) -> str:
    """0763... → +255763..."""
    p = phone.strip().replace(" ", "")
    if p.startswith("0"):
        return "+255" + p[1:]
    if p.startswith("255") and not p.startswith("+"):
        return "+" + p
    return p


def send_whatsapp(phone: str, message: str) -> bool:
    """Tuma ujumbe wa WhatsApp kupitia AT Chat API.

    Rudisha True ikiwa imefanikiwa, False vinginevyo.
    """
    if not wa_enabled():
        return False
    url = f"{settings.at_wa_base_url}/whatsapp/message/send"
    headers = {
        "apiKey": settings.at_api_key,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    payload = {
        "username": settings.at_username,
        "waNumber": wa_number(),
        "phoneNumber": _normalise(phone),
        "message": {"type": "text", "text": message},
    }
    with httpx.Client(timeout=15) as client:
        resp = client.post(url, json=payload, headers=headers)
    return resp.status_code == 200
