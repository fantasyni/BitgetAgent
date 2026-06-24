"""Unit test for _extract_coins with real Bitget response data."""
import json

# Simulate the actual MCP response structures.
USDT_FUTURES_RAW = json.loads('''{
  "tool": "get_account_assets",
  "ok": true,
  "data": {
    "endpoint": "GET /api/v2/mix/account/accounts",
    "requestTime": "2026-06-13T10:29:27.043Z",
    "data": [{
      "marginCoin": "USDT",
      "locked": "0",
      "available": "10000",
      "usdtEquity": "10000",
      "assetList": [
        {"coin": "BTC", "available": "0.5", "balance": "0.5"},
        {"coin": "ETH", "available": "10", "balance": "10"}
      ]
    }]
  }
}''')

SPOT_EMPTY_RAW = json.loads('''{
  "tool": "get_account_assets",
  "ok": true,
  "data": {
    "endpoint": "GET /api/v2/spot/account/assets",
    "requestTime": "...",
    "data": []
  }
}''')

COIN_FUTURES_RAW = json.loads('''{
  "tool": "get_account_assets",
  "ok": true,
  "data": {
    "endpoint": "GET /api/v2/mix/account/accounts",
    "requestTime": "...",
    "data": [{
      "marginCoin": "BTC",
      "available": "0",
      "usdtEquity": "0"
    }, {
      "marginCoin": "ETH",
      "available": "0",
      "usdtEquity": "0"
    }]
  }
}''')


def test_extract_coins():
    from bitget_agent.services.wallet.service import WalletService

    # 1. USDT-FUTURES: should extract USDT + BTC + ETH from assetList.
    coins = WalletService._extract_coins(USDT_FUTURES_RAW, "futures/USDT-FUTURES")
    assert len(coins) == 3, f"Expected 3 coins, got {len(coins)}: {coins}"
    assert coins[0]["coin"] == "USDT"
    assert coins[0]["available"] == "10000"
    assert coins[1]["coin"] == "BTC"
    assert coins[1]["available"] == "0.5"
    assert coins[2]["coin"] == "ETH"
    assert coins[2]["available"] == "10"
    print("[PASS] USDT-FUTURES: extracted USDT + BTC + ETH from assetList")

    # 2. Spot empty: should return empty list.
    coins = WalletService._extract_coins(SPOT_EMPTY_RAW, "spot")
    assert coins == [], f"Expected empty, got {coins}"
    print("[PASS] Spot empty: returned empty list")

    # 3. COIN-FUTURES: should extract zero-balance entries.
    coins = WalletService._extract_coins(COIN_FUTURES_RAW, "futures/COIN-FUTURES")
    assert len(coins) == 2, f"Expected 2, got {len(coins)}"
    assert coins[0]["coin"] == "BTC"
    assert coins[0]["available"] == "0"
    assert coins[1]["coin"] == "ETH"
    print("[PASS] COIN-FUTURES: extracted BTC + ETH (zero balance)")

    print("\nAll 3 tests passed!")


if __name__ == "__main__":
    test_extract_coins()
