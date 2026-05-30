from app.ai.import_service import _loads_json_object


def test_loads_json_object_filters_closed_thinking_content():
    result = _loads_json_object(
        '<think>{"not": "json result"}</think>\n{"broker_hint": null, "holdings": [], "warnings": []}'
    )

    assert result == {"broker_hint": None, "holdings": [], "warnings": []}


def test_loads_json_object_filters_unclosed_thinking_content_before_json():
    result = _loads_json_object(
        '<think>先分析截图字段，然后输出 JSON\n{"broker_hint": "广发证券", "holdings": [], "warnings": []}'
    )

    assert result == {"broker_hint": "广发证券", "holdings": [], "warnings": []}
