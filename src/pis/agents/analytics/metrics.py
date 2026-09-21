"""Pure financial metrics (Pandas/NumPy only — no LLM)."""

from __future__ import annotations

import numpy as np
import pandas as pd


class EmptySeriesError(ValueError):
    """Raised when a metric is requested on an empty price/return series."""


class BenchmarkAbsentError(EmptySeriesError):
    """Raised when benchmark returns are missing or empty.

    HTTP/API callers should map this to **422 Unprocessable Entity** (benchmark
    required for beta). Distinct from generic empty portfolio series errors.
    """



class MissingFxRateError(ValueError):
    """Raised when an FX rate required to convert to ``base_currency`` is absent.

    HTTP/API callers should map this to **422 Unprocessable Entity**.
    """


class ZeroMarketValueError(ValueError):
    """Raised when invested/portfolio market value is zero or non-positive.

    Weight normalization (divide by ``sum(quantity * price)``) is undefined.
    HTTP/API callers should map this to **422 Unprocessable Entity**.
    """


def normalize_currency(code: str) -> str:
    """Uppercase / strip an ISO-like currency code."""
    return code.strip().upper()


def resolve_fx_rate(
    from_currency: str,
    to_currency: str,
    rates: dict[tuple[str, str], float],
) -> float:
    """Return multiplier converting ``from_currency`` → ``to_currency``.

    ``rates`` maps ``(FROM, TO)`` → rate. Identity is ``1.0``. If only the
    inverse pair is present, ``1 / inverse`` is used. Missing pairs raise
    ``MissingFxRateError``.
    """
    src = normalize_currency(from_currency)
    dst = normalize_currency(to_currency)
    if src == dst:
        return 1.0

    direct = rates.get((src, dst))
    if direct is not None:
        rate = float(direct)
        if rate <= 0:
            raise ValueError(f"FX rate must be positive for {src}/{dst}: {rate}")
        return rate

    inverse = rates.get((dst, src))
    if inverse is not None:
        inv = float(inverse)
        if inv <= 0:
            raise ValueError(f"FX rate must be positive for {dst}/{src}: {inv}")
        return 1.0 / inv

    raise MissingFxRateError(
        f"missing FX rate for {src}→{dst} (and inverse {dst}→{src})"
    )


def convert_prices_to_base(
    prices: pd.Series,
    currencies: dict[str, str],
    base_currency: str,
    rates: dict[tuple[str, str], float],
) -> pd.Series:
    """Convert ticker-indexed mark prices from native currency to ``base_currency``.

    ``currencies`` maps ticker → asset currency. Missing FX raises
    ``MissingFxRateError``.
    """
    base = normalize_currency(base_currency)
    converted: dict[str, float] = {}
    for ticker, price in prices.items():
        key = str(ticker)
        if key not in currencies:
            raise KeyError(f"missing currency for ticker: {key}")
        rate = resolve_fx_rate(currencies[key], base, rates)
        converted[key] = float(price) * rate
    return pd.Series(converted, dtype=float)


def convert_price_frame_to_base(
    prices: pd.DataFrame,
    currencies: dict[str, str],
    base_currency: str,
    rates: dict[tuple[str, str], float],
) -> pd.DataFrame:
    """Scale each price column by the FX rate into ``base_currency`` (constant rate)."""
    base = normalize_currency(base_currency)
    out = prices.astype(float).copy()
    for ticker in out.columns:
        key = str(ticker)
        if key not in currencies:
            raise KeyError(f"missing currency for ticker: {key}")
        rate = resolve_fx_rate(currencies[key], base, rates)
        out[ticker] = out[ticker] * rate
    return out


def compute_returns(prices: pd.Series, *, method: str = "log") -> pd.Series:
    """Compute period returns from a price series.

    ``method='log'`` uses log returns; ``method='simple'`` uses pct_change.
    The first observation is dropped (NaN).
    """
    if prices.empty:
        raise EmptySeriesError("prices series is empty")
    if method == "log":
        returns = np.log(prices / prices.shift(1))
    elif method == "simple":
        returns = prices.pct_change()
    else:
        raise ValueError(f"unsupported returns method: {method!r}")
    return returns.dropna()


def compute_volatility(
    returns: pd.Series,
    *,
    periods_per_year: int = 252,
    annualize: bool = True,
) -> float:
    """Sample standard deviation of returns; optionally annualized."""
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    vol = float(returns.std(ddof=1))
    if annualize:
        vol *= float(np.sqrt(periods_per_year))
    return vol


def compute_sharpe(
    returns: pd.Series,
    *,
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> float:
    """Annualized Sharpe ratio from period returns.

    ``risk_free_rate`` is annualized; it is converted to a per-period rate.
    """
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    rf_period = risk_free_rate / periods_per_year
    excess = returns - rf_period
    vol = float(excess.std(ddof=1))
    if vol == 0.0:
        raise EmptySeriesError("returns volatility is zero; Sharpe undefined")
    mean_excess = float(excess.mean())
    return mean_excess / vol * float(np.sqrt(periods_per_year))


def compute_rolling_volatility(
    returns: pd.Series,
    *,
    window: int,
    periods_per_year: int = 252,
    annualize: bool = True,
) -> pd.Series:
    """Rolling sample volatility over a configurable window.

    Uses ``ddof=1`` (same as ``compute_volatility``). Warm-up rows before the
    first full window are ``NaN``. Raises ``EmptySeriesError`` when ``returns``
    is empty or shorter than ``window``.
    """
    if window < 2:
        raise ValueError(f"window must be >= 2, got {window}")
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    if len(returns) < window:
        raise EmptySeriesError(
            f"returns series too short for window={window}: len={len(returns)}"
        )
    rolling_std = returns.rolling(window=window, min_periods=window).std(ddof=1)
    if annualize:
        rolling_std = rolling_std * float(np.sqrt(periods_per_year))
    rolling_std.name = "rolling_volatility"
    return rolling_std


def compute_rolling_sharpe(
    returns: pd.Series,
    *,
    window: int,
    risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> pd.Series:
    """Rolling annualized Sharpe over a configurable window.

    Matches ``compute_sharpe`` math per window (excess mean / excess std *
    sqrt(periods_per_year)). Windows with zero volatility yield ``NaN``.
    Raises ``EmptySeriesError`` when ``returns`` is empty or shorter than
    ``window``.
    """
    if window < 2:
        raise ValueError(f"window must be >= 2, got {window}")
    if returns.empty:
        raise EmptySeriesError("returns series is empty")
    if len(returns) < window:
        raise EmptySeriesError(
            f"returns series too short for window={window}: len={len(returns)}"
        )
    rf_period = risk_free_rate / periods_per_year
    excess = returns - rf_period
    roll_mean = excess.rolling(window=window, min_periods=window).mean()
    roll_std = excess.rolling(window=window, min_periods=window).std(ddof=1)
    sharpe = roll_mean / roll_std.replace(0.0, np.nan) * float(np.sqrt(periods_per_year))
    sharpe.name = "rolling_sharpe"
    return sharpe


def compute_correlation_matrix(
    returns: pd.DataFrame,
    *,
    method: str = "pearson",
    min_periods: int | None = None,
) -> pd.DataFrame:
    """Pairwise correlation matrix of asset return columns.

    ``returns`` has tickers as columns and periods as rows. Default method is
    Pearson (``DataFrame.corr``). Requires at least two columns and enough
    overlapping observations for a defined coefficient.

    Raises ``EmptySeriesError`` when the frame is empty, has fewer than two
    assets, or lacks sufficient overlapping rows. Raises ``ValueError`` for an
    unsupported ``method``.
    """
    if returns.empty:
        raise EmptySeriesError("returns frame is empty")
    if returns.shape[1] < 2:
        raise EmptySeriesError(
            f"correlation requires at least two assets, got {returns.shape[1]}"
        )
    if method not in {"pearson", "kendall", "spearman"}:
        raise ValueError(f"unsupported correlation method: {method!r}")

    numeric = returns.apply(pd.to_numeric, errors="coerce")
    # Drop rows that are entirely NaN so min_periods applies to real overlap.
    numeric = numeric.dropna(how="all")
    if numeric.empty:
        raise EmptySeriesError("returns frame has no usable observations")

    effective_min = 2 if min_periods is None else min_periods
    if effective_min < 2:
        raise ValueError(f"min_periods must be >= 2, got {effective_min}")
    if len(numeric) < effective_min:
        raise EmptySeriesError(
            f"returns frame too short for correlation: len={len(numeric)}, "
            f"min_periods={effective_min}"
        )

    corr = numeric.corr(method=method, min_periods=effective_min)
    if corr.isna().all().all():
        raise EmptySeriesError("correlation undefined for given returns")
    return corr


def compute_beta(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    min_periods: int = 2,
) -> float:
    """OLS beta of portfolio returns versus a benchmark return series.

    ``β = Cov(R_p, R_b) / Var(R_b)`` with sample moments (``ddof=1``), matching
    the slope of the single-factor regression ``R_p = α + β R_b + ε``.

    Series are aligned on the intersection of their indices; rows with NaN in
    either series are dropped. Requires at least ``min_periods`` overlapping
    observations and non-zero benchmark variance.

    Raises:
        BenchmarkAbsentError: ``benchmark_returns`` is ``None`` or empty after
            cleaning. Documented HTTP mapping: **422**.
        EmptySeriesError: portfolio returns empty/too short, insufficient
            overlap, or benchmark variance is zero (beta undefined).
        ValueError: ``min_periods < 2``.
    """
    if min_periods < 2:
        raise ValueError(f"min_periods must be >= 2, got {min_periods}")
    if benchmark_returns is None or (
        isinstance(benchmark_returns, pd.Series) and benchmark_returns.empty
    ):
        raise BenchmarkAbsentError(
            "benchmark returns absent; required for beta (API → 422)"
        )

    if portfolio_returns.empty:
        raise EmptySeriesError("portfolio returns series is empty")

    aligned = pd.concat(
        [
            portfolio_returns.astype(float).rename("portfolio"),
            benchmark_returns.astype(float).rename("benchmark"),
        ],
        axis=1,
        join="inner",
    ).dropna()
    if aligned.empty or len(aligned) < min_periods:
        # Distinguish truly missing benchmark column/data from short overlap.
        if benchmark_returns.dropna().empty:
            raise BenchmarkAbsentError(
                "benchmark returns absent; required for beta (API → 422)"
            )
        raise EmptySeriesError(
            f"insufficient overlapping returns for beta: "
            f"len={len(aligned)}, min_periods={min_periods}"
        )

    bench = aligned["benchmark"]
    port = aligned["portfolio"]
    var_b = float(bench.var(ddof=1))
    if not np.isfinite(var_b) or var_b <= 0.0 or np.isclose(var_b, 0.0):
        raise EmptySeriesError("benchmark variance is zero; beta undefined")
    cov_pb = float(port.cov(bench, ddof=1))
    return cov_pb / var_b


def _align_portfolio_benchmark_returns(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    min_periods: int = 2,
) -> pd.DataFrame:
    """Inner-join align portfolio and benchmark returns; drop NaN rows.

    Raises:
        BenchmarkAbsentError: benchmark missing/empty (HTTP → 422).
        EmptySeriesError: portfolio empty/too short or insufficient overlap.
        ValueError: ``min_periods < 2``.
    """
    if min_periods < 2:
        raise ValueError(f"min_periods must be >= 2, got {min_periods}")
    if benchmark_returns is None or (
        isinstance(benchmark_returns, pd.Series) and benchmark_returns.empty
    ):
        raise BenchmarkAbsentError(
            "benchmark returns absent; required for excess/TE (API → 422)"
        )
    if portfolio_returns.empty:
        raise EmptySeriesError("portfolio returns series is empty")

    aligned = pd.concat(
        [
            portfolio_returns.astype(float).rename("portfolio"),
            benchmark_returns.astype(float).rename("benchmark"),
        ],
        axis=1,
        join="inner",
    ).dropna()
    if aligned.empty or len(aligned) < min_periods:
        if benchmark_returns.dropna().empty:
            raise BenchmarkAbsentError(
                "benchmark returns absent; required for excess/TE (API → 422)"
            )
        raise EmptySeriesError(
            f"insufficient overlapping returns for excess/TE: "
            f"len={len(aligned)}, min_periods={min_periods}"
        )
    return aligned


def compute_excess_returns(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    min_periods: int = 2,
) -> pd.Series:
    """Period active returns ``R_p - R_b`` on the aligned index intersection."""
    aligned = _align_portfolio_benchmark_returns(
        portfolio_returns, benchmark_returns, min_periods=min_periods
    )
    excess = aligned["portfolio"] - aligned["benchmark"]
    excess.name = "excess_return"
    return excess


def compute_excess_return(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    periods_per_year: int = 252,
    annualize: bool = True,
    min_periods: int = 2,
) -> float:
    """Mean active return (``mean(R_p - R_b)``); optionally annualized.

    Arithmetic annualization matches Sharpe mean scaling:
    ``mean_excess * periods_per_year`` when ``annualize`` is True.
    """
    excess = compute_excess_returns(
        portfolio_returns, benchmark_returns, min_periods=min_periods
    )
    mean_excess = float(excess.mean())
    if annualize:
        return mean_excess * float(periods_per_year)
    return mean_excess


def compute_tracking_error(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series | None,
    *,
    periods_per_year: int = 252,
    annualize: bool = True,
    min_periods: int = 2,
) -> float:
    """Tracking error: sample std of active returns ``R_p - R_b``.

    Uses ``ddof=1``. When ``annualize`` is True, scales by
    ``sqrt(periods_per_year)`` (same convention as ``compute_volatility``).
    Perfect tracking (zero active-return variance) yields ``0.0``.
    """
    excess = compute_excess_returns(
        portfolio_returns, benchmark_returns, min_periods=min_periods
    )
    te = float(excess.std(ddof=1))
    if not np.isfinite(te):
        raise EmptySeriesError("tracking error undefined for given returns")
    if annualize:
        te *= float(np.sqrt(periods_per_year))
    return te


def _weights_to_series(weights: pd.Series | dict[str, float]) -> pd.Series:
    """Normalize weight input to a float Series indexed by ticker."""
    if isinstance(weights, dict):
        series = pd.Series(weights, dtype=float)
    else:
        series = weights.astype(float)
    if series.empty:
        raise EmptySeriesError("weights are empty")
    return series


def compute_hhi(weights: pd.Series | dict[str, float]) -> float:
    """Herfindahl-Hirschman Index of portfolio concentration: ``Σ w_i²``.

    Weights are portfolio fractions (typically summing to 1). Equal weights of
    ``n`` assets → ``1/n``; a single 100% holding → ``1.0``.
    """
    w = _weights_to_series(weights)
    return float((w ** 2).sum())


def compute_return_contributions(
    weights: pd.Series | dict[str, float],
    asset_returns: pd.Series | dict[str, float],
) -> dict[str, float]:
    """Per-asset contribution to portfolio return: ``c_i = w_i * r_i``.

    Contributions sum to the portfolio return ``Σ w_i r_i``. Missing tickers
    in either mapping raise ``KeyError``.
    """
    w = _weights_to_series(weights)
    if isinstance(asset_returns, dict):
        r = pd.Series(asset_returns, dtype=float)
    else:
        r = asset_returns.astype(float)
    if r.empty:
        raise EmptySeriesError("asset returns are empty")

    missing = sorted(set(w.index.astype(str)) - set(map(str, r.index)))
    if missing:
        raise KeyError(f"missing returns for tickers: {missing}")

    r_aligned = r.reindex(w.index).astype(float)
    contrib = w * r_aligned
    return {str(ticker): float(value) for ticker, value in contrib.items()}


def compute_risk_contributions(
    weights: pd.Series | dict[str, float],
    returns: pd.DataFrame,
    *,
    periods_per_year: int = 252,
    annualize: bool = True,
) -> dict[str, float]:
    """Euler risk contributions to portfolio volatility.

    With covariance ``Σ`` of asset returns and weights ``w``, portfolio
    volatility is ``σ_p = sqrt(w' Σ w)``. Component contribution for asset
    ``i`` is ``CTR_i = w_i * (Σ w)_i / σ_p``. Contributions sum to ``σ_p``.

    ``returns`` has tickers as columns. Sample covariance uses ``ddof=1``.
    When ``annualize`` is True, ``Σ`` is scaled by ``periods_per_year`` so
    contributions are in annualized-vol units (same convention as
    ``compute_volatility``).
    """
    w = _weights_to_series(weights)
    if returns.empty:
        raise EmptySeriesError("returns frame is empty")

    missing = sorted(set(w.index.astype(str)) - set(map(str, returns.columns)))
    if missing:
        raise KeyError(f"missing return columns for tickers: {missing}")

    frame = returns.loc[:, w.index].astype(float).dropna(how="any")
    if len(frame) < 2:
        raise EmptySeriesError(
            f"returns too short for risk contributions: len={len(frame)}"
        )

    cov = frame.cov(ddof=1)
    if annualize:
        cov = cov * float(periods_per_year)

    sigma_w = cov.to_numpy() @ w.to_numpy()
    var_p = float(w.to_numpy() @ sigma_w)
    if not np.isfinite(var_p) or var_p <= 0.0 or np.isclose(var_p, 0.0):
        raise EmptySeriesError("portfolio variance is zero; risk contributions undefined")

    sigma_p = float(np.sqrt(var_p))
    ctr = w.to_numpy() * sigma_w / sigma_p
    return {str(ticker): float(value) for ticker, value in zip(w.index, ctr, strict=True)}


def compute_max_drawdown(prices: pd.Series) -> float:
    """Maximum drawdown as a negative fraction of peak (e.g. ``-0.25`` for -25%).

    Empty series raises ``EmptySeriesError``.
    """
    if prices.empty:
        raise EmptySeriesError("prices series is empty")
    cumulative_max = prices.cummax()
    drawdowns = prices / cumulative_max - 1.0
    return float(drawdowns.min())


def compute_equity_curve(
    holdings: pd.DataFrame,
    prices: pd.DataFrame,
) -> pd.Series:
    """Mark-to-market portfolio equity over time from holdings + price history.

    ``holdings`` must include columns ``ticker`` and ``quantity``.
    ``prices`` is a DataFrame with tickers as columns and timestamps as index
    (close prices). Rows with any missing required ticker price are dropped.

    Returns a Series ``equity[t] = Σ quantity_i * price_i[t]``.
    """
    required = {"ticker", "quantity"}
    missing = required - set(holdings.columns)
    if missing:
        raise ValueError(f"holdings missing columns: {sorted(missing)}")
    if holdings.empty:
        raise EmptySeriesError("holdings are empty")
    if prices.empty:
        raise EmptySeriesError("prices frame is empty")

    quantities = (
        holdings.groupby("ticker", sort=False)["quantity"].sum().astype(float)
    )
    missing_cols = sorted(set(quantities.index.astype(str)) - set(map(str, prices.columns)))
    if missing_cols:
        raise KeyError(f"missing price columns for tickers: {missing_cols}")

    aligned = prices.loc[:, quantities.index].astype(float).dropna(how="any")
    if aligned.empty:
        raise EmptySeriesError("no overlapping price history for equity curve")

    equity = aligned.mul(quantities, axis=1).sum(axis=1)
    equity.name = "equity"
    return equity


def compute_cumulative_returns(equity: pd.Series) -> pd.Series:
    """Cumulative simple returns from an equity (or price) level series.

    ``cum[t] = equity[t] / equity[t0] - 1``. First observation is 0.0.
    """
    if equity.empty:
        raise EmptySeriesError("equity series is empty")
    base = float(equity.iloc[0])
    if base == 0.0:
        raise ValueError("equity base level must be non-zero")
    cumulative = equity.astype(float) / base - 1.0
    cumulative.name = equity.name or "cumulative_return"
    return cumulative


# Synthetic ticker/sector keys for portfolio ``cash_balance`` in exposures.
CASH_TICKER = "CASH"
CASH_SECTOR = "Cash"


def compute_exposures(
    holdings: pd.DataFrame,
    prices: pd.Series,
    *,
    cash_balance: float = 0.0,
) -> dict[str, dict[str, float]]:
    """Compute portfolio weights by ticker, sector, and asset type.

    ``holdings`` must include columns ``ticker``, ``quantity``, and optionally
    ``sector`` and ``type`` (``AssetType`` value strings such as ``ETF``,
    ``STOCK``, ``BOND``, ``CRYPTO``). ``prices`` is indexed by ticker (latest
    mark price). Optional ``cash_balance`` (portfolio cash in base currency) is
    included as weight under ticker ``CASH`` / sector ``Cash`` / type ``CASH``.

    Returns ``{"by_asset": {...}, "by_sector": {...}, "by_type": {...}}`` with
    each map's weights summing to 1.0 when total market value (holdings + cash)
    is positive. Non-positive total raises ``ZeroMarketValueError``. Missing
    ``sector`` / ``type`` columns default to ``"Unknown"`` so legacy ETF/STOCK
    callers keep working.
    """
    cash = float(cash_balance)
    if cash < 0:
        raise ValueError("cash_balance must be non-negative")

    required = {"ticker", "quantity"}
    missing = required - set(holdings.columns)
    if missing:
        raise ValueError(f"holdings missing columns: {sorted(missing)}")
    if holdings.empty:
        if cash > 0:
            return {
                "by_asset": {CASH_TICKER: 1.0},
                "by_sector": {CASH_SECTOR: 1.0},
                "by_type": {CASH_TICKER: 1.0},
            }
        return {"by_asset": {}, "by_sector": {}, "by_type": {}}

    frame = holdings.copy()
    if "sector" not in frame.columns:
        frame["sector"] = "Unknown"
    if "type" not in frame.columns:
        frame["type"] = "Unknown"

    frame = frame.set_index("ticker", drop=False)
    missing_prices = sorted(set(frame.index) - set(prices.index))
    if missing_prices:
        raise KeyError(f"missing prices for tickers: {missing_prices}")

    frame["price"] = prices.reindex(frame.index).astype(float)
    frame["market_value"] = frame["quantity"].astype(float) * frame["price"]
    invested = float(frame["market_value"].sum())
    total = invested + cash
    if not np.isfinite(total) or total <= 0:
        raise ZeroMarketValueError(
            "total portfolio market value must be positive"
        )

    by_asset = {
        str(ticker): float(value / total)
        for ticker, value in frame["market_value"].items()
    }
    by_sector_series = frame.groupby("sector", sort=True)["market_value"].sum() / total
    by_sector = {str(sector): float(weight) for sector, weight in by_sector_series.items()}
    by_type_series = frame.groupby("type", sort=True)["market_value"].sum() / total
    by_type = {str(asset_type): float(weight) for asset_type, weight in by_type_series.items()}
    if cash > 0:
        by_asset[CASH_TICKER] = float(cash / total)
        by_sector[CASH_SECTOR] = by_sector.get(CASH_SECTOR, 0.0) + float(cash / total)
        by_type[CASH_TICKER] = by_type.get(CASH_TICKER, 0.0) + float(cash / total)
    return {"by_asset": by_asset, "by_sector": by_sector, "by_type": by_type}
