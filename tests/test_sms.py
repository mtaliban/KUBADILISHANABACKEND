"""Tests za SMS service (Africa's Talking) — bila API key SMS haitumi,
namba zinabadilishwa kuwa format ya +255XXXXXXXXX, `from` huwekwa daima,
na kosa lolote halitupi exception."""

import httpx
import pytest

from app.config import settings
from app.services import sms as sms_mod


@pytest.fixture(autouse=True)
def _reset_settings(monkeypatch):
    """Kila test iwe na settings za SMS zake."""
    monkeypatch.setattr(settings, "at_api_key", "")
    monkeypatch.setattr(settings, "at_username", "Kubdportal")
    monkeypatch.setattr(settings, "at_sender_id", "KUBADPORTAL")
    monkeypatch.setattr(settings, "at_base_url", "https://api.africastalking.com")
    monkeypatch.setattr(settings, "at_wa_number", "")


def _fake_response(status_code=200, json_body=None):
    return httpx.Response(
        status_code,
        json=json_body if json_body is not None else {},
        request=httpx.Request("POST", "https://api.africastalking.com/version1/messaging"),
    )


def _ok_body(status="Success", code=100):
    return {
        "SMSMessageData": {
            "Message": "Sent to 1/1 Total Cost: TZS 22.0000",
            "Recipients": [
                {
                    "cost": "TZS 22.0000",
                    "messageId": "ATXid_test",
                    "messageParts": 1,
                    "number": "+255763795801",
                    "status": status,
                    "statusCode": code,
                }
            ],
        }
    }


def test_sms_disabled_without_key():
    """Bila API key → SMS hazitumi (system inaendelea, haivunjiki)."""
    assert sms_mod.sms_enabled() is False
    assert sms_mod.send_sms("0763795801", "Hello") is False


def test_sms_enabled_with_key(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    assert sms_mod.sms_enabled() is True


def test_phone_normalization():
    assert sms_mod._normalize_phone("0763795801") == "+255763795801"
    assert sms_mod._normalize_phone("+255763795801") == "+255763795801"
    assert sms_mod._normalize_phone("763795801") == "+255763795801"
    assert sms_mod._normalize_phone("123") is None


def test_send_sms_sends_json_to_bulk_endpoint(monkeypatch):
    """Ombi linapaswa kuwa JSON kwa /version1/messaging/bulk, na senderId ipo daima."""
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    captured = {}

    def fake_post(url, json=None, headers=None, **kwargs):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return _fake_response(200, _ok_body())

    monkeypatch.setattr(sms_mod.httpx, "Client", lambda *a, **k: type(
        "C", (), {
            "__enter__": lambda s: s,
            "__exit__": lambda s, *a: False,
            "post": staticmethod(fake_post),
        }
    )())

    assert sms_mod.send_sms("0763795801", "Habari") is True
    assert captured["url"].endswith("/version1/messaging/bulk")
    assert captured["headers"]["apiKey"] == "atsk_test"
    assert captured["json"]["phoneNumbers"] == ["+255763795801"]
    assert captured["json"]["senderId"] == "KUBADPORTAL"
    assert captured["json"]["username"] == "Kubdportal"


def test_send_sms_accepts_http_201(monkeypatch):
    """AT hurudisha 201 kwa SMS iliyopokelewa."""
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    monkeypatch.setattr(sms_mod, "_post_bulk", lambda numbers, message: _fake_response(201, _ok_body()))
    assert sms_mod.send_sms("0763795801", "Habari") is True


def test_send_sms_rejected_returns_false(monkeypatch):
    """InvalidSenderId → False, siyo exception."""
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    body = {"SMSMessageData": {"Message": "InvalidSenderId", "Recipients": []}}
    monkeypatch.setattr(sms_mod, "_post_bulk", lambda numbers, message: _fake_response(200, body))
    assert sms_mod.send_sms("0763795801", "Habari") is False


def test_send_sms_http_error_returns_false(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    monkeypatch.setattr(sms_mod, "_post_bulk", lambda numbers, message: _fake_response(401, {"errorMessage": "The supplied authentication is invalid"}))
    assert sms_mod.send_sms("0763795801", "Habari") is False


def test_send_sms_empty_message(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    assert sms_mod.send_sms("0763795801", "") is False


def test_send_sms_invalid_phone(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    assert sms_mod.send_sms("123", "Habari") is False


def test_send_bulk_sms_counts_recipients(monkeypatch):
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    body = {
        "SMSMessageData": {
            "Message": "Sent to 2/2 Total Cost: TZS 44.0000",
            "Recipients": [
                {"number": "+255795724383", "status": "Success", "statusCode": 100},
                {"number": "+255625607088", "status": "Success", "statusCode": 100},
            ],
        }
    }
    monkeypatch.setattr(sms_mod, "_post_bulk", lambda numbers, message: _fake_response(201, body))
    assert sms_mod.send_bulk_sms(["0795724383", "0625607088"], "Habari") == 2


def test_notify_user_uses_sms(monkeypatch):
    """notify_user hutuma SMS pekee — WhatsApp haitumiki."""
    monkeypatch.setattr(settings, "at_api_key", "atsk_test")
    monkeypatch.setattr(sms_mod, "_post_bulk", lambda numbers, message: _fake_response(200, _ok_body()))
    assert sms_mod.notify_user("0763795801", "Habari") is None
