"""Decimal money foundation for SmartShop POS (BDT, 2 decimal places).

Money columns in the existing SQLite schema are REAL and are deliberately
*not* destructively migrated in Step 3 (that would need a backup, a table
rebuild and owner approval; a future step may move to integer paisa or TEXT
decimals). Until then, all money arithmetic should go through these helpers
at the boundary: convert with :func:`to_decimal`, compute exactly, quantize
with :func:`quantize_bdt`, and only convert back with ``float(...)`` when
persisting to a REAL column or returning a legacy float API.
"""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

BDT_QUANTUM = Decimal("0.01")
ZERO = Decimal("0.00")

__all__ = [
    "BDT_QUANTUM",
    "ZERO",
    "to_decimal",
    "quantize_bdt",
    "quantize_money",
    "sum_money",
    "add_money",
    "format_money",
    "parse_money",
    "to_db_money",
]

_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def to_decimal(value, default=None):
    """Convert ``value`` to an exact :class:`Decimal`.

    Floats go through ``str()`` so ``0.1`` becomes ``Decimal('0.1')`` and
    not its binary expansion. ``None``/empty string become ``default``
    (``Decimal('0')`` unless overridden). Currency symbols (৳/Tk/BDT),
    thousands separators and Bengali digits in strings are accepted.
    Raises ``ValueError`` for unparseable or non-finite values unless a
    non-None ``default`` handling is wanted by the caller via try/except.
    """
    if value is None:
        return Decimal("0") if default is None else default
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, bool):  # bool is an int subclass; treat as invalid money
        raise ValueError(f"Invalid money value: {value!r}")
    elif isinstance(value, int):
        result = Decimal(value)
    elif isinstance(value, float):
        result = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip().translate(_BN_DIGITS)
        if not text:
            return Decimal("0") if default is None else default
        negative = text.startswith("(") and text.endswith(")")
        if negative:
            text = text[1:-1].strip()
        for token in ("৳", "Tk", "TK", "tk", "BDT", "bdt", ",", " "):
            text = text.replace(token, "")
        try:
            result = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid money value: {value!r}") from exc
        if negative:
            result = -abs(result)
    else:
        # Last resort for other numeric types (e.g. Fraction-like via str).
        try:
            result = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"Invalid money value: {value!r}") from exc
    if not result.is_finite():
        raise ValueError(f"Invalid money value: {value!r}")
    return result


def quantize_bdt(value):
    """Round to BDT paisa precision (2dp, ROUND_HALF_UP)."""
    return to_decimal(value).quantize(BDT_QUANTUM, rounding=ROUND_HALF_UP)


# Alias with the generic name callers may expect.
quantize_money = quantize_bdt


def sum_money(values):
    """Exact quantized sum, e.g. ``sum_money([0.1, 0.2]) == Decimal('0.30')``."""
    total = Decimal("0")
    for value in values or []:
        total += to_decimal(value)
    return quantize_bdt(total)


def add_money(*values):
    """Exact quantized sum of the given amounts."""
    return sum_money(values)


def parse_money(value):
    """Parse a currency string/number to a quantized Decimal."""
    return quantize_bdt(to_decimal(value))


def format_money(amount, symbol="৳"):
    """Format as ``'৳ 1,234.50'`` (same shape as legacy format_currency)."""
    return f"{symbol} {quantize_bdt(amount):,.2f}"


def to_db_money(value):
    """Value safe to persist in a legacy REAL column: float of quantized BDT."""
    return float(quantize_bdt(value))
