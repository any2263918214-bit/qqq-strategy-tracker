import pandas as pd
from indicators import rsi

def enrich_market(df: pd.DataFrame, ma_period: int = 150, rsi_period: int = 14) -> pd.DataFrame:
    out = df.copy()
    out["MA150"] = out["Close"].rolling(ma_period, min_periods=ma_period).mean()
    out["RSI14"] = rsi(out["Close"], rsi_period)
    out["MA150_PREV"] = out["MA150"].shift(1)
    out["CLOSE_PREV"] = out["Close"].shift(1)
    return out

def evaluate_strategy(df: pd.DataFrame, strategy: dict) -> dict:
    if not strategy.get("enabled", False):
        return {"status": "DISABLED", "reason": "Strategy is disabled.", "position": {"in_position": False}}
    params = strategy.get("indicators", {})
    ma_period = int(params.get("trend_ma_period", 150))
    rsi_period = int(params.get("rsi_period", 14))
    oversold = float(params.get("oversold_threshold", 30))
    exit_rsi = float(params.get("exit_rsi_threshold", 30))
    min_hold = int(params.get("minimum_holding_sessions_after_entry", 2))
    data = enrich_market(df, ma_period, rsi_period).dropna(subset=["MA150", "MA150_PREV", "RSI14"]).copy()
    if len(data) < 2:
        return {"status": "INSUFFICIENT_HISTORY", "reason": f"At least {ma_period + rsi_period + 2} daily bars are needed for indicators.", "position": {"in_position": False}}

    holding = False
    entry_date = entry_price = entry_index = entry_type = None
    history, closed_trades = [], []
    for i in range(len(data)):
        row = data.iloc[i]
        date = data.index[i].strftime("%Y-%m-%d")
        close, ma = float(row["Close"]), float(row["MA150"])
        rsi_value = float(row["RSI14"])
        prev_close, prev_ma = float(row["CLOSE_PREV"]), float(row["MA150_PREV"])
        right_buy = close > ma and prev_close > prev_ma and ma > prev_ma
        left_buy = rsi_value < oversold
        exit_setup = close < ma and prev_close < prev_ma and rsi_value > exit_rsi

        if holding:
            held_sessions = i - entry_index
            if held_sessions >= min_hold and exit_setup:
                event = {"type": "SELL", "date": date, "price": close, "reason": "连续两日收盘低于各自MA150，且T日RSI(14)>30；已满足最短持有期。"}
                history.append(event)
                closed_trades.append({
                    "entry_date": entry_date, "exit_date": date,
                    "entry_price": round(float(entry_price), 4), "exit_price": round(close, 4),
                    "entry_type": entry_type, "return_pct": round((close / entry_price - 1) * 100, 4),
                    "holding_sessions": held_sessions,
                })
                holding = False
                entry_date = entry_price = entry_index = entry_type = None
            else:
                continue

        if not holding and (right_buy or left_buy):
            types = (["RIGHT_TREND"] if right_buy else []) + (["LEFT_OVERSOLD"] if left_buy else [])
            entry_type = "+".join(types)
            entry_date, entry_price, entry_index = date, close, i
            holding = True
            history.append({"type": "BUY", "date": date, "price": close, "entry_type": entry_type, "reason": "；".join(types)})

    latest = data.iloc[-1]
    latest_close, latest_ma = float(latest["Close"]), float(latest["MA150"])
    latest_rsi = float(latest["RSI14"])
    prev_close, prev_ma = float(latest["CLOSE_PREV"]), float(latest["MA150_PREV"])
    right_conditions = [
        {"label": "T日收盘 > MA150", "passed": latest_close > latest_ma, "left_value": round(latest_close,4), "operator": ">", "right_value": round(latest_ma,4)},
        {"label": "T-1日收盘 > T-1日MA150", "passed": prev_close > prev_ma, "left_value": round(prev_close,4), "operator": ">", "right_value": round(prev_ma,4)},
        {"label": "T日MA150斜率向上", "passed": latest_ma > prev_ma, "left_value": round(latest_ma,4), "operator": ">", "right_value": round(prev_ma,4)},
    ]
    left_conditions = [{"label":"T日 RSI(14) < 30","passed":latest_rsi < oversold,"left_value":round(latest_rsi,4),"operator":"<","right_value":oversold}]
    exit_conditions = [
        {"label":"T日收盘 < T日MA150","passed":latest_close < latest_ma,"left_value":round(latest_close,4),"operator":"<","right_value":round(latest_ma,4)},
        {"label":"T-1日收盘 < T-1日MA150","passed":prev_close < prev_ma,"left_value":round(prev_close,4),"operator":"<","right_value":round(prev_ma,4)},
        {"label":"T日 RSI(14) > 30（否则继续持有）","passed":latest_rsi > exit_rsi,"left_value":round(latest_rsi,4),"operator":">","right_value":exit_rsi},
    ]
    if holding:
        held = len(data) - 1 - entry_index
        status = "HOLDING"
        reason = f"当前持仓：{entry_type}；入场日 {entry_date}；已过 {held} 个后续交易日收盘。"
        if held < min_hold:
            reason += f" 最短持有期尚未满足（需至少 {min_hold} 个后续交易日收盘）。"
        elif latest_rsi <= exit_rsi and all(x["passed"] for x in exit_conditions[:2]):
            reason += " 已连续两日低于MA150，但RSI仍≤30，按规则继续持有。"
        else:
            reason += " 尚未满足完整离场条件。"
    elif all(x["passed"] for x in right_conditions):
        status, reason = "RIGHT_TREND_ENTRY_READY", "右侧趋势买入三项条件全部满足；当前未持仓。"
    elif all(x["passed"] for x in left_conditions):
        status, reason = "LEFT_OVERSOLD_ENTRY_READY", "左侧超跌条件满足；当前未持仓。"
    else:
        status, reason = "FLAT", "当前未持仓，尚无入场条件触发。"

    wins = [t for t in closed_trades if t["return_pct"] > 0]
    returns = [t["return_pct"] for t in closed_trades]
    equity = peak = 1.0
    max_drawdown = 0.0
    for ret in returns:
        equity *= 1 + ret / 100
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = min(max_drawdown, (equity / peak - 1) * 100)
    backtest = {
        "closed_trades": len(closed_trades), "wins": len(wins), "losses": len(closed_trades)-len(wins),
        "win_rate_pct": round(len(wins)/len(closed_trades)*100,2) if closed_trades else None,
        "average_return_pct": round(sum(returns)/len(returns),4) if returns else None,
        "compounded_return_pct": round((equity-1)*100,4), "max_drawdown_pct": round(max_drawdown,4),
        "average_holding_sessions": round(sum(t["holding_sessions"] for t in closed_trades)/len(closed_trades),2) if closed_trades else None,
        "open_position_unrealized_return_pct": round((float(data.iloc[-1]["Close"])/float(entry_price)-1)*100,4) if holding else None,
        "closed_trade_details": closed_trades[-100:],
        "methodology": "Signal-close fills; no fees, slippage, taxes, dividends, or partial fills. Historical replay starts at the available 3-year data window.",
    }
    return {
        "status": status, "reason": reason,
        "position": {"in_position": holding, "entry_date": entry_date, "entry_price": entry_price, "entry_type": entry_type,
                     "held_sessions_after_entry": len(data)-1-entry_index if holding else None,
                     "minimum_holding_sessions_after_entry": min_hold},
        "entry": {
            "right_trend": {"configured":True,"passed":all(x["passed"] for x in right_conditions),"conditions":right_conditions},
            "left_oversold": {"configured":True,"passed":all(x["passed"] for x in left_conditions),"conditions":left_conditions},
        },
        "exit": {"configured":True,"passed":all(x["passed"] for x in exit_conditions),"conditions":exit_conditions},
        "last_event": history[-1] if history else None, "event_history": history[-100:],
        "backtest": backtest,
        "indicators": {"ma150":round(latest_ma,4),"ma150_previous":round(prev_ma,4),"rsi14":round(latest_rsi,4)},
    }
