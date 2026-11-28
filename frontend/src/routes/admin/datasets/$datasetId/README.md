# Synthetic Distribution Demo

## Overview

Compare original and perturbed distributions for one external dataset and export individual charts.

## Interface

- `/admin/datasets/$datasetId/synthetic-demo` loads the dataset identified by `datasetId` and displays the original and perturbed distribution for each column returned by the demo. [synthetic-demo.tsx:Route] [synthetic-demo.tsx:SyntheticDemoPage] [synthetic-demo.tsx:ColumnChart]

## Invariants

- The epsilon slider starts at `1.0` and ranges from `0.1` to `5.0` in `0.1` increments. Generation is disabled during a request and for datasets marked `pending_mapping` or `purged`. [synthetic-demo.tsx:SyntheticDemoPage]
- The page presents a column-by-column distribution preview and states that perturbation runs independently for each column. [synthetic-demo.tsx:SyntheticDemoPage]

## Side Effects

- Generating clears the previous mutation result and sends the selected epsilon to `POST /api/datasets/{datasetId}/synthetic-demo`. [synthetic-demo.tsx:SyntheticDemoPage] [../../../../lib/queries.ts:useSyntheticDemo]
- Exporting a chart generates and downloads a PNG in the browser. [synthetic-demo.tsx:ExportButton]

## Verification

From `frontend/`, run `pnpm build`.
