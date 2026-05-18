from datetime import UTC, datetime

from app.api.imports import _update_holding_from_row
from app.api.stocks import _build_holding_history
from app.models.entities import Holding, HoldingHistory
from app.schemas.imports import HoldingImportRow


class CaptureSession:
    def __init__(self):
        self.added = []

    def add(self, item):
        self.added.append(item)


def test_profile_holding_history_keeps_original_updated_at_and_archived_at():
    original_updated_at = datetime(2026, 5, 1, 9, 30, tzinfo=UTC)
    holding = Holding(
        id=1,
        user_id=1,
        stock_id=1,
        quantity=100,
        average_cost=12.3,
        updated_at=original_updated_at,
    )

    before_archive = datetime.now(UTC)
    history = _build_holding_history(holding)

    assert history.updated_at == original_updated_at
    assert history.archived_at >= before_archive


def test_import_holding_history_keeps_original_updated_at_and_archived_at():
    original_updated_at = datetime(2026, 5, 1, 9, 30, tzinfo=UTC)
    holding = Holding(
        id=1,
        user_id=1,
        stock_id=1,
        quantity=100,
        average_cost=12.3,
        broker="原券商",
        updated_at=original_updated_at,
    )
    row = HoldingImportRow(row_id="1", quantity=200, average_cost=11.8, broker="新券商")
    session = CaptureSession()

    before_archive = datetime.now(UTC)
    _update_holding_from_row(session, holding, row)

    history = next(item for item in session.added if isinstance(item, HoldingHistory))
    assert history.updated_at == original_updated_at
    assert history.archived_at >= before_archive
    assert holding.updated_at == history.archived_at
