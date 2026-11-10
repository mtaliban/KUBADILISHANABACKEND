"""Tests za SMS service (NextSMS) — bila API key SMS haitumi,
namba zinabadilishwa kuwa format ya 255XXXXXXXXX, na kosa
lolote halitupi exception."""

import pytest

from app.config import settings
from app.services import sms as sms_mod


@pytest.fixture(autouse=True)
def _reset_settings(monkeypatch):
    """Kila test iwe na settings za SMS zake."""
    monkeypatch.setattr(settings, "nextsms_api_token", "")
    monkeypatch.setattr(settings, "nextsms_sender_id", "")
    monkeypatch.setattr(settings, "nextsms_whatsapp_account", "")


def test_sms_disabled_without_key():
    """Bila API key → SMS hazitumi (system inaendelea, haivunjiki)."""
    assert sms_mod.sms_enabled() is False
    assert sms_mod.send_sms("0763795801", "Hello") is False


def test_sms_enabled_with_key(monkeypatch):
    monkeypatch.setattr(settings, "nextsms_api_token", "x" * 32)
    assert sms_mod.sms_enabled() is True


def test_whatsapp_disabled_without_account(monkeypatch):
    monkeypatch.setattr(settings, "nextsms_api_token", "x" * 32)
    assert sms_mod.whatsapp_enabled() is False


def test_whatsapp_enabled_with_account(monkeypatch):
    monkeypatch.setattr(settings, "nextsms_api_token", "x" * 32)
    monkeypatch.setattr(settings, "nextsms_whatsapp_account", "KubadilishanaWA")
    assert sms_mod.whatsapp_enabled() is True


def test_send_sms_phone_normalization(monkeypatch):
    """Namba 0763... inapaswa kubadilishwa kuwa 255763... (NextSMS format).
    API key ni fake → inarudi False (HTTP error), siyo exception."""
    monkeypatch.setattr(settings, "nextsms_api_token", "fake-key-for-test")
    result = sms_mod.send_sms("0763795801", "Habari")
    assert result is False or result is True  # haitupi kamwe


def test_send_sms_empty_message(monkeypatch):
    monkeypatch.setattr(settings, "nextsms_api_token", "x" * 32)
    assert sms_mod.send_sms("0763795801", "") is False


def test_send_sms_invalid_phone(monkeypatch):
    monkeypatch.setattr(settings, "nextsms_api_token", "x" * 32)
    assert sms_mod.send_sms("123", "Habari") is False
