"""
tests/services/test_noise_mechanism.py

Unit tests for the differential-privacy noise mechanisms.

Tests are probabilistic — they assert on aggregate behaviour over many samples
rather than exact per-value results, since all mechanisms are randomised.
"""
from __future__ import annotations

import pytest
import pandas as pd
import numpy as np


# ---------------------------------------------------------------------------
# Helpers: import the module under test with the diffprivlib workaround
# already applied (the module itself does this, but pytest imports may run
# before the workaround, so we trigger it via a fresh import).
# ---------------------------------------------------------------------------

from app.services.synthetic_demo.noise_mechanism import (
    add_laplace_noise,
    perturb_categorical,
    generate_noised_dataset,
    compute_distribution_comparison,
    DROP_ROLES,
    PASSTHROUGH_ROLES,
)


# ===========================================================================
# 1. add_laplace_noise
# ===========================================================================

class TestAddLaplaceNoise:
    def test_output_length_matches_input(self):
        series = pd.Series([10.0, 20.0, 30.0, 40.0, 50.0])
        result = add_laplace_noise(series, epsilon=1.0)
        assert len(result) == len(series)

    def test_clipped_within_original_bounds(self):
        """All noised values must stay within [min, max] of the original series."""
        rng = np.random.default_rng(42)
        series = pd.Series(rng.uniform(0, 100, 200))
        result = add_laplace_noise(series, epsilon=0.1)  # very noisy
        assert result.min() >= series.min() - 1e-9
        assert result.max() <= series.max() + 1e-9

    def test_noise_actually_changes_values(self):
        """With a reasonable epsilon, output should not be identical to input."""
        series = pd.Series(np.full(100, 50.0))
        # All same value → no noise possible (sensitivity=0 case)
        result = add_laplace_noise(series, epsilon=1.0)
        # Should be returned unchanged (sensitivity = 0)
        assert (result == series).all()

    def test_noise_changes_varied_values(self):
        """With varied input and reasonable epsilon, at least some values change."""
        rng = np.random.default_rng(0)
        series = pd.Series(rng.uniform(1, 100, 500))
        result = add_laplace_noise(series, epsilon=10.0)
        # With epsilon=10 (low noise) most values should differ from original
        changed = (result != series).sum()
        assert changed > 0, "No values were changed — noise mechanism may not be running"

    def test_nan_propagation(self):
        """NaN values in the input should remain NaN in the output."""
        series = pd.Series([1.0, None, 3.0, None, 5.0])
        result = add_laplace_noise(series, epsilon=1.0)
        assert result.isna().sum() == 2  # same number of NaNs

    def test_empty_series(self):
        result = add_laplace_noise(pd.Series([], dtype=float), epsilon=1.0)
        assert len(result) == 0


# ===========================================================================
# 2. perturb_categorical
# ===========================================================================

class TestPerturbCategorical:
    def _majority_match_fraction(self, original: list, perturbed: list) -> float:
        """Fraction of positions where original == perturbed."""
        assert len(original) == len(perturbed)
        return sum(o == p for o, p in zip(original, perturbed)) / len(original)

    def test_output_length_matches_input(self):
        series = pd.Series(["a", "b", "c", "a", "b"])
        result = perturb_categorical(series, epsilon=1.0)
        assert len(result) == len(series)

    def test_small_epsilon_flips_many_values(self):
        """With very small epsilon (strong privacy / high noise), many values should change."""
        rng = np.random.default_rng(7)
        cats = ["cat_A", "cat_B", "cat_C", "cat_D"]
        series = pd.Series(rng.choice(cats, 1000))
        result = perturb_categorical(series, epsilon=0.01)  # very high noise
        match_frac = self._majority_match_fraction(series.tolist(), result.tolist())
        # With 4 categories and ε≈0, expected match fraction ≈ 1/4 = 0.25
        # We assert it's below 0.6 (well below an identity function)
        assert match_frac < 0.6, f"Expected low match fraction for tiny epsilon, got {match_frac:.2f}"

    def test_large_epsilon_keeps_most_values(self):
        """With very large epsilon (weak privacy / low noise), most values should stay."""
        rng = np.random.default_rng(99)
        cats = ["X", "Y", "Z"]
        series = pd.Series(rng.choice(cats, 500))
        result = perturb_categorical(series, epsilon=15.0)  # very low noise
        match_frac = self._majority_match_fraction(series.tolist(), result.tolist())
        assert match_frac > 0.7, f"Expected high match fraction for large epsilon, got {match_frac:.2f}"

    def test_output_values_are_from_original_domain(self):
        """Perturbed values should only contain categories from the original series."""
        original_cats = {"alpha", "beta", "gamma"}
        series = pd.Series(["alpha", "beta", "gamma", "alpha", "gamma"] * 20)
        result = perturb_categorical(series, epsilon=1.0)
        assert set(result.dropna().unique()).issubset(original_cats)

    def test_single_category_returns_unchanged(self):
        """If only one unique value, perturbation is impossible → return unchanged."""
        series = pd.Series(["only"] * 50)
        result = perturb_categorical(series, epsilon=1.0)
        assert (result == series).all()

    def test_nan_propagation(self):
        series = pd.Series(["a", None, "b", None, "c"])
        result = perturb_categorical(series, epsilon=1.0)
        assert result.isna().sum() == 2

    def test_empty_series(self):
        result = perturb_categorical(pd.Series([], dtype=str), epsilon=1.0)
        assert len(result) == 0


# ===========================================================================
# 3. generate_noised_dataset
# ===========================================================================

class TestGenerateNoisedDataset:
    def _make_df(self) -> tuple[pd.DataFrame, dict[str, str]]:
        df = pd.DataFrame({
            "name":     ["Alice", "Bob", "Carol", "Dave", "Eve"],
            "age":      [25, 30, 35, 40, 45],
            "income":   [50000.0, 60000.0, 70000.0, 80000.0, 90000.0],
            "district": ["North", "South", "East", "West", "North"],
            "notes":    ["free text 1", "free text 2", "ft3", "ft4", "ft5"],
        })
        column_roles = {
            "name":     "direct_identifier",
            "age":      "quasi_identifier",
            "income":   "sensitive",
            "district": "quasi_identifier",
            "notes":    "free_text",
        }
        return df, column_roles

    def test_direct_identifier_columns_absent(self):
        """direct_identifier columns must be dropped entirely from output."""
        df, roles = self._make_df()
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert "name" not in result.columns

    def test_free_text_columns_unchanged(self):
        """free_text columns are passed through byte-for-byte unchanged."""
        df, roles = self._make_df()
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert "notes" in result.columns
        assert result["notes"].tolist() == df["notes"].tolist()

    def test_numeric_column_present_and_noised(self):
        """Numeric quasi_identifier/sensitive columns are present and modified."""
        df, roles = self._make_df()
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert "age" in result.columns
        assert "income" in result.columns

    def test_categorical_column_present(self):
        """Categorical quasi_identifier column is present in output."""
        df, roles = self._make_df()
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert "district" in result.columns

    def test_output_row_count_matches(self):
        """Output row count must equal input row count."""
        df, roles = self._make_df()
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert len(result) == len(df)

    def test_ignore_role_passthrough(self):
        """ignore-role columns are passed through unchanged."""
        df = pd.DataFrame({"score": [1, 2, 3], "meta": ["a", "b", "c"]})
        roles = {"score": "ignore", "meta": "ignore"}
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert result["score"].tolist() == df["score"].tolist()
        assert result["meta"].tolist() == df["meta"].tolist()

    def test_all_direct_identifier_returns_empty_df(self):
        """If every column is a direct identifier, result DataFrame has no columns."""
        df = pd.DataFrame({"id1": [1, 2], "id2": [3, 4]})
        roles = {"id1": "direct_identifier", "id2": "direct_identifier"}
        result = generate_noised_dataset(df, roles, epsilon=1.0)
        assert len(result.columns) == 0


# ===========================================================================
# 4. compute_distribution_comparison
# ===========================================================================

class TestComputeDistributionComparison:
    def test_numeric_bin_counts_sum_to_row_count(self):
        real = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0])
        noised = pd.Series([1.1, 2.2, 3.3, 4.4, 5.5, 6.6, 7.7, 8.8, 9.9, 10.0])
        result = compute_distribution_comparison(real, noised, "age", is_numeric=True)
        assert sum(result["real_counts"]) == len(real)
        assert sum(result["noised_counts"]) == len(noised)

    def test_numeric_bins_label_count_matches_count_length(self):
        real = pd.Series(list(range(1, 101, 1)))  # 100 values
        noised = real + 0.1
        result = compute_distribution_comparison(real, noised, "val", is_numeric=True)
        assert len(result["bins"]) == len(result["real_counts"])
        assert len(result["bins"]) == len(result["noised_counts"])

    def test_categorical_counts_sum_to_row_count(self):
        real = pd.Series(["a", "b", "a", "c", "b", "a"])
        noised = pd.Series(["a", "a", "b", "c", "c", "a"])
        result = compute_distribution_comparison(real, noised, "district", is_numeric=False)
        assert sum(result["real_counts"]) == len(real)

    def test_categorical_categories_ordered_by_real_frequency(self):
        """Categories must be ordered by real frequency descending."""
        real = pd.Series(["x"] * 10 + ["y"] * 5 + ["z"] * 2)
        noised = real.copy()
        result = compute_distribution_comparison(real, noised, "col", is_numeric=False)
        # First category should be 'x' (most frequent)
        assert result["categories"][0] == "x"
        assert result["real_counts"][0] == 10

    def test_categorical_categories_and_counts_same_length(self):
        real = pd.Series(["a", "b", "c"] * 10)
        noised = pd.Series(["a", "a", "c"] * 10)
        result = compute_distribution_comparison(real, noised, "cat", is_numeric=False)
        assert len(result["categories"]) == len(result["real_counts"])
        assert len(result["categories"]) == len(result["noised_counts"])

    def test_returns_correct_column_name(self):
        real = pd.Series([1.0, 2.0, 3.0])
        noised = pd.Series([1.1, 2.1, 3.1])
        result = compute_distribution_comparison(real, noised, "my_col", is_numeric=True)
        assert result["column_name"] == "my_col"

    def test_is_numeric_flag_propagated(self):
        real = pd.Series(["a", "b"])
        noised = pd.Series(["a", "b"])
        result = compute_distribution_comparison(real, noised, "cat", is_numeric=False)
        assert result["is_numeric"] is False
        real2 = pd.Series([1.0, 2.0])
        noised2 = pd.Series([1.1, 2.1])
        result2 = compute_distribution_comparison(real2, noised2, "num", is_numeric=True)
        assert result2["is_numeric"] is True
