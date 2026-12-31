"""Typed data models, enums, and capability detection for Daikin One Local API."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any

from .exceptions import DaikinInvalidResponseError


class ThermostatMode(IntEnum):
    """Daikin One thermostat HVAC mode values."""

    OFF = 0
    HEAT = 1
    COOL = 2
    AUTO = 3
    EMERGENCY_HEAT = 4
    FAN_ONLY = 5
    DRY = 6


class EquipmentState(IntEnum):
    """Daikin One active equipment operational state values."""

    COOLING = 1
    OVERCOOLING = 2
    HEATING = 3
    FAN = 4
    IDLE = 5
    WAITING_TO_COOL = 6
    WAITING_TO_HEAT = 7
    AUX_FAN = 8


class FanMode(IntEnum):
    """Daikin One configured blower fan mode values."""

    AUTO = 0
    ON = 1
    SCHEDULE = 2


class FanState(IntEnum):
    """Daikin One active blower fan running state values."""

    OFF = 0
    RUNNING = 1


class TempUnits(IntEnum):
    """Daikin One thermostat touchscreen display temperature units."""

    FAHRENHEIT = 0
    CELSIUS = 1


def _require_str(data: Mapping[str, Any], key: str) -> str:
    if key not in data:
        raise DaikinInvalidResponseError(f"Missing required field: {key!r}")
    value = data[key]
    if not isinstance(value, str):
        raise DaikinInvalidResponseError(
            f"Field {key!r} expected str, got {type(value).__name__}"
        )
    return value


def _require_int(data: Mapping[str, Any], key: str) -> int:
    if key not in data:
        raise DaikinInvalidResponseError(f"Missing required field: {key!r}")
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise DaikinInvalidResponseError(
            f"Field {key!r} expected int, got {type(value).__name__}"
        )
    return value


def _require_float(data: Mapping[str, Any], key: str) -> float:
    if key not in data:
        raise DaikinInvalidResponseError(f"Missing required field: {key!r}")
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise DaikinInvalidResponseError(
            f"Field {key!r} expected number, got {type(value).__name__}"
        )
    result = float(value)
    if not math.isfinite(result):
        raise DaikinInvalidResponseError(f"Field {key!r} must be a finite number")
    return result


def _require_int_list(data: Mapping[str, Any], key: str) -> tuple[int, ...]:
    if key not in data:
        raise DaikinInvalidResponseError(f"Missing required field: {key!r}")
    value = data[key]
    if not isinstance(value, list):
        raise DaikinInvalidResponseError(
            f"Field {key!r} expected list, got {type(value).__name__}"
        )
    items: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, int):
            raise DaikinInvalidResponseError(
                f"Field {key!r} elements must be int, got {type(item).__name__}"
            )
        items.append(item)
    return tuple(items)


def _parse_enum[E: IntEnum](enum_cls: type[E], value: int) -> E | None:
    try:
        return enum_cls(value)
    except ValueError:
        return None


_DEVICE_INFO_KEYS = frozenset({"api_ver", "type", "model", "brand", "firmware"})

_THERMOSTAT_INFO_KEYS = frozenset(
    {
        "name",
        "mode",
        "availableModes",
        "state",
        "fan",
        "fanState",
        "tempUnits",
        "spaceTemp",
        "heatSetpoint",
        "coolSetpoint",
        "coolSetpointMax",
        "coolSetpointMin",
        "heatSetpointMax",
        "heatSetpointMin",
        "setpointDelta",
        "spaceHum",
    }
)


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    """Device and API metadata returned by ``GET /``."""

    api_ver: int
    device_type: str
    model: str
    brand: str
    firmware: str
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DeviceInfo:
        """Parse a ``GET /`` JSON object into a ``DeviceInfo``."""
        extra = {k: v for k, v in data.items() if k not in _DEVICE_INFO_KEYS}
        return cls(
            api_ver=_require_int(data, "api_ver"),
            device_type=_require_str(data, "type"),
            model=_require_str(data, "model"),
            brand=_require_str(data, "brand"),
            firmware=_require_str(data, "firmware"),
            extra=extra,
        )


@dataclass(frozen=True, slots=True)
class ThermostatInfo:
    """Thermostat state and telemetry returned by ``GET /query/info``."""

    name: str
    mode: ThermostatMode | None
    raw_mode: int
    available_modes: tuple[ThermostatMode, ...]
    raw_available_modes: tuple[int, ...]
    state: EquipmentState | None
    raw_state: int
    fan: FanMode | None
    raw_fan: int
    fan_state: FanState | None
    raw_fan_state: int
    temp_units: TempUnits | None
    raw_temp_units: int
    space_temp: float
    heat_setpoint: float
    cool_setpoint: float
    cool_setpoint_max: float
    cool_setpoint_min: float
    heat_setpoint_max: float
    heat_setpoint_min: float
    setpoint_delta: float
    space_hum: float
    extra: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ThermostatInfo:
        """Parse a ``GET /query/info`` JSON object into a ``ThermostatInfo``."""
        raw_mode = _require_int(data, "mode")
        raw_available_modes = _require_int_list(data, "availableModes")
        raw_state = _require_int(data, "state")
        raw_fan = _require_int(data, "fan")
        raw_fan_state = _require_int(data, "fanState")
        raw_temp_units = _require_int(data, "tempUnits")

        known_modes = tuple(
            parsed
            for raw in raw_available_modes
            if (parsed := _parse_enum(ThermostatMode, raw)) is not None
        )
        extra = {k: v for k, v in data.items() if k not in _THERMOSTAT_INFO_KEYS}

        return cls(
            name=_require_str(data, "name"),
            mode=_parse_enum(ThermostatMode, raw_mode),
            raw_mode=raw_mode,
            available_modes=known_modes,
            raw_available_modes=raw_available_modes,
            state=_parse_enum(EquipmentState, raw_state),
            raw_state=raw_state,
            fan=_parse_enum(FanMode, raw_fan),
            raw_fan=raw_fan,
            fan_state=_parse_enum(FanState, raw_fan_state),
            raw_fan_state=raw_fan_state,
            temp_units=_parse_enum(TempUnits, raw_temp_units),
            raw_temp_units=raw_temp_units,
            space_temp=_require_float(data, "spaceTemp"),
            heat_setpoint=_require_float(data, "heatSetpoint"),
            cool_setpoint=_require_float(data, "coolSetpoint"),
            cool_setpoint_max=_require_float(data, "coolSetpointMax"),
            cool_setpoint_min=_require_float(data, "coolSetpointMin"),
            heat_setpoint_max=_require_float(data, "heatSetpointMax"),
            heat_setpoint_min=_require_float(data, "heatSetpointMin"),
            setpoint_delta=_require_float(data, "setpointDelta"),
            space_hum=_require_float(data, "spaceHum"),
            extra=extra,
        )


@dataclass(frozen=True, slots=True)
class DeviceCapabilities:
    """Detected capabilities of a Daikin One thermostat."""

    api_ver: int
    model: str
    device_type: str
    supported_modes: frozenset[ThermostatMode]
    supports_heat: bool
    supports_cool: bool
    supports_auto: bool
    supports_emergency_heat: bool
    supports_fan_only: bool
    supports_dry: bool
    supports_fan_control: bool
    supports_humidity: bool
    supports_settings: bool


def detect_capabilities(
    device_info: DeviceInfo,
    info: ThermostatInfo,
) -> DeviceCapabilities:
    """Derive device capabilities from ``GET /`` and ``GET /query/info`` payloads."""
    modes = frozenset(info.available_modes)
    return DeviceCapabilities(
        api_ver=device_info.api_ver,
        model=device_info.model,
        device_type=device_info.device_type,
        supported_modes=modes,
        supports_heat=ThermostatMode.HEAT in modes,
        supports_cool=ThermostatMode.COOL in modes,
        supports_auto=ThermostatMode.AUTO in modes,
        supports_emergency_heat=ThermostatMode.EMERGENCY_HEAT in modes,
        supports_fan_only=ThermostatMode.FAN_ONLY in modes,
        supports_dry=ThermostatMode.DRY in modes,
        supports_fan_control=info.fan is not None,
        supports_humidity=math.isfinite(info.space_hum),
        supports_settings=device_info.api_ver >= 1,
    )
