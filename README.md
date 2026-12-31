# aiodaikin-one-local

Async Python client library for the [Daikin One Local API](https://daikincomfort.com/dakin-one-local-api), built on `aiohttp` with zero Home Assistant dependencies.

## Features

- Async HTTP client supporting an injected `aiohttp.ClientSession` (for Home Assistant) or a standalone context-managed session.
- Typed models (`DeviceInfo`, `ThermostatInfo`) and `IntEnum` definitions for `GET /` and `GET /query/info` with forward-compatible handling of unknown fields and enum values.
- Capability detection (`detect_capabilities()`) keyed on `api_ver`, `model`, `device_type`, and `availableModes`.
- `POST /control` and `POST /settings` with `application/x-www-form-urlencoded` payloads, 1-decimal Celsius formatting, optional device-bounds & Auto-mode deadband validation, and `HTTP 200 OK` error-envelope (`{"error": true, "reason": "..."}`) handling.

## Usage

### Standalone (Context Manager)

```python
import asyncio
from aiodaikin_one_local import DaikinOneLocalClient, ThermostatMode


async def main() -> None:
    async with DaikinOneLocalClient("192.0.2.10") as client:
        device = await client.get_device_info()
        info = await client.get_info()
        caps = await client.get_capabilities(device_info=device, info=info)
        print(device.model, info.space_temp, caps.supported_modes)

        await client.set_control(
            mode=ThermostatMode.HEAT,
            heat_setpoint=20.6,
            current_info=info,
        )


asyncio.run(main())
```

### Injected `aiohttp.ClientSession` (Home Assistant)

```python
client = DaikinOneLocalClient("192.0.2.10", session=hass_session)
info = await client.get_info()
# client.close() will NOT close the injected session.
```

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check src tests
ruff format --check src tests
mypy src tests
pytest --cov=aiodaikin_one_local
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
