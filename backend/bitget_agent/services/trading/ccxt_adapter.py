"""CCXT Bitget adapter — market data + order execution.

Provides a unified interface for:
- Fetching OHLCV candles
- Querying order book / ticker
- Placing and cancelling orders
- Querying account balance and positions
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import structlog

from bitget_agent.config.settings import get_settings
from bitget_agent.services.trading.types import MarketDataRequest, OHLCVBar, OrderType, PositionSide

logger = structlog.get_logger(__name__)


class CCXTAdapter:
    """Unified adapter for CCXT Bitget exchange operations."""

    def __init__(
        self,
        exchange_id: str = "bitget",
        api_key: str = "",
        api_secret: str = "",
        password: str = "",
        sandbox: bool = True,
    ) -> None:
        self.exchange_id = exchange_id
        self.api_key = api_key
        self.api_secret = api_secret
        self.password = password
        self.sandbox = sandbox
        self._exchange: Any = None

    @classmethod
    def from_settings(cls) -> CCXTAdapter:
        """Create from application settings."""
        settings = get_settings()
        trading = settings.trading
        return cls(
            exchange_id=trading.default_exchange,
            api_key=trading.bitget_api_key,
            api_secret=trading.bitget_api_secret,
            password=trading.bitget_password,
            sandbox=trading.sandbox_mode,
        )

    def _get_exchange(self) -> Any:
        """Lazy-load the ccxt exchange instance."""
        if self._exchange is not None:
            return self._exchange

        import ccxt
        import requests

        config: dict[str, Any] = {
            "apiKey": self.api_key,
            "secret": self.api_secret,
            "hostname": "bitget.com",
            "options": {
                "defaultType": "spot",
            },
        }
        if self.password:
            config["password"] = self.password

        if self.sandbox:
            config["options"]["sandbox"] = True

        exchange_class = getattr(ccxt, self.exchange_id)
        self._exchange = exchange_class(config)

        # Fix: ccxt's default Session can have SSL issues on some platforms.
        # A fresh requests Session resolves this.
        self._exchange.session = requests.Session()
        self._exchange.session.verify = True

        logger.info(
            "CCXT exchange initialized",
            exchange=self.exchange_id,
            sandbox=self.sandbox,
        )
        return self._exchange

    # ── Market Data ──────────────────────────────────────────────────────────

    async def fetch_ohlcv(
        self,
        symbol: str = "BTC/USDT",
        timeframe: str = "1h",
        since_days: int = 30,
        limit: int = 500,
    ) -> list[OHLCVBar]:
        """Fetch OHLCV candles from Bitget via CCXT."""
        exchange = self._get_exchange()

        since_ms = exchange.parse8601(
            datetime.now(timezone.utc).replace(
                hour=0, minute=0, second=0, microsecond=0
            ).isoformat()
        ) - since_days * 86400000

        all_candles: list[list[float]] = []
        current_since = since_ms

        while True:
            candles = exchange.fetch_ohlcv(
                symbol, timeframe, since=current_since, limit=limit
            )
            if not candles:
                break
            all_candles.extend(candles)
            if len(candles) < limit:
                break
            current_since = candles[-1][0] + 1

        bars: list[OHLCVBar] = []
        for c in all_candles:
            bars.append(OHLCVBar(
                timestamp=int(c[0]),
                open=float(c[1]),
                high=float(c[2]),
                low=float(c[3]),
                close=float(c[4]),
                volume=float(c[5]),
            ))

        logger.info("OHLCV fetched", symbol=symbol, timeframe=timeframe, count=len(bars))
        return bars

    async def fetch_ticker(self, symbol: str = "BTC/USDT") -> dict[str, Any]:
        """Fetch current ticker for a symbol."""
        exchange = self._get_exchange()
        ticker = exchange.fetch_ticker(symbol)
        return {
            "symbol": ticker.get("symbol", symbol),
            "last": ticker.get("last"),
            "bid": ticker.get("bid"),
            "ask": ticker.get("ask"),
            "high_24h": ticker.get("high"),
            "low_24h": ticker.get("low"),
            "volume_24h": ticker.get("baseVolume"),
            "change_pct_24h": ticker.get("percentage"),
            "timestamp": ticker.get("timestamp"),
        }

    async def fetch_order_book(
        self, symbol: str = "BTC/USDT", limit: int = 20
    ) -> dict[str, Any]:
        """Fetch current order book."""
        exchange = self._get_exchange()
        ob = exchange.fetch_order_book(symbol, limit)
        return {
            "symbol": symbol,
            "bids": ob.get("bids", [])[:limit],
            "asks": ob.get("asks", [])[:limit],
            "timestamp": ob.get("timestamp"),
        }

    # ── Account ──────────────────────────────────────────────────────────────

    async def fetch_balance(self) -> dict[str, Any]:
        """Fetch account balance."""
        exchange = self._get_exchange()
        balance = exchange.fetch_balance()
        total = balance.get("total", {})
        free = balance.get("free", {})
        used = balance.get("used", {})
        return {
            "total": {k: float(v) for k, v in total.items() if float(v) > 0},
            "free": {k: float(v) for k, v in free.items() if float(v) > 0},
            "used": {k: float(v) for k, v in used.items() if float(v) > 0},
            "timestamp": balance.get("timestamp"),
        }

    async def fetch_positions(self, symbols: list[str] | None = None) -> list[dict[str, Any]]:
        """Fetch open positions."""
        exchange = self._get_exchange()
        positions = exchange.fetch_positions(symbols)
        result: list[dict[str, Any]] = []
        for p in positions:
            if float(p.get("contracts", 0)) != 0:
                result.append({
                    "symbol": p.get("symbol"),
                    "side": p.get("side"),
                    "contracts": p.get("contracts"),
                    "entry_price": p.get("entryPrice"),
                    "mark_price": p.get("markPrice"),
                    "unrealized_pnl": p.get("unrealizedPnl"),
                    "percentage": p.get("percentage"),
                })
        return result

    async def fetch_open_orders(self, symbol: str | None = None) -> list[dict[str, Any]]:
        """Fetch open orders."""
        exchange = self._get_exchange()
        orders = exchange.fetch_open_orders(symbol)
        result: list[dict[str, Any]] = []
        for o in orders:
            result.append({
                "id": o.get("id"),
                "symbol": o.get("symbol"),
                "side": o.get("side"),
                "type": o.get("type"),
                "price": o.get("price"),
                "amount": o.get("amount"),
                "filled": o.get("filled"),
                "remaining": o.get("remaining"),
                "status": o.get("status"),
                "timestamp": o.get("timestamp"),
            })
        return result

    # ── Orders ───────────────────────────────────────────────────────────────

    async def place_order(
        self,
        symbol: str,
        side: str,  # "buy" or "sell"
        order_type: str,  # "market", "limit", "stop"
        amount: float,
        price: float | None = None,
        stop_price: float | None = None,
    ) -> dict[str, Any]:
        """Place an order on Bitget."""
        exchange = self._get_exchange()

        params: dict[str, Any] = {}
        if stop_price is not None:
            params["stopPrice"] = stop_price

        order = exchange.create_order(
            symbol=symbol,
            type=order_type,
            side=side,
            amount=amount,
            price=price,
            params=params,
        )

        logger.info(
            "Order placed",
            symbol=symbol,
            side=side,
            type=order_type,
            amount=amount,
            price=price,
            order_id=order.get("id"),
        )

        return {
            "id": order.get("id"),
            "symbol": order.get("symbol"),
            "side": order.get("side"),
            "type": order.get("type"),
            "price": order.get("price"),
            "amount": order.get("amount"),
            "filled": order.get("filled"),
            "remaining": order.get("remaining"),
            "status": order.get("status"),
            "timestamp": order.get("timestamp"),
        }

    async def cancel_order(self, order_id: str, symbol: str = "") -> dict[str, Any]:
        """Cancel an existing order."""
        exchange = self._get_exchange()
        result = exchange.cancel_order(order_id, symbol)
        logger.info("Order cancelled", order_id=order_id)
        return {"id": order_id, "status": "cancelled", **result}

    async def cancel_all_orders(self, symbol: str = "") -> list[dict[str, Any]]:
        """Cancel all open orders."""
        exchange = self._get_exchange()
        orders = exchange.fetch_open_orders(symbol)
        results: list[dict[str, Any]] = []
        for o in orders:
            result = exchange.cancel_order(o["id"], symbol)
            results.append({"id": o["id"], "status": "cancelled", **result})
        logger.info("All orders cancelled", count=len(results))
        return results
