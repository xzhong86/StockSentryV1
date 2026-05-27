from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "StockSentry"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./stocksentry.db"
    market_data_cache_path: str = "./data/persistent/market_data_cache.sqlite3"
    tushare_stock_basic_cache_path: str = "./data/persistent/tushare_stock_basic_cache.json"
    tushare_sw_industry_cache_path: str = "./data/persistent/tushare_sw_industry_cache.json"
    tushare_stock_basic_cache_ttl_hours: int = 24

    provider_sources: str = "tushare,akshare"
    tushare_token: str | None = None
    tushare_rt_k_enabled: bool = False
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4.1-mini"
    import_ai_api_key: str | None = None
    import_ai_base_url: str | None = None
    import_ai_model: str | None = None

    bark_device_key: str | None = None
    bark_server_url: str = "https://api.day.app"
    bark_icon_url: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    report_email_to: str | None = None

    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:5173"])

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()
