# Dataset upload parsing

## Overview

Converts uploaded spreadsheet bytes into column names and row dictionaries for storage by the dataset router.

## Interface

- `parse_and_validate_dataset(file_contents, filename)` returns `(column_names, rows_data, row_count)` or raises `ValueError`. [upload.py:parse_and_validate_dataset]

## Invariants

- The extension allowlist is case-insensitive and includes `.csv`, `.xlsx`, and `.xls`. Pandas reads the first sheet for Excel input. Legacy `.xls` requires the optional `xlrd` reader, which the backend dependency set omits. [upload.py:ALLOWED_EXTENSIONS] [upload.py:parse_and_validate_dataset] [../../../pyproject.toml:dependencies]
- Inputs need at least one data row and column, with limits of 10,000 rows, 256 columns, and 10 MiB per upload. XLSX also has a 64 MiB expanded-size limit. The parser trims headers and resolves repeated names without overwriting previous columns. CSV preserves leading zeroes and exact high-precision text. [upload.py:MAX_ROWS] [upload.py:parse_and_validate_dataset]
- Cell conversion maps missing values to `None` and date or timestamp values to ISO strings. [upload.py:_clean_value]

## Side Effects

None

## Verification

Run `.venv/bin/python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
