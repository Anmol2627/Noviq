# Noviq

*Intelligence behind every number.*

Noviq is a data analysis platform in development. The goal is to ask a question
about a dataset and get an answer you can trace to the rows, filters and
calculations that produced it.

**Phase 1.11 · Cleaning previews** — Inspect local CSV files for missing
values, duplicates and outliers. Preview row removals and text edits,
filter data, measure correlations and compare groups in offline bar charts.
Web uploads and model integration are planned.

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

### Inspect and preview the table

Continue with the same `frame` from the example above.

```python
import json

from noviq.analytics.profiling import inspect_dataset, preview_dataset

info = inspect_dataset(frame)
print(info["row_count"], info["column_count"], info["columns"][2])
sample = preview_dataset(frame, max_rows=2)
print(json.dumps(sample, allow_nan=False))
```

Inspection reports three rows, three columns and a stored type of `string`
for salary. It returns every column name and type in order, with no cell
values. The preview produces the following JSON, shown with indentation.

```json
{
  "columns": ["id", "region", "salary"],
  "rows": [["007", "NA", "30000"], ["008", "EU", null]],
  "rows_truncated": true,
  "columns_truncated": false,
  "text_truncated": false
}
```

The [preview function](backend/src/noviq/analytics/profiling.py) defaults
to the first 5 rows and 10 columns. Set `max_rows` and `max_columns` to
integers from 1 through 20. Labels and values longer than 100 characters
are shortened with a final ellipsis. Missing values become JSON `null`.
Other values are display strings. The Pandas index is omitted.

Use the original table for calculations. A preview may contain sensitive
data and the first few rows may be unrepresentative.

### Summarize a measurement

Use the complete `frame` above. The third row is absent from the two-row
preview but contributes to the salary calculation.

```python
from noviq.analytics.descriptive import get_statistics

summary = get_statistics(frame, "salary")
print(json.dumps(summary, allow_nan=False, indent=2))
```

```json
{
  "column": "salary",
  "row_count": 3,
  "count": 2,
  "missing_count": 1,
  "mean": 40000.0,
  "minimum": 30000.0,
  "q1": 35000.0,
  "median": 40000.0,
  "q3": 45000.0,
  "maximum": 50000.0,
  "sample_variance": 200000000.0,
  "sample_std_dev": 14142.13562373095
}
```

- Choose an exact column name and confirm the values represent a measurement
  in consistent units. Numeric-looking IDs can pass conversion.
- The [numeric validator](backend/src/noviq/analytics/numeric.py) skips
  Pandas missing cells and accepts decimal or scientific notation with
  optional surrounding whitespace. A literal `NA`, whitespace alone,
  currency symbols, grouping separators or nonfinite numbers stop analysis.
  A missing, ambiguous or empty selection raises `NumericColumnError`.
- Calculations use floating point. Conversion rejects values whose decimal
  value changes when converted to a float and printed back. Arithmetic
  can still round. Use a separate exact-decimal workflow for accounting.
- The [summary](backend/src/noviq/analytics/descriptive.py) uses linear
  interpolation with the minimum and maximum as percentile endpoints.
  Sample variance uses `count - 1`. With one measurement both sample
  spread fields are `null`. With repeated identical measurements both
  are zero. An unrepresentable variance raises `NumericColumnError`.

### Check missing values across the table

Use the same three-row employee table. The region code `NA` counts as
present. One salary is missing.

```python
from noviq.analytics.missing_values import check_missing_values

report = check_missing_values(frame)
print(json.dumps(report, allow_nan=False, indent=2))
```

```json
{
  "row_count": 3,
  "rows_with_missing": 1,
  "missing_cell_count": 1,
  "columns": [
    {"name": "id", "missing_count": 0, "missing_percentage": 0.0},
    {"name": "region", "missing_count": 0, "missing_percentage": 0.0},
    {"name": "salary", "missing_count": 1, "missing_percentage": 33.333333333333336}
  ]
}
```

Each column's percentage uses all rows as the denominator. With zero rows,
the counts are zero and percentages are `null`. A row with two missing
fields contributes two missing cells and one affected row.

The [report](backend/src/noviq/analytics/missing_values.py) counts Pandas
missing markers. The CSV loader turns empty fields into missing markers.
Text such as `NULL`, whitespace and numeric zero remain present. A present
value can still be invalid for a calculation. The check leaves data intact
and does not determine why values are missing.

### Compare full rows or selected columns

The employee records above are unique, but two employees share the same
region. Run both checks on the original table.

```python
from noviq.analytics.duplicates import detect_duplicates

assert detect_duplicates(frame)["extra_copy_count"] == 0
by_region = detect_duplicates(frame, subset=["region"])
print(json.dumps(by_region, allow_nan=False, indent=2))
```

```json
{
  "row_count": 3,
  "compared_columns": ["region"],
  "duplicate_group_count": 1,
  "rows_in_duplicate_groups": 2,
  "extra_copy_count": 1,
  "sample_row_positions": [1, 2],
  "sample_truncated": false
}
```

The [detector](backend/src/noviq/analytics/duplicates.py) compares all
columns by default. For a narrower check, pass a nonempty list of distinct,
unambiguous column names. Every selected value must match. Case, whitespace
and leading zeros matter for CSV text. Missing cells match other missing
cells in the same column, so a missing identifier can produce a match.

A group of three equal keys contributes three matching rows and two extra
copies. Counts cover the entire table. The sample shows the first ten
matching positions at most, including first occurrences. Positions start
at zero in the current table and ignore index labels. The detector leaves
all records intact. Sharing a region alone is no reason to delete a row.

### Filter rows before analysis

Using the same employee table, select the EU records and check how many
have a known salary of at least 40,000.

```python
from noviq.analytics.filtering import filter_data

eu = filter_data(frame, "region", "eq", "EU")
eligible = filter_data(eu, "salary", "gte", 40_000)
eu_stats = get_statistics(eu, "salary")
result = {
    "eu_rows": len(eu),
    "missing_salaries": eu_stats["missing_count"],
    "eligible_ids": eligible["id"].tolist(),
    "mean_known_salary": eu_stats["mean"],
}
print(json.dumps(result, allow_nan=False, indent=2))
```

```json
{
  "eu_rows": 2,
  "missing_salaries": 1,
  "eligible_ids": ["009"],
  "mean_known_salary": 50000.0
}
```

[filter_data](backend/src/noviq/analytics/filtering.py) applies one condition
per call. Chaining calls narrows the result to rows meeting both conditions.
It returns a separate DataFrame with original values, columns, index labels
and row order. An empty result still has the original schema.

| Operator | Value | Match |
| --- | --- | --- |
| `eq`, `ne` | String | Exact text equality or inequality, including case and spaces |
| `eq`, `ne` | Number | Numeric equality or inequality |
| `gt`, `gte`, `lt`, `lte` | Number | Greater, greater or equal, less, less or equal |
| `contains` | Nonempty string | Case-sensitive literal substring |
| `is_missing`, `not_missing` | Omit | Missing or present cells |

For identifiers, pass text. For example, `"007"` preserves leading zeros
while a numeric comparison with `7` also matches the text `"007"`.
Missing cells fail ordinary comparisons, including `ne`. Numeric filters
validate every present value in the current input before selecting rows.
An invalid measurement stops the operation. A prior filter can narrow the
input to the relevant group. Arbitrary expressions are unsupported.

### Compare salaries by region

Use the original employee table to compare regions. The EU has two employees
and one known salary. Its mean uses that single measurement.

```python
from noviq.analytics.aggregation import group_and_aggregate

regional = group_and_aggregate(frame, "region", "salary", operation="mean")
print(json.dumps(regional, allow_nan=False, indent=2))
```

```json
{
  "group_by": ["region"],
  "value_column": "salary",
  "operation": "mean",
  "row_count": 3,
  "group_count": 2,
  "groups": [
    {"key": {"region": "NA"}, "row_count": 1, "count": 1, "missing_count": 0, "value": 30000.0},
    {"key": {"region": "EU"}, "row_count": 2, "count": 1, "missing_count": 1, "value": 50000.0}
  ]
}
```

- [group_and_aggregate](backend/src/noviq/analytics/aggregation.py) accepts
  one key column or a list of distinct columns. Each observed combination
  appears once, in first-seen order. Missing keys appear as `null`.
- The default `count` includes every row. Supply a value column to count
  only present cells. Each group's `count` plus `missing_count` equals
  its `row_count`. The requested result is in `value`.
- `sum`, `mean`, `median`, `min` and `max` require a numeric measurement.
  Invalid present values stop the report. With no measurements, even
  `sum` returns `null`. A recorded zero counts as a measurement.
- An empty selection produces no groups. More than 100 groups raises an
  error. Filter first or choose fewer keys. Group labels are returned in
  full and may contain sensitive data.

### Compare experience and salary

Use a second synthetic CSV with two measurements. One employee has no
recorded experience and another has no recorded salary. Only the five rows
with both measurements contribute to Pearson's correlation coefficient.

```python
from noviq.analytics.correlation import calculate_correlation

with TemporaryDirectory(dir=".") as folder:
    source = Path(folder) / "experience.csv"
    source.write_bytes(
        b"years,salary\n1,40000\n2,30000\n,65000\n"
        b"3,50000\n4,70000\n6,\n5,60000\n"
    )
    employees = load_csv(source)

association = calculate_correlation(employees, "years", "salary")
print(json.dumps(association, allow_nan=False, indent=2))
```

```json
{
  "method": "pearson",
  "x_column": "years",
  "y_column": "salary",
  "row_count": 7,
  "pair_count": 5,
  "excluded_count": 2,
  "coefficient": 0.8,
  "undefined_reason": null
}
```

In these five pairs, salaries tend to increase with experience. The result
describes this small sample. It cannot establish causation. Missing rows
and extreme values can change the result substantially.

- [calculate_correlation](backend/src/noviq/analytics/correlation.py) accepts
  two distinct columns from the full table or a filtered subset. Both
  columns must pass numeric validation before incomplete rows are excluded.
  A row missing both measurements counts as one excluded row.
- The coefficient ranges from −1 to 1. The sign indicates direction and
  the magnitude describes the strength of a linear relationship. A value
  of zero can still occur with a curved relationship.
- An undefined coefficient is `null`. The reason is `insufficient_pairs`
  for fewer than two complete rows or `constant_input` if either measurement
  has no variation among the complete pairs. With just two varying pairs,
  the coefficient always has magnitude one. Check the sample size.

### Review unusual delivery times

Compare deliveries on route A. Filtering first defines the population
for the quartiles. Route B has an unknown duration that would prevent a
numeric report on the complete file.

```python
from noviq.analytics.outliers import detect_outliers

with TemporaryDirectory(dir=".") as folder:
    source = Path(folder) / "deliveries.csv"
    source.write_bytes(
        b"route,minutes\nB,unknown\nA,21\nA,\nA,4\nA,10\nA,14\n"
        b"B,42\nA,12\nA,3\nA,20\nA,11\nA,13\n"
    )
    deliveries = load_csv(source)

route = filter_data(deliveries, "route", "eq", "A")
outliers = detect_outliers(route, "minutes")
print(json.dumps(outliers, allow_nan=False, indent=2))
```

```json
{
  "column": "minutes",
  "method": "iqr",
  "multiplier": 1.5,
  "row_count": 10,
  "count": 9,
  "missing_count": 1,
  "q1": 10.0,
  "q3": 14.0,
  "iqr": 4.0,
  "lower_fence": 4.0,
  "upper_fence": 20.0,
  "below_count": 1,
  "above_count": 1,
  "outlier_count": 2,
  "sample_row_positions": [0, 6],
  "sample_truncated": false
}
```

The [detector](backend/src/noviq/analytics/outliers.py) uses the same
inclusive quartiles as the descriptive summary. The interquartile range
(IQR) is Q3 minus Q1. The [1.5 IQR rule](https://www.itl.nist.gov/div898/handbook/prc/section1/prc16.htm)
places the fences six minutes below Q1 and above Q3 here. The 4- and
20-minute deliveries lie on the fences. Only 21 and 3 fall outside.

- Inspect the sample with `route.iloc[outliers["sample_row_positions"]]`.
  Positions start at zero in the current table and include gaps. Counts
  cover every flag. The sample contains the first ten positions at most.
- Missing cells are skipped. Invalid present measurements and selections
  with no measurements raise `NumericColumnError`.
- When Q1 equals Q3, both fences equal that value. Every different
  measurement is flagged. Review small, skewed or heavily repeated samples
  carefully. An unusual delivery can be genuine. No row is changed or removed.

### Chart net sales by region

Run this example from `backend/` after syncing the locked dependencies.
It writes a self-contained chart to the ignored `reports/` directory.
Open `noviq-sales.html` in a browser and hover over South to see how many
rows contributed to its total. Running it again replaces the example file.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from noviq.analytics.csv_loader import load_csv
from noviq.charts import create_chart

with TemporaryDirectory(dir=".") as folder:
    source = Path(folder) / "sales.csv"
    source.write_bytes(
        b"region,net sales\nNorth,4200\nSouth,5100\nWest,3600\n"
        b"North,2600\nCentral,0\nCoastal,-850\nEast,\nSouth,\n"
    )
    sales = load_csv(source)

chart = create_chart(sales, "region", "net sales", operation="sum")
output = Path("../reports/noviq-sales.html")
output.parent.mkdir(exist_ok=True)
chart.write_html(output, include_plotlyjs=True, auto_open=False, config={"displaylogo": False})
comparison = {
    "categories": list(chart.layout.yaxis.ticktext),
    "values": list(chart.data[0].x),
}
print(json.dumps(comparison, allow_nan=False, indent=2))
```

```json
{
  "categories": ["North", "South", "West", "Central", "Coastal", "East"],
  "values": [6800.0, 5100.0, 3600.0, 0.0, -850.0, null]
}
```

North contributes two sales of 4,200 and 2,600. South has one known sale
and one missing value. Central recorded zero. Coastal's negative total
extends left of zero. East has no known sales and displays **No data**.

- [create_chart](backend/src/noviq/charts.py) returns a Plotly figure.
  It accepts one category column and the same operations as grouped
  aggregation. The default counts rows. Pass a measurement to count
  present values or use `sum`, `mean`, `median`, `min` or `max`.
- The chart keeps first-seen order and accepts 1–20 groups. Missing keys
  display as `(missing)`. Use distinct printable labels up to 40 characters
  with no surrounding whitespace. Empty charts, all-null results and
  ambiguous labels raise errors. Filter first to narrow a large selection.
- Use `chart.to_json()` for a structured specification. The offline HTML
  embeds Plotly.js, category labels, aggregates and contributor counts.
  Treat both formats as potentially sensitive.

### Preview a cleaning operation

From `backend/`, compare the original and proposed city names in six
synthetic records. Each call evaluates a single proposal on the supplied
table. The function leaves the file and table unchanged.

```python
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from noviq.analytics.cleaning import preview_cleaning
from noviq.analytics.csv_loader import load_csv

with TemporaryDirectory(dir=".") as folder:
    source = Path(folder) / "contacts.csv"
    source.write_bytes(
        b"id,city\n007, Pune \n008,\n009,Delhi\n007, Pune \n010,NA\n011,\n"
    )
    contacts = load_csv(source)

proposal = preview_cleaning(contacts, "trim_whitespace", column="city")
print(json.dumps(proposal, allow_nan=False, indent=2))
```

```json
{
  "operation": "trim_whitespace",
  "column": "city",
  "applied": false,
  "row_count_before": 6,
  "row_count_after": 6,
  "affected_row_count": 2,
  "sample": [
    {"row_position": 0, "before": " Pune ", "after": "Pune"},
    {"row_position": 3, "before": " Pune ", "after": "Pune"}
  ],
  "sample_truncated": false,
  "text_truncated": false
}
```

| Operation | Arguments after the operation | Effect on the example |
| --- | --- | --- |
| `trim_whitespace` | `column="city"` | Trim two city names. Internal spaces stay intact. |
| `fill_missing` | `column="city", replacement="Unknown"` | Fill two missing cities and keep the literal `NA`. |
| `drop_missing` | `column="city"` | Remove the two rows with missing cities, leaving four. |
| `drop_duplicates` | None | Keep the first copy of each complete row, leaving five. |

[preview_cleaning](backend/src/noviq/analytics/cleaning.py) counts all
affected rows and samples the first ten changes in input order. Row
positions start at zero in the current table. Removal samples contain
positions only. Text edits include potentially sensitive before and after
values. Review the full source when the sample or text is truncated.

Column names and nonblank replacement text are limited to 100 characters.
Text operations require a text column. Trimming whitespace alone yields
an empty string, which remains distinct from a missing cell in memory.
The preview cannot apply or authorize a transformation.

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
