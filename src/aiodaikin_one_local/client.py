"""Async HTTP client for the Daikin One Local API."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from types import TracebackType
from typing import Any, Self

import aiohttp

from .exceptions import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinInvalidResponseError,
    DaikinTimeoutError,
    DaikinValidationError,
)
from .models import (
    DeviceCapabilities,
    DeviceInfo,
    FanMode,
    TempUnits,
    ThermostatInfo,
    ThermostatMode,
    detect_capabilities,
)

DEFAULT_PORT = 80
DEFAULT_TIMEOUT = 10.0


def _build_base_url(host: str, port: int) -> str:
    clean_host = host.strip().rstrip(".")
    if not clean_host:
        raise DaikinValidationError("Host must be a non-empty string")
    if "://" in clean_host or "/" in clean_host:
        raise DaikinValidationError(
            "Host must be an IP address or hostname without scheme or path"
        )
    if isinstance(port, bool) or not (1 <= port <= 65535):
        raise DaikinValidationError(f"Port must be between 1 and 65535, got {port!r}")

    netloc = (
        f"[{clean_host}]"
        if ":" in clean_host and not clean_host.startswith("[")
        else clean_host
    )
    if port == DEFAULT_PORT:
        return f"http://{netloc}"
    return f"http://{netloc}:{port}"


def _validate_int_param(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DaikinValidationError(
            f"{name} must be an int, got {type(value).__name__}"
        )
    return int(value)


def _validate_temp_param(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise DaikinValidationError(
            f"{name} must be a number, got {type(value).__name__}"
        )
    result = float(value)
    if not math.isfinite(result):
        raise DaikinValidationError(f"{name} must be a finite number")
    return round(result, 1)


class DaikinOneLocalClient:
    """Async client for communicating with a Daikin One thermostat over LAN."""

    def __init__(
        self,
        host: str,
        *,
        port: int = DEFAULT_PORT,
        session: aiohttp.ClientSession | None = None,
        timeout: float = DEFAULT_TIMEOUT,
    ) -> None:
        """Initialize the client for a single thermostat."""
        if isinstance(timeout, bool) or timeout <= 0 or not math.isfinite(timeout):
            raise DaikinValidationError("Timeout must be a positive finite number")
        self._base_url = _build_base_url(host, port)
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._session = session
        self._owns_session = session is None

    @property
    def base_url(self) -> str:
        """Return the thermostat base URL."""
        return self._base_url

    async def __aenter__(self) -> Self:
        """Enter async context, creating an owned session if needed."""
        self._ensure_session()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit async context, closing the session only if owned."""
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP session if created by this client."""
        if self._owns_session and self._session is not None:
            if not self._session.closed:
                await self._session.close()
            self._session = None

    def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None or (self._owns_session and self._session.closed):
            self._session = aiohttp.ClientSession()
        return self._session

    async def _get_json(self, path: str) -> Mapping[str, Any]:
        session = self._ensure_session()
        url = f"{self._base_url}{path}"
        try:
            async with session.get(url, timeout=self._timeout) as response:
                body = await response.text()
                if response.status != 200:
                    raise DaikinInvalidResponseError(
                        f"GET {path} returned unexpected HTTP status {response.status}"
                    )
        except TimeoutError as err:
            raise DaikinTimeoutError(f"Timed out requesting GET {path}") from err
        except aiohttp.ClientError as err:
            raise DaikinConnectionError(
                f"Connection error requesting GET {path}: {err}"
            ) from err

        try:
            parsed: Any = json.loads(body)
        except json.JSONDecodeError as err:
            raise DaikinInvalidResponseError(
                f"GET {path} returned invalid JSON"
            ) from err

        if not isinstance(parsed, dict):
            raise DaikinInvalidResponseError(
                f"GET {path} expected JSON object, got {type(parsed).__name__}"
            )
        return parsed

    async def _post_form(self, path: str, payload: dict[str, str]) -> None:
        session = self._ensure_session()
        url = f"{self._base_url}{path}"
        try:
            async with session.post(
                url, data=payload, timeout=self._timeout
            ) as response:
                body = (await response.text()).strip()
                if response.status != 200:
                    raise DaikinInvalidResponseError(
                        f"POST {path} returned unexpected HTTP status {response.status}"
                    )
        except TimeoutError as err:
            raise DaikinTimeoutError(f"Timed out requesting POST {path}") from err
        except aiohttp.ClientError as err:
            raise DaikinConnectionError(
                f"Connection error requesting POST {path}: {err}"
            ) from err

        if not body:
            return

        try:
            parsed: Any = json.loads(body)
        except json.JSONDecodeError as err:
            raise DaikinInvalidResponseError(
                f"POST {path} returned unexpected non-JSON body"
            ) from err

        if isinstance(parsed, dict) and parsed.get("error") is True:
            reason = parsed.get("reason")
            message = (
                reason
                if isinstance(reason, str) and reason
                else "Unknown Daikin API error"
            )
            raise DaikinAPIError(message)

        raise DaikinInvalidResponseError(
            f"POST {path} returned unexpected response body: {parsed!r}"
        )

    async def get_device_info(self) -> DeviceInfo:
        """Fetch device and API metadata from ``GET /``."""
        data = await self._get_json("/")
        return DeviceInfo.from_dict(data)

    async def get_info(self) -> ThermostatInfo:
        """Fetch current thermostat state and telemetry from ``GET /query/info``."""
        data = await self._get_json("/query/info")
        return ThermostatInfo.from_dict(data)

    async def get_capabilities(
        self,
        *,
        device_info: DeviceInfo | None = None,
        info: ThermostatInfo | None = None,
    ) -> DeviceCapabilities:
        """Return detected capabilities, fetching missing metadata if needed."""
        resolved_device = (
            device_info if device_info is not None else await self.get_device_info()
        )
        resolved_info = info if info is not None else await self.get_info()
        return detect_capabilities(resolved_device, resolved_info)

    async def set_control(
        self,
        *,
        mode: ThermostatMode | int | None = None,
        fan: FanMode | int | None = None,
        heat_setpoint: float | None = None,
        cool_setpoint: float | None = None,
        current_info: ThermostatInfo | None = None,
    ) -> None:
        """Update operational mode, fan setting, and/or setpoints via ``POST /control``.

        All temperatures are in degrees Celsius and rounded to 1 decimal place.
        When ``current_info`` is provided, mode availability, setpoint bounds, and
        Auto-mode deadband (``setpoint_delta``) are validated before sending.
        """
        payload: dict[str, str] = {}

        mode_int = _validate_int_param(mode, "mode") if mode is not None else None
        fan_int = _validate_int_param(fan, "fan") if fan is not None else None
        heat_val = (
            _validate_temp_param(heat_setpoint, "heat_setpoint")
            if heat_setpoint is not None
            else None
        )
        cool_val = (
            _validate_temp_param(cool_setpoint, "cool_setpoint")
            if cool_setpoint is not None
            else None
        )

        if (
            mode_int is None
            and fan_int is None
            and heat_val is None
            and cool_val is None
        ):
            raise DaikinValidationError(
                "At least one control parameter must be provided"
            )

        if current_info is not None:
            if (
                mode_int is not None
                and mode_int not in current_info.raw_available_modes
            ):
                raise DaikinValidationError(
                    f"Mode {mode_int} is not in available modes "
                    f"{current_info.raw_available_modes}"
                )
            if heat_val is not None and not (
                current_info.heat_setpoint_min
                <= heat_val
                <= current_info.heat_setpoint_max
            ):
                raise DaikinValidationError(
                    f"heat_setpoint {heat_val} outside allowed range "
                    f"[{current_info.heat_setpoint_min}, "
                    f"{current_info.heat_setpoint_max}]"
                )
            if cool_val is not None and not (
                current_info.cool_setpoint_min
                <= cool_val
                <= current_info.cool_setpoint_max
            ):
                raise DaikinValidationError(
                    f"cool_setpoint {cool_val} outside allowed range "
                    f"[{current_info.cool_setpoint_min}, "
                    f"{current_info.cool_setpoint_max}]"
                )
            effective_mode = mode_int if mode_int is not None else current_info.raw_mode
            if effective_mode == ThermostatMode.AUTO:
                effective_heat = (
                    heat_val if heat_val is not None else current_info.heat_setpoint
                )
                effective_cool = (
                    cool_val if cool_val is not None else current_info.cool_setpoint
                )
                gap = round(effective_cool - effective_heat, 4)
                min_delta = round(current_info.setpoint_delta, 4)
                if gap < min_delta:
                    raise DaikinValidationError(
                        "Auto mode deadband violation: "
                        f"cool_setpoint ({effective_cool}) - "
                        f"heat_setpoint ({effective_heat}) = {gap} < "
                        f"setpoint_delta ({min_delta})"
                    )

        if mode_int is not None:
            payload["mode"] = str(mode_int)
        if fan_int is not None:
            payload["fan"] = str(fan_int)
        if heat_val is not None:
            payload["heatSetpoint"] = f"{heat_val:.1f}"
        if cool_val is not None:
            payload["coolSetpoint"] = f"{cool_val:.1f}"

        await self._post_form("/control", payload)

    async def set_settings(
        self,
        *,
        temp_units: TempUnits | int | None = None,
        setpoint_delta: float | None = None,
    ) -> None:
        """Update persistent thermostat settings via ``POST /settings``."""
        payload: dict[str, str] = {}

        units_int = (
            _validate_int_param(temp_units, "temp_units")
            if temp_units is not None
            else None
        )
        delta_val = (
            _validate_temp_param(setpoint_delta, "setpoint_delta")
            if setpoint_delta is not None
            else None
        )

        if units_int is None and delta_val is None:
            raise DaikinValidationError(
                "At least one settings parameter must be provided"
            )

        if units_int is not None:
            if units_int not in (TempUnits.FAHRENHEIT, TempUnits.CELSIUS):
                raise DaikinValidationError(
                    f"temp_units must be 0 (Fahrenheit) or 1 (Celsius), got {units_int}"
                )
            payload["tempUnits"] = str(units_int)

        if delta_val is not None:
            if delta_val <= 0:
                raise DaikinValidationError(
                    f"setpoint_delta must be positive, got {delta_val}"
                )
            payload["setpointDelta"] = f"{delta_val:.1f}"

        await self._post_form("/settings", payload)
