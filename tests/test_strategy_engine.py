import sys
from pathlib import Path
import unittest
from unittest.mock import patch
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from strategy_engine import evaluate_strategy

class StrategyEngineTests(unittest.TestCase):
    def test_empty_history_is_handled(self):
        idx = pd.date_range("2024-01-01", periods=10, freq="B")
        df = pd.DataFrame({"Close": [100.0] * 10}, index=idx)
        strategy = {"enabled": True, "indicators": {"trend_ma_period": 5, "rsi_period": 3}}
        result = evaluate_strategy(df, strategy)
        self.assertIn(result["status"], {"FLAT", "HOLDING", "RIGHT_TREND_ENTRY_READY", "LEFT_OVERSOLD_ENTRY_READY"})
        self.assertIn("backtest", result)
        self.assertEqual(result["backtest"]["closed_trades"], 0)

    def test_flat_prices_have_finite_rsi_and_no_nan_output(self):
        idx = pd.date_range("2024-01-01", periods=220, freq="B")
        df = pd.DataFrame({"Close": [100.0] * 220}, index=idx)
        strategy = {"enabled": True, "indicators": {"trend_ma_period": 20, "rsi_period": 14}}
        result = evaluate_strategy(df, strategy)
        self.assertEqual(result["indicators"]["rsi14"], 50.0)
        self.assertEqual(result["status"], "FLAT")
        self.assertEqual(result["backtest"]["closed_trades"], 0)

    def test_oversold_entry_holds_until_t_plus_two_and_rsi_recovery(self):
        idx = pd.date_range("2024-01-01", periods=4, freq="B")
        df = pd.DataFrame({"Close": [90.0, 80.0, 75.0, 70.0]}, index=idx)
        enriched = df.copy()
        enriched["MA150"] = [100.0, 100.0, 100.0, 100.0]
        enriched["MA150_PREV"] = [100.0, 100.0, 100.0, 100.0]
        enriched["CLOSE_PREV"] = [91.0, 90.0, 80.0, 75.0]
        enriched["RSI14"] = [50.0, 20.0, 25.0, 35.0]
        strategy = {"enabled": True, "indicators": {
            "trend_ma_period": 2, "rsi_period": 2, "oversold_threshold": 30,
            "exit_rsi_threshold": 30, "minimum_holding_sessions_after_entry": 2
        }}
        with patch("strategy_engine.enrich_market", return_value=enriched):
            result = evaluate_strategy(df, strategy)
        self.assertFalse(result["position"]["in_position"])
        self.assertEqual([event["type"] for event in result["event_history"]], ["BUY", "SELL"])
        self.assertEqual(result["backtest"]["closed_trades"], 1)
        self.assertEqual(result["backtest"]["closed_trade_details"][0]["holding_sessions"], 2)

if __name__ == "__main__":
    unittest.main()
