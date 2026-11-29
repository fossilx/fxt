import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="examples/p02_cusum")


@app.cell
def _():
    from datetime import datetime, time, timedelta, timezone

    import marimo as mo
    import plotly.graph_objects as go
    import polars as pl
    from plotly.subplots import make_subplots

    from fxt.research_v1.plotting import COLORS, add_event_markers, add_price, gap_breaks, with_close_time
    from fxt.research_v1.samplers import CUSUMSampler
    from fxt.services import get_lake
    from fxtapps.research.examples.common.lake import LakeSelection, choices
    from fxtapps.research.examples.p02_cusum import PROJECT

    UTC = timezone.utc
    return (
        COLORS,
        CUSUMSampler,
        LakeSelection,
        PROJECT,
        UTC,
        add_event_markers,
        add_price,
        choices,
        datetime,
        gap_breaks,
        get_lake,
        go,
        make_subplots,
        mo,
        pl,
        time,
        timedelta,
        with_close_time,
    )


@app.cell(hide_code=True)
def _(PROJECT, mo):
    mo.md(rf"""
    # {PROJECT.key}: the CUSUM sampler

    A **sampler** decides *when* something is worth looking at. Instead of a row every hour, it
    emits an **event** only after price has moved "enough". CUSUM measures "enough" in units of
    recent volatility:

    $$z_t = \frac{{r_t}}{{\sigma_{{t-1}}}}, \qquad
      S^+_t = \max(0,\ S^+_{{t-1}} + z_t), \qquad
      S^-_t = \min(0,\ S^-_{{t-1}} + z_t)$$

    where $r_t$ is the bar's log return and $\sigma_{{t-1}}$ an EWMA volatility through the previous bar.
    When $S^+ > h$ an **up** event fires (when $S^- < -h$, a **down** event), and both sums reset to 0.
    Small back-and-forth moves cancel out; a run of moves the same way adds up.

    ```python
    sampler = CUSUMSampler(h=3)
    events  = sampler.sample(bars, symbol="EURJPY")   # -> Events: event_id, t0, direction, price_t0 (+ ret, z, vol)
    trace   = sampler.trace(bars)                     # per bar: z, s_up, s_dn, direction (what's plotted below)
    ```
    """)
    return


@app.cell
def _(get_lake):
    lake = get_lake()
    return (lake,)


@app.cell
def _(choices, lake, mo):
    _opts = choices(lake, "source", "derived")
    source = mo.ui.dropdown(options=_opts, value=_opts[0] if _opts else None, label="source")
    return (source,)


@app.cell
def _(choices, lake, mo, source):
    _opts = choices(lake, "market", "derived", source=source.value) if source.value else []
    market = mo.ui.dropdown(options=_opts, value=_opts[0] if _opts else None, label="market")
    return (market,)


@app.cell
def _(choices, lake, market, mo, source):
    _opts = choices(lake, "symbol", "derived", source=source.value, market=market.value) if market.value else []
    symbol = mo.ui.dropdown(options=_opts, value=_opts[0] if _opts else None, label="symbol", searchable=True)
    return (symbol,)


@app.cell
def _(choices, lake, market, mo, source, symbol):
    _opts = (
        choices(lake, "interval", "derived", source=source.value, market=market.value, symbol=symbol.value)
        if symbol.value else []
    )
    interval = mo.ui.dropdown(
        options=_opts, value="1HOUR" if "1HOUR" in _opts else (_opts[0] if _opts else None), label="bar interval"
    )
    return (interval,)


@app.cell
def _(choices, interval, lake, market, mo, source, symbol):
    _opts = (
        [str(y) for y in choices(lake, "year", "derived", source=source.value, market=market.value,
                                 symbol=symbol.value, interval=interval.value)]
        if interval.value else []
    )
    years = mo.ui.multiselect(options=_opts, value=_opts[-1:], label="year(s)")
    return (years,)


@app.cell
def _(interval, market, mo, source, symbol, years):
    mo.vstack([
        mo.md("### Data"),
        mo.hstack([source, market, symbol], justify="start", gap=2),
        mo.hstack([interval, years], justify="start", gap=2),
    ])
    return


@app.cell
def _(LakeSelection, interval, lake, market, mo, pl, source, symbol, years):
    mo.stop(not (symbol.value and interval.value and years.value), mo.md("_Pick a symbol, interval and year(s)._"))

    sel = LakeSelection(
        layer="derived", source=source.value, market=market.value, symbols=(symbol.value,),
        interval=interval.value, years=tuple(sorted(int(y) for y in years.value)),
    )
    # the sampler only needs bar open time + mid prices
    bars = (
        sel.scan(lake, keys=False)
        .select("time", "mid_open", "mid_high", "mid_low", "mid_close")
        .sort("time")
        .collect()
    )
    active_days = bars["time"].dt.date().n_unique()
    mo.md(f"**{sel.label()}**: {bars.height:,} bars over {active_days} active days, "
          f"{bars['time'].min():%Y-%m-%d} → {bars['time'].max():%Y-%m-%d}")
    return active_days, bars, sel


@app.cell
def _(bars, mo, timedelta):
    _first, _last = bars["time"].min().date(), bars["time"].max().date()
    h = mo.ui.slider(1.0, 6.0, step=0.25, value=3.0, label="threshold h", show_value=True)
    vol_span = mo.ui.slider(6, 120, step=6, value=24, label="vol span (bars)", show_value=True)
    vol_warmup = mo.ui.slider(0, 120, step=6, value=24, label="vol warmup (bars)", show_value=True)
    window = mo.ui.date_range(
        start=_first, stop=_last, value=(_first, min(_first + timedelta(days=13), _last)), label="plot window"
    )
    mo.vstack([
        mo.md("### CUSUM settings"),
        mo.hstack([h, vol_span, vol_warmup], justify="start", gap=2),
        window,
    ])
    return h, vol_span, vol_warmup, window


@app.cell
def _(CUSUMSampler, bars, h, interval, sel, timedelta, vol_span, vol_warmup):
    _iv = {"1MIN": timedelta(minutes=1), "5MIN": timedelta(minutes=5), "15MIN": timedelta(minutes=15),
           "30MIN": timedelta(minutes=30), "1HOUR": timedelta(hours=1)}.get(interval.value, timedelta(hours=1))
    sampler = CUSUMSampler(h=h.value, vol_span=vol_span.value, vol_warmup=vol_warmup.value, interval=_iv)
    events = sampler.sample(bars, symbol=sel.symbols[0])
    trace = sampler.trace(bars)
    return events, sampler, trace


@app.cell(hide_code=True)
def _(active_days, events, mo, sampler):
    _up = int((events.frame["direction"] == 1).sum())
    mo.md(f"""
    ## Events

    `{sampler.label}`: **{len(events):,} events** ({_up:,} up / {len(events) - _up:,} down),
    **{len(events) / max(active_days, 1):.2f} per active day**.

    Top panel: price, with a triangle at each event (at the close of the bar that fired).
    Middle: the two running sums, and the ±h lines they have to cross.
    Bottom: each bar's z. Hover over anything for values.
    """)
    return


@app.cell
def _(
    COLORS,
    UTC,
    add_event_markers,
    add_price,
    bars,
    datetime,
    events,
    gap_breaks,
    go,
    h,
    make_subplots,
    pl,
    sampler,
    time,
    timedelta,
    trace,
    window,
    with_close_time,
):
    _lo = datetime.combine(window.value[0], time(), UTC)
    _hi = datetime.combine(window.value[1], time(), UTC) + timedelta(days=1)
    _b = with_close_time(bars, sampler.interval).filter(pl.col("t").is_between(_lo, _hi))
    _tr = trace.filter(pl.col("t").is_between(_lo, _hi))
    _ev = events.between(_lo, _hi).frame

    _fig = make_subplots(rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.03, row_heights=[0.55, 0.3, 0.15])

    # row 1: price + events (the plotting helpers draw on the first subplot)
    add_price(_fig, _b, price=sampler.price)
    add_event_markers(_fig, _ev, hover_cols=["event_id", "direction", "ret", "z", "vol"])

    # row 2: the accumulators
    _x = _tr["t"].to_list()
    _fig.add_trace(go.Scatter(x=_x, y=_tr["s_up"].to_list(), name="S⁺", mode="lines",
                              line=dict(color=COLORS["up"], width=1.3, shape="hv")), row=2, col=1)
    _fig.add_trace(go.Scatter(x=_x, y=_tr["s_dn"].to_list(), name="S⁻", mode="lines",
                              line=dict(color=COLORS["down"], width=1.3, shape="hv")), row=2, col=1)
    for _lvl in (h.value, -h.value):
        _fig.add_hline(y=_lvl, line_dash="dash", line_color="#888", row=2, col=1,
                       annotation_text=f"{_lvl:+g}", annotation_position="right")
    _f = _tr.filter(pl.col("direction") != 0)
    _fig.add_trace(go.Scatter(
        x=_f["t"].to_list(),
        y=pl.select(pl.when(_f["direction"] == 1).then(_f["s_up"]).otherwise(_f["s_dn"])).to_series().to_list(),
        mode="markers", name="fire", marker=dict(color="#333", size=6, symbol="circle-open"),
    ), row=2, col=1)

    # row 3: z per bar
    _fig.add_trace(go.Bar(
        x=_x, y=_tr["z"].to_list(), name="z",
        marker_color=[COLORS["up"] if (v or 0) >= 0 else COLORS["down"] for v in _tr["z"].to_list()],
        opacity=0.6,
    ), row=3, col=1)

    _fig.update_layout(template="plotly_white", height=760, hovermode="x unified", bargap=0,
                       title=f"{events.symbol} · {sampler.label} · {len(_ev)} events in window",
                       legend=dict(orientation="h", y=1.04, x=0), margin=dict(l=60, r=40, t=80, b=30))
    _fig.update_yaxes(title_text=sampler.price, row=1, col=1)
    _fig.update_yaxes(title_text="cum. z", row=2, col=1)
    _fig.update_yaxes(title_text="z", row=3, col=1)
    _fig.update_xaxes(rangebreaks=gap_breaks(_b["t"]))
    _fig
    return


@app.cell
def _(events, mo):
    mo.vstack([
        mo.md("**Events table.** Core columns first (shared by every sampler), then CUSUM's extras."),
        mo.ui.table(events.frame, page_size=10, selection=None),
    ])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Over the whole selection

    Event counts by month, and how the threshold trades frequency against size:
    a higher `h` waits for a bigger cumulative move, so there are fewer events.
    """)
    return


@app.cell
def _(COLORS, events, go, pl):
    _m = (
        events.frame.group_by(pl.col("t0").dt.truncate("1mo").alias("month"), "direction")
        .len().sort("month")
    )
    _fig = go.Figure()
    for _d, _name, _c in ((1, "up", COLORS["up"]), (-1, "down", COLORS["down"])):
        _s = _m.filter(pl.col("direction") == _d)
        _fig.add_trace(go.Bar(x=_s["month"].to_list(), y=_s["len"].to_list(), name=_name, marker_color=_c))
    _fig.update_layout(template="plotly_white", barmode="stack", height=320, title="events per month",
                       margin=dict(l=60, r=20, t=50, b=30))
    _fig
    return


@app.cell
def _(CUSUMSampler, active_days, bars, mo, pl, sampler):
    _rows = []
    for _h in (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 5.0, 6.0):
        _ev = CUSUMSampler(h=_h, vol_span=sampler.vol_span, vol_warmup=sampler.vol_warmup,
                           interval=sampler.interval).sample(bars).frame
        _rows.append({
            "h": _h,
            "events": _ev.height,
            "per_active_day": round(_ev.height / max(active_days, 1), 2),
            "median_hours_between": (
                round(_ev["t0"].diff().dt.total_minutes().median() / 60, 1) if _ev.height > 1 else None
            ),
            "median_abs_z_at_fire": round(_ev["z"].abs().median(), 2) if _ev.height else None,
        })
    mo.vstack([mo.md("**Threshold sweep** (other settings as above)"), pl.DataFrame(_rows)])
    return


if __name__ == "__main__":
    app.run()
