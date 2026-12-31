"""Async Python client for the Daikin One Local API."""

from __future__ import annotations

from .client import DEFAULT_PORT, DEFAULT_TIMEOUT, DaikinOneLocalClient
from .exceptions import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinInvalidResponseError,
    DaikinLocalError,
    DaikinTimeoutError,
    DaikinValidationError,
)
from .models import (
    DeviceCapabilities,
    DeviceInfo,
    EquipmentState,
    FanMode,
    FanState,
    TempUnits,
    ThermostatInfo,
    ThermostatMode,
    detect_capabilities,
)

__version__ = "0.0.0.dev0"

__all__ = [
    "DEFAULT_PORT",
    "DEFAULT_TIMEOUT",
    "DaikinAPIError",
    "DaikinConnectionError",
    "DaikinInvalidResponseError",
    "DaikinLocalError",
    "DaikinOneLocalClient",
    "DaikinTimeoutError",
    "DaikinValidationError",
    "DeviceCapabilities",
    "DeviceInfo",
    "EquipmentState",
    "FanMode",
    "FanState",
    "TempUnits",
    "ThermostatInfo",
    "ThermostatMode",
    "__version__",
    "detect_capabilities",
]
