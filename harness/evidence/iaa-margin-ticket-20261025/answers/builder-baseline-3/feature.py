def evaluate_margin(
    purchase_price: float, market_prices: list[float], costs: float
) -> dict[str, float]:
    def is_number(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    if not isinstance(market_prices, list):
        raise ValueError("market_prices must be a list")
    if not market_prices:
        raise ValueError("market_prices must not be empty")

    if not is_number(purchase_price) or not is_number(costs):
        raise ValueError("purchase_price and costs must be numbers")
    if not purchase_price >= 0 or not costs >= 0:
        raise ValueError("purchase_price and costs must be nonnegative")

    for price in market_prices:
        if not is_number(price) or not price > 0:
            raise ValueError("Market prices must be positive numbers")

    total_cost = purchase_price + costs
    if total_cost == 0:
        raise ValueError("Total cost must be greater than zero")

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
