import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="CUSUM + triple barrier")


@app.cell
def _():
    from datetime import date, datetime, time, timedelta, timezone

    import marimo as mo
    import numpy as np
    import plotly.graph_objects as go
    import polars as pl

    from fxt.research_v1 import plotting
    from fxt.research_v1.labelers import TripleBarrierLabeler
    from fxt.research_v1.samplers import CUSUMSampler

    UTC = timezone.utc
    return (
        CUSUMSampler,
        TripleBarrierLabeler,
        UTC,
        datetime,
        go,
        mo,
        np,
        pl,
        plotting,
        time,
        timedelta,
    )


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # CUSUM sampling + triple-barrier labeling

    ```
    bars ──► Sampler.sample() ──► Events ──► Labeler.label() ──► Labels ──► .with_side() ──► outcome
                  (CUSUM)          .plot()     (triple barrier)    .plot()
                                                                   .plot_event()
    ```

    Change any control and everything below it recomputes.
    Runs on synthetic data by default. Set `USE_LAKE = True` in the data cell to use real bars.
    """)


@app.cell
def _():
    SOURCE = "dukascopy"
    MARKET = "forex"
    SYMBOL = "EURJPY"
    INTERVAL = "TICK"

    return (SYMBOL,)


@app.cell
def _(UTC, datetime, np, pl, timedelta):
    USE_LAKE = False


    def synthetic_fx_bars(weeks=8, seed=7, start_price=160.0):
        """Random walk with fat tails on the FX week (Sun 22:00 -> Fri 22:00 UTC)."""
        rng = np.random.default_rng(seed)
        start = datetime(2024, 3, 3, 22, tzinfo=UTC)  # a Sunday
        t = pl.datetime_range(start, start + timedelta(weeks=weeks), "1m", eager=True, time_zone="UTC")
        wd, hr = t.dt.weekday(), t.dt.hour()
        t = t.filter(~(((wd == 5) & (hr >= 22)) | (wd == 6) | ((wd == 7) & (hr < 22))))
        close = start_price * np.exp(np.cumsum(rng.standard_t(4, len(t)) * 0.00012))
        wick = np.abs(rng.normal(0, 0.00005, len(t))) * start_price
        m1 = (
            pl.DataFrame({"time": t, "mid_close": close})
            .with_columns(pl.col("mid_close").shift(1).fill_null(close[0]).alias("mid_open"))
            .with_columns(
                (pl.max_horizontal("mid_open", "mid_close") + wick).alias("mid_high"),
                (pl.min_horizontal("mid_open", "mid_close") - wick).alias("mid_low"),
            )
            .select("time", "mid_open", "mid_high", "mid_low", "mid_close")
        )
        h1 = m1.group_by_dynamic("time", every="1h").agg(
            pl.col("mid_open").first(), pl.col("mid_high").max(), pl.col("mid_low").min(), pl.col("mid_close").last()
        )
        return m1, h1


    def lake_bars(symbol, interval, years, root="data/lake/derived/source=dukascopy/market=forex"):
        """Adjust `root` / the glob to your lake layout."""
        cols = ["time", "mid_open", "mid_high", "mid_low", "mid_close"]
        files = [f"{root}/symbol={symbol}/interval={interval}/year={y}/*.parquet" for y in years]
        return pl.concat([pl.read_parquet(f, columns=cols, hive_partitioning=False) for f in files]).sort("time")


    if USE_LAKE:
        SYMBOL, YEARS = "EURJPY", [2023]
        h1 = lake_bars(SYMBOL, "1HOUR", YEARS)
        m1 = lake_bars(SYMBOL, "1MIN", YEARS)
    else:
        SYMBOL = "SYNTH"
        m1, h1 = synthetic_fx_bars()
    return SYMBOL, h1, m1


app._unparsable_cell(
    r"""
    #from fxt.data.paths import Lake
    from fxt.services import get_lake()

    lake = get_lake()
    lake.derived.path(source="dukascopy", market="forex", symbol="")
    """,
    name="_",
)


@app.cell(hide_code=True)
def _(SYMBOL, h1, m1, mo):
    mo.md(f"""
    ## 1. Bars

    **{SYMBOL}**: {h1.height:,} hourly bars, {m1.height:,} minute bars,
    {h1["time"].min():%Y-%m-%d} → {h1["time"].max():%Y-%m-%d}.

    - `h1` (hourly): CUSUM runs on these, and they set barrier widths (vol) and the vertical-barrier clock.
    - `m1` (1MIN): the labeler scans these for the first barrier touch.
    """)


@app.cell
def _(h1, mo):
    _first = h1["time"].min().date()
    _last = h1["time"].max().date()
    _week_end = min(_first.fromordinal(_first.toordinal() + 12), _last)

    h_slider = mo.ui.slider(1.5, 6.0, step=0.5, value=3.0, label="CUSUM h", show_value=True)
    k_slider = mo.ui.slider(0.25, 3.0, step=0.25, value=1.0, label="barrier k", show_value=True)
    n_slider = mo.ui.slider(12, 120, step=12, value=48, label="vertical N (hours)", show_value=True)
    side_radio = mo.ui.radio(options=["follow", "fade"], value="follow", label="side rule", inline=True)
    window = mo.ui.date_range(start=_first, stop=_last, value=(_first.fromordinal(_first.toordinal() + 7), _week_end), label="plot window")
    clip_switch = mo.ui.switch(label="clip boxes at exit", value=False)
    bands_switch = mo.ui.switch(label="show bands", value=True)

    mo.vstack([
        mo.md("### Controls"),
        mo.hstack([h_slider, k_slider, n_slider], justify="start", gap=2),
        mo.hstack([side_radio, window], justify="start", gap=2),
        mo.hstack([clip_switch, bands_switch], justify="start", gap=2),
    ])
    return (
        bands_switch,
        clip_switch,
        h_slider,
        k_slider,
        n_slider,
        side_radio,
        window,
    )


@app.cell
def _(UTC, datetime, time, timedelta, window):
    # date picker gives dates; the plots want UTC datetimes covering whole days
    start = datetime.combine(window.value[0], time(), UTC)
    end = datetime.combine(window.value[1], time(), UTC) + timedelta(days=1)
    return end, start


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 2. Sampler: CUSUM

    CUSUM decides **when** something is worth looking at. Each hourly return is divided by recent
    volatility (`z`). The sampler keeps running sums of upward and downward `z` and fires an event
    when either passes `h`, then resets both. Hover over a marker to see `ret`, `z` and `vol`.
    """)


@app.cell
def _(CUSUMSampler, SYMBOL, h1, h_slider):
    sampler = CUSUMSampler(h=h_slider.value)
    events = sampler.sample(h1, symbol=SYMBOL)
    return (events,)


@app.cell
def _(end, events, h1, mo, start):
    _fig = events.plot(h1, start=start, end=end)
    _fig.update_layout(height=450)
    mo.vstack([mo.md(f"**{len(events)} events** in the full data"), _fig, events.frame])


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### How `h` changes the event count
    Higher `h` gives fewer, larger moves.
    """)


@app.cell
def _(CUSUMSampler, h1, pl):
    pl.DataFrame(
        [{"h": _h, "events": len(CUSUMSampler(h=_h).sample(h1))} for _h in (2, 2.5, 3, 4, 5)]
    ).with_columns((pl.col("events") / (h1.height / 24)).round(2).alias("per_trading_day"))


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 3. Labeler: triple barrier

    Each event gets three barriers:

    - **upper** = `price_t0 · exp(+k·√N·vol)`
    - **lower** = `price_t0 · exp(−k·√N·vol)`
    - **vertical** = the close of the hourly bar `N` bars later (weekends don't count)

    Whichever price touches first (scanned on 1MIN bars) is the `touch`.
    The dotted bands show where the barriers would sit for an entry at every bar close.
    """)


@app.cell
def _(TripleBarrierLabeler, events, h1, k_slider, m1, n_slider, side_radio):
    labeler = TripleBarrierLabeler(k=k_slider.value, vertical_bars=n_slider.value)
    labels = labeler.label(events, h1, fine_bars=m1)
    sided = labels.with_side(side_radio.value)
    return labeler, labels, sided


@app.cell
def _(bands_switch, clip_switch, end, h1, mo, sided, start):
    _fig = sided.plot(h1, start=start, end=end, clip_at_exit=clip_switch.value, bands=bands_switch.value)
    _fig.update_layout(height=600)
    _counts = sided.frame.group_by("outcome").len().sort("outcome")
    mo.vstack([_fig, mo.md("**Outcomes (all events)**"), _counts])


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### Barrier width over time
    It's `2·k·√N·vol`, so it follows volatility directly.
    """)


@app.cell
def _(go, h1, labeler, plotting):
    _b = labeler.bands(h1).drop_nulls()
    _fig = go.Figure(go.Scatter(x=_b["t"].to_list(), y=((_b["upper"] / _b["lower"] - 1) * 100).to_list(), mode="lines"))
    _fig.update_layout(template="plotly_white", title="Barrier width (% of price)", yaxis_title="%", height=300)
    _fig.update_xaxes(rangebreaks=plotting.gap_breaks(_b["t"]))
    _fig


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ### One event up close
    The 1MIN path the labeler actually scanned, inside the event's box.
    """)


@app.cell
def _(mo, pl, sided):
    _f = sided.frame.filter(pl.col("vertical_time").is_not_null()).sort("t0")
    _options = {f"{r['t0']:%Y-%m-%d %H:%M} · {r['outcome']:>7} · {r['event_id']}": r["event_id"] for r in _f.iter_rows(named=True)}
    event_picker = mo.ui.dropdown(options=_options, value=next(iter(_options)) if _options else None, label="event", searchable=True)
    event_picker
    return (event_picker,)


@app.cell
def _(event_picker, h1, m1, mo, sided):
    mo.stop(event_picker.value is None, mo.md("_No labelable events._"))
    _fig = sided.plot_event(event_picker.value, h1, fine_bars=m1)
    _fig.update_layout(height=450)
    _fig


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## 4. Follow vs fade

    Touches don't depend on trade direction, so both side rules reuse the same scan.
    **follow** trades the way CUSUM fired (momentum). **fade** trades against it (mean reversion).
    """)


@app.cell
def _(labels, pl):
    def _summary(lb):
        f = lb.frame.filter(pl.col("outcome") != "insufficient_data")
        return f.group_by("side_rule").agg(
            pl.len().alias("n"),
            (pl.col("outcome") == "pt").mean().round(3).alias("pt_rate"),
            (pl.col("outcome") == "sl").mean().round(3).alias("sl_rate"),
            (pl.col("outcome") == "timeout").mean().round(3).alias("timeout_rate"),
            (pl.col("ret") * pl.col("side") * 1e4).mean().round(1).alias("mean_bp"),
        )

    pl.concat([_summary(labels.with_side("follow")), _summary(labels.with_side("fade"))])


if __name__ == "__main__":
    app.run()
