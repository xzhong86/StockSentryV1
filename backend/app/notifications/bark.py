import httpx

from app.core.config import get_settings


class BarkNotifier:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def send(self, title: str, message: str) -> bool:
        if not self.settings.bark_device_key:
            return False
        url = f"https://api.day.app/{self.settings.bark_device_key}/{title}/{message}"
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(url)
        response.raise_for_status()
        return True
