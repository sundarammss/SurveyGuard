"""
app/services/synthetic_demo/noise_mechanism.py

Differential-privacy noise mechanisms for the synthetic distribution demo.

Uses OpenDP (opendp) mechanisms directly — no hand-rolled numpy.random noise math.
Provides a formally-grounded ε-differential-privacy implementation.

OpenDP version used: 0.15.x (see pyproject.toml)
Reference:
  - Laplace mechanism: Dwork & Roth (2014) "The Algorithmic Foundations of DP"
  - Randomized Response: Warner (1965); k-RR: Kairouz et al. (2016)
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

import opendp.prelude as dp

# Enable "contrib" features required for make_laplace and make_randomized_response.
dp.enable_features("contrib")

from opendp.measurements import make_laplace, make_randomized_response  # noqa: E402
from opendp.domains import atom_domain                                   # noqa: E402
from opendp.metrics import absolute_distance                             # noqa: E402

# ---------------------------------------------------------------------------
# Role classification sets
# ---------------------------------------------------------------------------
# Roles where values should be perturbed with DP noise.
NUMERIC_NOISEABLE_ROLES = {"quasi_identifier", "sensitive"}
CATEGORICAL_NOISEABLE_ROLES = {"quasi_identifier", "sensitive"}

# Roles whose columns are dropped entirely from output (never noised).
DROP_ROLES = {"direct_identifier"}

# Roles whose columns are passed through without any modification.
PASSTHROUGH_ROLES = {"free_text", "ignore", "gps_lat", "gps_lon", "date", "duration_seconds"}


# ---------------------------------------------------------------------------
# 1. Numeric noise: Laplace mechanism (via OpenDP make_laplace)
# ---------------------------------------------------------------------------

def add_laplace_noise(series: pd.Series, epsilon: float) -> pd.Series:
    """Apply Laplace-mechanism noise to a numeric series using OpenDP.

    The Laplace scale is set to sensitivity/epsilon.  Sensitivity is
    approximated as (max − min), which is a conservative global sensitivity
    upper bound for a clipped domain — appropriate for this demo context.
    Note: a formally tight local sensitivity bound would require knowledge
    of the data-generating process; (max − min) is a safe simplification.

    After noise is applied, values are clipped back to [min, max] so that
    physically implausible values (e.g. negative ages) are avoided.  OpenDP's
    Laplace mechanism has no inherent domain constraint, so this clipping step
    runs after the mechanism call.

    Args:
        series: Numeric pandas Series. NaN values are propagated unchanged.
        epsilon: Privacy budget ε > 0.  Smaller = more noise / more private.

    Returns:
        A new Series of the same length with Laplace noise applied.
    """
    if series.empty:
        return series.copy()

    numeric = pd.to_numeric(series, errors="coerce")
    col_min = float(numeric.min())
    col_max = float(numeric.max())

    # Edge case: constant column → sensitivity = 0 → no noise needed.
    if col_max == col_min:
        return series.copy()

    # Global sensitivity approximated as column range.
    sensitivity = col_max - col_min
    # Laplace scale = sensitivity / epsilon (standard DP formula).
    scale = sensitivity / epsilon

    # Build an OpenDP integer Laplace measurement.
    # We round values to integers for the discrete Laplace, then convert back.
    meas = make_laplace(atom_domain(T=int), absolute_distance(T=int), scale=scale)

    def _noise_one(val: object) -> object:
        if val is None or (isinstance(val, float) and math.isnan(val)):
            return val
        int_val = int(round(float(val)))
        noised = meas(int_val)
        # Clip back to original domain to keep values physically meaningful.
        return float(max(col_min, min(col_max, noised)))

    return series.map(_noise_one)


# ---------------------------------------------------------------------------
# 2. Categorical noise: k-Randomized Response (via OpenDP)
# ---------------------------------------------------------------------------

def perturb_categorical(series: pd.Series, epsilon: float) -> pd.Series:
    """Apply k-Randomized Response to a categorical series using OpenDP.

    Uses OpenDP's make_randomized_response with the optimal probability for
    k categories derived from epsilon:
        P(keep) = exp(ε) / (exp(ε) + k − 1)

    This corresponds to the k-ary Randomized Response mechanism (Kairouz et al.,
    2016), which achieves ε-local differential privacy.  With small ε the
    mechanism randomizes heavily (low P(keep)); with large ε it mostly returns
    the true value (P(keep) → 1).

    Args:
        series: Categorical/object pandas Series.
        epsilon: Privacy budget ε > 0.  Smaller = stronger privacy / more flips.

    Returns:
        A new Series with values perturbed according to the k-RR mechanism.
    """
    if series.empty:
        return series.copy()

    # Collect unique non-null string categories.
    unique_vals = [v for v in series.dropna().unique()]
    str_vals = [str(v) for v in unique_vals]
    str_map = {v: str(v) for v in unique_vals}

    if len(str_vals) <= 1:
        # Only one unique value → perturbation is impossible.
        return series.copy()

    k = len(str_vals)
    # Optimal k-RR probability for ε-LDP.
    prob = math.exp(epsilon) / (math.exp(epsilon) + k - 1)
    # Clamp to valid [0,1] range (numerical precision for very large ε).
    prob = min(1.0, max(1.0 / k, prob))

    meas = make_randomized_response(categories=str_vals, prob=prob)
    reverse_map = {str(v): v for v in unique_vals}

    def _perturb_one(val: object) -> object:
        if val is None or (isinstance(val, float) and math.isnan(val)):
            return val
        key = str_map.get(val, str(val))
        if key not in set(str_vals):
            return val  # Unknown value not seen during fit → unchanged.
        noised_key = meas(key)
        return reverse_map.get(noised_key, val)

    return series.map(_perturb_one)


# ---------------------------------------------------------------------------
# 3. Orchestrator
# ---------------------------------------------------------------------------

def generate_noised_dataset(
    df: pd.DataFrame,
    column_roles: dict[str, str],
    epsilon: float = 1.0,
) -> pd.DataFrame:
    """Produce a privacy-noised copy of df, one column at a time.

    Column treatment by role:
    - direct_identifier  → dropped entirely (never noised; correct per DP best practice)
    - free_text / ignore / gps_lat / gps_lon / date / duration_seconds
                         → passed through unchanged (Presidio's job, not DP's)
    - quasi_identifier / sensitive, numeric dtype  → Laplace noise (OpenDP)
    - quasi_identifier / sensitive, object dtype   → k-RR mechanism (OpenDP)

    LIMITATION: each column is processed independently.  Cross-column
    correlations (e.g. age vs. income) are NOT preserved.  This is a
    distribution-shape preview only, not full synthetic data generation.

    Args:
        df: Raw DataFrame loaded from UploadedDatasetRow records.
        column_roles: Mapping {column_name: role_string}.
        epsilon: Shared ε privacy budget applied to every column individually.

    Returns:
        New DataFrame (same index); direct_identifier columns absent.
    """
    result_cols: dict[str, pd.Series] = {}

    for col in df.columns:
        role = column_roles.get(col, "ignore")

        if role in DROP_ROLES:
            continue  # Drop — never include direct identifiers in output.

        if role in PASSTHROUGH_ROLES:
            result_cols[col] = df[col].copy()
            continue

        if role in NUMERIC_NOISEABLE_ROLES:
            series = df[col]
            numeric_check = pd.to_numeric(series.dropna(), errors="coerce")
            if numeric_check.notna().all() and len(numeric_check) > 0:
                result_cols[col] = add_laplace_noise(series, epsilon)
                continue

        if role in CATEGORICAL_NOISEABLE_ROLES:
            result_cols[col] = perturb_categorical(df[col], epsilon)
            continue

        # Fallback: unrecognised role → pass through unchanged.
        result_cols[col] = df[col].copy()

    return pd.DataFrame(result_cols, index=df.index)


# ---------------------------------------------------------------------------
# 4. Distribution comparison payload builder
# ---------------------------------------------------------------------------

def compute_distribution_comparison(
    real: pd.Series,
    noised: pd.Series,
    column_name: str,
    is_numeric: bool,
) -> dict:
    """Build a chart-ready payload comparing real vs. noised distributions.

    For numeric columns:
        Bins both series using the same numpy.histogram bin edges (derived from
        the real series' min/max).  Returns:
        {"column_name", "is_numeric": True, "bins", "real_counts", "noised_counts"}

    For categorical columns:
        Returns aligned count arrays for the same category ordering (sorted by
        real frequency descending):
        {"column_name", "is_numeric": False, "categories", "real_counts", "noised_counts"}

    Both real_counts and noised_counts sum to the number of non-null values in
    the respective input series.
    """
    if is_numeric:
        real_num = pd.to_numeric(real, errors="coerce").dropna()
        noised_num = pd.to_numeric(noised, errors="coerce").dropna()

        if len(real_num) == 0:
            return {
                "column_name": column_name,
                "is_numeric": True,
                "bins": [],
                "real_counts": [],
                "noised_counts": [],
            }

        col_min = float(real_num.min())
        col_max = float(real_num.max())
        if col_min == col_max:
            col_max = col_min + 1.0  # Prevent zero-width bins.

        n_bins = min(10, max(2, len(real_num) // 5))
        bin_edges = np.linspace(col_min, col_max, n_bins + 1)

        real_counts, _ = np.histogram(real_num.values, bins=bin_edges)
        noised_counts, _ = np.histogram(noised_num.values, bins=bin_edges)

        bin_labels = [
            f"{bin_edges[i]:.1f}–{bin_edges[i+1]:.1f}"
            for i in range(len(bin_edges) - 1)
        ]

        return {
            "column_name": column_name,
            "is_numeric": True,
            "bins": bin_labels,
            "real_counts": real_counts.tolist(),
            "noised_counts": noised_counts.tolist(),
        }

    else:
        # Categorical comparison.
        real_str = real.fillna("<null>").astype(str)
        noised_str = noised.fillna("<null>").astype(str)

        real_counts_raw = real_str.value_counts()
        ordered_cats = real_counts_raw.index.tolist()  # Most frequent first.

        noised_counts_raw = noised_str.value_counts()

        real_vals = [int(real_counts_raw.get(c, 0)) for c in ordered_cats]
        noised_vals = [int(noised_counts_raw.get(c, 0)) for c in ordered_cats]

        return {
            "column_name": column_name,
            "is_numeric": False,
            "categories": ordered_cats,
            "real_counts": real_vals,
            "noised_counts": noised_vals,
        }
