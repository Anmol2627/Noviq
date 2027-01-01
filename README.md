# Noviq

*Intelligence behind every number.*

Noviq is a data analysis platform in development. The goal is to ask a question
about a dataset and get an answer you can trace to the rows, filters and
calculations that produced it.

**Phase 1.1 · Local CSV loading** — Load small CSV files into Pandas tables
with explicit validation. Schema inspection and statistical analysis are
still ahead. There is no upload service, model integration or UI yet.

## Try the CSV loader

With Git, [uv](https://docs.astral.sh/uv/getting-started/installation/) and
Python 3.12 available, run these commands from the repository root.

```sh
cd backend
uv sync --locked
uv run --locked python -c "import noviq; print(noviq.__version__)"
uv run --locked pytest -q
```

The first sync needs package downloads. No credentials are required.
Run this example in Python from `backend/` using `uv run --locked python`.
It creates and removes a small synthetic CSV in a temporary directory.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from noviq.analytics.csv_loader import load_csv

with TemporaryDirectory(dir=".") as folder:
    source = Path(folder) / "employees.csv"
    source.write_bytes(b"id,region,salary\n007,NA,30000\n008,EU,\n009,EU,50000\n")
    frame = load_csv(source)

print(frame.to_string(index=False))
print(frame.shape)
```

```text
 id region salary
007     NA  30000
008     EU   <NA>
009     EU  50000
(3, 3)
```

The table contains three rows and three columns. All columns use nullable
text. The region code `NA` is literal text. The missing salary displays as
`<NA>`. Convert measurements deliberately before doing arithmetic.

### Accepted files

- Use a trusted local path to a regular `.csv` file, UTF-8 with or without
  a byte order mark. The caller is responsible for authorizing the path.
- Use comma separators and double quotes. No delimiter detection is attempted.
  A semicolon-separated table can appear as a single column.
- Supply unique, nonblank column names and at least one data record.
  Names are compared exactly. Each record must match the header width.
- Blank lines outside quoted fields are skipped. Empty fields, including
  quoted empty strings, become missing. Spaces and duplicate rows are kept.
- Limits are 5 MiB, 256 columns and 250,000 data cells. Python's CSV
  parser also limits individual field length.

[load_csv](backend/src/noviq/analytics/csv_loader.py) reads without writing
to the file. It raises `CsvValidationError` for invalid CSV input and leaves
filesystem exceptions such as `FileNotFoundError` available to the caller.

## Where to start

- [Development guide](DEVELOPMENT.md) covers setup, checks and Git workflow.
- [Architecture](docs/architecture.md) traces a proposed query from input to evidence.
- [The roadmap](ROADMAP.md) tracks implemented and planned features.
