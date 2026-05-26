from sqlmodel import Session, SQLModel, create_engine

from app.core import runtime_config
from app.core.runtime_config import (
    BARK_NOTIFICATION_SETTING_KEY,
    get_bark_notification_enabled,
    parse_bool_setting,
    set_system_setting_value,
)


def test_parse_bool_setting_handles_boolean_values():
    assert parse_bool_setting(True, default=False) is True
    assert parse_bool_setting(False, default=True) is False


def test_parse_bool_setting_handles_string_values():
    assert parse_bool_setting("true", default=False) is True
    assert parse_bool_setting("false", default=True) is False
    assert parse_bool_setting("off", default=True) is False


def test_parse_bool_setting_falls_back_for_unknown_values():
    assert parse_bool_setting("unknown", default=True) is True
    assert parse_bool_setting(None, default=False) is False


def test_bark_notification_enabled_reads_runtime_switch(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'runtime.sqlite3'}")
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(runtime_config, "engine", engine)

    with Session(engine) as session:
        set_system_setting_value(session, BARK_NOTIFICATION_SETTING_KEY, {"enabled": False})

    assert get_bark_notification_enabled(default=True) is False
