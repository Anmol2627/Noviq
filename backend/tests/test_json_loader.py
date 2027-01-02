"""Strict JSON record shape and scalar preservation."""

from pathlib import Path

import pandas as pd
import pytest

from noviq.analytics.json_loader import load_json
from noviq.analytics.tabular import DatasetValidationError


def test_preserves_number_tokens_key_order_unicode_and_missingness(
    tmp_path: Path,
) -> None:
    source = tmp_path / "records.JSON"
    content = (
        '\ufeff[{"id":"007","amount":1.20e+3,"ok":true,"note":null},'
        '{"ok":false,"note":"","amount":9007199254740993,"id":"東京"},'
        '{"id":"NA","amount":-0,"ok":null,"note":"=2+2"}]'
    ).encode()
    source.write_bytes(content)
    expected = pd.DataFrame(
        {
            "id": ["007", "東京", "NA"],
            "amount": ["1.20e+3", "9007199254740993", "-0"],
            "ok": ["true", "false", None],
            "note": [None, "", "=2+2"],
        },
        dtype="string",
    )
    pd.testing.assert_frame_equal(load_json(str(source)), expected)
    assert source.read_bytes() == content


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"[]",
        b"{}",
        b"[{}]",
        b'[{" ":1}]',
        b"[1]",
        b'[{"a":1},null]',
        b'[{"a":1},{"b":2}]',
        b'[{"a":1},{"a":1,"b":2}]',
        b'[{"a":"private","a":2}]',
        b'[{"a":[]}]',
        b'[{"a":{"x":"private"}}]',
        b'[{"a":NaN}]',
        b'[{"a":-Infinity}]',
        b'[{"a":Infinity}]',
        b'[{"a":"private"}] trailing',
        b'[{"a":"\\u0000"}]',
        b'[{"\\ud800":1}]',
        b'[{"a":"\\udfff"}]',
        b"\xff",
        b"[" * 2000 + b"]" * 2000,
    ],
)
def test_rejects_invalid_json_without_disclosing_data(
    tmp_path: Path, content: bytes
) -> None:
    source = tmp_path / "records.json"
    source.write_bytes(content)
    with pytest.raises(DatasetValidationError) as error:
        load_json(source)
    assert "private" not in str(error.value)
    assert source.read_bytes() == content
