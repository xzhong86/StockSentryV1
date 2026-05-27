import httpx
import logging

from app.core.config import get_settings
from app.core.runtime_config import get_bark_notification_enabled

BARK_TITLE_PREFIX = "股市守望者："
BARK_GROUP = "stock-sentry"
logger = logging.getLogger(__name__)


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
        payload = _build_bark_payload(self.settings.bark_device_key, title, message, self.settings.bark_icon_url)
        logger.info("Sending Bark notification payload: %s", _redact_bark_payload(payload))
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json=payload)
        if response.is_error:
            raise BarkNotificationError(_format_bark_error(response))
        return True


def _build_bark_payload(device_key: str, title: str, message: str, icon_url: str | None = None) -> dict[str, str]:
    payload = {
        "device_key": device_key,
        "title": _format_bark_title(title),
        "body": message,
        "group": BARK_GROUP,
    }
    if icon_url:
        payload["icon"] = icon_url
    return payload


def _format_bark_title(title: str) -> str:
    return title if title.startswith(BARK_TITLE_PREFIX) else f"{BARK_TITLE_PREFIX}{title}"


def _redact_bark_payload(payload: dict[str, str]) -> dict[str, str]:
    return {**payload, "device_key": "[BARK_DEVICE_KEY]"} if "device_key" in payload else payload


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
