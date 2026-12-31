"""Unit tests for DaikinOneLocalClient."""

from __future__ import annotations

import json
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from unittest.mock import patch

import aiohttp
import pytest

from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinInvalidResponseError,
    DaikinOneLocalClient,
    DaikinTimeoutError,
    DaikinValidationError,
    FanMode,
    TempUnits,
    ThermostatInfo,
    ThermostatMode,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
TEST_HOST = "192.0.2.10"
BASE_URL = f"http://{TEST_HOST}"


def _load_fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return data


class _FakeResponse:
    """Minimal async context manager mimicking aiohttp.ClientResponse."""

    def __init__(
        self,
        *,
        status: int = 200,
        body: str = "",
        payload: dict[str, Any] | None = None,
    ) -> None:
        self.status = status
        self._body = json.dumps(payload) if payload is not None else body

    async def text(self) -> str:
        return self._body

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        return None


def test_base_url_formatting() -> None:
    """Host and port normalize cleanly for IPv4, hostname, IPv6, and custom port."""
    assert DaikinOneLocalClient("192.0.2.10").base_url == "http://192.0.2.10"
    assert (
        DaikinOneLocalClient("daikinone-thermostat-005301.local.").base_url
        == "http://daikinone-thermostat-005301.local"
    )
    assert (
        DaikinOneLocalClient("192.0.2.10", port=8080).base_url
        == "http://192.0.2.10:8080"
    )
    assert DaikinOneLocalClient("2001:db8::1").base_url == "http://[2001:db8::1]"
    assert (
        DaikinOneLocalClient("2001:db8::1", port=8080).base_url
        == "http://[2001:db8::1]:8080"
    )


@pytest.mark.parametrize(
    ("host", "port", "timeout"),
    [
        ("", 80, 10.0),
        ("   ", 80, 10.0),
        ("http://192.0.2.10", 80, 10.0),
        ("192.0.2.10/query", 80, 10.0),
        ("192.0.2.10", 0, 10.0),
        ("192.0.2.10", 70000, 10.0),
        ("192.0.2.10", 80, 0.0),
        ("192.0.2.10", 80, -1.0),
        ("192.0.2.10", 80, float("nan")),
    ],
)
def test_invalid_init_args(host: str, port: int, timeout: float) -> None:
    """Invalid host, port, or timeout raises DaikinValidationError."""
    with pytest.raises(DaikinValidationError):
        DaikinOneLocalClient(host, port=port, timeout=timeout)


async def test_injected_session_not_closed() -> None:
    """Closing a client with an injected session leaves the session open."""
    async with aiohttp.ClientSession() as session:
        async with DaikinOneLocalClient(TEST_HOST, session=session) as client:
            assert client.base_url == BASE_URL
        assert not session.closed


async def test_owned_session_created_and_closed() -> None:
    """Standalone context manager creates and closes its own session."""
    root_payload = _load_fixture("root_oneplus_v1.json")

    async with DaikinOneLocalClient(TEST_HOST) as client:
        with patch.object(
            aiohttp.ClientSession,
            "get",
            return_value=_FakeResponse(payload=root_payload),
        ):
            device = await client.get_device_info()
            assert device.model == "ONEPLUS"
            session = client._session
            assert session is not None
            assert not session.closed
    assert session.closed


async def test_get_device_info_and_info_and_capabilities() -> None:
    """GET / and GET /query/info return typed models and capabilities."""
    root_payload = _load_fixture("root_oneplus_v1.json")
    info_payload = _load_fixture("query_info_oneplus_v1.json")
    requested_urls: list[str] = []

    def fake_get(url: str, **_kwargs: Any) -> _FakeResponse:
        requested_urls.append(url)
        if url.endswith("/query/info"):
            return _FakeResponse(payload=info_payload)
        return _FakeResponse(payload=root_payload)

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)
        with patch.object(session, "get", side_effect=fake_get):
            caps = await client.get_capabilities()
            assert caps.api_ver == 1
            assert caps.supports_auto is True
            assert caps.supports_dry is False

    assert requested_urls == [f"{BASE_URL}/", f"{BASE_URL}/query/info"]


async def test_set_control_success_and_rounding() -> None:
    """POST /control encodes form fields with 1-decimal Celsius rounding."""
    info = ThermostatInfo.from_dict(_load_fixture("query_info_oneplus_v1.json"))
    captured: dict[str, Any] = {}

    def fake_post(url: str, *, data: dict[str, str], **_kwargs: Any) -> _FakeResponse:
        captured["url"] = url
        captured["data"] = data
        return _FakeResponse(status=200, body="")

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)
        with patch.object(session, "post", side_effect=fake_post):
            await client.set_control(
                mode=ThermostatMode.AUTO,
                fan=FanMode.ON,
                heat_setpoint=20.64,
                cool_setpoint=22.86,
                current_info=info,
            )

    assert captured["url"] == f"{BASE_URL}/control"
    assert captured["data"] == {
        "mode": "3",
        "fan": "1",
        "heatSetpoint": "20.6",
        "coolSetpoint": "22.9",
    }


async def test_set_control_api_error_envelope() -> None:
    """HTTP 200 OK with error JSON raises DaikinAPIError with reason."""
    err_payload = _load_fixture("error_control_invalid_mode.json")

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)
        with (
            patch.object(
                session, "post", return_value=_FakeResponse(payload=err_payload)
            ),
            pytest.raises(
                DaikinAPIError, match="Mode not available for this thermostat"
            ) as exc_info,
        ):
            await client.set_control(mode=ThermostatMode.DRY)
        assert exc_info.value.reason == "Mode not available for this thermostat"


async def test_set_control_client_side_validation() -> None:
    """Client-side validation rejects empty, non-finite, out-of-bounds, and deadband."""
    info = ThermostatInfo.from_dict(_load_fixture("query_info_oneplus_v1.json"))

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)

        with pytest.raises(DaikinValidationError, match="At least one"):
            await client.set_control()

        with pytest.raises(DaikinValidationError, match="finite"):
            await client.set_control(heat_setpoint=float("inf"))

        with pytest.raises(DaikinValidationError, match="not in available modes"):
            await client.set_control(mode=ThermostatMode.DRY, current_info=info)

        with pytest.raises(DaikinValidationError, match="heat_setpoint"):
            await client.set_control(heat_setpoint=10.0, current_info=info)

        with pytest.raises(DaikinValidationError, match="cool_setpoint"):
            await client.set_control(cool_setpoint=30.0, current_info=info)

        with pytest.raises(DaikinValidationError, match="deadband"):
            await client.set_control(
                mode=ThermostatMode.AUTO,
                heat_setpoint=21.5,
                cool_setpoint=22.5,
                current_info=info,
            )


async def test_set_control_deadband_exact_boundary_allowed() -> None:
    """Exact deadband boundary (22.3 - 20.6 == 1.7) passes without float drift error."""
    info = ThermostatInfo.from_dict(_load_fixture("query_info_oneplus_v1.json"))

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)
        with patch.object(session, "post", return_value=_FakeResponse(body="")):
            await client.set_control(
                mode=ThermostatMode.AUTO,
                heat_setpoint=20.6,
                cool_setpoint=22.3,
                current_info=info,
            )


async def test_set_settings_success_and_errors() -> None:
    """POST /settings encodes form payload and handles error envelopes & validation."""
    err_payload = _load_fixture("error_settings_invalid_temp_units.json")
    captured: dict[str, Any] = {}

    def fake_post(url: str, *, data: dict[str, str], **_kwargs: Any) -> _FakeResponse:
        captured["url"] = url
        captured["data"] = data
        return _FakeResponse(status=200, body="")

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)
        with patch.object(session, "post", side_effect=fake_post):
            await client.set_settings(temp_units=TempUnits.CELSIUS, setpoint_delta=1.74)

        assert captured["url"] == f"{BASE_URL}/settings"
        assert captured["data"] == {
            "tempUnits": "1",
            "setpointDelta": "1.7",
        }

        with (
            patch.object(
                session, "post", return_value=_FakeResponse(payload=err_payload)
            ),
            pytest.raises(DaikinAPIError, match="Invalid tempUnits value"),
        ):
            await client.set_settings(temp_units=TempUnits.FAHRENHEIT)

        with pytest.raises(DaikinValidationError, match="At least one"):
            await client.set_settings()

        with pytest.raises(DaikinValidationError, match="temp_units"):
            await client.set_settings(temp_units=5)

        with pytest.raises(DaikinValidationError, match="positive"):
            await client.set_settings(setpoint_delta=0.0)


async def test_protocol_errors_from_http_responses() -> None:
    """Non-200 statuses, invalid JSON, and unexpected bodies raise InvalidResponse."""
    get_responses = [
        _FakeResponse(status=500, body="error"),
        _FakeResponse(status=200, body="not-json"),
        _FakeResponse(status=200, body="[]"),
    ]
    post_responses = [
        _FakeResponse(status=502, body=""),
        _FakeResponse(status=200, body="<html>oops</html>"),
        _FakeResponse(status=200, payload={"unexpected": 1}),
    ]

    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)

        with patch.object(session, "get", side_effect=get_responses):
            with pytest.raises(DaikinInvalidResponseError, match="status 500"):
                await client.get_device_info()

            with pytest.raises(DaikinInvalidResponseError, match="invalid JSON"):
                await client.get_device_info()

            with pytest.raises(DaikinInvalidResponseError, match="JSON object"):
                await client.get_device_info()

        with patch.object(session, "post", side_effect=post_responses):
            with pytest.raises(DaikinInvalidResponseError, match="status 502"):
                await client.set_control(mode=ThermostatMode.OFF)

            with pytest.raises(DaikinInvalidResponseError, match="non-JSON"):
                await client.set_control(mode=ThermostatMode.OFF)

            with pytest.raises(DaikinInvalidResponseError, match="unexpected"):
                await client.set_control(mode=ThermostatMode.OFF)


async def test_transport_errors() -> None:
    """Timeouts and connection errors map to typed exceptions."""
    async with aiohttp.ClientSession() as session:
        client = DaikinOneLocalClient(TEST_HOST, session=session)

        with (
            patch.object(session, "get", side_effect=TimeoutError()),
            pytest.raises(DaikinTimeoutError),
        ):
            await client.get_device_info()

        with (
            patch.object(
                session, "get", side_effect=aiohttp.ClientConnectionError("refused")
            ),
            pytest.raises(DaikinConnectionError),
        ):
            await client.get_device_info()

        with (
            patch.object(session, "post", side_effect=TimeoutError()),
            pytest.raises(DaikinTimeoutError),
        ):
            await client.set_control(mode=ThermostatMode.OFF)

        with (
            patch.object(
                session, "post", side_effect=aiohttp.ClientConnectionError("reset")
            ),
            pytest.raises(DaikinConnectionError),
        ):
            await client.set_control(mode=ThermostatMode.OFF)
