import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="manual/p01_sr_zones")


@app.cell
def _():
    import marimo as mo
    import numpy as np
    import plotly.graph_objects as go
    import polars as pl

    from fxt.services import get_lake
    from fxtapps.research.examples.common.lake import choices
    from fxtapps.research.manual.common.bars import atr, load_bars
    from fxtapps.research.manual.common.pivots import zigzag
    from fxtapps.research.manual.p01_sr_zones import PROJECT
    from fxtapps.research.manual.p01_sr_zones.sr import random_zones, zone_tests, zones_at
    return (PROJECT, atr, choices, get_lake, go, load_bars, mo, np, pl, random_zones, zigzag, zone_tests,
            zones_at)


@app.cell(hide_code=True)
def _(PROJECT, mo):
    mo.md(rf"""
    # {PROJECT.key}: support/resistance zones

    1. **Pivots**: zigzag swing highs/lows. A pivot only counts from the bar where price had
       reversed by the threshold (its *confirmation*), not from the peak itself.
    2. **Zones**: pivot prices known at bar `as_of`, merged while within `width` of each other,
       at least 2 touches, ranked by recency-weighted touch count.
    3. **Tests**: after `as_of`, the first time price comes back into each zone: did it bounce
       (`held`) or close through (`broke`)? Same test on random zones of the same widths.
    """)
    return


@app.cell
def _(get_lake):
    lake = get_lake()
    return (lake,)


@app.cell
def _(choices, lake, mo):
    _opts = choices(lake, "symbol", "derived", source="dukascopy", market="forex")
    symbol = mo.ui.dropdown(options=_opts, value=_opts[0] if _opts else None, label="symbol", searchable=True)
    return (symbol,)


@app.cell
def _(choices, lake, mo, symbol):
    _opts = choices(lake, "interval", "derived", source="dukascopy", market="forex",
                    symbol=symbol.value) if symbol.value else []
    interval = mo.ui.dropdown(options=_opts, value="1HOUR" if "1HOUR" in _opts else (_opts[0] if _opts else None),
                              label="bar interval")
    return (interval,)


@app.cell
def _(choices, interval, lake, mo, symbol):
    _opts = [str(y) for y in choices(lake, "year", "derived", source="dukascopy", market="forex",
                                     symbol=symbol.value, interval=interval.value)] if interval.value else []
    years = mo.ui.multiselect(options=_opts, value=_opts[-2:], label="year(s)")
    return (years,)


@app.cell
def _(mo):
    mode = mo.ui.dropdown(options=["atr", "pct"], value="atr", label="zigzag threshold")
    thr_atr = mo.ui.slider(1.0, 10.0, step=0.5, value=4.0, label="ATR multiple", show_value=True)
    thr_pct = mo.ui.slider(0.1, 3.0, step=0.1, value=0.5, label="percent", show_value=True)
    width = mo.ui.slider(0.1, 2.0, step=0.1, value=0.5, label="zone width (x ATR)", show_value=True)
    react = mo.ui.slider(0.25, 3.0, step=0.25, value=1.0, label="react (x ATR)", show_value=True)
    as_of = mo.ui.slider(0.1, 0.95, step=0.01, value=0.6, label="as_of (fraction of data)", show_value=True)
    return as_of, mode, react, thr_atr, thr_pct, width


@app.cell
def _(as_of, interval, mo, mode, react, symbol, thr_atr, thr_pct, width, years):
    mo.vstack([
        mo.md("### Data and settings"),
        mo.hstack([symbol, interval, years], justify="start", gap=2),
        mo.hstack([mode, thr_atr, thr_pct], justify="start", gap=2),
        mo.hstack([width, react, as_of], justify="start", gap=2),
    ])
    return


@app.cell
def _(atr, interval, lake, load_bars, mo, symbol, years):
    mo.stop(not (symbol.value and interval.value and years.value), mo.md("_Pick a symbol, interval and year(s)._"))
    bars = load_bars(lake, symbol.value, interval.value, [int(y) for y in years.value])
    a = atr(bars, span=14)
    mo.md(f"**{symbol.value} {interval.value}**: {bars.height:,} bars, "
          f"{bars['time'].min():%Y-%m-%d} → {bars['time'].max():%Y-%m-%d}")
    return a, bars


@app.cell
def _(bars, mode, thr_atr, thr_pct, zigzag):
    piv = (zigzag(bars, atr_mult=thr_atr.value) if mode.value == "atr"
           else zigzag(bars, pct=thr_pct.value / 100))
    return (piv,)


@app.cell
def _(a, as_of, bars, piv, width, zones_at):
    t_as_of = int(as_of.value * (bars.height - 1))
    zones = zones_at(piv, t_as_of, width=width.value * a[t_as_of])
    return t_as_of, zones


@app.cell
def _(bars, go, pl, piv, t_as_of, zones):
    _lo, _hi = max(0, t_as_of - 600), min(bars.height, t_as_of + 300)
    _b = bars.slice(_lo, _hi - _lo)
    _fig = go.Figure()
    _fig.add_trace(go.Scatter(x=_b["time"], y=_b["close"], mode="lines", name="close",
                              line={"width": 1, "color": "#555"}))
    _p = piv.filter(pl.col("idx").is_between(_lo, _hi - 1))
    for _k, _name, _c in ((1, "swing high", "#d62728"), (-1, "swing low", "#2ca02c")):
        _s = _p.filter(pl.col("kind") == _k)
        _fig.add_trace(go.Scatter(x=_s["time"], y=_s["price"], mode="markers", name=_name,
                                  marker={"color": _c, "size": 7}))
    for _z in zones.head(8).iter_rows(named=True):
        _fig.add_hrect(y0=_z["low"], y1=_z["high"], fillcolor="#1f77b4", opacity=0.15 + 0.05 * min(_z["touches"], 6),
                       line_width=0)
    _fig.add_vline(x=bars["time"][t_as_of], line_dash="dot", line_color="#888")
    _fig.update_layout(template="plotly_white", height=480, title="top 8 zones known at the dotted line",
                       margin={"l": 60, "r": 20, "t": 50, "b": 30})
    _fig
    return


@app.cell
def _(mo, zones):
    mo.vstack([mo.md(f"**{zones.height} zones** at as_of, best first"), mo.ui.table(zones, page_size=10, selection=None)])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Do zones hold more than random levels?

    Walk `as_of` forward every `step` bars. At each stop: the top `k` zones, and `k` random zones of
    the same widths placed in the price range of the last `lookback` bars. Test each over the next
    `horizon` bars. Pooled held/broke counts below. Nothing here is out of sample yet:
    pick the settings on early years, then report later ones.
    """)
    return


@app.cell
def _(mo):
    step = mo.ui.slider(24, 480, step=24, value=120, label="step (bars)", show_value=True)
    horizon = mo.ui.slider(24, 720, step=24, value=240, label="horizon (bars)", show_value=True)
    top_k = mo.ui.slider(1, 10, step=1, value=4, label="top k zones", show_value=True)
    mo.hstack([step, horizon, top_k], justify="start", gap=2)
    return horizon, step, top_k


@app.cell
def _(a, bars, horizon, pl, piv, random_zones, react, step, top_k, width, zone_tests, zones_at):
    _close = bars["close"].to_numpy()
    _rows = []
    for _i, _t in enumerate(range(500, bars.height - horizon.value, step.value)):
        _z = zones_at(piv, _t, width=width.value * a[_t]).head(top_k.value)
        if _z.is_empty():
            continue
        _rz = random_zones(_z, _close[_t - 500:_t].min(), _close[_t - 500:_t].max(), seed=_i)
        for _kind, _zz in (("zones", _z), ("random", _rz)):
            _r = zone_tests(bars, _zz, _t + 1, _t + 1 + horizon.value, scale=a, react=react.value)
            _rows.append(_r.with_columns(pl.lit(_kind).alias("kind"), pl.lit(_t).alias("as_of")))
    walk = pl.concat(_rows) if _rows else pl.DataFrame()
    return (walk,)


@app.cell
def _(mo, pl, walk):
    mo.stop(walk.is_empty(), mo.md("_Not enough data for the walk-forward._"))
    _s = (
        walk.filter(pl.col("outcome").is_in(["held", "broke"]))
        .group_by("kind").agg(
            pl.len().alias("resolved_tests"),
            (pl.col("outcome") == "held").mean().round(3).alias("held_rate"),
            pl.col("bars_to_outcome").median().alias("median_bars"),
        ).sort("kind")
    )
    _all = walk.group_by("kind", "outcome").len().sort("kind", "outcome")
    mo.vstack([mo.md("**Held rate, zones vs random**"), _s, mo.md("All outcomes"), _all])
    return


if __name__ == "__main__":
    app.run()
