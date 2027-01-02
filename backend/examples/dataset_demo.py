"""Exercise the local dataset API with a temporary synthetic CSV."""

from uuid import UUID

import httpx2

from noviq.workspace import WORKSPACE


def main() -> None:
    key = WORKSPACE / "workspace.key"
    if not key.is_file():
        raise SystemExit(
            "Run uv run --locked python -m noviq.workspace from backend first."
        )
    with httpx2.Client(
        base_url="http://127.0.0.1:8000",
        headers={"Authorization": "Bearer " + key.read_text(encoding="ascii")},
        trust_env=False,
        follow_redirects=False,
    ) as client:
        source = b"id,region,sales\n007,North,30\n008,South,\n009,North,50\n"
        created = client.post("/datasets", files={"file": ("demo.csv", source)})
        created.raise_for_status()
        target = "/datasets/" + str(UUID(created.json()["id"]))
        try:
            info = client.get(target).raise_for_status().json()
            print(
                f"Uploaded {info['row_count']} rows and {info['column_count']} columns."
            )
            response = client.get(target + "/preview").raise_for_status()
            print("Preview request ID", response.headers["X-Request-ID"])
            preview = response.json()
            print(*preview["columns"], sep=" | ")
            for row in preview["rows"]:
                print(
                    *(value if value is not None else "(missing)" for value in row),
                    sep=" | ",
                )
        finally:
            client.delete(target).raise_for_status()
            print("Removed the demo upload.")


if __name__ == "__main__":
    main()
