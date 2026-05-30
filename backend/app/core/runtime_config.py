from typing import Any

from sqlmodel import Session, select

from app.core.database import engine
from app.models import SystemSetting
from app.models.base import utc_now

TUSHARE_RT_K_SETTING_KEY = "tushare_rt_k_enabled"
REALTIME_QUOTE_CACHE_SETTING_KEY = "realtime_quote_cache_enabled"
BARK_NOTIFICATION_SETTING_KEY = "bark_notification_enabled"
IMPORT_AI_CONFIG_SETTING_KEY = "import_ai_config"


def get_import_ai_config(default: dict[str, Any] | None = None) -> dict[str, Any]:
    fallback = default or {}
    try:
        with Session(engine) as session:
            value = get_system_setting_value(session, IMPORT_AI_CONFIG_SETTING_KEY)
    except Exception:  # noqa: BLE001 - import AI config should fall back to environment settings
        return fallback
    return _dict_setting(value, fallback)


def get_tushare_rt_k_enabled(default: bool = False) -> bool:
    try:
        with Session(engine) as session:
            value = get_system_setting_value(session, TUSHARE_RT_K_SETTING_KEY)
    except Exception:  # noqa: BLE001 - runtime config should not break provider fallback
        return default
    return _bool_setting(value, default)


def get_realtime_quote_cache_enabled(default: bool = True) -> bool:
    try:
        with Session(engine) as session:
            value = get_system_setting_value(session, REALTIME_QUOTE_CACHE_SETTING_KEY)
    except Exception:  # noqa: BLE001 - runtime config should not break provider fallback
        return default
    return _bool_setting(value, default)


def get_bark_notification_enabled(default: bool = True) -> bool:
    try:
        with Session(engine) as session:
            value = get_system_setting_value(session, BARK_NOTIFICATION_SETTING_KEY)
    except Exception:  # noqa: BLE001 - notification config should not break alert scans
        return default
    return _bool_setting(value, default)


def get_system_setting_value(session: Session, key: str) -> Any:
    setting = session.exec(select(SystemSetting).where(SystemSetting.key == key)).first()
    return setting.value if setting else None


def set_system_setting_value(session: Session, key: str, value: dict[str, Any]) -> SystemSetting:
    setting = session.exec(select(SystemSetting).where(SystemSetting.key == key)).first()
    if setting is None:
        setting = SystemSetting(key=key, value=value)
    else:
        setting.value = value
        setting.updated_at = utc_now()
    session.add(setting)
    session.commit()
    session.refresh(setting)
    return setting


def parse_bool_setting(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on", "enabled"}:
            return True
        if normalized in {"0", "false", "no", "n", "off", "disabled", ""}:
            return False
    return default


def parse_text_setting(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _bool_setting(value: Any, default: bool) -> bool:
    if not isinstance(value, dict) or "enabled" not in value:
        return default
    return parse_bool_setting(value["enabled"], default)


def _dict_setting(value: Any, default: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(value, dict):
        return default
    return value
