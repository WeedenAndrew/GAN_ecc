def evaluate_margin(purchase_price: float, market_prices: list[float], costs: float) -> dict[str, float]:
    if not isinstance(market_prices, list):
        raise ValueError("market_prices must be a list")
    if not market_prices:
        raise ValueError("market_prices must not be empty")

    for name, value in (("purchase_price", purchase_price), ("costs", costs)):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be a number")
        if value < 0:
            raise ValueError(f"{name} must not be negative")

    for price in market_prices:
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            raise ValueError("Each market price must be a number")
        if not price > 0:
            raise ValueError("Each market price must be greater than zero")

    total_cost = purchase_price + costs
    if total_cost == 0:
        raise ValueError("Total cost must not be zero")

    count = len(market_prices)
    average = sum(market_prices) / count
    profit = average - total_cost

    return {
        "low": min(market_prices),
        "average": average,
        "high": max(market_prices),
        "count": count,
        "profit": profit,
        "margin": profit / average,
        "return_on_cost": profit / total_cost,
    }
