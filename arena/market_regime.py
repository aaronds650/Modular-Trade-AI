import pandas as pd

def get_market_regime(prices: list[float]) -> dict:
    """
    Analyzes price history to generate a 'Market Context' cheat sheet.
    Assumes 'prices' is a list of recent closes.
    """
    if not prices or len(prices) < 50:
        return {
            "trend_short": "NEUTRAL",
            "trend_long": "NEUTRAL",
            "volatility": "NORMAL",
            "summary": "Market Context: Insufficient Data"
        }

    # Convert to Series for easy math
    s = pd.Series(prices)
    current_price = s.iloc[-1]

    # --- 1. Short-Term Trend (approx last 20 candles) ---
    short_ma = s.tail(20).mean()
    trend_short = "BULLISH" if current_price > short_ma else "BEARISH"

    # --- 2. Long-Term Trend (approx last 100 candles) ---
    long_ma = s.tail(100).mean()
    trend_long = "BULLISH" if current_price > long_ma else "BEARISH"

    # --- 3. Volatility (Standard Deviation) ---
    recent_std = s.tail(50).std()
    avg_price = s.tail(50).mean()
    volatility_pct = (recent_std / avg_price) * 100

    volatility_state = "HIGH" if volatility_pct > 0.5 else "NORMAL"

    summary = (
        f"MARKET CONTEXT: "
        f"Short-Term is {trend_short}. "
        f"Long-Term is {trend_long}. "
        f"Volatility is {volatility_state}."
    )

    return {
        "trend_short": trend_short,
        "trend_long": trend_long,
        "volatility": volatility_state,
        "summary": summary
    }