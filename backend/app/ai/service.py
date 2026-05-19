from app.core.config import get_settings


class AiAnalysisService:
    def __init__(self) -> None:
        self.settings = get_settings()

    def build_report_prompt(self, context: str, instruction: str | None = None) -> str:
        return "\n".join(
            [
                "你是 StockSentry 的 A 股个人投资助手。",
                "请基于用户持仓、关注理由、策略记录、市场数据和新闻生成谨慎的分析。",
                "不要直接给出买卖指令，重点提示风险、需要复核的信息和明日观察点。",
                instruction or "",
                "",
                context,
            ]
        )

    async def summarize(self, context: str, instruction: str | None = None) -> str:
        if not self.settings.openai_api_key:
            return "AI 未配置：请在 Settings 中配置 OPENAI_API_KEY 后生成正式分析。"

        from openai import AsyncOpenAI

        client = AsyncOpenAI(
            api_key=self.settings.openai_api_key,
            base_url=self.settings.openai_base_url,
        )
        response = await client.responses.create(
            model=self.settings.openai_model,
            input=self.build_report_prompt(context, instruction),
        )
        return response.output_text
