"""
tests/services/test_dataset_upload.py — Unit tests for dataset upload parsing & validation.
"""
import io
from datetime import datetime
import numpy as np
import pandas as pd
import pytest

from app.services.dataset.upload import parse_and_validate_dataset, MAX_ROWS


def test_parse_valid_csv():
    csv_data = "name,age,city\nAlice,30,New York\nBob,25,San Francisco\n"
    cols, rows, count = parse_and_validate_dataset(csv_data.encode("utf-8"), "test.csv")
    assert cols == ["name", "age", "city"]
    assert count == 2
    assert len(rows) == 2
    assert rows[0] == {"name": "Alice", "age": 30, "city": "New York"}
    assert rows[1] == {"name": "Bob", "age": 25, "city": "San Francisco"}


def test_parse_valid_excel():
    df = pd.DataFrame({
        "product": ["Widget A", "Widget B"],
        "price": [19.99, 29.50]
    })
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Sheet1")
    excel_bytes = output.getvalue()

    cols, rows, count = parse_and_validate_dataset(excel_bytes, "products.xlsx")
    assert cols == ["product", "price"]
    assert count == 2
    assert rows[0] == {"product": "Widget A", "price": 19.99}


def test_reject_more_than_max_rows():
    df = pd.DataFrame({"col": range(MAX_ROWS + 1)})
    csv_bytes = df.to_csv(index=False).encode("utf-8")

    with pytest.raises(ValueError) as exc_info:
        parse_and_validate_dataset(csv_bytes, "large.csv")
    assert "exceeds the maximum limit" in str(exc_info.value)


def test_reject_unsupported_file_extension():
    with pytest.raises(ValueError) as exc_info:
        parse_and_validate_dataset(b"some content", "data.json")
    assert "Unsupported file format" in str(exc_info.value)


def test_reject_empty_csv_zero_rows():
    csv_data = "header1,header2\n"
    with pytest.raises(ValueError) as exc_info:
        parse_and_validate_dataset(csv_data.encode("utf-8"), "empty.csv")
    assert "contains 0 data rows" in str(exc_info.value)


def test_duplicate_column_names_sanitization():
    csv_data = "name, age, name ,age \nAlice,30,Bob,25\n"
    cols, rows, count = parse_and_validate_dataset(csv_data.encode("utf-8"), "dups.csv")
    assert cols == ["name", "age", "name_2", "age_2"]
    assert rows[0] == {"name": "Alice", "age": 30, "name_2": "Bob", "age_2": 25}


def test_json_safety_nan_nat_dates():
    df = pd.DataFrame({
        "name": ["Alice", "Bob"],
        "score": [95.5, np.nan],
        "dob": [pd.Timestamp("1990-05-15"), pd.NaT]
    })
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False)

    cols, rows, count = parse_and_validate_dataset(buf.getvalue(), "dates.xlsx")
    assert rows[0]["score"] == 95.5
    assert rows[1]["score"] is None
    assert rows[0]["dob"] == "1990-05-15T00:00:00"
    assert rows[1]["dob"] is None


def test_preserves_leading_zeroes_and_resolves_colliding_headers():
    cols, rows, _ = parse_and_validate_dataset(
        b"pin, field ,field,field_2\n001234,first,second,third\n", "sample.csv",
    )
    assert cols == ["pin", "field", "field_2", "field_2_2"]
    assert rows[0] == {"pin": "001234", "field": "first", "field_2": "second", "field_2_2": "third"}


def test_malformed_csv_does_not_echo_cells():
    with pytest.raises(ValueError, match="Failed to parse") as error:
        parse_and_validate_dataset(b'name,age\n"private malformed value\n', "sample.csv")
    assert "private" not in str(error.value)
