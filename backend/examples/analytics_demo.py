"""Compare filtered totals with an API chart and save a standalone local example."""

from pathlib import Path
from uuid import UUID, uuid4

import httpx2
import plotly.io as pio

from noviq.workspace import WORKSPACE

SOURCE = (
    b"month,region,sales\n"
    b"Jan,North,100\nFeb,North,120\nFeb,South,90\nFeb,East,45\n"
    b"Feb,North,30\nFeb,South,\nFeb,West,-15\n"
)


def main() -> None:
    key = WORKSPACE / "workspace.key"
    if not key.is_file():
        raise SystemExit("Initialize the workspace from backend first.")
    with httpx2.Client(
        base_url="http://127.0.0.1:8000",
        headers={"Authorization": "Bearer " + key.read_text(encoding="ascii")},
        trust_env=False,
        follow_redirects=False,
    ) as client:
        upload = client.post("/datasets", files={"file": ("sales.csv", SOURCE)})
        target = "/datasets/" + str(UUID(upload.raise_for_status().json()["id"]))
        try:
            base = target + "/analytics/"
            filters = [{"column": "month", "operator": "eq", "value": "Feb"}]
            metric = {"filters": filters, "value_column": "sales", "operation": "sum"}
            stats = client.post(
                base + "statistics", json={"filters": filters, "column": "sales"}
            )
            summary = stats.raise_for_status().json()
            groups = client.post(
                base + "aggregate", json={**metric, "group_by": ["region"]}
            )
            totals = {
                g["key"]["region"]: g["value"]
                for g in groups.raise_for_status().json()["groups"]
            }
            chart = client.post(
                base + "bar-chart", json={**metric, "category": "region"}
            )
            figure = pio.from_json(chart.raise_for_status().text)
            bars = dict(
                zip(figure.layout.yaxis.ticktext, figure.data[0].x, strict=True)
            )
            if (
                totals != {"North": 150, "South": 90, "East": 45, "West": -15}
                or bars != totals
            ):
                raise ValueError(
                    "February totals or bar values do not match the source."
                )
            print(
                f"February mean {summary['mean']}, present {summary['count']}, missing {summary['missing_count']}"
            )
            print("Regional totals", totals)
            print("Chart request ID", chart.headers["X-Request-ID"])
            folder = Path(__file__).resolve().parents[2] / "reports" / "analytics-demo"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"february-{uuid4().hex[:12]}.html"
            figure.write_html(path, include_plotlyjs=True, auto_open=False)
            print("Offline chart", path)
        finally:
            client.delete(target).raise_for_status()


if __name__ == "__main__":
    main()
