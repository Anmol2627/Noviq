# Noviq

*Intelligence behind every number.*

Noviq is a data analysis platform in development. The goal is to ask a question
about a dataset and get an answer you can trace to the rows, filters and
calculations that produced it.

**Phase 0 · Project foundation** — An installable Python package, locked
development tools and a packaging smoke test are available. CSV support comes
next. There is no analysis engine, model integration, web server or UI yet.

## Try the foundation

With Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) and
Python 3.12 available, run these commands from the repository root.

```sh
cd backend
uv sync --locked
uv run --locked python -c "import noviq; print(noviq.__version__)"
uv run --locked pytest -q
```

Expect `0.1.0` and one passing test. The first sync needs package downloads.
No API key, environment file or paid service is required.

## Where to start

- [Development guide](DEVELOPMENT.md) covers setup, checks and Git workflow.
- [Architecture](docs/architecture.md) traces a proposed query from input to evidence.
- [The roadmap](ROADMAP.md) tracks implemented and planned features.
