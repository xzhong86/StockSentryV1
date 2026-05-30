import base64
import json
import re
from typing import Any

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.runtime_config import get_import_ai_config, parse_text_setting


class BrokerScreenshotAiService:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def recognize(
        self,
        image_bytes: bytes,
        content_type: str,
        import_type: str,
        stock_context: str | None = None,
        broker_context: str | None = None,
    ) -> dict[str, Any]:
        runtime_config = get_import_ai_config()
        api_key = (
            parse_text_setting(runtime_config.get("api_key"))
            or self.settings.import_ai_api_key
            or self.settings.openai_api_key
        )
        base_url = (
            parse_text_setting(runtime_config.get("base_url"))
            or self.settings.import_ai_base_url
            or self.settings.openai_base_url
        )
        model = (
            parse_text_setting(runtime_config.get("model"))
            or self.settings.import_ai_model
            or self.settings.openai_model
        )
        if not api_key:
            raise HTTPException(
                status_code=400,
                detail="图片识别模型未配置，请在信息导入页面设置 API Key，或设置 IMPORT_AI_API_KEY / OPENAI_API_KEY",
            )

        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        data_url = f"data:{content_type};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        prompt = self._build_prompt(import_type, stock_context, broker_context)
        response = await client.chat.completions.create(
            model=model,
            temperature=_temperature_for_model(model),
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
        )
        text = response.choices[0].message.content or ""
        return _loads_json_object(text)

    def _build_prompt(
        self,
        import_type: str,
        stock_context: str | None,
        broker_context: str | None,
    ) -> str:
        base = [
            "你是 StockSentry 的证券软件截图 OCR 与结构化抽取助手。",
            "请只根据截图可见内容抽取，不要猜测缺失字段。不要评价图片内容，只做信息提取相关的工作。",
            "返回严格 JSON，不要 Markdown，不要解释。",
            "所有金额、价格、数量都返回数字；百分比返回去掉 % 后的数字。",
            "无法确定的字段返回 null，并在 warnings 写明。",
            "confidence 是 0 到 1 的数字。",
        ]
        if import_type == "trade":
            base.extend(
                [
                    "这是交易/成交记录截图。",
                    stock_context or "用户没有提供指定股票，请抽取截图中可见的股票代码或名称。",
                    "trade_type 只能是 buy、sell 或 null。",
                    "trade_date 尽量返回 YYYY-MM-DD；只有月日时按截图上下文，无法确定年份则返回 null 并 warning。",
                    'JSON 格式：{"broker_hint": string|null, "trades": [{"raw_text": string|null, "stock_code": string|null, "stock_name": string|null, "trade_type": "buy"|"sell"|null, "trade_date": string|null, "price": number|null, "quantity": number|null, "amount": number|null, "fee": number|null, "reason": string|null, "note": string|null, "confidence": number, "warnings": string[]}], "warnings": string[]}',
                ]
            )
        else:
            base.extend(
                [
                    "这是持仓截图。",
                    broker_context or "用户未提供券商名称，broker_hint 可返回截图中可见券商名，否则为 null。",
                    "只抽取每一只股票的股票名称、持仓数量、平均价格/成本。",
                    "忽略市值、现价、浮动盈亏、盈亏比例、可用数量等其他字段。",
                    "如果持仓成本出现0或者负数，属于正常情况，是券商软件核算持仓收益导致的。",
                    'JSON 格式：{"broker_hint": string|null, "holdings": [{"raw_text": string|null, "stock_name": string|null, "quantity": number|null, "average_cost": number|null, "confidence": number, "warnings": string[]}], "warnings": string[]}',
                ]
            )
        return "\n".join(base)


def _loads_json_object(text: str) -> dict[str, Any]:
    cleaned = _strip_thinking_content(text).strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.S)
    if fenced:
        cleaned = fenced.group(1).strip()
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=502, detail="模型返回的识别结果不是合法 JSON") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=502, detail="模型返回的识别结果格式不正确")
    return value


def _strip_thinking_content(text: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.S | re.I)
    unclosed_think = re.search(r"<think>.*", cleaned, flags=re.S | re.I)
    if unclosed_think:
        json_start = _find_json_object_start(cleaned, unclosed_think.start())
        if json_start is not None:
            return cleaned[json_start:]
        return cleaned[: unclosed_think.start()]
    return cleaned


def _find_json_object_start(text: str, start: int = 0) -> int | None:
    for index in range(start, len(text)):
        if text[index] == "{":
            return index
    return None


def _temperature_for_model(model: str) -> float:
    if model.lower().startswith("kimi-"):
        return 1
    return 0
