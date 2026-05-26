from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_session
from app.core.runtime_config import (
    BARK_NOTIFICATION_SETTING_KEY,
    REALTIME_QUOTE_CACHE_SETTING_KEY,
    TUSHARE_RT_K_SETTING_KEY,
    get_system_setting_value,
    parse_bool_setting,
    set_system_setting_value,
)
from app.models import User
from app.providers.manager import _parse_provider_sources
from app.schemas.config import (
    ConfigStatusItem,
    ConfigStatusResponse,
    RuntimeSwitchConfigUpdate,
)

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/status", response_model=ConfigStatusResponse)
def get_config_status(
    _current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ConfigStatusResponse:
    return _build_config_status(session)


@router.patch("/tushare-rt-k", response_model=ConfigStatusResponse)
def update_tushare_rt_k_config(
    payload: RuntimeSwitchConfigUpdate,
    _current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ConfigStatusResponse:
    set_system_setting_value(
        session,
        TUSHARE_RT_K_SETTING_KEY,
        {"enabled": payload.enabled, "source": "frontend"},
    )
    return _build_config_status(session)


@router.patch("/realtime-quote-cache", response_model=ConfigStatusResponse)
def update_realtime_quote_cache_config(
    payload: RuntimeSwitchConfigUpdate,
    _current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ConfigStatusResponse:
    set_system_setting_value(
        session,
        REALTIME_QUOTE_CACHE_SETTING_KEY,
        {"enabled": payload.enabled, "source": "frontend"},
    )
    return _build_config_status(session)


@router.patch("/bark-notification", response_model=ConfigStatusResponse)
def update_bark_notification_config(
    payload: RuntimeSwitchConfigUpdate,
    _current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ConfigStatusResponse:
    set_system_setting_value(
        session,
        BARK_NOTIFICATION_SETTING_KEY,
        {"enabled": payload.enabled, "source": "frontend"},
    )
    return _build_config_status(session)


def _build_config_status(session: Session) -> ConfigStatusResponse:
    settings = get_settings()
    provider_sources = _parse_provider_sources(settings.provider_sources)
    tushare_rt_k_enabled = _effective_tushare_rt_k_enabled(session, settings.tushare_rt_k_enabled)
    realtime_quote_cache_enabled = _effective_realtime_quote_cache_enabled(session)
    bark_notification_enabled = _effective_bark_notification_enabled(session)
    email_configured = all(
        [
            settings.smtp_host,
            settings.smtp_username,
            settings.smtp_password,
            settings.report_email_to,
        ]
    )

    return ConfigStatusResponse(
        items=[
            ConfigStatusItem(
                key="provider_sources",
                label="Provider Sources",
                configured=bool(provider_sources),
                detail=", ".join(provider_sources) or "未启用数据源",
            ),
            ConfigStatusItem(
                key="tushare_token",
                label="Tushare Token",
                configured=bool(settings.tushare_token),
                detail="服务端环境变量 TUSHARE_TOKEN",
            ),
            ConfigStatusItem(
                key="tushare_rt_k",
                label="Tushare rt_k 实时接口",
                configured=tushare_rt_k_enabled,
                detail="可在当前页面修改，启用后需要 Tushare 账号具备 rt_k 权限",
            ),
            ConfigStatusItem(
                key="akshare_fallback",
                label="AkShare Fallback",
                configured="akshare" in provider_sources,
                detail="PROVIDER_SOURCES 包含 akshare 时可用",
            ),
            ConfigStatusItem(
                key="market_data_cache",
                label="本地行情缓存",
                configured=bool(settings.market_data_cache_path),
                detail=settings.market_data_cache_path,
            ),
            ConfigStatusItem(
                key="realtime_quote_cache",
                label="实时行情公共缓存",
                configured=realtime_quote_cache_enabled,
                detail="控制 ProviderManager 实时行情公共层缓存",
            ),
            ConfigStatusItem(
                key="openai_api_key",
                label="OpenAI API Key",
                configured=bool(settings.openai_api_key),
                detail=(
                    f"模型：{settings.openai_model}"
                    + (
                        f" / Base URL：{settings.openai_base_url}"
                        if settings.openai_base_url
                        else ""
                    )
                ),
            ),
            ConfigStatusItem(
                key="import_ai",
                label="信息导入识别模型",
                configured=bool(settings.import_ai_api_key or settings.openai_api_key),
                detail=(
                    f"模型：{settings.import_ai_model or settings.openai_model}"
                    + (
                        f" / Base URL：{settings.import_ai_base_url or settings.openai_base_url}"
                        if settings.import_ai_base_url or settings.openai_base_url
                        else ""
                    )
                ),
            ),
            ConfigStatusItem(
                key="bark_device_key",
                label="Bark 通知",
                configured=bool(settings.bark_device_key) and bark_notification_enabled,
                detail=_bark_config_detail(
                    bool(settings.bark_device_key),
                    bark_notification_enabled,
                    settings.bark_server_url,
                ),
            ),
            ConfigStatusItem(
                key="smtp",
                label="邮件通知",
                configured=email_configured,
                detail="SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD / REPORT_EMAIL_TO",
            ),
        ],
        provider_sources=provider_sources,
        realtime_quote_cache_enabled=realtime_quote_cache_enabled,
        tushare_rt_k_enabled=tushare_rt_k_enabled,
        bark_notification_enabled=bark_notification_enabled,
    )


def _effective_tushare_rt_k_enabled(session: Session, default: bool) -> bool:
    setting = get_system_setting_value(session, TUSHARE_RT_K_SETTING_KEY)
    if not isinstance(setting, dict) or "enabled" not in setting:
        return default
    return parse_bool_setting(setting["enabled"], default)


def _effective_realtime_quote_cache_enabled(session: Session) -> bool:
    setting = get_system_setting_value(session, REALTIME_QUOTE_CACHE_SETTING_KEY)
    if not isinstance(setting, dict) or "enabled" not in setting:
        return True
    return parse_bool_setting(setting["enabled"], True)


def _effective_bark_notification_enabled(session: Session) -> bool:
    setting = get_system_setting_value(session, BARK_NOTIFICATION_SETTING_KEY)
    if not isinstance(setting, dict) or "enabled" not in setting:
        return True
    return parse_bool_setting(setting["enabled"], True)


def _bark_config_detail(has_device_key: bool, enabled: bool, server_url: str) -> str:
    if not enabled:
        return "已停用，可在通知设置中开启"
    if not has_device_key:
        return "缺少服务端环境变量 BARK_DEVICE_KEY"
    return f"已开启，服务端：{server_url}"
