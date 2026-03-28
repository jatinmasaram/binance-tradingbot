""" input validation for trading bot cli parameters"""

from __future__ import annotations

import re
from typing import Optional

from bot.logging_config import get_logger

logger = get_logger("validators")

# ── Constants ─────────────────────────────────────────────────────────────────

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_MARKET", "STOP"}

# Binance symbol pattern: uppercase letters only, 2-20 chars (e.g. BTCUSDT)
SYMBOL_RE = re.compile(r"^[A-Z]{2,20}$")

# Minimum notional / quantity guards (conservative defaults)
MIN_QUANTITY = 0.001
MAX_QUANTITY = 1_000_000.0
MIN_PRICE = 0.0001
MAX_PRICE = 10_000_000.0


# ── Exceptions ────────────────────────────────────────────────────────────────


class ValidationError(ValueError):
    """ raised when user-supplied input fails validation"""


# ── Validators ────────────────────────────────────────────────────────────────


def validate_symbol(symbol: str) -> str:
    
    clean = symbol.strip().upper()
    if not SYMBOL_RE.match(clean):
        raise ValidationError(
            f"Invalid symbol '{symbol}'. "
            "Expected uppercase letters only, 2–20 characters (e.g. BTCUSDT)."
        )
    logger.debug("Symbol validated: %s", clean)
    return clean


def validate_side(side: str) -> str:
    
    clean = side.strip().upper()
    if clean not in VALID_SIDES:
        raise ValidationError(
            f"Invalid side '{side}'. Must be one of: {', '.join(sorted(VALID_SIDES))}."
        )
    logger.debug("Side validated: %s", clean)
    return clean


def validate_order_type(order_type: str) -> str:
    """ ValidationError: If not a supported type.
    """
    clean = order_type.strip().upper()
    if clean not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. "
            f"Must be one of: {', '.join(sorted(VALID_ORDER_TYPES))}."
        )
    logger.debug("Order type validated: %s", clean)
    return clean


def validate_quantity(quantity: float) -> float:
    """ validate order quantity.

    Args:
        quantity: Order quantity as a float.

    Returns:
        validated quantity.

    Raises:
        ValidationError: If quantity is out of acceptable range.
    """
    if quantity <= 0:
        raise ValidationError(f"Quantity must be positive, got {quantity}.")
    if quantity < MIN_QUANTITY:
        raise ValidationError(
            f"Quantity {quantity} is below minimum allowed ({MIN_QUANTITY})."
        )
    if quantity > MAX_QUANTITY:
        raise ValidationError(
            f"Quantity {quantity} exceeds maximum allowed ({MAX_QUANTITY})."
        )
    logger.debug("Quantity validated: %s", quantity)
    return quantity


def validate_price(price: Optional[float], order_type: str) -> Optional[float]:
    """Validate limit price.

    Args:
        price: Limit price (None is acceptable for MARKET orders).
        order_type: The resolved order type string.

    Returns:
        Validated price or None.

    Raises:
        ValidationError: If price is missing for LIMIT orders, or invalid.
    """
    if order_type in ("LIMIT", "STOP"):
        if price is None:
            raise ValidationError(
                f"Price is required for {order_type} orders. "
                "Provide --price <value>."
            )
        if price <= 0:
            raise ValidationError(f"Price must be positive, got {price}.")
        if price < MIN_PRICE:
            raise ValidationError(
                f"Price {price} is below minimum allowed ({MIN_PRICE})."
            )
        if price > MAX_PRICE:
            raise ValidationError(
                f"Price {price} exceeds maximum allowed ({MAX_PRICE})."
            )
        logger.debug("Price validated: %s", price)
    elif price is not None:
        logger.warning(
            "Price %s supplied for %s order — it will be ignored.", price, order_type
        )
    return price


def validate_stop_price(stop_price: Optional[float], order_type: str) -> Optional[float]:
    """Validate stop price for STOP_MARKET / STOP orders."""
    if order_type in ("STOP_MARKET", "STOP"):
        if stop_price is None:
            raise ValidationError(
                f"Stop price is required for {order_type} orders. "
                "Provide --stop-price <value>."
            )
        if stop_price <= 0:
            raise ValidationError(f"Stop price must be positive, got {stop_price}.")
        logger.debug("Stop price validated: %s", stop_price)
    return stop_price


def validate_all(
    symbol: str,
    side: str,
    order_type: str,
    quantity: float,
    price: Optional[float] = None,
    stop_price: Optional[float] = None,
) -> dict:
    """Run all validators and return a clean parameter dict.

    Raises:
        ValidationError: On the first failing validation.
    """
    return {
        "symbol": validate_symbol(symbol),
        "side": validate_side(side),
        "order_type": validate_order_type(order_type),
        "quantity": validate_quantity(quantity),
        "price": validate_price(price, order_type.strip().upper()),
        "stop_price": validate_stop_price(stop_price, order_type.strip().upper()),
    }
