"""Order placement and response formatting layer.

Separates business logic from CLI concerns and from raw HTTP calls.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from bot.client import BinanceFuturesClient, BinanceAPIError
from bot.validators import validate_all, ValidationError
from bot.logging_config import get_logger

logger = get_logger("orders")


# ── Result dataclass ──────────────────────────────────────────────────────────


@dataclass
class OrderResult:
    """Structured representation of a placed order outcome."""

    success: bool
    order_id: Optional[int] = None
    client_order_id: Optional[str] = None
    symbol: Optional[str] = None
    side: Optional[str] = None
    order_type: Optional[str] = None
    status: Optional[str] = None
    quantity: Optional[float] = None
    executed_qty: Optional[float] = None
    avg_price: Optional[float] = None
    price: Optional[float] = None
    error_code: Optional[int] = None
    error_message: Optional[str] = None
    raw_response: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_response(cls, response: Dict[str, Any]) -> "OrderResult":
        """Build an OrderResult from a successful Binance API response."""
        return cls(
            success=True,
            order_id=response.get("orderId"),
            client_order_id=response.get("clientOrderId"),
            symbol=response.get("symbol"),
            side=response.get("side"),
            order_type=response.get("type"),
            status=response.get("status"),
            quantity=_safe_float(response.get("origQty")),
            executed_qty=_safe_float(response.get("executedQty")),
            avg_price=_safe_float(response.get("avgPrice")),
            price=_safe_float(response.get("price")),
            raw_response=response,
        )

    @classmethod
    def from_error(cls, code: Optional[int], message: str) -> "OrderResult":
        """Build a failed OrderResult from an error."""
        return cls(
            success=False,
            error_code=code,
            error_message=message,
        )

    def summary(self) -> str:
        """Return a human-readable summary string."""
        if not self.success:
            return (
                f"❌ Order FAILED\n"
                f"   Error code : {self.error_code}\n"
                f"   Message    : {self.error_message}"
            )
        lines = [
            "Order placed successfully",
            f"   Order ID      : {self.order_id}",
            f"   Client OID    : {self.client_order_id}",
            f"   Symbol        : {self.symbol}",
            f"   Side          : {self.side}",
            f"   Type          : {self.order_type}",
            f"   Status        : {self.status}",
            f"   Orig Qty      : {self.quantity}",
            f"   Executed Qty  : {self.executed_qty}",
        ]
        if self.avg_price:
            lines.append(f"   Avg Price     : {self.avg_price}")
        if self.price and self.order_type == "LIMIT":
            lines.append(f"   Limit Price   : {self.price}")
        return "\n".join(lines)


# order service


class OrderService:
    
    def __init__(self, client: BinanceFuturesClient) -> None:
        self._client = client

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> OrderResult:
        
        #  validate 
        try:
            params = validate_all(
                symbol=symbol,
                side=side,
                order_type=order_type,
                quantity=quantity,
                price=price,
                stop_price=stop_price,
            )
        except ValidationError as exc:
            logger.warning("Validation failed: %s", exc)
            return OrderResult.from_error(code=None, message=str(exc))

        # log request summary 
        logger.info(
            "Order request | symbol=%s side=%s type=%s qty=%s price=%s stopPrice=%s",
            params["symbol"],
            params["side"],
            params["order_type"],
            params["quantity"],
            params["price"],
            params["stop_price"],
        )

        # place order 
        try:
            response = self._client.place_order(
                symbol=params["symbol"],
                side=params["side"],
                order_type=params["order_type"],
                quantity=params["quantity"],
                price=params["price"],
                stop_price=params["stop_price"],
                time_in_force=time_in_force,
            )
        except BinanceAPIError as exc:
            logger.error("API error placing order: code=%s msg=%s", exc.code, exc.msg)
            return OrderResult.from_error(code=exc.code, message=exc.msg)
        except Exception as exc:  # network errors, timeouts, etc.
            logger.error("Unexpected error placing order: %s", exc, exc_info=True)
            return OrderResult.from_error(code=None, message=str(exc))

        # ── Parse response ────────────────────────────────────────────────────
        result = OrderResult.from_response(response)
        logger.info(
            "Order response | orderId=%s status=%s executedQty=%s avgPrice=%s",
            result.order_id,
            result.status,
            result.executed_qty,
            result.avg_price,
        )
        logger.debug("Full response: %s", json.dumps(response, indent=2))
        return result


# ── Helpers ───────────────────────────────────────────────────────────────────


def _safe_float(value: Any) -> Optional[float]:
    """ convert a string or number to float returning None on failure"""
    if value is None:
        return None
    try:
        f = float(value)
        return f if f != 0.0 else None
    except (TypeError, ValueError):
        return None
