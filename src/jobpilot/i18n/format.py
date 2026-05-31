"""Locale-aware number, currency, and date formatting (Requirement 10.2/10.3).

Pure stdlib formatting that respects per-locale grouping/decimal separators and
date ordering. This avoids depending on the host's locale configuration (which
is unreliable in containers) while staying deterministic and testable.
"""

from __future__ import annotations

from datetime import datetime

# (thousands_separator, decimal_separator) per locale.
_SEPARATORS: dict[str, tuple[str, str]] = {
    "en": (",", "."),
    "es": (".", ","),
    "de": (".", ","),
    "fr": ("\u202f", ","),  # narrow no-break space
}

_CURRENCY_SYMBOL: dict[str, str] = {
    "USD": "$",
    "GBP": "£",
    "EUR": "€",
    "JPY": "¥",
    "INR": "₹",
    "CAD": "C$",
    "AUD": "A$",
    "SGD": "S$",
    "BRL": "R$",
    "ZAR": "R",
    "PLN": "zł",
    "CHF": "CHF",
}

# Locales that place the currency symbol after the amount.
_SYMBOL_SUFFIX_LOCALES = frozenset({"de", "fr", "es"})

# Date ordering per locale.
_DATE_ORDER: dict[str, str] = {
    "en": "%Y-%m-%d",
    "es": "%d/%m/%Y",
    "de": "%d.%m.%Y",
    "fr": "%d/%m/%Y",
}


def _grouping(locale: str) -> tuple[str, str]:
    return _SEPARATORS.get(locale, _SEPARATORS["en"])


def format_number(value: float, locale: str = "en", decimals: int = 0) -> str:
    thousands, decimal = _grouping(locale)
    negative = value < 0
    rounded = abs(round(value, decimals))
    int_part = int(rounded)
    int_str = f"{int_part:,}".replace(",", thousands)
    if decimals > 0:
        frac = f"{rounded - int_part:.{decimals}f}"[2:]
        result = f"{int_str}{decimal}{frac}"
    else:
        result = int_str
    return f"-{result}" if negative else result


def format_currency(
    amount: float, currency: str = "USD", locale: str = "en", decimals: int = 0
) -> str:
    symbol = _CURRENCY_SYMBOL.get(currency.upper(), currency.upper() + " ")
    number = format_number(amount, locale, decimals)
    if locale in _SYMBOL_SUFFIX_LOCALES:
        return f"{number}\u00a0{symbol}".strip()
    return f"{symbol}{number}"


def format_date(value: datetime, locale: str = "en") -> str:
    return value.strftime(_DATE_ORDER.get(locale, _DATE_ORDER["en"]))
