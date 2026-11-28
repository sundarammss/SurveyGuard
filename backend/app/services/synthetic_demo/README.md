# Dataset noise demonstration

## Overview

Applies OpenDP mechanisms per column and prepares chart data that compares the original and perturbed distributions.

## Interface

- `generate_noised_dataset` returns a DataFrame with the input index. It calls `add_laplace_noise` for numeric values or `perturb_categorical` for categories. [noise_mechanism.py:generate_noised_dataset] [noise_mechanism.py:add_laplace_noise] [noise_mechanism.py:perturb_categorical]
- `compute_distribution_comparison` aligns numeric histogram bins or categorical count arrays for the two series. [noise_mechanism.py:compute_distribution_comparison]

## Invariants

- Direct identifiers are dropped. The `quasi_identifier` and `sensitive` roles are eligible for perturbation. Remaining columns are copied into the output. [noise_mechanism.py:generate_noised_dataset]
- Numeric perturbation derives its scale from the observed range and epsilon, then clips the perturbed values to that range. Categorical perturbation uses the observed categories and epsilon. [noise_mechanism.py:add_laplace_noise] [noise_mechanism.py:perturb_categorical]
- Each column is processed independently. Categorical comparisons group missing values under `<null>`. [noise_mechanism.py:generate_noised_dataset] [noise_mechanism.py:compute_distribution_comparison]

## Side Effects

- Importing the module enables OpenDP's `contrib` features. The mechanisms sample noise in memory. [noise_mechanism.py:enable_features] [noise_mechanism.py:add_laplace_noise] [noise_mechanism.py:perturb_categorical]

## Verification

Run `uv run python -m pytest` from `backend` with the [test environment](../../../README.md#verification).
