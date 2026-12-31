"""Exception hierarchy for the Daikin One Local API client."""

from __future__ import annotations


class DaikinLocalError(Exception):
    """Base exception for all Daikin One Local API errors."""


class DaikinConnectionError(DaikinLocalError):
    """Raised when a network or transport error occurs."""


class DaikinTimeoutError(DaikinConnectionError):
    """Raised when a request to the thermostat times out."""


class DaikinInvalidResponseError(DaikinLocalError):
    """Raised when the thermostat returns an unexpected or malformed response."""


class DaikinAPIError(DaikinLocalError):
    """Raised when the thermostat returns an application-level error envelope."""

    def __init__(self, reason: str) -> None:
        """Initialize with the thermostat-reported error reason."""
        super().__init__(reason)
        self.reason = reason


class DaikinValidationError(DaikinLocalError, ValueError):
    """Raised when caller-supplied parameters fail client-side validation."""
