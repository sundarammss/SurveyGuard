# Dataset route compatibility imports

## Overview

Provides an alternate import path for the dataset routers.

## Interface

- The module re-exports `router` and `alias_router` from `app.routers.datasets`. [datasets.py:router] [datasets.py:alias_router]

## Invariants

- Both exports use the original router objects. [datasets.py:router] [datasets.py:alias_router]

## Side Effects

None

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
