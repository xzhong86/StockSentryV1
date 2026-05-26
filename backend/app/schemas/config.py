from sqlmodel import SQLModel


class ConfigStatusItem(SQLModel):
    key: str
    label: str
    configured: bool
    detail: str | None = None


class ConfigStatusResponse(SQLModel):
    items: list[ConfigStatusItem]
    provider_sources: list[str]
    realtime_quote_cache_enabled: bool
    tushare_rt_k_enabled: bool
    bark_notification_enabled: bool


class RuntimeSwitchConfigUpdate(SQLModel):
    enabled: bool
