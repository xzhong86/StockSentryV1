from app.models import AlertEvent, BrokerStrategy, Holding
from app.models.enums import AlertSeverity, StrategyStatus


class AlertEvaluator:
    def evaluate_strategy_distance(
        self,
        holding: Holding,
        strategy: BrokerStrategy,
        current_price: float | None = None,
        threshold_pct: float = 1.0,
    ) -> AlertEvent | None:
        if strategy.status != StrategyStatus.ACTIVE or current_price is None:
            return None

        target = strategy.trigger_price or strategy.upper_price or strategy.lower_price
        if not target:
            return None

        distance_pct = abs(current_price - target) / target * 100
        if distance_pct > threshold_pct:
            return None

        return AlertEvent(
            stock_id=holding.stock_id,
            severity=AlertSeverity.WATCH,
            title="接近券商策略触发价",
            message=f"当前价 {current_price:.2f} 距离策略价格 {target:.2f} 约 {distance_pct:.2f}%",
            raw_context={"strategy_id": strategy.id, "distance_pct": distance_pct},
        )
