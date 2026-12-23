import pandas as pd

def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    result = 100 - (100 / (1 + rs))
    result = result.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    result = result.mask((avg_loss == 0) & (avg_gain == 0), 50.0)
    return result

def indicator_series(df: pd.DataFrame, spec: dict) -> pd.Series:
    kind = spec.get("type")
    if kind == "close":
        return df["Close"]
    if kind == "sma":
        return df["Close"].rolling(int(spec["period"])).mean()
    if kind == "ema":
        return df["Close"].ewm(span=int(spec["period"]), adjust=False).mean()
    if kind == "rsi":
        return rsi(df["Close"], int(spec.get("period", 14)))
    raise ValueError(f"Unsupported indicator type: {kind}")
