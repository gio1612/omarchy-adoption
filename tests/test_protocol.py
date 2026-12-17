import pytest
from protocol import (
    PROTOCOL_VERSION,
    ProtocolError,
    dumps,
    event,
    parse_line,
    parse_request,
    response,
)


def test_response_ok_shape():
    payload = response(7, True, {"foo": "bar"})
    assert payload == {
        "type": "response", "v": PROTOCOL_VERSION, "id": 7,
        "ok": True, "result": {"foo": "bar"},
    }


def test_response_error_shape():
    payload = response(7, False, code="bad", message="nope")
    assert payload["ok"] is False
    assert payload["error"] == {"code": "bad", "message": "nope"}


def test_event_shape():
    payload = event("stats_update", {"a": 1})
    assert payload == {
        "type": "event", "v": PROTOCOL_VERSION,
        "event": "stats_update", "state": {"a": 1},
    }


def test_parse_line_roundtrip():
    payload = response(1, True, {"x": 1})
    assert parse_line(dumps(payload)) == payload


def test_parse_line_invalid_input():
    assert parse_line("not json") is None
    assert parse_line("") is None
    assert parse_line("   ") is None
    assert parse_line("[1,2,3]") is None


def request(command, **params):
    return {"v": 2, "id": 1, "command": command, **params}


def test_missing_optional_params_take_their_defaults():
    assert parse_request(request("stats")).params == {"window": "today"}
    assert parse_request(request("history")).params == {"days": 14}
    assert parse_request(request("key_heatmap")).params == {"window": "all", "device": None}
    assert parse_request(request("get_log")).params == {"limit": 120}
    assert parse_request(request("hello")).params == {}


def test_valid_params_pass_through():
    parsed = parse_request(request("key_heatmap", window="week", device="Corne"))
    assert (parsed.id, parsed.command) == (1, "key_heatmap")
    assert parsed.params == {"window": "week", "device": "Corne"}
    assert parse_request(request("set_logging", enabled=False)).params == {"enabled": False}
    assert parse_request(request("set_mouse_weight", value=2)).params == {"value": 2.0}
    assert parse_request(request("history", days=90)).params == {"days": 90}


@pytest.mark.parametrize("command, params", [
    ("set_logging", {"enabled": "false"}),
    ("set_logging", {"enabled": 0}),
    ("set_logging", {}),
    ("stats", {"window": "banana"}),
    ("stats", {"window": None}),
    ("history", {"days": 0}),
    ("history", {"days": 91}),
    ("history", {"days": "14"}),
    ("history", {"days": True}),
    ("get_log", {"limit": 401}),
    ("key_heatmap", {"device": 7}),
    ("set_mouse_weight", {"value": "2"}),
    ("set_mouse_weight", {"value": 0.05}),
    ("set_mouse_weight", {"value": 11}),
    ("set_mouse_weight", {}),
])
def test_bad_values_are_invalid_value_errors(command, params):
    with pytest.raises(ProtocolError) as caught:
        parse_request(request(command, **params))
    assert caught.value.code == "invalid_value"


def test_unknown_command_is_its_own_error():
    with pytest.raises(ProtocolError) as caught:
        parse_request(request("nope"))
    assert caught.value.code == "unknown_command"
