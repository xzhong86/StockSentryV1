from sqlmodel import Session, SQLModel, create_engine, select

from app.api.stocks import create_stock
from app.models import Stock, User, WatchlistItem
from app.models.enums import Market
from app.schemas.stocks import StockCreate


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
