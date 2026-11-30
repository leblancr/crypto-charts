from fastapi import HTTPException

from backend.routers.coins import cached_get

PERIODS = ("24h", "7d", "14d", "30d")

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "top_movers",
            "description": (
                "Best and worst performing coins among the top 50 by market "
                "cap over a time period."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "period": {
                        "type": "string",
                        "enum": list(PERIODS),
                        "description": "Time period",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "How many gainers and losers to return (1-10)",
                    },
                },
                "required": ["period"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "coin_snapshot",
            "description": (
                "Current price, market cap rank, 24h high/low and percent "
                "changes for one coin."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "coin_id": {
                        "type": "string",
                        "description": "CoinGecko id, e.g. bitcoin, ethereum, solana",
                    }
                },
                "required": ["coin_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "price_history_summary",
            "description": (
                "Start price, end price, high, low and percent change for a "
                "coin over the last N days."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "coin_id": {
                        "type": "string",
                        "description": "CoinGecko id, e.g. bitcoin",
                    },
                    "days": {
                        "type": "integer",
                        "description": "Number of days (1-365)",
                    },
                },
                "required": ["coin_id"],
            },
        },
    },
]


def _round(value, digits=2):
    return round(value, digits) if isinstance(value, (int, float)) else None


async def top_movers(period="7d", limit=5):
    if period not in PERIODS:
        return {"error": f"period must be one of {', '.join(PERIODS)}"}

    limit = max(1, min(int(limit), 10))
    params = {
        "vs_currency": "usd",
        "order": "market_cap_desc",
        "per_page": 50,
        "page": 1,
        "sparkline": "false",
        "price_change_percentage": ",".join(PERIODS),
    }
    data = await cached_get("/coins/markets", params, ttl=300)
    key = f"price_change_percentage_{period}_in_currency"

    rows = [
        {
            "id": c["id"],
            "symbol": c["symbol"],
            "name": c["name"],
            "change_pct": round(c[key], 2),
        }
        for c in data
        if c.get(key) is not None
    ]
    rows.sort(key=lambda r: r["change_pct"], reverse=True)

    return {
        "period": period,
        "gainers": rows[:limit],
        "losers": rows[-limit:][::-1],
    }


async def coin_snapshot(coin_id):
    params = {
        "vs_currency": "usd",
        "ids": coin_id.lower(),
        "price_change_percentage": ",".join(PERIODS),
    }
    data = await cached_get("/coins/markets", params, ttl=60)

    if not data:
        return {
            "error": f"No coin found with id '{coin_id}'. "
            "Use a CoinGecko id such as bitcoin."
        }

    c = data[0]
    return {
        "id": c["id"],
        "name": c["name"],
        "price_usd": c.get("current_price"),
        "market_cap_rank": c.get("market_cap_rank"),
        "high_24h": c.get("high_24h"),
        "low_24h": c.get("low_24h"),
        "change_24h_pct": _round(c.get("price_change_percentage_24h_in_currency")),
        "change_7d_pct": _round(c.get("price_change_percentage_7d_in_currency")),
        "change_14d_pct": _round(c.get("price_change_percentage_14d_in_currency")),
        "change_30d_pct": _round(c.get("price_change_percentage_30d_in_currency")),
    }


async def price_history_summary(coin_id, days=30):
    days = max(1, min(int(days), 365))
    data = await cached_get(
        f"/coins/{coin_id.lower()}/market_chart",
        {"vs_currency": "usd", "days": str(days)},
        ttl=300,
    )
    prices = [p for _, p in data.get("prices", [])]

    if len(prices) < 2 or prices[0] == 0:
        return {"error": f"Not enough price data for '{coin_id}'"}

    start, end = prices[0], prices[-1]
    return {
        "id": coin_id.lower(),
        "days": days,
        "start_price": round(start, 2),
        "end_price": round(end, 2),
        "change_pct": round((end - start) / start * 100, 2),
        "high": round(max(prices), 2),
        "low": round(min(prices), 2),
    }


async def run_tool(name: str, arguments: dict):
    try:
        if name == "top_movers":
            return await top_movers(
                arguments.get("period", "7d"), arguments.get("limit", 5)
            )
        if name == "coin_snapshot":
            return await coin_snapshot(str(arguments["coin_id"]))
        if name == "price_history_summary":
            return await price_history_summary(
                str(arguments["coin_id"]), arguments.get("days", 30)
            )
        return {"error": f"Unknown tool: {name}"}
    except HTTPException as exc:
        return {"error": f"Price service error {exc.status_code}"}
    except (KeyError, ValueError, TypeError) as exc:
        return {"error": f"Bad arguments for {name}: {exc}"}
