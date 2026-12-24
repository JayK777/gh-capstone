---
applyTo: "src/**"
---
# Python Implementation Rules
- Python version: 3.11+
- All public functions must have type hints.
- Use `pathlib.Path` for file operations — never `os.path`.
- Use `httpx` for HTTP calls with an explicit timeout (3 s default via `request_with_retry`; never omit it).
- Load secrets exclusively from `os.environ` or `python-dotenv` — never hardcode.
- Maximum function length: 30 lines. Extract helpers beyond that.
- Import order: stdlib → third-party → local (enforced by isort).
- All modules must define `__all__`.
