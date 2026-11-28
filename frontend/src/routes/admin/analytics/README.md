# Survey Analytics

## Overview

Inspect Parquet-backed survey data and initiate exports from the admin console.

## Interface

- `/admin/analytics/parquet` lets an admin choose a survey and inspect overview trends, question results, cross-tabulations, data quality and pipeline status. [parquet.tsx:Route] [parquet.tsx:ParquetAnalyticsPage] [parquet.tsx:ANALYTICS_TABS]

## Invariants

- The overview starts at a 90-day window and offers 30-, 90- and 180-day windows. [parquet.tsx:OverviewTab]
- The cross-tab picker excludes free-text questions. The query requires two different question IDs, and the chart renders only when the result contains at most 12 row keys. [parquet.tsx:CrossTabTab] [parquet.tsx:CROSS_TAB_CHART_MAX_ROWS] [../../../lib/queries.ts:useParquetCrossTab]

## Side Effects

- Run export posts to `/api/analytics/parquet/export` and invalidates Parquet analytics queries on success. [parquet.tsx:PipelineTab] [parquet.tsx:ParquetAnalyticsPage] [../../../lib/queries.ts:useParquetExport]
- The overview can download a PNG. Question results, the cross-tab grid and the non-response table can download CSV files. [parquet.tsx:OverviewTab] [parquet.tsx:QuestionDetail] [parquet.tsx:CrossTabTab] [parquet.tsx:DataQualityTab]

## Verification

From `frontend/`, run `pnpm build`.
