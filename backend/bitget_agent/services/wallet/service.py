"""WalletService — thin wrapper around bitget-core MCP tools.

All wallet operations delegate to bitget-core's TypeScript tools via
the MCP bridge (bitget-mcp-server subprocess). No Bitget API logic
lives in Python — the TypeScript layer handles signing, routing, and
error normalisation.
"""

from __future__ import annotations

import json
from typing import Any, TYPE_CHECKING

import structlog

if TYPE_CHECKING:
    from bitget_agent.mcp.manager import MCPClientManager

logger = structlog.get_logger(__name__)

# MCP server name — must match the name used when registering the
# bitget-mcp-server subprocess in ServiceManager._start_mcp_bridge().
BITGET_MCP_SERVER = "bitget"


class WalletService:
    """Wallet operations backed by bitget-core MCP tools.

    Delegates to the ``get_account_assets`` tool from bitget-core's
    ``account.ts``.  Because the MCP bridge is a subprocess, the first
    call may incur a small cold-start latency (~200-500ms) while the
    Node.js runtime initialises.

    Usage::

        from bitget_agent.services.wallet import WalletService
        wallet = WalletService(mcp_manager)
        assets = await wallet.get_account_assets(account_type="all")
    """

    def __init__(self, mcp_manager: MCPClientManager) -> None:
        self._mcp = mcp_manager

    # ------------------------------------------------------------------
    # get_account_assets
    # ------------------------------------------------------------------

    async def get_account_assets(
        self,
        account_type: str = "all",
        coin: str | None = None,
        product_type: str | None = None,
    ) -> dict[str, Any]:
        """Query account asset balances.

        Mirrors bitget-core ``account.ts:get_account_assets`` exactly.

        Args:
            account_type: One of ``"spot"``, ``"futures"``, or ``"all"``.
            coin: Optional coin filter (e.g. ``"BTC"``).
            product_type: Required when *account_type* is ``"futures"``.
                One of the Bitget product-type enum values (e.g.
                ``"USDT-FUTURES"``, ``"COIN-FUTURES"``).

        Returns:
            dict with keys ``endpoint``, ``requestTime``, ``data``
            (the normalised bitget-core response envelope).
        """
        args: dict[str, Any] = {"accountType": account_type}
        if coin:
            args["coin"] = coin
        if product_type:
            args["productType"] = product_type

        logger.info(
            "wallet_get_account_assets",
            account_type=account_type,
            coin=coin,
            product_type=product_type,
        )

        try:
            result = await self._mcp.call_tool(
                BITGET_MCP_SERVER,
                "get_account_assets",
                args,
            )
        except Exception as exc:
            msg = str(exc)
            parsed_err: dict[str, Any] | None = None

            if msg.startswith("Tool error: "):
                payload = msg[len("Tool error: "):]
                try:
                    parsed_err = json.loads(payload)
                except json.JSONDecodeError:
                    pass

            # Bitget demo/sandbox does not expose funding-assets or
            # all-account-balance.  Treat 404 as "empty, not an error".
            if parsed_err:
                err = parsed_err.get("error", {})
                err_code = err.get("code", "") if isinstance(err, dict) else ""
                err_msg = err.get("message", "") if isinstance(err, dict) else ""

                # Bitget demo/sandbox does not support funding or all-account-balance.
                # Treat any API error on these as "unavailable, not an error".
                if account_type in ("funding", "all"):
                    logger.info(
                        "wallet_endpoint_unavailable",
                        account_type=account_type,
                        code=err_code,
                    )
                    return {
                        "endpoint": (
                            err.get("endpoint", "")
                            if isinstance(err, dict)
                            else ""
                        ),
                        "requestTime": parsed_err.get("timestamp", ""),
                        "data": [],
                        "unavailable": True,
                    }

                # For spot/futures, 404 means the endpoint itself is missing.
                if err_code == "404" or "404" in err_msg:
                    logger.info(
                        "wallet_endpoint_unavailable",
                        account_type=account_type,
                        endpoint=err.get("endpoint", "") if isinstance(err, dict) else "",
                    )
                    return {
                        "endpoint": (
                            err.get("endpoint", "")
                            if isinstance(err, dict)
                            else ""
                        ),
                        "requestTime": parsed_err.get("timestamp", ""),
                        "data": [],
                        "unavailable": True,
                    }

                # All other errors — surface.
                if isinstance(err, dict):
                    raise ValueError(
                        f"Bitget API error: {err_msg or err}"
                    ) from exc

            raise ValueError(f"MCP tool call failed: {msg}") from exc

        # MCP returns the JSON text string from bitget-core's successResult.
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except json.JSONDecodeError:
                pass  # not JSON, return as-is

        # If the MCP tool returned an error envelope, surface it.
        if isinstance(result, dict) and result.get("ok") is False:
            err = result.get("error", {})
            err_msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
            raise ValueError(f"Bitget API error: {err_msg}")

        return result

    # ------------------------------------------------------------------
    # Convenience: aggregated balance summary
    # ------------------------------------------------------------------

    async def get_balance_summary(self) -> dict[str, Any]:
        """Return an aggregated balance view across spot and futures.

        Queries spot, USDT-M futures individually and merges the results.

        Returns:
            dict with ``coins`` (list of {coin, available, frozen, usdtValue,
            account_group}) and ``total_usdt_value``.
        """
        results: list[dict[str, Any]] = []
        errors: list[str] = []

        async def _fetch_one(account_type: str, product_type: str | None = None) -> None:
            try:
                kwargs: dict[str, Any] = {"account_type": account_type}
                if account_type == "futures":
                    kwargs["product_type"] = product_type or "USDT-FUTURES"
                elif product_type:
                    kwargs["product_type"] = product_type
                raw = await self.get_account_assets(**kwargs)
                coins = self._extract_coins(raw, account_group=(
                    f"futures/{product_type}" if product_type else account_type
                ))
                results.extend(coins)
            except ValueError as e:
                errors.append(f"{account_type}: {e}")
                logger.warning(
                    "wallet_balance_fetch_failed",
                    account_type=account_type,
                    error=str(e),
                )

        # Fetch sequentially — the MCP stdio bridge doesn't safely
        # multiplex concurrent requests on a single pipe.
        for acct in ("spot", "futures"):
            await _fetch_one(acct)

        # Deduplicate + filter zero-balance entries.
        seen: dict[tuple[str, str], dict[str, Any]] = {}
        sections: dict[str, int] = {}
        for c in results:
            avail = float(c.get("available", "0") or "0")
            frozen = float(c.get("frozen", "0") or "0")
            usdt = float(c.get("usdt_value", "0") or "0")
            if avail == 0 and frozen == 0 and usdt == 0:
                continue
            key = (c["coin"], c["account_group"])
            if key not in seen or usdt > float(seen[key].get("usdt_value", "0") or "0"):
                seen[key] = c
            grp = c.get("account_group", "other")
            sections[grp] = sections.get(grp, 0) + 1
        deduped = list(seen.values())

        total_usdt = sum(
            float(c.get("usdt_value", 0) or 0) for c in deduped
        )

        return {
            "coins": deduped,
            "total_usdt_value": str(total_usdt),
            "count": len(deduped),
            "sections": sections,
            "errors": errors or None,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_coins(raw: dict[str, Any], account_group: str) -> list[dict[str, Any]]:
        """Extract coin entries from a single-account-type MCP response."""

        def _normalise(entry: dict[str, Any], group: str) -> dict[str, Any]:
            coin = entry.get("coin") or entry.get("marginCoin") or ""
            available = entry.get("available") or "0"
            frozen = entry.get("frozen") or entry.get("locked") or entry.get("hold") or "0"
            usdt = (
                entry.get("usdtValue")
                or entry.get("usdtEquity")
                or entry.get("accountEquity")
                or "0"
            )
            if entry.get("balance") is not None and float(entry.get("balance") or "0") > 0:
                available = entry["balance"]
            return {
                "coin": str(coin),
                "available": str(available),
                "frozen": str(frozen),
                "usdt_value": str(usdt),
                "account_group": group,
            }

        # Unwrap MCP → Bitget envelope → actual data list.
        data: Any = raw
        while isinstance(data, dict) and "data" in data and data["data"] is not None:
            data = data["data"]

        entries: list[dict[str, Any]] = []
        if isinstance(data, list):
            entries = [e for e in data if isinstance(e, dict)]
        elif isinstance(data, dict):
            for v in data.values():
                if isinstance(v, list):
                    entries.extend(e for e in v if isinstance(e, dict))

        coins: list[dict[str, Any]] = []
        for entry in entries:
            if entry.get("coin") or entry.get("marginCoin"):
                coins.append(_normalise(entry, account_group))
            asset_list = entry.get("assetList")
            if isinstance(asset_list, list):
                for a in asset_list:
                    if isinstance(a, dict) and a.get("coin"):
                        coins.append(_normalise(a, account_group))

        return coins
