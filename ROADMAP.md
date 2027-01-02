# Noviq roadmap

## Current checkpoint

- [x] **0 · Foundation** — Local Git workflow, Python package, uv lockfile,
  Ruff checks, pytest smoke test and development guides.
- [x] **1.1 · CSV loader** — Validate small local files, preserve data as
  nullable text and test malformed input, resource limits and source integrity.
- [x] **1.2 · Schema inspection and preview** — Report dimensions, ordered
  names and stored types. Bound the displayed rows, columns and text length.
- [x] **1.3 · Descriptive statistics** — Validate a selected measurement,
  report missing counts, quartiles and sample spread, and check known answers.
- [x] **1.4 · Missing value analysis** — Report missing cells, affected rows
  and per-column percentages while preserving literal text and source data.
- [x] **1.5 · Duplicate detection** — Compare full rows or selected columns,
  count repeated groups and extra copies, and sample matching positions.
- [x] **1.6 · Filtering** — Chain validated text, numeric and missing-value
  conditions while preserving row order, source values and labels.
- [x] **1.7 · Grouped aggregation** — Count rows and present values or
  summarize a measurement across observed groups, including missing keys.
- [x] **1.8 · Correlation analysis** — Measure Pearson correlation on
  complete pairs and report excluded rows and undefined results.
- [x] **1.9 · Outlier detection** — Report IQR fences, counts and a
  bounded sample of flagged positions without modifying observations.
- [x] **1.10 · Basic chart generation** — Render a horizontal Plotly bar
  chart from validated groups and verify labels, values and offline export.
- [x] **1.11 · Cleaning previews** — Preview row removals and text edits
  with affected counts and bounded samples. Preserve the original data.
- [x] **1.12 · Excel and JSON ingestion** — Load bounded XLSX worksheets
  and JSON records. Verify consistent analytics across all three formats.
- [x] **2.1 · FastAPI foundation** — Start the local API, test health
  and error responses and capture request IDs, durations and outcomes.
- [x] **2.2 · Dataset upload and management** — Accept bounded uploads,
  preserve originals and check access before resolving dataset IDs.
- [x] **2.3 · Analytics endpoints** — Run typed, read-only requests on
  authorized datasets and compare results with direct Python calls.
- [ ] **2.4 · Next.js and TypeScript** — Start the dashboard application
  and verify a live connection to the local health endpoint.

## Delivery sequence

Build the dashboard around working Python tools.
Verify each new feature against the backend and in the browser. The
table tracks the delivery sequence.

| Stage | Outcome to demonstrate |
| --- | --- |
| A · Core analytics (complete) | Run the same analytics on validated local CSV, Excel and JSON tables. |
| B · Web application (in progress) | Connect FastAPI and Next.js to existing tools. Verify authorized uploads, dataset exploration, charts and quality reports with real data. |
| C · Visualization | Complete vertical and horizontal bars, lines, scatter plots, histograms, box plots, correlation heatmaps and suitable donut charts. Add a chart builder and exports. |
| D · Tool calling and single agent | Check free provider limits, validate tool requests and trace calls from the first integration. Build a LangGraph baseline with history, budgets, recovery, cancellation and streamed chat. Keep terminal tests. |
| E · MCP and multi-agent workflows | Check access and measure local MCP overhead. Add supervisor routing, preparation, analysis, visualization and validation. Test handoffs and retries. Drive a live execution graph from real events. |
| F · Advanced analysis and release | Add approved cleaning, exploratory analysis, statistical tests, basic prediction and reports. Compare approaches, run end-to-end checks and CI, review resource limits and assess free hosting. Deployment requires separate authorization. |

### Dashboard milestones

- **2.1–2.3** — FastAPI setup, dataset upload and management, then typed
  endpoints for existing analytics. Track request IDs, durations and outcomes.
- **2.4–2.6** — Next.js with TypeScript, a design system and workspace navigation.
- **2.7–2.8** — Connect upload and exploration, then interactive analytics
  and data quality views. Verify changes against the same local dataset.

### Observability and evaluation

- **D** — Persist a trace for each run. Connect model calls, tool attempts
  and validation steps to their parents. Test success, failure, retry and
  cancellation paths with known tasks.
- **E** — Extend the same trace through agent handoffs and MCP. Inspect
  durations, errors and token usage when available. Verify that a saved
  trace reconstructs the live graph after reconnecting.
- **F** — Compare direct prompting, direct tools, the single agent and the
  team on matched inputs. Report correctness, recovery, latency and usage
  with sample sizes and reproducible run references. See the
  [planned architecture](docs/architecture.md) for trace boundaries.

Tests and documentation accompany each milestone. Benchmark results are pending.
