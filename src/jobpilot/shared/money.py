"""Currency and salary normalization helpers.

Salaries arrive from many countries in many currencies and cadences (yearly,
monthly, hourly). To make them comparable and filterable (Requirement 10.2) we
normalize everything to an annual amount in a single base currency (USD).

The FX rates here are a small static table for the MVP. In production these
would be sourced from a live FX provider and cached; the function contracts
below stay identical so the swap is isolated.
"""

from __future__ import annotations

# Approximate units of the given currency per 1 USD. Illustrative only.
_USD_PER_UNIT: dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "CAD": 0.74,
    "AUD": 0.66,
    "INR": 0.012,
    "SGD": 0.74,
    "JPY": 0.0067,
    "CHF": 1.12,
    "ZAR": 0.054,
    "BRL": 0.20,
    "PLN": 0.25,
}

SUPPORTED_CURRENCIES = frozenset(_USD_PER_UNIT)

# Multipliers to convert a pay cadence into a yearly figure.
_PERIOD_TO_YEARLY: dict[str, float] = {
    "year": 1.0,
    "yearly": 1.0,
    "annual": 1.0,
    "month": 12.0,
    "monthly": 12.0,
    "week": 52.0,
    "weekly": 52.0,
    "day": 260.0,  # ~working days per year
    "daily": 260.0,
    "hour": 2080.0,  # 40h * 52w
    "hourly": 2080.0,
}


def to_base_currency(amount: float | None, currency: str | None) -> float | None:
    """Convert ``amount`` in ``currency`` to the base currency (USD).

    Returns ``None`` when the amount is missing or the currency is unknown,
    so callers can distinguish "no data" from a real zero.
    """
    if amount is None:
        return None
    if currency is None:
        return None
    rate = _USD_PER_UNIT.get(currency.upper())
    if rate is None:
        return None
    return round(amount * rate, 2)


def normalize_salary(
    salary_min: float | None,
    salary_max: float | None,
    currency: str | None,
    period: str | None = "year",
) -> float | None:
    """Produce a single comparable annual salary in the base currency.

    Uses the midpoint of the provided range (or whichever bound exists),
    scales it to a yearly figure based on ``period``, then converts to USD.
    Returns ``None`` when there is not enough information.
    """
    bounds = [b for b in (salary_min, salary_max) if b is not None and b > 0]
    if not bounds:
        return None
    midpoint = sum(bounds) / len(bounds)

    period_key = (period or "year").strip().lower()
    yearly_multiplier = _PERIOD_TO_YEARLY.get(period_key, 1.0)
    yearly_amount = midpoint * yearly_multiplier

    return to_base_currency(yearly_amount, currency)
