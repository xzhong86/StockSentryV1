from collections.abc import Generator

from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine

from app.core.config import get_settings


settings = get_settings()
engine = create_engine(settings.database_url, echo=False)


def init_db() -> None:
    import app.models  # noqa: F401

    SQLModel.metadata.create_all(engine)
    _apply_sqlite_compat_migrations()


def _apply_sqlite_compat_migrations() -> None:
    if not settings.database_url.startswith("sqlite"):
        return

    user_scoped_tables = [
        "stock",
        "watchlistitem",
        "holding",
        "traderecord",
        "alertrule",
        "alertevent",
        "monitorrun",
        "monitorfocus",
        "monitorsetting",
        "report",
        "systemsetting",
    ]
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    with engine.begin() as connection:
        for table_name in user_scoped_tables:
            if table_name not in existing_tables:
                continue
            columns = {column["name"] for column in inspector.get_columns(table_name)}
            if "user_id" not in columns:
                connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN user_id INTEGER"))
            if table_name == "stock":
                stock_columns = {
                    "sw_l1_code": "VARCHAR",
                    "sw_l1_name": "VARCHAR",
                    "sw_l2_code": "VARCHAR",
                    "sw_l2_name": "VARCHAR",
                    "sw_l3_code": "VARCHAR",
                    "sw_l3_name": "VARCHAR",
                    "shares_outstanding": "FLOAT",
                    "eps_ttm": "FLOAT",
                    "revenue_ttm": "FLOAT",
                    "net_income_ttm": "FLOAT",
                    "book_value_per_share": "FLOAT",
                    "dividend_per_share": "FLOAT",
                    "roe": "FLOAT",
                    "fundamentals_updated_at": "DATETIME",
                }
                for column_name, column_type in stock_columns.items():
                    if column_name not in columns:
                        connection.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                        )
            if table_name == "watchlistitem":
                watchlist_columns = {
                    "focus_type": "VARCHAR",
                    "analysis_report": "VARCHAR",
                }
                for column_name, column_type in watchlist_columns.items():
                    if column_name not in columns:
                        connection.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                        )
            if table_name == "holding":
                _drop_sqlite_columns(
                    connection,
                    table_name,
                    columns,
                    ("current_price", "market_value", "profit_loss", "profit_loss_pct"),
                )
                holding_columns = {
                    "broker": "VARCHAR",
                    "trade_strategy": "VARCHAR",
                }
                for column_name, column_type in holding_columns.items():
                    if column_name not in columns:
                        connection.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                        )
                if "updated_at" in columns:
                    connection.execute(
                        text(
                            "UPDATE holding "
                            "SET updated_at = '2026-05-14 12:00:00' "
                            "WHERE quantity > 0 AND (updated_at IS NULL OR updated_at = '')"
                        )
                    )

            if table_name == "alertevent":
                event_columns = {
                    "run_id": "INTEGER",
                    "monitor_type": "VARCHAR",
                    "fingerprint": "VARCHAR",
                    "score": "FLOAT DEFAULT 0",
                }
                for column_name, column_type in event_columns.items():
                    if column_name not in columns:
                        connection.execute(
                            text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}")
                        )

        if "holdinghistory" in existing_tables:
            history_columns = {
                column["name"] for column in inspector.get_columns("holdinghistory")
            }
            _drop_sqlite_columns(
                connection,
                "holdinghistory",
                history_columns,
                ("current_price", "market_value", "profit_loss", "profit_loss_pct"),
            )
            if "updated_at" not in history_columns:
                connection.execute(text("ALTER TABLE holdinghistory ADD COLUMN updated_at DATETIME"))
            if "archived_at" not in history_columns:
                connection.execute(text("ALTER TABLE holdinghistory ADD COLUMN archived_at DATETIME"))
            updated_at_sources = [
                column_name
                for column_name in ("previous_updated_at", "changed_at", "archived_at")
                if column_name in history_columns
            ]
            if updated_at_sources:
                connection.execute(
                    text(
                        "UPDATE holdinghistory "
                        f"SET updated_at = COALESCE({', '.join(updated_at_sources)}) "
                        "WHERE updated_at IS NULL OR updated_at = ''"
                    )
                )
            archived_at_sources = [
                column_name
                for column_name in ("changed_at", "updated_at", "previous_updated_at")
                if column_name in history_columns or column_name == "updated_at"
            ]
            if archived_at_sources:
                connection.execute(
                    text(
                        "UPDATE holdinghistory "
                        f"SET archived_at = COALESCE({', '.join(archived_at_sources)}) "
                        "WHERE archived_at IS NULL OR archived_at = ''"
                    )
                )
            connection.execute(
                text(
                    "UPDATE holdinghistory "
                    "SET updated_at = COALESCE(updated_at, archived_at, CURRENT_TIMESTAMP) "
                    "WHERE updated_at IS NULL OR updated_at = ''"
                )
            )
            connection.execute(
                text(
                    "UPDATE holdinghistory "
                    "SET archived_at = COALESCE(archived_at, updated_at, CURRENT_TIMESTAMP) "
                    "WHERE archived_at IS NULL OR archived_at = ''"
                )
            )


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session


def _drop_sqlite_columns(
    connection,
    table_name: str,
    existing_columns: set[str],
    column_names: tuple[str, ...],
) -> None:
    for column_name in column_names:
        if column_name in existing_columns:
            connection.execute(text(f"ALTER TABLE {table_name} DROP COLUMN {column_name}"))
