import httpx

from app.core.config import get_settings
from app.notifications.bark import _format_bark_error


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
