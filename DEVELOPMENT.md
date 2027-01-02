# Developing Noviq

## Local setup

Use the repository root as your starting directory. The tested Windows setup
uses Git 2.50.1, Python 3.12.10 and uv 0.13.6. Python 3.12 is the supported
minor version. See the [uv installation guide](https://docs.astral.sh/uv/getting-started/installation/).

```sh
cd backend
uv sync --locked
uv run --locked python -c "import sys, noviq; print(sys.executable, noviq.__version__)"
```

The interpreter should be inside `backend/.venv`. No manual activation is
necessary. If the user cache is unwritable on Windows, set
`$env:UV_CACHE_DIR = Join-Path $PWD '.uv-cache'` in PowerShell from
`backend/` before running uv. Keep the cache and virtual environment local.

The local dataset loaders need no settings. [The example file](.env.example) documents
this. When settings are added, document safe examples there and keep secrets
out of Git and logs. Keep private JSON and other datasets under `datasets/`
or `uploads/`. Ignore rules cannot detect sensitive content elsewhere.

## Run the API

From `backend/`, run the [FastAPI app](backend/src/noviq/api/main.py)
on the loopback interface only. Initialize the local workspace under the
same OS account and working directory as the server and the example client.

```sh
uv run --locked python -m noviq.workspace
uv run --locked uvicorn noviq.api.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The [initializer](backend/src/noviq/workspace.py) creates
`uploads/workspace.key` once and never prints it. The first authorized
dataset operation creates `uploads/datasets.sqlite3`. The database holds
original bytes in cleartext. Protect this directory with OS permissions.
Keep keys out of URLs, shell history, screenshots, logs and version control.
If dataset routes return 401, check the current directory, the account's
read access and the Authorization header. Health requires no key.

From another terminal, run `uv run --locked python examples/dataset_demo.py`.
The [demo](backend/examples/dataset_demo.py) uses the local HTTP client
and reads the bearer key directly from disk. For a custom upload send
`multipart/form-data` with exactly one file named `file`. Include the
exact worksheet name in the optional text field `sheet` for a workbook
with multiple worksheets. Use the returned UUID for subsequent calls.

Use `--reload --reload-dir src` during local editing. Stop with Ctrl+C.
Keep [Uvicorn access logging](https://uvicorn.dev/settings/#logging)
disabled to avoid duplicating events with raw request targets. The
[middleware](backend/src/noviq/api/requests.py) emits JSON through the
Uvicorn logger at INFO. Do not enable debug tracebacks with private data.

In a second PowerShell terminal, inspect the status, content and request ID.

```powershell
$response = Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8000/health
$response.StatusCode
$response.Content
$response.Headers['X-Request-ID']
```

Use `/openapi.json` for the machine-readable schema and `/docs` for Swagger UI.
The [API tests](backend/tests/test_api.py) use FastAPI's TestClient with
the locked development dependency httpx2. Run
`uv run --locked pytest -q tests/test_api.py tests/test_dataset_api.py tests/test_datasets.py -W error`
without a server. Tests create separate temporary workspaces.
Add failure probes only to isolated apps created by the test suite.

## Verify the analytics API

From `backend/`, run the model and route tests with temporary workspaces.
The live demo requires the server and its workspace key.

```sh
uv run --locked pytest -q tests/test_analysis_models.py tests/test_analytics_api.py -W error
uv run --locked python examples/analytics_demo.py
```

Use `application/json` for analytics POST requests. The
[models](backend/src/noviq/api/analysis_models.py) allow at most eight
filters, eight grouping columns, 256 characters per selected column name
and 1,024 characters per filter value. Individual operations can impose
smaller limits. Aggregates allow 100 groups, charts 20 bars and previews
20 rows by 20 columns. Use exact names from the schema.

The [route handler](backend/src/noviq/api/analysis_route.py) rejects
requests over 16 KiB with `413 request_too_large` and results over 128 KiB
with `422 result_too_large`. Reduce the selection or grouping before retrying.
Other invalid arguments return `422 invalid_request`. Keep workspace keys
on the server side of future web integrations. Never log request bodies,
raw result data or chart payloads.

## Verify changes

Run from `backend/`. A nonzero exit code means the corresponding check failed.

```sh
uv lock --check
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked pytest -q
```

For the loader suites use `uv run --locked pytest -q tests/test_csv_loader.py tests/test_json_loader.py tests/test_excel_loader.py tests/test_loader.py`.
If Windows denies pytest access to its default temporary folder, run these
PowerShell commands from `backend/`. A fresh name matters because pytest
clears a supplied base directory before use.

```powershell
New-Item -ItemType Directory -Force .pytest_cache | Out-Null
$testDir = Join-Path '.pytest_cache' ([guid]::NewGuid().ToString())
uv run --locked pytest -q --basetemp $testDir
```

Use `uv run --locked ruff format .` to apply formatting. Review the diff.
Use `uv build` to create a source archive and wheel in ignored `dist/`.
Check the lock separately before building. To test the current wheel without
the editable installation, run this single command from the same directory.

```sh
uv run --no-project --isolated --with ./dist/noviq-0.1.0-py3-none-any.whl python -I -c "import noviq; print(noviq.__file__, noviq.__version__)"
```

## Package boundaries

- [pyproject.toml](backend/pyproject.toml) holds project metadata, Python
  constraints, build settings, development dependencies and tool settings.
- [uv.lock](backend/uv.lock) records the resolved versions. Use `uv add` for
  runtime dependencies and `uv add --dev` for developer tools. Review both
  files together. Avoid editing the lock by hand.
- [src/noviq](backend/src/noviq/) contains importable Python code.
  Keep functions small, typed and explicit about invalid inputs.
- [Charts](backend/src/noviq/charts.py) consume structured analytics results.
  Keep Plotly imports outside the analytics package. Run the chart tests with
  `uv run --locked pytest -q tests/test_charts.py` from `backend/`.
  Keep exported charts under the ignored `reports/` directory. The
  [standalone HTML option](https://plotly.com/python-api-reference/generated/plotly.io.to_html.html)
  embeds the rendering library for offline use.
- [tests](backend/tests/) contains pytest tests. Prefer deterministic fixtures
  with known answers. Use generated temporary files for private or invalid inputs.
- [Dataset loading](backend/src/noviq/analytics/loader.py) takes an authorized
  local path. Keep filesystem permissions in the calling layer. Never forward
  an untrusted path from an HTTP request or model directly to this function.
  Keep shared limits in [tabular.py](backend/src/noviq/analytics/tabular.py).
  Generate workbook and JSON fixtures in pytest temporary directories.

## Git workflow

1. At the root, inspect `git status -sb`, `git remote -v` and
   `git log -5 --oneline --decorate`. Preserve unrelated work.
2. Start each milestone from verified `main`. Use `git switch -c feature/<topic>`
   with a descriptive topic in place of the placeholder.
3. Implement, update the guides and run the checks. Stage specific paths.
   Review `git diff --cached` and `git diff --cached --check`.
4. Make a focused Conventional Commit such as
   `test: cover empty CSV inputs`. Use `feat` for features, `fix` for fixes,
   `docs` for documentation and `chore` for tooling.
5. Review each outgoing commit for sensitive or machine-local files. Push
   the feature branch with `git push -u origin feature/<topic>`.
6. Open a GitHub pull request targeting `main`. Describe the change, tests
   and limitations. Keep incomplete work in draft and push follow-up commits
   to the same branch.
7. After review and successful checks, choose **Create a merge commit**.
   Retain the feature branch on GitHub. Switch to local `main`, run
   `git pull --ff-only origin main` and repeat the checks on the merged code.
   Investigate any divergence before proceeding. Deployment requires
   separate authorization.
