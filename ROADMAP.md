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
- [ ] **1.11 · Cleaning previews** — Show proposed changes and affected
  rows while preserving the original data.

## Remaining phases

| Phase | Outcome to demonstrate |
| --- | --- |
| 1 · Core analytics | Preview cleaning on known data. Add Excel and JSON after CSV. |
| 2 · Tool calling | Select a free provider after checking its limits. Validate structured requests, run real Python tools from a terminal and track usage. |
| 3 · Single agent | Use LangGraph for state, memory, tool observations, recovery, limits and termination. Preserve this baseline. |
| 4 · MCP | Discover and call the same tools through a local server. Verify access checks and measure overhead separately. |
| 5 · Multi-agent | Build supervisor routing, preparation, analysis, visualization and validation in sequence. Test handoffs, corrections and bounded runs in the terminal. Parallelize only independent work. |
| 6 · API | Verify dataset access, persistent sessions, runs, cancellation, event streaming and errors through FastAPI. |
| 7 · Browser | Connect Next.js to the API for uploads, questions, data exploration, charts and a live execution graph backed by actual events. |
| 8 · Advanced analysis | Add exploratory analysis, approved cleaning, statistical tests, basic predictive models and downloadable reports. |
| 9 · Evaluation | Compare prompting, direct tools, one agent and a team on known answers. Report correctness, recovery, cost and latency under comparable conditions. |
| 10 · Release readiness | Run end-to-end checks and CI, review access and resource limits, document a reproducible local setup and evaluate free hosting. Publication requires authorization. |

Tests and documentation accompany each milestone. Benchmark results are pending.
