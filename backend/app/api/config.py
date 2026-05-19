from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.models import User
from app.schemas.config import ConfigStatusItem, ConfigStatusResponse

router = APIRouter(prefix="/config", tags=["config"])


@router.get("/status", response_model=ConfigStatusResponse)
def get_config_status(
    _current_user: User = Depends(get_current_user),
) -> ConfigStatusResponse:
    settings = get_settings()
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
                key="tushare_token",
                label="Tushare Token",
                configured=bool(settings.tushare_token),
                detail="服务端环境变量 TUSHARE_TOKEN",
            ),
            ConfigStatusItem(
                key="akshare_fallback",
                label="AkShare Fallback",
                configured=True,
                detail="Tushare 不可用时自动回退",
            ),
            ConfigStatusItem(
                key="market_data_cache",
                label="本地行情缓存",
                configured=bool(settings.market_data_cache_path),
                detail=settings.market_data_cache_path,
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
                configured=bool(settings.bark_device_key),
                detail="服务端环境变量 BARK_DEVICE_KEY",
            ),
            ConfigStatusItem(
                key="smtp",
                label="邮件通知",
                configured=email_configured,
                detail="SMTP_HOST / SMTP_USERNAME / SMTP_PASSWORD / REPORT_EMAIL_TO",
            ),
        ]
    )
