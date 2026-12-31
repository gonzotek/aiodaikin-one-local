"""Unit tests for data models, enums, and capability detection."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aiodaikin_one_local import (
    DaikinInvalidResponseError,
    DeviceInfo,
    EquipmentState,
    FanMode,
    FanState,
    TempUnits,
    ThermostatInfo,
    ThermostatMode,
    detect_capabilities,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))
    return data


def test_device_info_from_fixture() -> None:
    """Parse GET / fixture into DeviceInfo."""
    info = DeviceInfo.from_dict(_load_fixture("root_oneplus_v1.json"))
    assert info.api_ver == 1
    assert info.device_type == "residential"
    assert info.model == "ONEPLUS"
    assert info.brand == "DK"
    assert info.firmware == "4.1.6"
    assert info.extra == {}


def test_device_info_preserves_unknown_fields() -> None:
    """Unknown fields from future API versions are captured in extra."""
    data = _load_fixture("root_oneplus_v1.json")
    data["futureField"] = "v2-feature"
    info = DeviceInfo.from_dict(data)
    assert info.extra == {"futureField": "v2-feature"}


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        (lambda d: d.pop("api_ver"), "Missing required field"),
        (lambda d: d.__setitem__("api_ver", "1"), "expected int"),
        (lambda d: d.__setitem__("api_ver", True), "expected int"),
        (lambda d: d.__setitem__("model", 123), "expected str"),
    ],
)
def test_device_info_validation_errors(mutator: Any, match: str) -> None:
    """Malformed GET / payloads raise DaikinInvalidResponseError."""
    data = _load_fixture("root_oneplus_v1.json")
    mutator(data)
    with pytest.raises(DaikinInvalidResponseError, match=match):
        DeviceInfo.from_dict(data)


def test_thermostat_info_from_fixture() -> None:
    """Parse GET /query/info fixture including integer-to-float coercion."""
    info = ThermostatInfo.from_dict(_load_fixture("query_info_oneplus_v1.json"))
    assert info.name == "Thermostat"
    assert info.mode is ThermostatMode.HEAT
    assert info.raw_mode == 1
    assert info.available_modes == (
        ThermostatMode.OFF,
        ThermostatMode.HEAT,
        ThermostatMode.COOL,
        ThermostatMode.AUTO,
    )
    assert info.raw_available_modes == (0, 1, 2, 3)
    assert info.state is EquipmentState.IDLE
    assert info.fan is FanMode.AUTO
    assert info.fan_state is FanState.OFF
    assert info.temp_units is TempUnits.FAHRENHEIT
    assert info.space_temp == 20.7
    assert info.heat_setpoint == 20.6
    assert info.cool_setpoint == 22.8
    assert info.heat_setpoint_max == 25.0
    assert isinstance(info.heat_setpoint_max, float)
    assert info.setpoint_delta == 1.7
    assert info.space_hum == 42.0
    assert isinstance(info.space_hum, float)
    assert info.extra == {}


def test_thermostat_info_forward_compat_unknown_enums_and_fields() -> None:
    """Unknown enum values and extra keys do not crash parsing."""
    data = _load_fixture("query_info_oneplus_v1.json")
    data["mode"] = 99
    data["availableModes"] = [0, 1, 99]
    data["state"] = 42
    data["fan"] = 7
    data["fanState"] = 3
    data["tempUnits"] = 2
    data["outdoorTemp"] = 12.3

    info = ThermostatInfo.from_dict(data)
    assert info.mode is None
    assert info.raw_mode == 99
    assert info.available_modes == (ThermostatMode.OFF, ThermostatMode.HEAT)
    assert info.raw_available_modes == (0, 1, 99)
    assert info.state is None
    assert info.raw_state == 42
    assert info.fan is None
    assert info.raw_fan == 7
    assert info.fan_state is None
    assert info.raw_fan_state == 3
    assert info.temp_units is None
    assert info.raw_temp_units == 2
    assert info.extra == {"outdoorTemp": 12.3}


@pytest.mark.parametrize(
    ("mutator", "match"),
    [
        (lambda d: d.pop("spaceTemp"), "Missing required field"),
        (lambda d: d.__setitem__("spaceTemp", True), "expected number"),
        (lambda d: d.__setitem__("spaceTemp", float("nan")), "finite number"),
        (lambda d: d.__setitem__("availableModes", "0,1"), "expected list"),
        (lambda d: d.__setitem__("availableModes", [0, True]), "elements must be int"),
    ],
)
def test_thermostat_info_validation_errors(mutator: Any, match: str) -> None:
    """Malformed GET /query/info payloads raise DaikinInvalidResponseError."""
    data = _load_fixture("query_info_oneplus_v1.json")
    mutator(data)
    with pytest.raises(DaikinInvalidResponseError, match=match):
        ThermostatInfo.from_dict(data)


def test_detect_capabilities_oneplus() -> None:
    """Capabilities reflect residential ONEPLUS fixture."""
    device = DeviceInfo.from_dict(_load_fixture("root_oneplus_v1.json"))
    info = ThermostatInfo.from_dict(_load_fixture("query_info_oneplus_v1.json"))
    caps = detect_capabilities(device, info)

    assert caps.api_ver == 1
    assert caps.model == "ONEPLUS"
    assert caps.device_type == "residential"
    assert caps.supports_heat is True
    assert caps.supports_cool is True
    assert caps.supports_auto is True
    assert caps.supports_emergency_heat is False
    assert caps.supports_fan_only is False
    assert caps.supports_dry is False
    assert caps.supports_fan_control is True
    assert caps.supports_humidity is True
    assert caps.supports_settings is True


def test_detect_capabilities_extended_modes() -> None:
    """Capabilities detect P1P2/S21/heat-pump modes when advertised."""
    device = DeviceInfo.from_dict(_load_fixture("root_oneplus_v1.json"))
    data = _load_fixture("query_info_oneplus_v1.json")
    data["availableModes"] = [0, 1, 2, 3, 4, 5, 6]
    info = ThermostatInfo.from_dict(data)
    caps = detect_capabilities(device, info)

    assert caps.supports_emergency_heat is True
    assert caps.supports_fan_only is True
    assert caps.supports_dry is True
