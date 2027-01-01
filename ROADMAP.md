# Noviq roadmap

## Current checkpoint

- [x] **0 · Foundation** — Local Git workflow, Python package, uv lockfile,
  Ruff checks, pytest smoke test and development guides.
- [ ] **1.1 · Next up** — Load a small CSV into a Pandas DataFrame, define
  invalid input behavior and test valid, empty and malformed inputs. Keep the
  source unchanged. No web upload or model is required.

## Remaining phases

| Phase | Outcome to demonstrate |
| --- | --- |
| 1 · Core analytics | Inspect schema and previews, measure missing values and duplicates, calculate statistics, filter, aggregate, correlate, detect outliers, chart and preview cleaning on known data. Add Excel and JSON after CSV. |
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
