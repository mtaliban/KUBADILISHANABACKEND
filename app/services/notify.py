"""Kutuma ujumbe kwa mtumiaji — SMS kupitia Africa's Talking.

WhatsApp haitumiki kwa sasa: namba ya WhatsApp haijaunganishwa kwenye
akaunti ya AT, hivyo ujumbe wote wa nje hutumwa kwa SMS tu.

`dispatch()` huchagua njia kutoka kwenye orodha ya channels:
  "app"  → notification ya app (hii hufanywa na MQTT subscriber, hapa ni no-op)
  "sms"  → SMS kupitia Africa's Talking

"whatsapp" ikitokea (mfano kwenye tangazo la zamani) inatumwa kama SMS.
Hakuna ujumbe unaotumwa kwa WhatsApp.
"""
import logging
from typing import Iterable

from .sms import send_sms, sms_enabled

logger = logging.getLogger(__name__)

_ALLOWED = {"app", "sms"}
_ALIASES = {"whatsapp": "sms"}


def normalise_channels(channels: Iterable[str] | None) -> list[str]:
    out: list[str] = []
    for c in channels or []:
        c = _ALIASES.get(c, c)
        if c in _ALLOWED:
            out.append(c)
    return list(dict.fromkeys(out)) or ["app"]


def dispatch(user: dict, text: str, channels: Iterable[str] | None = None, sms_limit: int = 160) -> str:
    """Tuma ujumbe kwa SMS. Rudisha "sms" ikiwa imefanikiwa, "" ikiwa hapana.

    WhatsApp haitumiki — channel ya "whatsapp" inatumwa kama SMS.
    """
    chans = normalise_channels(channels)
    if "sms" in chans and sms_enabled():
        number = (user.get("phone_primary") or "").strip()
        if number and send_sms(number, text, limit=sms_limit):
            return "sms"

    return ""
