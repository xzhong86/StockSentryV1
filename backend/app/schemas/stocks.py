from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.models.enums import Market


class StockLookupRequest(SQLModel):
    query: str


class StockCandidate(SQLModel):
    id: int | None = None
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    sw_l1_code: str | None = None
    sw_l1_name: str | None = None
    sw_l2_code: str | None = None
    sw_l2_name: str | None = None
    sw_l3_code: str | None = None
    sw_l3_name: str | None = None
    area: str | None = None
    list_date: date | None = None
    shares_outstanding: float | None = None
    eps_ttm: float | None = None
    revenue_ttm: float | None = None
    net_income_ttm: float | None = None
    book_value_per_share: float | None = None
    dividend_per_share: float | None = None
    roe: float | None = None
    fundamentals_updated_at: datetime | None = None
    is_active: bool = True
    exists: bool = False


class StockCreate(SQLModel):
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    sw_l1_code: str | None = None
    sw_l1_name: str | None = None
    sw_l2_code: str | None = None
    sw_l2_name: str | None = None
    sw_l3_code: str | None = None
    sw_l3_name: str | None = None
    area: str | None = None
    list_date: date | None = None
    shares_outstanding: float | None = None
    eps_ttm: float | None = None
    revenue_ttm: float | None = None
    net_income_ttm: float | None = None
    book_value_per_share: float | None = None
    dividend_per_share: float | None = None
    roe: float | None = None
    fundamentals_updated_at: datetime | None = None
    is_active: bool = True


class StockRead(SQLModel):
    id: int
    ts_code: str
    symbol: str
    name: str
    market: Market
    industry: str | None = None
    sw_l1_code: str | None = None
    sw_l1_name: str | None = None
    sw_l2_code: str | None = None
    sw_l2_name: str | None = None
    sw_l3_code: str | None = None
    sw_l3_name: str | None = None
    area: str | None = None
    list_date: date | None = None
    shares_outstanding: float | None = None
    eps_ttm: float | None = None
    revenue_ttm: float | None = None
    net_income_ttm: float | None = None
    book_value_per_share: float | None = None
    dividend_per_share: float | None = None
    roe: float | None = None
    fundamentals_updated_at: datetime | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class StockListItem(StockRead):
    attention_level: str = "medium"
    focus_type: str | None = None


class StockPortfolioItem(StockRead):
    holding_id: int | None = None
    quantity: int = 0
    average_cost: float = 0
    current_price: float | None = None
    change_percent: float | None = None
    profit_loss: float | None = None
    profit_loss_pct: float | None = None
    broker: str | None = None
    trade_strategy: str | None = None
    trade_count: int = 0
    is_past_holding: bool = False


class KlinePoint(SQLModel):
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: float | None = None
    amount: float | None = None
    pct_chg: float | None = None


class StockHistoryResponse(SQLModel):
    stock: StockRead
    period: str
    source: str
    points: list[KlinePoint]


class IndustryIndexBasic(SQLModel):
    ts_code: str
    name: str | None = None
    fullname: str | None = None
    market: str | None = None
    publisher: str | None = None
    index_type: str | None = None
    category: str | None = None
    base_date: date | None = None
    base_point: float | None = None
    list_date: date | None = None
    weight_rule: str | None = None
    desc: str | None = None
    exp_date: date | None = None


class IndustryIndexTrendResponse(SQLModel):
    index: IndustryIndexBasic
    period: str
    source: str
    points: list[KlinePoint]


class PriceDistributionBin(SQLModel):
    index: int
    price_start: float
    price_end: float
    price_mid: float
    value: float
    percent: float


class StockPriceDistributionResponse(SQLModel):
    stock: StockRead
    days: int
    bins: int
    source: str
    trade_days: int
    min_price: float | None = None
    max_price: float | None = None
    bin_width: float | None = None
    holding_average_cost: float | None = None
    bins_data: list[PriceDistributionBin]


class FinancialTrendPoint(SQLModel):
    period: date
    quarter: str
    revenue: float | None = None
    net_profit: float | None = None
    revenue_yoy: float | None = None
    net_profit_yoy: float | None = None
    gross_margin: float | None = None
    net_margin: float | None = None
    roe: float | None = None
    operating_cashflow: float | None = None
    free_cashflow: float | None = None
    debt_to_assets: float | None = None
    cash: float | None = None
    total_liabilities: float | None = None
    total_assets: float | None = None
    equity: float | None = None
    announcement_date: date | None = None


class StockFinancialTrendResponse(SQLModel):
    stock: StockRead
    source: str
    start_period: date
    end_period: date
    points: list[FinancialTrendPoint]


class StockValuationPoint(SQLModel):
    trade_date: date
    pe_ttm: float | None = None
    pb: float | None = None
    dv_ttm: float | None = None
    pe: float | None = None
    ps: float | None = None
    dv_ratio: float | None = None


class StockValuationResponse(SQLModel):
    stock: StockRead
    source: str
    start_date: date
    end_date: date
    points: list[StockValuationPoint]


class StockQuote(SQLModel):
    price: float | None = None
    change: float | None = None
    change_percent: float | None = None
    previous_close: float | None = None
    open: float | None = None
    day_high: float | None = None
    day_low: float | None = None
    volume: float | None = None
    amount: float | None = None
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    trade_date: date | None = None
    source: str


class StockDerivedMetrics(SQLModel):
    market_cap: float | None = None
    pe_ttm: float | None = None
    pb_ratio: float | None = None
    ps_ratio: float | None = None
    dividend_yield: float | None = None


class StockSnapshotResponse(SQLModel):
    stock: StockRead
    quote: StockQuote
    metrics: StockDerivedMetrics


class StockBasicInfoRefreshResponse(SQLModel):
    source: str
    total: int
    updated: int
    unchanged: int
    missing: int
    errors: list[dict[str, str]] = []


class WatchlistProfileRead(SQLModel):
    id: int | None = None
    attention_level: str = "medium"
    focus_type: str | None = None
    price_anchor: float | None = None
    reason: str | None = None
    tags: list[str] = Field(default_factory=list)
    note: str | None = None
    analysis_report: str | None = None


class HoldingRead(SQLModel):
    id: int | None = None
    quantity: int = 0
    average_cost: float = 0
    broker: str | None = None
    trade_strategy: str | None = None
    position_note: str | None = None
    updated_at: datetime | None = None


class HoldingHistoryRead(SQLModel):
    id: int
    quantity: int = 0
    average_cost: float = 0
    broker: str | None = None
    trade_strategy: str | None = None
    position_note: str | None = None
    updated_at: datetime
    archived_at: datetime


class HoldingUpdate(SQLModel):
    quantity: int = 0
    average_cost: float = 0
    broker: str | None = None
    trade_strategy: str | None = None
    position_note: str | None = None


class TradeRecordRead(SQLModel):
    id: int
    trade_type: str
    trade_date: date
    price: float
    quantity: int
    amount: float
    fee: float = 0
    reason: str | None = None
    note: str | None = None
    created_at: datetime
    updated_at: datetime


class TradeRecordCreate(SQLModel):
    trade_type: str
    trade_date: date
    price: float
    quantity: int
    fee: float = 0
    reason: str | None = None
    note: str | None = None


class StockProfileRead(SQLModel):
    stock: StockRead
    watchlist: WatchlistProfileRead
    holding: HoldingRead
    holding_history: list[HoldingHistoryRead] = Field(default_factory=list)
    trades: list[TradeRecordRead]


class StockProfileUpdate(SQLModel):
    attention_level: str = "medium"
    focus_type: str | None = None
    price_anchor: float | None = None
    reason: str | None = None
    tags: list[str] = Field(default_factory=list)
    note: str | None = None
    analysis_report: str | None = None
    holding: HoldingUpdate = Field(default_factory=HoldingUpdate)
