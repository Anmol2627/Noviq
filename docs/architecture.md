# Noviq architecture

## Local HTTP service

Uvicorn serves the [FastAPI application](../backend/src/noviq/api/main.py)
on loopback. It exposes `GET /health`, dataset and analytics routes. FastAPI uses the
[response type](https://fastapi.tiangolo.com/tutorial/response-model/)
for validation and OpenAPI documentation. The health response reports
the installed version and liveness. No database, files or models are needed.

The [ASGI middleware](../backend/src/noviq/api/requests.py) assigns a UUID
to each HTTP request, stores it on request state and sets `X-Request-ID`
when the response starts. It measures elapsed application time with a
monotonic clock until the handler finishes, including streaming and
background work. This excludes client network latency outside the app.
The JSON event includes a method from a fixed list or `OTHER`, the route
template when available, status, outcome and duration in milliseconds.
Absent templates stay null. Never substitute a raw URL or request body.

| HTTP status | Error code | Meaning |
| --- | --- | --- |
| 401 | `unauthorized` | Missing or invalid workspace key |
| 404 | `not_found` | Unknown route or dataset |
| 405 | `method_not_allowed` | Unsupported method, with the router's Allow header |
| 409 | `workspace_full` | Dataset count or byte quota reached |
| 413 | `upload_too_large` | File or multipart body exceeded the limit |
| 413 | `request_too_large` | Analytics JSON exceeded 16 KiB |
| 415 | `unsupported_format` | Wrong request media type or file extension |
| 422 | `invalid_request` | Request validation failed |
| 422 | `result_too_large` | Serialized analytics result exceeded 128 KiB |
| 500 | `internal_error` | Unexpected failure before the response started |

Each JSON error carries `error` and `request_id`. Other HTTP errors use
`http_error`. Additional failure probes use test-only routes in
the [API suite](../backend/tests/test_api.py). Once headers have been
sent, a failure can interrupt a stream. The event retains the sent
status and records the failure separately. Request IDs support correlation
only. Persistent run traces are planned.

## Local dataset workspace

1. The [dataset router](../backend/src/noviq/api/datasets.py) checks the
   bearer key before parsing an upload or accessing SQLite. The key grants
   read and write access to one local workspace. A UUID identifies one
   stored copy. Responses use `Cache-Control: no-store`.
2. The server counts streamed bytes even without Content-Length. It permits
   5 MiB plus 64 KiB of multipart overhead, one file and one optional sheet
   field. It checks file size separately. [Starlette multipart parsing](https://www.starlette.io/requests/#request-files)
   may spool files to temporary storage. The client filename is discarded
   after checking its extension and rejecting path separators.
3. The [service](../backend/src/noviq/datasets.py) writes a generated
   temporary path under the workspace and validates it with the existing
   loader. Parsing runs off the event loop, one parse at a time per process.
   The temporary directory is cleaned on normal return and exceptions.
4. The [store](../backend/src/noviq/storage.py) inserts the exact bytes
   and metadata in one [SQLAlchemy transaction](https://docs.sqlalchemy.org/en/20/core/connections.html#connect-and-begin-once-from-the-engine).
   SQLite reserves a write lock before checking the 20-dataset and 50 MiB
   quotas. These cover active originals. Database pages, journals and
   temporary files require additional space.
5. Metadata queries skip the binary column. Preview reloads the original,
   reuses the selected worksheet and limits the displayed sample. Deletion
   removes one row. It does not guarantee physical erasure of SQLite pages.

This design supports a single local user. Only use trusted local hosts
and protect the directory. Public hosting needs per-user authorization,
durable storage, retention controls and limits on processing and concurrency.

## Read-only analytics API

The [router](../backend/src/noviq/api/analytics.py) serves schema inspection
and nine POST operations under `/datasets/{dataset_id}/analytics`. JSON
bodies keep comparison values out of URLs. A
[custom FastAPI route](https://fastapi.tiangolo.com/how-to/custom-request-and-route/)
counts incoming bytes, rejects duplicate JSON fields and checks floating-point
tokens for precision loss. Strict models reject extra fields. The workspace
dependency checks access before dataset lookup. Synchronous handlers run
the existing loaders and calculations in a worker thread.

Each request loads a fresh table. Ordered filters select a copy, then a
fixed Python function computes the requested report. No saved table is
modified. Filtering changes the meaning of sample positions, which refer
to the rows in the selection. The chart endpoint returns Plotly data and
layout. The client decides whether to render or export them.

FastAPI validates the returned reports. The route checks the encoded
size before sending a response. Rejecting an oversized report preserves
the meaning of group labels and totals. This bounds transfer size only.
Parsing and serialization still consume memory and processing time.
The [HTTP tests](../backend/tests/test_analytics_api.py) compare full and
filtered reports with Python results and check stored bytes after analysis.

## Local dataset analysis

The [loader](../backend/src/noviq/analytics/loader.py) is a Python
function. Python callers choose an authorized local file. The dataset
service resolves IDs and supplies controlled paths for HTTP requests.

```mermaid
flowchart LR
    File[Authorized local file] --> Read[Bounded binary read]
    Read -->|CSV or JSON| Decode[UTF-8 decoding]
    Decode -->|CSV| Parse[Python CSV reader]
    Decode -->|JSON| Records[Validate flat objects and align keys]
    Read -->|XLSX| Archive[Check ZIP limits]
    Archive --> Worksheet[Stream one named or sole worksheet]
    Worksheet --> Check
    Records --> Check
    Parse --> Check[Check header, record widths and limits]
    Check --> Table[Pandas DataFrame with nullable strings]
    Table --> Inspect[Dimensions and ordered column metadata]
    Table --> Mask[Boolean mask of missing cells]
    Mask --> Counts[Column counts and percentages]
    Mask --> Affected[Rows with any missing cell]
    Table --> Keys[All columns or validated selection]
    Keys --> Match[Compare rows with consistent missing markers]
    Match --> Report[Group counts, extra copies and sample positions]
    Table --> Slice[First rows and columns]
    Slice --> Preview[Display strings, nulls and truncation flags]
    Table --> Select[Full selected column]
    Table --> Filter[Validate a column, operator and value]
    Filter --> Compare[One Boolean decision per row]
    Compare --> Subset[Copy matching rows]
    Subset --> Select
    Table --> Proposal[Validate one cleaning proposal]
    Subset --> Proposal
    Proposal --> AffectedRows[Mark affected rows in input order]
    AffectedRows --> Impact[Projected size and bounded sample]
    Table --> Group[Validate keys and requested operation]
    Subset --> Group
    Group -->|Numeric| Measure[Validate aligned measurements]
    Measure -->|Invalid| Error
    Measure -->|Valid| Partition[Group observed rows including missing keys]
    Group -->|Count| Partition
    Partition --> Limit[Reject more than 100 groups]
    Limit --> Results[Per-group counts and requested value]
    Results --> Chart[Validate category labels and chart limits]
    Chart --> Figure[Plotly horizontal bar chart]
    Figure --> Spec[JSON specification]
    Figure --> Export[Caller writes offline HTML]
    Select --> Validate[Separate missing cells and validate measurements]
    Validate -->|Valid| Summary[Counts, center, quartiles and sample spread]
    Validate -->|Present values| Quartiles[Inclusive Q1 and Q3]
    Quartiles --> Fences[Compute lower and upper IQR fences]
    Fences --> Flags[Count both tails and sample row positions]
    Validate -->|Invalid| Error[NumericColumnError]
    Table --> Pair[Validate two numeric columns]
    Subset --> Pair
    Pair -->|Invalid| Error
    Pair -->|Valid| Complete[Select rows with both measurements]
    Complete --> Sample[Check pair count and variation]
    Sample -->|Defined| Pearson[Rescale and compute Pearson coefficient]
    Sample -->|Undefined| Reason[Null coefficient with reason]
```

The loader reads the original once. Structural errors stop processing and
return no partial table. The file, decoded text and parsed rows can coexist
in memory, so this design is for small files. It does not infer business
meaning, perform cleaning or execute content from cells.

[Shared validation](../backend/src/noviq/analytics/tabular.py) caps bytes,
columns and data cells. Each format maps its own missing markers to nullable
text. The [JSON reader](../backend/src/noviq/analytics/json_loader.py)
uses [decoder hooks](https://docs.python.org/3.12/library/json.html#json.load)
to detect duplicate keys and preserve number tokens. It decodes the bounded
document in memory before checking the full table shape.

The [Excel reader](../backend/src/noviq/analytics/excel_loader.py) checks
archive metadata and uses [openpyxl read-only mode](https://openpyxl.readthedocs.io/en/stable/optimized.html)
with defusedxml installed and external link preservation disabled. It resets
worksheet dimensions to inspect actual rows, rejects formulas and errors in
the selected sheet and closes the workbook even on validation failure.
These limits target small local files. HTTP uploads also pass the workspace
checks and quotas described above.

The [integration tests](../backend/tests/test_loader.py) compare source
bytes, table contents, statistics, filters, cleaning previews, grouped totals
and Plotly values across three equivalent inputs.

[Profiling](../backend/src/noviq/analytics/profiling.py) operates on the
loaded table in memory. Inspection reads the shape and stored types. Preview
slices by position before formatting individual values. Its row arrays align
with a separate list of labels, so identically shortened labels cannot cause
one cell to replace another. Neither operation changes the source table.
Both produce dictionaries that can be serialized with Python's JSON library.

[Missing value analysis](../backend/src/noviq/analytics/missing_values.py)
reads the full table once to build a temporary Boolean mask. Summing down
each column counts missing fields. Checking whether each row has any gaps
counts affected rows once, even when multiple fields are missing. The result
contains column names and aggregates only. No cell values or row indices
are returned. The mask requires space proportional to the number of cells.

[Duplicate detection](../backend/src/noviq/analytics/duplicates.py) compares
the selected values in a temporary table. Standardizing missing markers there
keeps comparisons consistent across single and multiple columns. Two Pandas
masks flag every row in a repeated group and every copy after the first.
Subtracting the second count from the first gives the number of repeated
groups. The report includes at most ten positions in the input table.
Positions can change after sorting or filtering. No records are removed.

[Filtering](../backend/src/noviq/analytics/filtering.py) uses a fixed set
of comparisons and literal substring matching. Input never becomes executable
code. A condition produces a Boolean mask aligned with the current table.
Missing cells fail ordinary comparisons. Unsupported operators raise an
error. The returned table can feed a second
filter, inspection, preview or statistical calculation. It may contain all
input rows, so any future agent interface must bound what it exposes.

[Numeric conversion](../backend/src/noviq/analytics/numeric.py) validates
measurements in a temporary nullable Series with the original index. Filters
and grouped calculations need all positions, including missing ones.
Statistics drop missing positions only after conversion. Each path rejects
invalid present measurements.
The caller chooses a meaningful measurement and must establish its units.

[Grouped aggregation](../backend/src/noviq/analytics/aggregation.py) accepts
the full table or a filtered subset. Pandas groups aligned values by the
selected columns in first-seen order. Missing keys stay in the partition,
so group sizes sum to the input row count. Each numeric result uses only
present measurements within its group. A group without measurements keeps
its key and counts and has a null numeric result.

The 100-group limit bounds the number of output records. Pandas still
processes the input to identify the groups. Keys retain their full labels,
so a future tool interface must check access and bound the serialized size.
The [tests](../backend/tests/test_aggregation.py) compare counts, sums,
means and extrema with an independent SQLite query on synthetic rows.

[Descriptive statistics](../backend/src/noviq/analytics/descriptive.py)
uses Python's statistics module for the mean, inclusive quartiles and
sample variance. The [tests](../backend/tests/test_descriptive.py) use
hand-calculated answers, an end-to-end CSV fixture and a repeatable Pandas
comparison. These checks run during development. They do not verify each
user query at runtime.

[Outlier detection](../backend/src/noviq/analytics/outliers.py) shares
inclusive quartiles with descriptive statistics. It can run independently
of the variance calculation. Quartile interpolation and fence comparisons
use decimal representations of the validated numbers. This avoids flagging
decimal boundary values due to binary rounding. The JSON report converts
thresholds to floats and rejects overflow or underflow to zero.

The detector sorts present measurements for the quartiles and scans
the aligned column in its original order for strict comparisons. Missing
rows keep their positions. Only the first ten flagged positions are stored.
The [tests](../backend/tests/test_outliers.py) compare counts and positions
with Pandas and verify that filtering preserves the source file and table.

[Correlation](../backend/src/noviq/analytics/correlation.py) uses one
mask for both validated columns. Dropping gaps independently could pair
measurements from different rows. Pair count plus excluded count always
equals the size of the current table. The report contains no individual
measurements. A constant input is detected on the complete rows alone.

For a defined result, each column is scaled by a positive power of two
and shifted by its first scaled value. These transformations preserve the
linear correlation while reducing the risk of overflow and loss of precision.
Python's [statistics.correlation](https://docs.python.org/3.12/library/statistics.html#statistics.correlation)
computes the coefficient. The [tests](../backend/tests/test_correlation.py)
use hand-calculated results, extreme scales and a separate Pandas comparison.

### Read-only cleaning previews

[Cleaning previews](../backend/src/noviq/analytics/cleaning.py) evaluate
one explicit operation on a full or filtered table. The duplicate detector
and preview share the same missing-marker rules. The detector reports all
matches. The preview marks only later copies of complete rows. A missing
value proposal checks one named column. Text edits use a temporary nullable
series and compare full values before shortening the display sample.

The response contains projected totals, up to ten affected row positions
and up to 100 characters per sampled text value. Positions refer to the
current ordering. A later approval workflow must bind the complete operation
and its arguments to an authorized dataset version. A sample cannot be used
as an edit list. Applying a change will require separate approval and must
preserve the source version.

### Chart generation

[create_chart](../backend/src/noviq/charts.py) calls grouped aggregation
on the full or filtered table. The analytics package stays independent of
Plotly. Each group supplies one bar value, a category label and counts for
the hover details. Numeric row positions keep identifiers like `007` and
`7` distinct. The value axis includes zero. Separate labels show zero and
missing results even when neither draws a visible bar.

The chart accepts at most 20 groups and 40 characters per source label.
It rejects ambiguous labels and never silently samples categories. Dataset
text is escaped for display and the hover template is fixed. The caller
controls export. The API checks workspace access before generating a
figure. A Plotly specification contains plotted data.

The [chart tests](../backend/tests/test_charts.py) verify trace values and
axis labels against known data, contributor counts, strict JSON encoding,
filtered CSV integrity and the absence of external script tags in offline HTML.

## Development checks

One repository will hold the components that evolve together. Today it contains
a single installable Python package under `backend/src/noviq`. The test
runner imports it and checks its version. No server process is required.

```mermaid
flowchart LR
    P[pyproject.toml] --> U[uv sync --locked]
    L[uv.lock] --> U
    U --> E[Local virtual environment]
    E --> R[Ruff checks]
    E --> T[pytest]
    T --> I[Import noviq]
    I --> A[Compare installed and declared versions]
    P --> A
```

## Target design · planned

```mermaid
flowchart TD
    UI[Next.js browser interface] -->|HTTP request| API[FastAPI]
    API -->|Check access| DS[Dataset service]
    DS --> Store[(Versioned files and metadata)]
    API <--> DB[(SQLite sessions and runs)]
    API --> Run[Run controller]
    Run -->|Single mode| One[Single agent]
    Run -->|Team mode| Sup[Supervisor]
    Sup <-->|Delegate and collect| Roles[Preparation / Analysis / Visualization / Validation]
    One <--> State[Run state and budgets]
    Sup <--> State
    Roles <--> State
    One --> Client[MCP client]
    Roles --> Client
    Client <-->|Local standard I/O| Server[Noviq MCP server]
    Server -->|Resolve authorized dataset ID| DS
    Server --> Calc[Independent Python analytics]
    Calc -->|Structured result| Server
    Client -->|Tool observations| State
    State --> Check[Evidence checks]
    Check -->|Correction within budget| Run
    Check -->|Answer or limitation| API
    Run -->|Execution events| Trace[Run trace]
    Trace --> DB
    Trace -->|Progress events| API
    API -->|Results and event stream| UI
```

### Observability and run replay

The HTTP service already records request IDs, elapsed time and outcome.
The first model and tool integrations will link these requests to runs.
One trace represents one run. A span records a timed operation, such as
one tool attempt. A retry gets its own span so failed attempts remain visible.

| Record | Planned fields |
| --- | --- |
| Run | Run ID, trace ID, request ID, mode, dataset version ID, start, end and terminal status |
| Span | Span ID, parent span ID, agent or component, operation, attempt, duration, status and safe error code |
| Event | Run ID, sequence number, span ID, event type, timestamp and approved summary fields |
| Evidence | Validation result, reference to an authorized artifact and provider-reported token counts when available |

The controller will persist events locally and stream them through the API.
The browser will use the same records for the live graph and replay. After
a disconnect, request events after the last seen sequence number and ignore
duplicates. Record handoffs explicitly. Measure total elapsed time separately
from individual spans because nested or concurrent operations overlap.

Enforce the same access checks on traces as on runs. Allow only reviewed
metadata. Exclude raw prompts, private reasoning, dataset rows, tool payloads,
secrets and unrestricted exception text. Test with synthetic sensitive fields
and verify deletion and retention limits before enabling persistent history.

For evaluation, record task version, code revision, model, tool set and
budget alongside run references. Include failed and cancelled runs in outcome
counts. Compare known-answer accuracy, successful recoveries per eligible
failure, median and p95 latency, and measured usage. Mark unavailable usage
as unknown. A completed run alone cannot establish answer correctness.

### Trace a question

Suppose a test file has salaries of 30,000, a blank and 50,000 in the same
currency. Someone asks for the average salary.

1. **Receive.** Next.js and TypeScript handle the question. Uvicorn runs the
   FastAPI service. Pydantic checks request fields. The service must separately
   check that the session can read this dataset version.
2. **Choose.** A model proposes a tool and arguments. The controller checks
   permissions, the column, the operation and remaining budget. Ambiguous
   units or columns may require clarification.
3. **Compute.** If the agreed rule excludes missing values, the mean is
   (30,000 + 50,000) / 2 = 40,000. Pandas handles tables and NumPy supports
   numerical operations. The result should include the method, two valid
   rows, one excluded row and the dataset version.
4. **Check.** Verify the sum and denominator through an independent path
   where practical. Counting the blank as zero would change the result.
   A second model agreeing with the first cannot establish correctness.
5. **Respond.** Explain the missing-value rule alongside the number. Record
   the run for follow-up questions. Stream actual progress over server-sent
   events. Plotly renders chart specifications when a chart is useful.

The local CSV and statistics functions now compute this mean and both
counts. The statistics endpoint exposes this calculation. Agent decisions
and runtime verification remain planned.

### Why start with one agent?

A single agent alternates between deciding, calling a tool and reading the
result. LangGraph will make each step a node and each possible next step an
edge. Shared state records the question, dataset reference, findings, errors
and remaining budget. Keep large tables in controlled storage.

In team mode a supervisor assigns only relevant work. Preparation checks data
quality, analysis computes findings, visualization chooses a representation
and validation checks evidence with read-only tools. Each role has distinct
permissions. One provider can serve all roles. The simple mean might need
only analysis and a deterministic check. A monthly revenue decline may require
date inspection, grouped comparisons, a chart and independent validation.

More handoffs can add latency and cost. Keep both modes and compare them
using the same questions, tools, data, model and matched budgets.

### Why add Model Context Protocol?

Direct calls make the first analytics functions easy to debug. Later the
backend will host an MCP client that discovers tools and sends typed requests
to a local server over standard input and output. The server validates requests
and calls the same Python functions. Separate processes cannot rely on shared
Python variables. They need controlled storage and authorized dataset identifiers.

MCP provides a reusable tool interface. It adds serialization, timeouts and
process management. REST remains the browser-facing interface. Neither protocol
alone enforces dataset access or proves that a numerical answer is correct.
