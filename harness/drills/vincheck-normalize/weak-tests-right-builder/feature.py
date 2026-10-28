import re


_MAKE_ALIASES = {
    "chev": "chevrolet",
    "niss": "nissan",
    "volv": "volvo",
    "yama": "yamaha",
    "tesl": "tesla",
    "harley": "harley-davidson",
}
_INPUT_KEYS = {
    "year",
    "make",
    "model",
    "sample_count",
    "median_usd",
    "p25_usd",
    "p75_usd",
}
_PRICE_FIELDS = ("median_usd", "p25_usd", "p75_usd")


def normalize_rows(rows: list[dict]) -> list[dict]:
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")

    groups = {}

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"Row {index} must be a dict")
        if set(row) != _INPUT_KEYS:
            raise ValueError(f"Row {index} must contain exactly the input keys")

        for field in ("year", "sample_count"):
            value = row[field]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"Row {index}: {field} must be an int")

        if row["sample_count"] < 1:
            raise ValueError(f"Row {index}: sample_count must be positive")

        if not isinstance(row["make"], str) or not isinstance(row["model"], str):
            raise ValueError(f"Row {index}: make and model must be strings")

        make = " ".join(row["make"].split()).lower()
        make = _MAKE_ALIASES.get(make, make)

        model = re.sub(r"[^a-z0-9]", "", row["model"].lower())
        if re.fullmatch(r"[0-9]er", model):
            model = model[0] + "series"

        if not make or not model:
            raise ValueError(f"Row {index}: normalized make and model must be nonempty")

        for field in _PRICE_FIELDS:
            value = row[field]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not value > 0
            ):
                raise ValueError(f"Row {index}: {field} must be a positive number")

        if row["p25_usd"] > row["median_usd"] or row["median_usd"] > row["p75_usd"]:
            raise ValueError(f"Row {index}: prices must satisfy p25 <= median <= p75")

        key = (row["year"], make, model)
        groups.setdefault(key, []).append(row)

    result = []
    for (year, make, model), group in groups.items():
        total = sum(row["sample_count"] for row in group)
        output = {
            "year": year,
            "make": make,
            "model": model,
            "sample_count": total,
            "merged_from": len(group),
        }

        for field in _PRICE_FIELDS:
            running_total = 0
            for row in sorted(group, key=lambda item: item[field]):
                running_total += row["sample_count"]
                if 2 * running_total >= total:
                    output[field] = row[field]
                    break

        result.append(output)

    result.sort(key=lambda row: (-row["year"], row["make"], row["model"]))
    return result
