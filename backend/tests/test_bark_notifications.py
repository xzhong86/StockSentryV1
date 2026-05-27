import httpx

from app.core.config import get_settings
from app.notifications.bark import _build_bark_payload, _format_bark_error


def test_build_bark_payload_adds_title_prefix_group_and_icon():
    payload = _build_bark_payload(
        "secret-device-key",
        "监控提醒",
        "测试消息",
        "https://example.com/robot.png",
    )

    assert payload == {
        "device_key": "secret-device-key",
        "title": "股市守望者：监控提醒",
        "body": "测试消息",
        "group": "stock-sentry",
        "icon": "https://example.com/robot.png",
    }


def test_build_bark_payload_does_not_duplicate_title_prefix():
    payload = _build_bark_payload("secret-device-key", "股市守望者：监控提醒", "测试消息")

    assert payload["title"] == "股市守望者：监控提醒"
    assert payload["group"] == "stock-sentry"
    assert "icon" not in payload


def test_format_bark_error_redacts_device_key(monkeypatch):
    monkeypatch.setenv("BARK_DEVICE_KEY", "secret-device-key")
    get_settings.cache_clear()
    request = httpx.Request("POST", "https://api.day.app/push")
    response = httpx.Response(
        400,
        json={
            "code": 400,
            "message": (
                "failed to get device token: failed to get "
                "[secret-device-key] device token from database"
            ),
        },
        request=request,
    )

    message = _format_bark_error(response)

    assert "secret-device-key" not in message
    assert "[BARK_DEVICE_KEY]" in message
    get_settings.cache_clear()
