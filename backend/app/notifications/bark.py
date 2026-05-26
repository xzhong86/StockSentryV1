import httpx

from app.core.config import get_settings
from app.core.runtime_config import get_bark_notification_enabled


class BarkNotificationError(RuntimeError):
    pass


class BarkNotifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def send(self, title: str, message: str) -> bool:
        if not get_bark_notification_enabled():
            return False
        if not self.settings.bark_device_key:
            return False
        url = f"{self.settings.bark_server_url.rstrip('/')}/push"
        payload = {
            "device_key": self.settings.bark_device_key,
            "title": title,
            "body": message,
        }
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json=payload)
        if response.is_error:
            raise BarkNotificationError(_format_bark_error(response))
        return True


def _format_bark_error(response: httpx.Response) -> str:
    message: str | None = None
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        raw_message = payload.get("message")
        if isinstance(raw_message, str):
            message = raw_message
    if not message:
        message = response.text.strip() or response.reason_phrase
    return f"Bark request failed ({response.status_code}): {_redact_device_key(message)}"


def _redact_device_key(value: str) -> str:
    device_key = get_settings().bark_device_key
    if not device_key:
        return value
    return value.replace(device_key, "[BARK_DEVICE_KEY]")
