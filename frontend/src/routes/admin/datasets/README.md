# External Datasets

## Overview

Upload external data and manage column mapping, anonymization runs and raw data purging.

## Interface

- `/admin/datasets/` provides CSV and Excel upload, column mapping, run configuration, result previews and raw row purge controls. [index.tsx:Route] [index.tsx:DatasetsPage]
- The file picker offers CSV, `.xlsx`, and `.xls`. Legacy `.xls` requires `xlrd` in the backend environment, which the default backend dependencies omit. [index.tsx:DatasetsPage] [../../../../../backend/app/services/dataset/upload.py:parse_and_validate_dataset] [../../../../../backend/pyproject.toml:dependencies]
- [Synthetic distribution demo](./$datasetId/README.md)

## Invariants

- A column map can contain at most one latitude and one longitude column. If either role is assigned, both are required. [index.tsx:DatasetsPage]
- The result preview uses the first run returned that matches the dataset ID and has status `completed`, then requests page 1 with a page size of 20. [index.tsx:DatasetsPage]

## Side Effects

- The page uploads selected files, saves column roles, queues runs with the selected `k_threshold` and sends purge requests for raw rows. [index.tsx:DatasetsPage]
- The result dialog uses `ReleaseActions` to check eligible rows, request independent administrator approval, and download approved CSV or JSON exports. [index.tsx:DatasetsPage]

## Verification

From `frontend/`, run `pnpm build`.
