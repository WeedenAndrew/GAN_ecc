import copy
import math
from decimal import Decimal

import pytest

from feature import normalize_rows


INPUT_KEYS = {"year", "make", "model", "sample_count", "median_usd", "p25_usd", "p75_usd"}
OUTPUT_KEYS = INPUT_KEYS | {"merged_from"}


def row(year=2025, make="Acura", model="MDX", sample_count=10, median=20000, p25=15000, p75=25000):
    return {
        "year": year,
        "make": make,
        "model": model,
        "sample_count": sample_count,
        "median_usd": median,
        "p25_usd": p25,
        "p75_usd": p75,
    }


def flat(year=2025, make="Acura", model="MDX", sample_count=10, price=1000):
    return row(year, make, model, sample_count, price, price, price)


# ---------------------------------------------------------------- basics


def test_empty_list_returns_empty_list():
    assert normalize_rows([]) == []


def test_single_row_passes_through_with_normalised_names():
    result = normalize_rows([row(2024, "Acura", "MDX", 7, 20000, 15000, 25000)])
    assert result == [
        {
            "year": 2024,
            "make": "acura",
            "model": "mdx",
            "sample_count": 7,
            "median_usd": 20000,
            "p25_usd": 15000,
            "p75_usd": 25000,
            "merged_from": 1,
        }
    ]


def test_output_has_exactly_the_output_keys():
    result = normalize_rows([row(), row(year=2024), row(make="ACURA")])
    assert result
    for r in result:
        assert set(r.keys()) == OUTPUT_KEYS


def test_acura_example_merges():
    rows = [
        row(2025, "Acura", "MDX", 10, 20000, 15000, 25000),
        row(2025, "ACURA", "Mdx", 30, 22000, 18000, 26000),
    ]
    assert normalize_rows(rows) == [
        {
            "year": 2025,
            "make": "acura",
            "model": "mdx",
            "sample_count": 40,
            "median_usd": 22000,
            "p25_usd": 18000,
            "p75_usd": 26000,
            "merged_from": 2,
        }
    ]


def test_bmw_5er_and_5_series_merge():
    rows = [
        row(2023, "BMW", "5er", 4, 30000, 25000, 35000),
        row(2023, "BMW", "5 Series", 6, 32000, 27000, 36000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["make"] == "bmw"
    assert result[0]["model"] == "5series"
    assert result[0]["sample_count"] == 10
    assert result[0]["merged_from"] == 2


def test_chev_silverado():
    result = normalize_rows([row(2022, "Chev", "Silverado 1500", 5, 30000, 25000, 35000)])
    assert len(result) == 1
    assert result[0]["make"] == "chevrolet"
    assert result[0]["model"] == "silverado1500"
    assert result[0]["merged_from"] == 1
    assert result[0]["sample_count"] == 5


def test_same_vehicle_different_years_not_merged():
    rows = [
        row(2024, "Acura", "MDX", 10, 20000, 15000, 25000),
        row(2025, "Acura", "MDX", 30, 22000, 18000, 26000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 2
    assert [r["year"] for r in result] == [2025, 2024]
    assert all(r["merged_from"] == 1 for r in result)
    assert result[0]["sample_count"] == 30
    assert result[1]["sample_count"] == 10
    assert result[0]["median_usd"] == 22000
    assert result[1]["median_usd"] == 20000


def test_p25_greater_than_median_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(median=20000, p25=21000, p75=25000)])


def test_model_dashes_only_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(model="--")])


# ---------------------------------------------------------------- make normalisation


