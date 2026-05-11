from sqlmodel import SQLModel


class ConfigStatusItem(SQLModel):
    key: str
    label: str
    configured: bool
    detail: str | None = None


class ConfigStatusResponse(SQLModel):
    items: list[ConfigStatusItem]
