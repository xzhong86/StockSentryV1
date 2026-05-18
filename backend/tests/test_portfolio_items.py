from app.api.stocks import _build_portfolio_item
from app.models.entities import Holding, Stock
from app.models.enums import Market


def test_portfolio_item_uses_market_data_close_when_realtime_missing():
    stock = Stock(
        id=1,
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
    )
    holding = Holding(id=1, stock_id=1, quantity=100, average_cost=9.0)

    item = _build_portfolio_item(
        stock,
        holding,
        trade_count=1,
        realtime=None,
        market_data={"close": 10.0, "pct_chg": 1.5},
    )

    assert item.current_price == 10.0
    assert item.change_percent == 1.5
    assert item.profit_loss == 100.0
    assert item.profit_loss_pct == 100 / 9
