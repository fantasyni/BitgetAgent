"""Wallet API endpoints — account assets, balance queries.

All endpoints delegate to bitget-core's TypeScript MCP tools via
:class:`~bitget_agent.services.wallet.service.WalletService`.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from bitget_agent.services.wallet.service import WalletService

router = APIRouter(prefix="/wallet", tags=["wallet"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_wallet_service() -> WalletService:
    """Resolve WalletService via the global MCP manager singleton."""
    from bitget_agent.mcp.manager import get_mcp_manager

    mcp = get_mcp_manager()
    # Check if the bitget server is connected; if not, the bridge may
    # not have started yet (or credentials are missing).
    if "bitget" not in mcp.connected_servers:
        raise HTTPException(
            status_code=503,
            detail=(
                "Bitget MCP bridge not connected. "
                "Ensure BITGET_API_KEY / BITGET_SECRET_KEY are configured "
                "and the backend has finished starting up."
            ),
        )
    return WalletService(mcp)


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/assets")
async def get_account_assets(
    account_type: str = Query(
        default="all",
        enum=["spot", "futures", "all"],
        description="Target account type (funding not available in demo)",
    ),
    coin: str | None = Query(default=None, description="Optional coin filter"),
    product_type: str | None = Query(
        default=None,
        description="Product type (required when account_type=futures)",
    ),
) -> dict[str, Any]:
    """Get spot / futures / funding / all account balances.

    Delegates to bitget-core ``get_account_assets`` MCP tool.
    """
    wallet = _get_wallet_service()
    try:
        # /api/v2/mix/account/accounts requires productType — default it.
        pt = product_type
        if account_type == "futures" and not pt:
            pt = "USDT-FUTURES"
        raw = await wallet.get_account_assets(
            account_type=account_type,
            coin=coin,
            product_type=pt,
        )
        # Normalise into the same flat coin list used by /balance.
        coins = WalletService._extract_coins(
            raw,
            account_group=pt or account_type,
        )
        return {"ok": True, "coins": coins, "count": len(coins)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Bitget MCP tool call failed: {e}",
        ) from e


@router.get("/balance")
async def get_balance_summary() -> dict[str, Any]:
    """Get aggregated balance summary across all account types.

    Calls ``get_account_assets(account_type="all")`` and returns a
    flat coin list with total USDT value.
    """
    wallet = _get_wallet_service()
    try:
        result = await wallet.get_balance_summary()
        return {"ok": True, **result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Bitget MCP tool call failed: {e}",
        ) from e
