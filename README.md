# Zaby Python SDK

Python SDK for developers building applications with the Zaby platform.

The package is in initial development. Client interfaces and supported platform
capabilities will be defined as the SDK evolves.

## Local development

Requires Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync --locked
uv run --locked python -c "import zaby_sdk; print(zaby_sdk.__version__)"
uv run --locked ruff check .
uv run --locked ruff format --check .
uv build
```

The distribution is named `zaby-python-sdk` and the Python import is
`zaby_sdk`. The source lives in `src/zaby_sdk`.
