# API compatibility package

## Overview

Groups compatibility imports for API routes.

## Interface

- The dataset compatibility module exposes the two router objects. [routes/datasets.py:router] [routes/datasets.py:alias_router] See [Route compatibility imports](./routes/README.md).

## Invariants

None

## Side Effects

None

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../README.md#verification).
