from datetime import date

from sqlmodel import Field, SQLModel


class ImportWarning(SQLModel):
    message: str


class ImportStockRef(SQLModel):
    id: int | None = None
    ts_code: str | None = None
    symbol: str | None = None
    name: str | None = None
    matched: bool = False
    created: bool = False


class HoldingImportRow(SQLModel):
    row_id: str
    raw_text: str | None = None
    stock_code: str | None = None
    stock_name: str | None = None
    quantity: int | None = None
    average_cost: float | None = None
    broker: str | None = None
    confidence: float = 0
    stock: ImportStockRef | None = None
    importable: bool = False
    skip_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


class TradeImportRow(SQLModel):
    row_id: str
    raw_text: str | None = None
    stock_code: str | None = None
    stock_name: str | None = None
    trade_type: str | None = None
    trade_date: date | None = None
    price: float | None = None
    quantity: int | None = None
    amount: float | None = None
    fee: float = 0
    reason: str | None = None
    note: str | None = None
    broker: str | None = None
    confidence: float = 0
    stock: ImportStockRef | None = None
    importable: bool = False
    skip_reason: str | None = None
    warnings: list[str] = Field(default_factory=list)


class BrokerScreenshotRecognizeResponse(SQLModel):
    import_type: str
    broker_hint: str | None = None
    holdings: list[HoldingImportRow] = Field(default_factory=list)
    trades: list[TradeImportRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class BrokerScreenshotApplyRequest(SQLModel):
    import_type: str
    holdings: list[HoldingImportRow] = Field(default_factory=list)
    trades: list[TradeImportRow] = Field(default_factory=list)


class BrokerScreenshotApplyResponse(SQLModel):
    imported: int = 0
    skipped: int = 0
    holdings: list[HoldingImportRow] = Field(default_factory=list)
    trades: list[TradeImportRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
