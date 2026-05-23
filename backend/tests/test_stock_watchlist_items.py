from datetime import date

import pytest
from sqlmodel import Session, SQLModel, create_engine, select

from app.api.stocks import _build_price_distribution_response, create_stock
from app.models import Stock, User, WatchlistItem
from app.models.enums import Market
from app.schemas.stocks import KlinePoint, StockCreate


def test_create_stock_creates_watchlist_item(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'stocks.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    user = User(id=1, username="test", password_hash="hash")
    payload = StockCreate(
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
    )

    with Session(engine) as session:
        stock = create_stock(payload, session, user)
        watchlist_item = session.exec(
            select(WatchlistItem).where(
                (WatchlistItem.user_id == user.id)
                & (WatchlistItem.stock_id == stock.id)
            )
        ).first()

    assert watchlist_item is not None
    assert watchlist_item.attention_level.value == "medium"


def test_create_existing_stock_repairs_missing_watchlist_item(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'stocks.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    user = User(id=1, username="test", password_hash="hash")
    payload = StockCreate(
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
    )

    with Session(engine) as session:
        stock = Stock(**payload.model_dump(), user_id=user.id)
        session.add(stock)
        session.commit()
        session.refresh(stock)

        existing = create_stock(payload, session, user)
        watchlist_items = session.exec(
            select(WatchlistItem).where(
                (WatchlistItem.user_id == user.id)
                & (WatchlistItem.stock_id == stock.id)
            )
        ).all()

    assert existing.id == stock.id
    assert len(watchlist_items) == 1


def test_price_distribution_splits_each_day_weight_across_covered_bins():
    stock = Stock(
        id=1,
        user_id=1,
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
    )
    response = _build_price_distribution_response(
        stock=stock,
        days=730,
        bins=4,
        source="test",
        holding_average_cost=None,
        points=[
            KlinePoint(
                trade_date=date(2026, 5, 18),
                open=10,
                high=20,
                low=10,
                close=15,
            ),
            KlinePoint(
                trade_date=date(2026, 5, 19),
                open=20,
                high=30,
                low=20,
                close=25,
            ),
        ],
    )

    assert response.trade_days == 2
    assert response.min_price == 10
    assert response.max_price == 30
    assert response.holding_average_cost is None
    assert [item.value for item in response.bins_data] == pytest.approx([
        1 / 3,
        1 / 3,
        5 / 6,
        1 / 2,
    ])
    assert round(sum(item.value for item in response.bins_data), 4) == 2


def test_price_distribution_returns_average_cost_only_when_supplied():
    stock = Stock(
        id=1,
        user_id=1,
        ts_code="000001.SZ",
        symbol="000001",
        name="平安银行",
        market=Market.SZSE,
    )
    response = _build_price_distribution_response(
        stock=stock,
        days=730,
        bins=100,
        source="test",
        holding_average_cost=12.5,
        points=[
            KlinePoint(
                trade_date=date(2026, 5, 18),
                open=10,
                high=10,
                low=10,
                close=10,
            )
        ],
    )

    assert response.bins == 1
    assert response.holding_average_cost == 12.5
    assert response.bins_data[0].value == 1
