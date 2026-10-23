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


def test_empty_list_returns_new_list():
    rows = []
    result = normalize_rows(rows)
    assert result == []
    assert result is not rows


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


def test_returns_list_of_dicts():
    result = normalize_rows([row()])
    assert isinstance(result, list)
    assert all(isinstance(r, dict) for r in result)


# ---------------------------------------------------------------- spec edge cases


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


def test_exact_half_takes_lower_value():
    rows = [
        row(2025, "Ford", "F-150", 10, 1000, 800, 1200),
        row(2025, "FORD", "F150", 10, 2000, 1500, 2500),
    ]
    assert normalize_rows(rows) == [
        {
            "year": 2025,
            "make": "ford",
            "model": "f150",
            "sample_count": 20,
            "median_usd": 1000,
            "p25_usd": 800,
            "p75_usd": 1200,
            "merged_from": 2,
        }
    ]


def test_exact_half_independent_of_input_order():
    rows = [
        row(2025, "FORD", "F150", 10, 2000, 1500, 2500),
        row(2025, "Ford", "F-150", 10, 1000, 800, 1200),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["median_usd"] == 1000
    assert result[0]["p25_usd"] == 800
    assert result[0]["p75_usd"] == 1200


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


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Acura", "acura"),
        ("  Acura  ", "acura"),
        ("Land Rover", "land rover"),
        ("  Land    Rover ", "land rover"),
        ("Land\tRover", "land rover"),
        ("Land \t\n Rover", "land rover"),
        ("ALFA  ROMEO", "alfa romeo"),
        ("Mercedes-Benz", "mercedes-benz"),
    ],
)
def test_make_whitespace_and_case(raw, expected):
    result = normalize_rows([row(make=raw)])
    assert result[0]["make"] == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("chev", "chevrolet"),
        ("CHEV", "chevrolet"),
        ("  Chev ", "chevrolet"),
        ("niss", "nissan"),
        ("NISS", "nissan"),
        ("volv", "volvo"),
        ("Volv", "volvo"),
        ("yama", "yamaha"),
        ("YAMA", "yamaha"),
        ("tesl", "tesla"),
        ("Tesl", "tesla"),
        ("harley", "harley-davidson"),
        ("HARLEY", "harley-davidson"),
        (" Harley ", "harley-davidson"),
    ],
)
def test_make_alias_table(raw, expected):
    result = normalize_rows([row(make=raw)])
    assert result[0]["make"] == expected


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("Chevy", "chevy"),
        ("chevrolet", "chevrolet"),
        ("Toyo", "toyo"),
        ("Merc", "merc"),
        ("VW", "vw"),
        ("harley davidson", "harley davidson"),
        ("Harley-Davidson", "harley-davidson"),
        ("che v", "che v"),
        ("chevs", "chevs"),
        ("Nissan", "nissan"),
    ],
)
def test_make_not_in_alias_table_is_unchanged(raw, expected):
    result = normalize_rows([row(make=raw)])
    assert result[0]["make"] == expected


def test_alias_merges_with_full_make_name():
    rows = [
        flat(2025, "Chev", "Malibu", 3, 1000),
        flat(2025, "CHEVROLET", "Malibu", 5, 2000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["make"] == "chevrolet"
    assert result[0]["merged_from"] == 2
    assert result[0]["sample_count"] == 8


def test_harley_merges_with_harley_davidson():
    rows = [
        flat(2025, "Harley", "Street Glide", 2, 1000),
        flat(2025, "Harley-Davidson", "Street-Glide", 2, 2000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["make"] == "harley-davidson"
    assert result[0]["model"] == "streetglide"
    assert result[0]["merged_from"] == 2


def test_make_internal_whitespace_variants_merge():
    rows = [
        flat(2025, "Land Rover", "Defender", 1, 1000),
        flat(2025, "  LAND   ROVER ", "Defender", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["make"] == "land rover"
    assert result[0]["merged_from"] == 2


def test_make_hyphen_is_kept_so_not_merged_with_space():
    rows = [
        flat(2025, "Mercedes-Benz", "C300", 1, 1000),
        flat(2025, "Mercedes Benz", "C300", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 2
    assert {r["make"] for r in result} == {"mercedes-benz", "mercedes benz"}


def test_alias_does_not_apply_to_model():
    result = normalize_rows([row(make="Ford", model="chev")])
    assert result[0]["model"] == "chev"


# ---------------------------------------------------------------- model normalisation


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("F-150", "f150"),
        ("5 Series", "5series"),
        ("5er", "5series"),
        ("Silverado 1500", "silverado1500"),
        ("MDX", "mdx"),
        ("CR-V", "crv"),
        ("Model 3", "model3"),
        ("  RAV4  ", "rav4"),
        ("C.300 (AMG)!", "c300amg"),
        ("Ram_2500/HD", "ram2500hd"),
        ("x5", "x5"),
        ("X5", "x5"),
        ("11er", "11er"),
        ("5era", "5era"),
        ("er", "er"),
        ("a5er", "a5er"),
        ("5ers", "5ers"),
        ("3ER", "3series"),
        ("3 er", "3series"),
        ("7-er", "7series"),
        ("0er", "0series"),
        ("5series", "5series"),
    ],
)
def test_model_normalisation(raw, expected):
    result = normalize_rows([row(model=raw)])
    assert result[0]["model"] == expected


def test_model_non_ascii_letters_removed():
    result = normalize_rows([row(model="Café 2")])
    assert result[0]["model"] == "caf2"


def test_model_spelling_variants_merge():
    rows = [
        flat(2025, "Ford", "F-150", 1, 1000),
        flat(2025, "Ford", "F 150", 1, 1000),
        flat(2025, "Ford", "f150", 1, 1000),
        flat(2025, "Ford", "F.150", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["model"] == "f150"
    assert result[0]["merged_from"] == 4
    assert result[0]["sample_count"] == 4


def test_11er_does_not_merge_with_11series():
    rows = [
        flat(2025, "BMW", "11er", 1, 1000),
        flat(2025, "BMW", "11 Series", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 2
    assert {r["model"] for r in result} == {"11er", "11series"}


def test_different_makes_same_model_not_merged():
    rows = [
        flat(2025, "Ford", "Ranger", 1, 1000),
        flat(2025, "Mazda", "Ranger", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 2


def test_different_models_same_make_not_merged():
    rows = [
        flat(2025, "Ford", "F-150", 1, 1000),
        flat(2025, "Ford", "F-250", 1, 1000),
    ]
    result = normalize_rows(rows)
    assert len(result) == 2


# ---------------------------------------------------------------- merge rule


def test_merged_from_is_one_for_unmerged_rows():
    rows = [flat(2025, "A", "x", 1, 100), flat(2025, "B", "y", 1, 100)]
    result = normalize_rows(rows)
    assert [r["merged_from"] for r in result] == [1, 1]


def test_sample_count_is_summed():
    rows = [
        flat(2025, "Ford", "Focus", 3, 100),
        flat(2025, "FORD", "focus", 4, 200),
        flat(2025, "ford", "FOCUS", 5, 300),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    assert result[0]["sample_count"] == 12
    assert result[0]["merged_from"] == 3


def test_three_equal_counts_take_middle():
    rows = [
        flat(2025, "Ford", "Focus", 1, 300),
        flat(2025, "Ford", "Focus", 1, 100),
        flat(2025, "Ford", "Focus", 1, 200),
    ]
    result = normalize_rows(rows)
    assert result[0]["median_usd"] == 200
    assert result[0]["p25_usd"] == 200
    assert result[0]["p75_usd"] == 200


def test_odd_total_uses_true_half_not_floor():
    # T = 3, T/2 = 1.5; running totals 1 then 3 -> second value.
    rows = [
        flat(2025, "Ford", "Focus", 1, 100),
        flat(2025, "Ford", "Focus", 2, 200),
    ]
    result = normalize_rows(rows)
    assert result[0]["median_usd"] == 200
    assert result[0]["p25_usd"] == 200
    assert result[0]["p75_usd"] == 200


def test_heavy_low_row_dominates():
    rows = [
        flat(2025, "Ford", "Focus", 90, 100),
        flat(2025, "Ford", "Focus", 5, 500),
        flat(2025, "Ford", "Focus", 5, 900),
    ]
    result = normalize_rows(rows)
    assert result[0]["median_usd"] == 100


def test_heavy_high_row_dominates():
    rows = [
        flat(2025, "Ford", "Focus", 5, 100),
        flat(2025, "Ford", "Focus", 5, 500),
        flat(2025, "Ford", "Focus", 90, 900),
    ]
    result = normalize_rows(rows)
    assert result[0]["median_usd"] == 900


def test_running_total_crossing_exactly_half_in_middle():
    # T = 10, T/2 = 5. Sorted: 100(2), 200(3) -> running 5 >= 5 -> 200.
    rows = [
        flat(2025, "Ford", "Focus", 5, 300),
        flat(2025, "Ford", "Focus", 2, 100),
        flat(2025, "Ford", "Focus", 3, 200),
    ]
    result = normalize_rows(rows)
    assert result[0]["median_usd"] == 200


def test_result_independent_of_input_order():
    base = [
        row(2025, "Ford", "Focus", 2, 150, 100, 400),
        row(2025, "Ford", "Focus", 7, 300, 250, 350),
        row(2025, "Ford", "Focus", 3, 200, 50, 500),
        row(2025, "Ford", "Focus", 4, 250, 120, 260),
    ]
    expected = normalize_rows(base)
    for perm in (base[::-1], [base[2], base[0], base[3], base[1]], [base[1], base[3], base[0], base[2]]):
        assert normalize_rows(perm) == expected


def test_each_price_field_computed_separately():
    # T = 40, T/2 = 20.
    # p25 sorted: B 50 (30) -> 50
    # median sorted: A 200 (10), B 300 (40) -> 300
    # p75 sorted: B 400 (30) -> 400
    rows = [
        row(2025, "Ford", "Focus", 10, 200, 100, 900),
        row(2025, "Ford", "Focus", 30, 300, 50, 400),
    ]
    result = normalize_rows(rows)
    assert len(result) == 1
    r = result[0]
    assert r["p25_usd"] == 50
    assert r["median_usd"] == 300
    assert r["p75_usd"] == 400


def test_each_price_field_separately_values_come_from_different_rows():
    # T = 30, T/2 = 15.
    # p25 sorted: C 10 (10), A 20 (20) -> 20 (from A)
    # median sorted: B 100 (10), C 110 (20) -> 110 (from C)
    # p75 sorted: A 200 (10), B 300 (20) -> 300 (from B)
    rows = [
        row(2025, "Kia", "Rio", 10, 150, 20, 200),
        row(2025, "Kia", "Rio", 10, 100, 30, 300),
        row(2025, "Kia", "Rio", 10, 110, 10, 400),
    ]
    result = normalize_rows(rows)
    r = result[0]
    assert r["p25_usd"] == 20
    assert r["median_usd"] == 110
    assert r["p75_usd"] == 300
    assert r["p25_usd"] <= r["median_usd"] <= r["p75_usd"]


def test_single_row_group_values_unchanged_including_floats():
    result = normalize_rows([row(2025, "Kia", "Rio", 3, 12345.67, 10000.5, 15000.25)])
    r = result[0]
    assert r["median_usd"] == 12345.67
    assert r["p25_usd"] == 10000.5
    assert r["p75_usd"] == 15000.25


def test_merged_value_is_one_of_the_input_values():
    rows = [
        row(2025, "Kia", "Rio", 3, 1000.5, 900.25, 1100.75),
        row(2025, "Kia", "Rio", 3, 2000.5, 1900.25, 2100.75),
    ]
    r = normalize_rows(rows)[0]
    assert r["median_usd"] == 1000.5
    assert r["p25_usd"] == 900.25
    assert r["p75_usd"] == 1100.75


def test_mixed_int_and_float_prices_accepted():
    rows = [
        row(2025, "Kia", "Rio", 1, 1000, 900.0, 1100),
        row(2025, "Kia", "Rio", 5, 2000.0, 1900, 2100.0),
    ]
    r = normalize_rows(rows)[0]
    assert r["median_usd"] == 2000
    assert r["p25_usd"] == 1900
    assert r["p75_usd"] == 2100


def test_equal_prices_within_a_row_allowed():
    result = normalize_rows([row(median=1000, p25=1000, p75=1000)])
    assert result[0]["median_usd"] == 1000


def test_output_invariant_p25_le_median_le_p75():
    rows = []
    prices = [(100, 50, 900), (300, 250, 310), (200, 10, 210), (500, 490, 1000), (150, 140, 160)]
    counts = [1, 7, 3, 2, 9]
    for i, (c, (m, lo, hi)) in enumerate(zip(counts, prices)):
        rows.append(row(2025, "Kia", "Rio", c, m, lo, hi))
        rows.append(row(2024, "KIA", "rio", counts[-1 - i], m, lo, hi))
    for r in normalize_rows(rows):
        assert r["p25_usd"] <= r["median_usd"] <= r["p75_usd"]


def test_multiple_groups_merged_independently():
    rows = [
        row(2025, "Acura", "MDX", 10, 20000, 15000, 25000),
        row(2025, "Ford", "F-150", 10, 1000, 800, 1200),
        row(2025, "ACURA", "Mdx", 30, 22000, 18000, 26000),
        row(2025, "FORD", "F150", 10, 2000, 1500, 2500),
        row(2025, "Kia", "Rio", 4, 500, 400, 600),
    ]
    result = normalize_rows(rows)
    assert result == [
        {
            "year": 2025, "make": "acura", "model": "mdx", "sample_count": 40,
            "median_usd": 22000, "p25_usd": 18000, "p75_usd": 26000, "merged_from": 2,
        },
        {
            "year": 2025, "make": "ford", "model": "f150", "sample_count": 20,
            "median_usd": 1000, "p25_usd": 800, "p75_usd": 1200, "merged_from": 2,
        },
        {
            "year": 2025, "make": "kia", "model": "rio", "sample_count": 4,
            "median_usd": 500, "p25_usd": 400, "p75_usd": 600, "merged_from": 1,
        },
    ]


# ---------------------------------------------------------------- sorting


def test_sorted_by_year_desc_then_make_then_model():
    rows = [
        flat(2023, "Ford", "Ranger", 1, 100),
        flat(2025, "Toyota", "Camry", 1, 100),
        flat(2025, "Acura", "TLX", 1, 100),
        flat(2024, "Ford", "Bronco", 1, 100),
        flat(2025, "Acura", "MDX", 1, 100),
        flat(2023, "Ford", "Edge", 1, 100),
        flat(2025, "Toyota", "Avalon", 1, 100),
        flat(2024, "Audi", "A4", 1, 100),
    ]
    result = normalize_rows(rows)
    assert [(r["year"], r["make"], r["model"]) for r in result] == [
        (2025, "acura", "mdx"),
        (2025, "acura", "tlx"),
        (2025, "toyota", "avalon"),
        (2025, "toyota", "camry"),
        (2024, "audi", "a4"),
        (2024, "ford", "bronco"),
        (2023, "ford", "edge"),
        (2023, "ford", "ranger"),
    ]


def test_sort_uses_normalised_values():
    rows = [
        flat(2025, "chev", "Zeta", 1, 100),
        flat(2025, "Cadillac", "Escalade", 1, 100),
        flat(2025, "Chrysler", "300", 1, 100),
        flat(2025, "BMW", "x5", 1, 100),
        flat(2025, "BMW", "5er", 1, 100),
        flat(2025, "BMW", "M-3", 1, 100),
    ]
    result = normalize_rows(rows)
    assert [(r["make"], r["model"]) for r in result] == [
        ("bmw", "5series"),
        ("bmw", "m3"),
        ("bmw", "x5"),
        ("cadillac", "escalade"),
        ("chevrolet", "zeta"),
        ("chrysler", "300"),
    ]


def test_model_sort_is_string_order():
    rows = [
        flat(2025, "Ford", "F-250", 1, 100),
        flat(2025, "Ford", "F-1000", 1, 100),
        flat(2025, "Ford", "F-150", 1, 100),
    ]
    result = normalize_rows(rows)
    assert [r["model"] for r in result] == ["f1000", "f150", "f250"]


# ---------------------------------------------------------------- purity


def test_does_not_modify_input_list_or_dicts():
    rows = [
        row(2025, "  Acura ", "MDX", 10, 20000, 15000, 25000),
        row(2025, "ACURA", "Mdx", 30, 22000, 18000, 26000),
        row(2024, "Chev", "Silverado 1500", 5, 30000, 25000, 35000),
    ]
    snapshot = copy.deepcopy(rows)
    ids = [id(r) for r in rows]
    normalize_rows(rows)
    assert rows == snapshot
    assert [id(r) for r in rows] == ids
    for r in rows:
        assert set(r.keys()) == INPUT_KEYS


def test_returns_new_list_and_new_dicts():
    rows = [row(2025, "acura", "mdx", 10, 20000, 15000, 25000)]
    result = normalize_rows(rows)
    assert result is not rows
    assert result[0] is not rows[0]
    result[0]["make"] = "changed"
    assert rows[0]["make"] == "acura"


def test_repeated_calls_give_same_result():
    rows = [
        row(2025, "Acura", "MDX", 10, 20000, 15000, 25000),
        row(2025, "ACURA", "Mdx", 30, 22000, 18000, 26000),
    ]
    assert normalize_rows(rows) == normalize_rows(rows)


def test_larger_input_merges_correctly():
    rows = []
    makes = ["Ford", "FORD", " ford ", "Ford  "]
    models = ["F-150", "F150", "f 150", "F.150"]
    for i in range(4000):
        year = 2000 + (i % 25)
        rows.append(flat(year, makes[i % 4], models[(i // 4) % 4], 1, 1000 + (i % 7)))
    result = normalize_rows(rows)
    assert len(result) == 25
    assert [r["year"] for r in result] == list(range(2024, 1999, -1))
    assert sum(r["sample_count"] for r in result) == 4000
    assert sum(r["merged_from"] for r in result) == 4000
    for r in result:
        assert r["make"] == "ford"
        assert r["model"] == "f150"
        assert r["sample_count"] == 160
        assert r["merged_from"] == 160


# ---------------------------------------------------------------- errors: container


@pytest.mark.parametrize("bad", [None, (), {}, "rows", 5, set(), (row(),)])
def test_rows_not_a_list_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows(bad)


@pytest.mark.parametrize("bad", [None, 5, "row", [("year", 2025)], (1, 2)])
def test_row_not_a_dict_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(), bad])


@pytest.mark.parametrize("key", sorted(INPUT_KEYS))
def test_missing_key_raises(key):
    r = row()
    del r[key]
    with pytest.raises(ValueError):
        normalize_rows([r])


def test_extra_key_raises():
    r = row()
    r["trim"] = "base"
    with pytest.raises(ValueError):
        normalize_rows([r])


def test_merged_from_in_input_is_extra_key():
    r = row()
    r["merged_from"] = 1
    with pytest.raises(ValueError):
        normalize_rows([r])


def test_error_in_later_row_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(), row(), row(sample_count=0)])


# ---------------------------------------------------------------- errors: year / sample_count


@pytest.mark.parametrize("bad", [True, False, 2025.0, "2025", None, Decimal(2025)])
def test_year_not_int_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(year=bad)])


@pytest.mark.parametrize("bad", [True, False, 10.0, "10", None, Decimal(10)])
def test_sample_count_not_int_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(sample_count=bad)])


@pytest.mark.parametrize("bad", [0, -1, -100])
def test_sample_count_less_than_one_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(sample_count=bad)])


def test_sample_count_one_is_allowed():
    result = normalize_rows([row(sample_count=1)])
    assert result[0]["sample_count"] == 1


# ---------------------------------------------------------------- errors: make / model


@pytest.mark.parametrize("bad", [None, 5, b"Ford", ["Ford"], True])
def test_make_not_str_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(make=bad)])


@pytest.mark.parametrize("bad", [None, 150, b"F150", ["F150"], True])
def test_model_not_str_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(model=bad)])


@pytest.mark.parametrize("bad", ["", " ", "   ", "\t\n"])
def test_make_empty_after_normalising_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(make=bad)])


@pytest.mark.parametrize("bad", ["", " ", "--", "-", "!!!", " . / ", "é"])
def test_model_empty_after_normalising_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(model=bad)])


# ---------------------------------------------------------------- errors: prices


PRICE_FIELDS = ["median_usd", "p25_usd", "p75_usd"]


@pytest.mark.parametrize("field", PRICE_FIELDS)
@pytest.mark.parametrize("bad", [True, False, None, "1000", Decimal("1000"), [1000]])
def test_price_not_number_raises(field, bad):
    r = row(median=1000, p25=1000, p75=1000)
    r[field] = bad
    with pytest.raises(ValueError):
        normalize_rows([r])


@pytest.mark.parametrize("bad", [0, 0.0, -1, -0.01])
def test_all_prices_not_positive_raises(bad):
    with pytest.raises(ValueError):
        normalize_rows([row(median=bad, p25=bad, p75=bad)])


def test_p25_zero_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(median=1000, p25=0, p75=2000)])


def test_p25_negative_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(median=1000, p25=-5, p75=2000)])


def test_nan_price_raises():
    nan = math.nan
    with pytest.raises(ValueError):
        normalize_rows([row(median=nan, p25=nan, p75=nan)])


def test_median_greater_than_p75_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(median=26000, p25=15000, p75=25000)])


def test_p25_greater_than_p75_raises():
    with pytest.raises(ValueError):
        normalize_rows([row(median=20000, p25=30000, p75=10000)])


def test_invalid_price_order_in_mergeable_row_raises():
    rows = [
        row(2025, "Acura", "MDX", 10, 20000, 15000, 25000),
        row(2025, "ACURA", "Mdx", 30, 22000, 23000, 26000),
    ]
    with pytest.raises(ValueError):
        normalize_rows(rows)


def test_small_positive_float_prices_allowed():
    result = normalize_rows([row(median=0.02, p25=0.01, p75=0.03)])
    r = result[0]
    assert r["p25_usd"] == 0.01
    assert r["median_usd"] == 0.02
    assert r["p75_usd"] == 0.03


def test_canonical_model_helper():
    import feature
    assert feature.canonical_model("5er") == "5series"
