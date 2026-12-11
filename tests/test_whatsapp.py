"""Tests za WhatsApp service na ukaguzi kwamba WhatsApp HAITUMIKI.

Client ya AT WhatsApp (app/services/whatsapp.py) ipo tayari kwa siku
zijazo, lakini hakuna ujumbe unaotumwa kwa WhatsApp. Matangazo na
notifications hutumia SMS tu.
"""

import httpx
import pytest

from app.config import settings
from app.services import sms as sms_mod
from app.services import whatsapp as wa_mod


@pytest.fixture(autouse=True)
def _reset_settings(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "")
    monkeypatch.setattr(settings, "at_username", "Kubdportal")
    monkeypatch.setattr(settings, "at_wa_number", "")
    monkeypatch.setattr(settings, "at_wa_base_url", "https://chat.africastalking.com")
    monkeypatch.setattr(settings, "at_sender_id", "KUBADPORTAL")
    monkeypatch.setattr(settings, "at_base_url", "https://api.africastalking.com")


def _fake_response(status_code=200, json_body=None):
    return httpx.Response(
        status_code,
        json=json_body if json_body is not None else {},
        request=httpx.Request("POST", "https://chat.africastalking.com/whatsapp/message/send"),
    )


def _patch_client(monkeypatch, captured, response):
    def fake_post(url, json=None, headers=None, **kwargs):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return response

    monkeypatch.setattr(wa_mod.httpx, "Client", lambda *a, **k: type(
        "C", (), {
            "__enter__": lambda s: s,
            "__exit__": lambda s, *a: False,
            "post": staticmethod(fake_post),
        }
    )())


def _ok_sms_response(numbers):
    return _fake_response(200, {"SMSMessageData": {"Message": "Sent", "Recipients": [
        {"number": n, "status": "Success", "statusCode": 100} for n in numbers
    ]}})


# ── Client ya AT WhatsApp (haijatumika kwenye njia yoyote ya kutuma) ──


def test_whatsapp_wa_number_default():
    assert wa_mod.wa_number() == "+255627104501"


def test_whatsapp_needs_key(monkeypatch):
    assert wa_mod.wa_enabled() is False
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    assert wa_mod.wa_enabled() is True


def test_send_text_message_payload(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    captured = {}
    _patch_client(monkeypatch, captured, _fake_response(200, {"messageId": "ATXid_x", "status": "SENT"}))

    assert wa_mod.send_whatsapp("0763795801", "Habari") is True
    assert captured["url"].endswith("/whatsapp/message/send")
    assert captured["json"]["waNumber"] == "+255627104501"
    assert captured["json"]["phoneNumber"] == "+255763795801"


# ── Hakuna kutuma kwa WhatsApp ──


def test_notify_user_uses_sms_only(monkeypatch):
    """Hata key ya AT ikiwepo, notify_user hutuma SMS pekee."""
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")

    wa_calls = []
    monkeypatch.setattr(wa_mod, "send_whatsapp", lambda *a, **k: wa_calls.append(a) or True)
    sms_calls = []
    monkeypatch.setattr(sms_mod, "_post", lambda numbers, message, limit=160: sms_calls.append(numbers) or _ok_sms_response(numbers))

    sms_mod.notify_user("0763795801", "Habari")

    assert sms_calls == [["+255763795801"]]
    assert wa_calls == []


def test_announcement_defaults_are_sms_only():
    from app.modules.announcements.routes import AnnouncementCreate
    body = AnnouncementCreate(title="Tangazo", message="Habari")
    assert "sms" in body.channels
    assert "whatsapp" not in body.channels


def test_normalise_channels_turns_whatsapp_into_sms():
    from app.services import notify as notify_mod
    # Tangazo la zamani lenye "whatsapp" linatumwa kwa SMS.
    assert notify_mod.normalise_channels(["app", "whatsapp"]) == ["app", "sms"]


def test_dispatch_never_sends_whatsapp(monkeypatch):
    from app.services import notify as notify_mod

    monkeypatch.setattr(wa_mod, "send_whatsapp", lambda *a, **k: pytest.fail("WhatsApp haipaswi kutumwa"))
    monkeypatch.setattr(notify_mod, "sms_enabled", lambda: True)
    sent = []
    monkeypatch.setattr(notify_mod, "send_sms", lambda p, t, limit=160: sent.append((p, limit)) or True)

    user = {"full_name": "Juma", "phone_primary": "0763795801", "phone_whatsapp": "+255627104501"}
    assert notify_mod.dispatch(user, "Habari", ["app", "whatsapp", "sms"], sms_limit=480) == "sms"
    assert sent == [("0763795801", 480)]
