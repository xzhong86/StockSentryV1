from app.core.runtime_config import parse_bool_setting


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
