# aiodaikin-one-local

Async Python client library for the [Daikin One Local API](https://daikincomfort.com/dakin-one-local-api), built on `aiohttp` with zero Home Assistant dependencies.

## Features (Planned for v1.0)

- Async HTTP client supporting an injected `aiohttp.ClientSession` (or standalone context-managed session).
- Typed models for `GET /` and `GET /query/info` with forward-compatible handling of unknown fields.
- Capability detection keyed on `api_ver`, `model`, `type`, and `availableModes`.
- `POST /control` and `POST /settings` with `application/x-www-form-urlencoded` payloads, Celsius validation, and `HTTP 200 OK` error-envelope (`{"error": true, "reason": "..."}`) handling.

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
ruff check src tests
ruff format --check src tests
mypy src tests
pytest
```

## License

Apache License 2.0 — see [LICENSE](LICENSE).
