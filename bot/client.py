
# trading_bot/bot/client.py

from __future__ import annotations

import hashlib
import hmac
import json
import time
import urllib.parse
from typing import Any, Dict, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from bot.logging_config import get_logger

logger = get_logger("client")

# ── Defaults ─────────────────────────────────────────────────────────────────

TESTNET_BASE_URL = "https://testnet.binancefuture.com"
DEFAULT_TIMEOUT = 10  # seconds
RECV_WINDOW = 5_000   # milliseconds


# ── Retry strategy ───────────────────────────────────────────────────────────

def _build_session(retries: int = 3, backoff: float = 0.5) -> requests.Session:
    """  return requests with backoff retry strategy """
    session = requests.Session()
    retry_strategy = Retry(
        total=retries,
        backoff_factor=backoff,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST", "DELETE"],
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


# ── Client ────────────────────────────────────────────────────────────────────


class BinanceFuturesClient:
        
    
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = TESTNET_BASE_URL,
        timeout: int = DEFAULT_TIMEOUT,
        recv_window: int = RECV_WINDOW,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("API key and secret must not be empty.")

        self._api_key = api_key
        self._api_secret = api_secret.encode()  # bytes for HMAC
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.recv_window = recv_window
        self._session = _build_session()
        self._session.headers.update(
            {
                "X-MBX-APIKEY": self._api_key,
                "Content-Type": "application/x-www-form-urlencoded",
            }
        )
        self._time_offset_ms: int = 0  # corrected after sync
        self._sync_server_time()
        logger.info("BinanceFuturesClient initialised — base_url=%s", self.base_url)

    # ── Internals ─────────────────────────────────────────────────────────────

    def _sync_server_time(self) -> None:
        """ fetch Binance server time and compute clock offset to fix -1021 errors """
        try:
            local_before = int(time.time() * 1000)
            data = self._request("GET", "/fapi/v1/time", signed=False)
            local_after = int(time.time() * 1000)
            server_time = data["serverTime"]
            # Use midpoint of the round-trip as our local time estimate
            local_mid = (local_before + local_after) // 2
            self._time_offset_ms = server_time - local_mid
            logger.info("Server time synced — offset: %d ms", self._time_offset_ms)
        except Exception as exc:
            logger.warning("Could not sync server time: %s. Using local clock.", exc)

    def _timestamp(self) -> int:
        """ return current UTC timestamp in milliseconds """
        return int(time.time() * 1000) + self._time_offset_ms

    def _sign(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """ append HMAC-SHA256 signature """
        query_string = urllib.parse.urlencode(params)
        signature = hmac.new(
            self._api_secret,
            query_string.encode(),
            hashlib.sha256,
        ).hexdigest()
        params["signature"] = signature
        return params

    def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        signed: bool = False,
    ) -> Dict[str, Any]:
        """ execute an HTTP request and return the parsed json response.

        args:
            method:   HTTP verb ('GET', 'POST', 'DELETE').
            endpoint: API path, e.g. '/fapi/v1/order'.
            params:   Query/body parameters.
            signed:   Whether to append timestamp + signature.

        returns:
            parsed json response as a dict.

        raises:
            BinanceAPIError: For API-level errors (non-2xx or error code).
            requests.RequestException: For network-level failures.
        """
        params = params or {}

        if signed:
            params["timestamp"] = self._timestamp()
            params["recvWindow"] = self.recv_window
            self._sign(params)

        url = f"{self.base_url}{endpoint}"

        # Log the outgoing request (mask secret in logs)
        log_params = {k: v for k, v in params.items() if k != "signature"}
        logger.debug("→ %s %s | params=%s", method, url, json.dumps(log_params))

        try:
            if method == "GET":
                response = self._session.get(url, params=params, timeout=self.timeout)
            elif method == "POST":
                response = self._session.post(url, data=params, timeout=self.timeout)
            elif method == "DELETE":
                response = self._session.delete(url, params=params, timeout=self.timeout)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")
        except requests.exceptions.ConnectionError as exc:
            logger.error("Network connection error: %s", exc)
            raise
        except requests.exceptions.Timeout as exc:
            logger.error("Request timed out after %ss: %s", self.timeout, exc)
            raise
        except requests.exceptions.RequestException as exc:
            logger.error("Unexpected request error: %s", exc)
            raise

        logger.debug(
            "← %s %s | status=%s | body=%s",
            method,
            url,
            response.status_code,
            response.text[:500],  # truncate huge responses
        )

        # Parse JSON
        try:
            data = response.json()
        except ValueError:
            logger.error("Non-JSON response (status %s): %s", response.status_code, response.text)
            response.raise_for_status()
            raise

        # Binance API errors come back as 200 with a {"code": -XXXX, "msg": ...}
        if isinstance(data, dict) and "code" in data and data["code"] != 200:
            raise BinanceAPIError(code=data["code"], msg=data.get("msg", "Unknown error"))

        if not response.ok:
            response.raise_for_status()

        return data

    # ── Public API methods ────────────────────────────────────────────────────

    def get_server_time(self) -> Dict[str, Any]:
        """ fetch server time (for testing sync)"""
        return self._request("GET", "/fapi/v1/time")

    def get_exchange_info(self) -> Dict[str, Any]:
        """ fetch exchange info (trading rules, precision, etc.)"""
        return self._request("GET", "/fapi/v1/exchangeInfo")

    def get_account_info(self) -> Dict[str, Any]:
        """  fetch account info (balances, positions, etc.) requires signed request"""
        return self._request("GET", "/fapi/v2/account", signed=True)

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:

        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
        }

        if order_type == "LIMIT":
            params["price"] = price
            params["timeInForce"] = time_in_force

        if order_type in ("STOP_MARKET", "STOP"):
            params["stopPrice"] = stop_price

        if order_type == "STOP" and price is not None:
            params["price"] = price

        logger.info(
            "Placing %s %s order | symbol=%s qty=%s price=%s stopPrice=%s",
            side,
            order_type,
            symbol,
            quantity,
            price,
            stop_price,
        )

        return self._request("POST", "/fapi/v1/order", params=params, signed=True)

    def cancel_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """ cancel order by id """
        logger.info("Cancelling order %s for %s", order_id, symbol)
        return self._request(
            "DELETE",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )

    def get_open_orders(self, symbol: Optional[str] = None) -> Dict[str, Any]:
        """ fetch open orders by symbols or all open orders if symbol is None """
        params = {}
        if symbol:
            params["symbol"] = symbol
        return self._request("GET", "/fapi/v1/openOrders", params=params, signed=True)

    def get_order_status(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """ fetch current status of an order by id """
        return self._request(
            "GET",
            "/fapi/v1/order",
            params={"symbol": symbol, "orderId": order_id},
            signed=True,
        )


# ── Custom exception ──────────────────────────────────────────────────────────


class BinanceAPIError(Exception):
    """when  binance returns structured error response (code + message)"""

    def __init__(self, code: int, msg: str) -> None:
        self.code = code
        self.msg = msg
        super().__init__(f"Binance API error {code}: {msg}")