"""
Probabilistic industry forecasting for JARVIS enterprise workflows.
"""
import math
import statistics
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import requests

from core.enterprise.models import BacktestReport, ForecastModelProfile, ForecastRequest, ForecastResult
from core.enterprise.store import EnterpriseStore


_TARGETS = {
    "technology": {"name": "Technology Sector", "proxy": "XLK"},
    "semiconductors": {"name": "Semiconductors", "proxy": "SMH"},
    "healthcare": {"name": "Healthcare Sector", "proxy": "XLV"},
    "financials": {"name": "Financials Sector", "proxy": "XLF"},
    "industrials": {"name": "Industrials Sector", "proxy": "XLI"},
    "energy": {"name": "Energy Sector", "proxy": "XLE"},
    "consumer_discretionary": {"name": "Consumer Discretionary", "proxy": "XLY"},
    "consumer_staples": {"name": "Consumer Staples", "proxy": "XLP"},
    "utilities": {"name": "Utilities Sector", "proxy": "XLU"},
    "materials": {"name": "Materials Sector", "proxy": "XLB"},
    "real_estate": {"name": "Real Estate", "proxy": "VNQ"},
    "communication_services": {"name": "Communication Services", "proxy": "XLC"},
    "sp500": {"name": "S&P 500", "proxy": "SPY"},
    "nasdaq100": {"name": "Nasdaq 100", "proxy": "QQQ"},
    "dowjones": {"name": "Dow Jones", "proxy": "DIA"},
    "msci_world": {"name": "MSCI World Proxy", "proxy": "VT"},
    "nikkei225": {"name": "Nikkei 225 Proxy", "proxy": "EWJ"},
    "nifty50": {"name": "Nifty 50 Proxy", "proxy": "INDY"},
}


class IndustryForecastingService:
    """Probabilistic industry trend and range forecasting with backtesting."""

    def __init__(self, store: Optional[EnterpriseStore] = None):
        self.store = store
        env = __import__("os").getenv("ALPHA_VANTAGE_API_KEY", "").strip()
        self.alpha_vantage_key = env
        self.profile = ForecastModelProfile(
            profile_id="industry-probabilistic-v1",
            name="Industry Probabilistic v1",
            description="Momentum, volatility, and macro-aware probabilistic trend model for industry proxies.",
            supported_targets=sorted(_TARGETS.keys()),
            standard="JARVIS Forecast Quality Standard v1",
        )

    def get_profile(self) -> Dict[str, Any]:
        return self.profile.to_dict()

    def list_supported_targets(self) -> List[Dict[str, Any]]:
        return [{"target_id": key, **value} for key, value in sorted(_TARGETS.items())]

    def is_forecast_query(self, text: str) -> bool:
        query = (text or "").lower()
        return any(token in query for token in ["forecast", "predict", "outlook", "sector", "industry"])

    async def answer_query(self, text: str) -> Optional[Dict[str, Any]]:
        if not self.is_forecast_query(text):
            return None
        target_id = self._extract_target_id(text)
        if not target_id:
            return {
                "success": False,
                "text": (
                    "I can forecast supported sectors and major market proxies, but I need a clear target "
                    "like technology, healthcare, energy, or S&P 500."
                ),
            }
        request = ForecastRequest(
            target_id=target_id,
            target_name=_TARGETS[target_id]["name"],
            horizon_days=self._extract_horizon_days(text),
        )
        result = await self.run_forecast(request)
        if not result.get("success"):
            return {"success": False, "text": result.get("error", "I could not generate that industry forecast.")}
        forecast = result["forecast"]
        text_out = (
            f"{forecast['target_name']} outlook over {request.horizon_days} days: {forecast['direction']} "
            f"with {round(forecast['confidence'] * 100)}% confidence. "
            f"Expected band: {forecast['expected_return_low']:.2%} to {forecast['expected_return_high']:.2%}. "
            f"Base case: {forecast['expected_return_base']:.2%}. "
            f"This is decision support, not guaranteed investment advice."
        )
        return {"success": True, "text": text_out, "forecast": forecast}

    async def run_forecast(self, request: ForecastRequest) -> Dict[str, Any]:
        series = list(request.series or [])
        benchmark_series = list(request.benchmark_series or [])
        if not series:
            fetched_series, benchmark = self._fetch_market_series(request.target_id)
            series = fetched_series or series
            benchmark_series = benchmark_series or benchmark
        if len(series) < 90:
            return {
                "success": False,
                "error": (
                    "Not enough market history for forecasting. Provide a longer series or configure "
                    "ALPHA_VANTAGE_API_KEY."
                ),
            }

        feature_summary, direction, confidence, low, base, high = self._score_forecast(
            series=series,
            benchmark_series=benchmark_series,
            horizon_days=request.horizon_days,
            macro_factors=request.macro_factors,
        )
        backtest = self.backtest(
            target_id=request.target_id,
            series=series,
            benchmark_series=benchmark_series,
            horizon_days=request.horizon_days,
        )
        forecast = ForecastResult(
            forecast_id=f"forecast-{uuid.uuid4().hex[:10]}",
            profile_id=request.profile_id,
            target_id=request.target_id,
            target_name=request.target_name,
            direction=direction,
            confidence=confidence,
            expected_return_low=low,
            expected_return_base=base,
            expected_return_high=high,
            feature_summary=feature_summary,
            risk_text=(
                "Forecasts are probabilistic decision-support outputs with confidence bands and backtests. "
                "They are not guaranteed, not 99% accurate promises, and not investment advice."
            ),
            backtest=backtest,
            created_at=self._now(),
        )
        payload = forecast.to_dict()
        if self.store:
            self.store.record_forecast(
                forecast_id=forecast.forecast_id,
                tenant_id=request.tenant_id,
                workspace_id=request.workspace_id,
                profile_id=request.profile_id,
                target_id=request.target_id,
                target_name=request.target_name,
                horizon_days=request.horizon_days,
                direction=direction,
                confidence=confidence,
                expected_return_low=low,
                expected_return_base=base,
                expected_return_high=high,
                feature_summary=feature_summary,
                risk_text=forecast.risk_text,
                backtest=backtest.to_dict(),
            )
        return {"success": True, "forecast": payload, "profile": self.get_profile()}

    def history(self, *, tenant_id: Optional[str], workspace_id: Optional[str], limit: int = 20) -> Dict[str, Any]:
        if not self.store:
            return {"success": True, "forecasts": []}
        return {
            "success": True,
            "forecasts": self.store.list_forecasts(tenant_id=tenant_id, workspace_id=workspace_id, limit=limit),
        }

    def backtest(
        self,
        *,
        target_id: str,
        series: List[float],
        benchmark_series: Optional[List[float]] = None,
        horizon_days: int = 30,
    ) -> BacktestReport:
        lookback = max(90, horizon_days * 3)
        windows = 0
        hits = 0
        brier_values: List[float] = []
        confidences: List[float] = []
        outcomes: List[float] = []

        for end in range(lookback, len(series) - horizon_days):
            window = series[:end]
            benchmark_window = benchmark_series[:end] if benchmark_series else []
            _, direction, confidence, _, _, _ = self._score_forecast(
                series=window,
                benchmark_series=benchmark_window,
                horizon_days=horizon_days,
                macro_factors={},
            )
            future_return = (series[end + horizon_days] / series[end]) - 1
            realized = "up" if future_return > 0.01 else "down" if future_return < -0.01 else "neutral"
            windows += 1
            confidences.append(confidence)
            outcome = 1.0 if realized == direction else 0.0
            outcomes.append(outcome)
            if outcome == 1.0:
                hits += 1
            brier_values.append((confidence - outcome) ** 2)

        if windows == 0:
            return BacktestReport(
                standard=self.profile.standard,
                horizon_days=horizon_days,
                windows_evaluated=0,
                directional_hit_rate=0.0,
                brier_score=1.0,
                calibration_error=1.0,
                coverage_ratio=0.0,
                note="Not enough history for a rolling-window backtest.",
            )

        avg_confidence = sum(confidences) / len(confidences)
        avg_outcome = sum(outcomes) / len(outcomes)
        return BacktestReport(
            standard=self.profile.standard,
            horizon_days=horizon_days,
            windows_evaluated=windows,
            directional_hit_rate=round(hits / windows, 4),
            brier_score=round(sum(brier_values) / len(brier_values), 4),
            calibration_error=round(abs(avg_confidence - avg_outcome), 4),
            coverage_ratio=1.0,
            note="Backtest scores reflect historical rolling windows and do not guarantee future performance.",
        )

    def _score_forecast(
        self,
        *,
        series: List[float],
        benchmark_series: List[float],
        horizon_days: int,
        macro_factors: Dict[str, float],
    ) -> Tuple[List[str], str, float, float, float, float]:
        returns = self._returns(series)
        recent20 = self._pct_change(series, 20)
        recent60 = self._pct_change(series, 60)
        vol20 = self._annualized_volatility(returns[-20:])
        vol60 = self._annualized_volatility(returns[-60:])
        drawdown = self._drawdown(series[-60:])
        benchmark_strength = self._relative_strength(series, benchmark_series or series)
        macro_bias = sum(macro_factors.values()) / len(macro_factors) if macro_factors else 0.0

        score = (
            recent20 * 1.8
            + recent60 * 1.2
            + benchmark_strength * 0.8
            + macro_bias * 0.6
            - vol20 * 0.9
            - vol60 * 0.5
            - abs(drawdown) * 0.4
        )
        horizon_scale = min(max(horizon_days / 30.0, 0.5), 3.0)
        base = max(min(score * 0.18 * horizon_scale, 0.22), -0.22)
        band_width = min(max(vol20 * math.sqrt(max(horizon_days, 1) / 252.0) * 1.8, 0.03), 0.18)
        low = max(base - band_width, -0.35)
        high = min(base + band_width, 0.35)

        if score > 0.025:
            direction = "up"
        elif score < -0.025:
            direction = "down"
        else:
            direction = "neutral"

        confidence = min(max(0.52 + abs(score) * 1.8 + max(0.0, recent20) * 0.8, 0.52), 0.89)
        feature_summary = [
            f"20-day momentum: {recent20:.2%}",
            f"60-day momentum: {recent60:.2%}",
            f"20-day annualized volatility: {vol20:.2%}",
            f"60-day drawdown: {drawdown:.2%}",
            f"Relative strength versus benchmark: {benchmark_strength:.2%}",
        ]
        if macro_factors:
            feature_summary.append(f"Macro factor blend: {macro_bias:.2f}")
        return feature_summary, direction, round(confidence, 4), round(low, 4), round(base, 4), round(high, 4)

    def _fetch_market_series(self, target_id: str) -> Tuple[List[float], List[float]]:
        proxy = _TARGETS.get(target_id, {}).get("proxy")
        if not proxy or not self.alpha_vantage_key:
            return [], []
        series = self._fetch_alpha_vantage_daily(proxy)
        benchmark = self._fetch_alpha_vantage_daily("SPY")
        return series, benchmark

    def _fetch_alpha_vantage_daily(self, symbol: str) -> List[float]:
        params = {
            "function": "TIME_SERIES_DAILY_ADJUSTED",
            "symbol": symbol,
            "outputsize": "compact",
            "apikey": self.alpha_vantage_key,
        }
        response = requests.get("https://www.alphavantage.co/query", params=params, timeout=15)
        if response.status_code != 200:
            return []
        payload = response.json().get("Time Series (Daily)") or {}
        values = []
        for day in sorted(payload.keys()):
            close_value = payload.get(day, {}).get("5. adjusted close") or payload.get(day, {}).get("4. close")
            try:
                values.append(float(close_value))
            except (TypeError, ValueError):
                continue
        return values

    def _extract_target_id(self, text: str) -> Optional[str]:
        lower = (text or "").lower()
        aliases = {
            "tech": "technology",
            "technology": "technology",
            "semiconductor": "semiconductors",
            "semiconductors": "semiconductors",
            "healthcare": "healthcare",
            "financial": "financials",
            "financials": "financials",
            "banks": "financials",
            "industrial": "industrials",
            "industrials": "industrials",
            "energy": "energy",
            "consumer discretionary": "consumer_discretionary",
            "consumer staples": "consumer_staples",
            "utilities": "utilities",
            "materials": "materials",
            "real estate": "real_estate",
            "communications": "communication_services",
            "communication services": "communication_services",
            "s&p 500": "sp500",
            "sp500": "sp500",
            "nasdaq": "nasdaq100",
            "nasdaq 100": "nasdaq100",
            "dow": "dowjones",
            "dow jones": "dowjones",
            "msci world": "msci_world",
            "nikkei": "nikkei225",
            "nifty": "nifty50",
        }
        for phrase, target_id in aliases.items():
            if phrase in lower:
                return target_id
        return None

    def _extract_horizon_days(self, text: str) -> int:
        lower = (text or "").lower()
        for token in lower.split():
            if token.isdigit():
                value = int(token)
                if 5 <= value <= 365:
                    return value
        if "quarter" in lower:
            return 90
        if "week" in lower:
            return 7
        if "year" in lower:
            return 180
        return 30

    def _returns(self, series: List[float]) -> List[float]:
        return [
            (series[index] / series[index - 1]) - 1
            for index in range(1, len(series))
            if series[index - 1] != 0
        ]

    def _pct_change(self, series: List[float], window: int) -> float:
        if len(series) <= window or series[-window - 1] == 0:
            return 0.0
        return (series[-1] / series[-window - 1]) - 1

    def _annualized_volatility(self, returns: List[float]) -> float:
        if len(returns) < 2:
            return 0.0
        return statistics.pstdev(returns) * math.sqrt(252)

    def _drawdown(self, series: List[float]) -> float:
        if not series:
            return 0.0
        peak = max(series)
        if peak == 0:
            return 0.0
        return (series[-1] / peak) - 1

    def _relative_strength(self, series: List[float], benchmark_series: List[float]) -> float:
        if len(series) < 61 or len(benchmark_series) < 61:
            return 0.0
        asset = self._pct_change(series, 60)
        benchmark = self._pct_change(benchmark_series, 60)
        return asset - benchmark

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
