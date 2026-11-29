#=================================================================================(80)
#
#   fxt ;D
#
#=================================================================================(80)
"""
`fxt.research.plots`

Plotly figures for project notebooks, one per pipeline stage. Each takes the
stage's table (a `Preview.frame`, a stored artifact, a Dataset or an
Evaluation) and returns a `go.Figure`, so a notebook is: run a stage, show its
figure.

    price_events(bars, events)                    price with up/down events
    label_outcomes(labels)                        outcome counts and mean return by outcome
    barrier_box(labels, bars, event_id)           one event's barriers and path
    uniqueness_hist(weights)                      distribution of uniqueness
    folds_timeline(evaluation)                    train / purged / test per fold
    cumulative_pnl(evals)                         cumulative net bp of one or more evaluations
    fold_bars(evals, metric)                      one metric per fold, side by side

Gaps (weekends) are collapsed on time axes by default.
"""

#!================================================================================(80)
#! imports/exports
#!--------------------------------------------------------------------------------(80)
from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import timedelta
from typing import TYPE_CHECKING

import plotly.graph_objects as go
import polars as pl

if TYPE_CHECKING:
    from fxt.research.harness import Evaluation

__all__ = ["COLORS", "barrier_box", "cumulative_pnl", "fold_bars", "folds_timeline", "label_outcomes",
           "price_events", "uniqueness_hist"]

COLORS = {"price": "#264653", "up": "#2a9d8f", "down": "#e76f51", "pt": "#2a9d8f", "sl": "#e76f51",
          "timeout": "#8d99ae", "insufficient_data": "#d9d9d9", "train": "#a8dadc", "purged": "#f4a261",
          "test": "#1d3557"}
_SEQ = ("#1d3557", "#e76f51", "#2a9d8f", "#f4a261", "#6d597a", "#8d99ae")


def _layout(fig: go.Figure, title: str, height: int = 380) -> go.Figure:
    fig.update_layout(title=title, height=height, margin={"t": 40, "b": 30, "l": 50, "r": 20},
                      legend={"orientation": "h", "y": 1.02, "x": 1, "xanchor": "right", "yanchor": "bottom"},
                      template="plotly_white")
    return fig


def _hide_weekends(fig: go.Figure) -> go.Figure:
    fig.update_xaxes(rangebreaks=[{"bounds": ["sat", "mon"]}])
    return fig


def price_events(bars: pl.DataFrame, events: pl.DataFrame, *, price: str = "mid_close",
                 width: timedelta = timedelta(hours=1), title: str = "events",
                 hide_weekends: bool = True) -> go.Figure:
    """ Price at bar close with a marker per event (up / down). """
    b = bars.sort("time")
    fig = go.Figure(go.Scatter(x=b["time"] + width, y=b[price], name=price, mode="lines",
                               line={"width": 1, "color": COLORS["price"]}))
    for d, name in ((1, "up"), (-1, "down")):
        ev = events.filter(pl.col("direction") == d)
        fig.add_trace(go.Scatter(x=ev["t0"], y=ev["price_t0"], mode="markers", name=name,
                                 marker={"color": COLORS[name], "size": 7,
                                         "symbol": "triangle-up" if d == 1 else "triangle-down"}))
    fig = _layout(fig, f"{title} · {events.height:,} events")
    return _hide_weekends(fig) if hide_weekends else fig


def label_outcomes(labels: pl.DataFrame, *, by: str = "outcome") -> go.Figure:
    """ Count and mean side-adjusted return (bp) per outcome. """
    g = (labels.group_by(by).agg(pl.len().alias("n"), (pl.col("ret").mean() * 1e4).alias("mean_bp"))
         .sort(by))
    fig = go.Figure()
    fig.add_trace(go.Bar(x=g[by], y=g["n"], name="labels",
                         marker_color=[COLORS.get(v, "#888") for v in g[by]]))
    fig.add_trace(go.Scatter(x=g[by], y=g["mean_bp"], name="mean ret (bp)", yaxis="y2", mode="markers",
                             marker={"size": 12, "color": "#000", "symbol": "diamond"}))
    fig.update_layout(yaxis2={"overlaying": "y", "side": "right", "title": "bp"}, yaxis={"title": "labels"})
    return _layout(fig, f"labels by {by}", 320)


def barrier_box(labels: pl.DataFrame, bars: pl.DataFrame, event_id: str, *, pad: timedelta = timedelta(hours=6),
                price: str = "mid_close") -> go.Figure:
    """ One labeled event (triple barrier extras needed): path, barriers, vertical barrier, exit. """
    r = labels.filter(pl.col("event_id") == event_id)
    if r.is_empty():
        raise KeyError(event_id)
    r = r.row(0, named=True)
    end = r["vertical_time"] or r["t1"] or r["t0"]
    b = bars.filter(pl.col("time").is_between(r["t0"] - pad, end + pad)).sort("time")
    fig = go.Figure(go.Scatter(x=b["time"], y=b[price], name=price, mode="lines",
                               line={"width": 1, "color": COLORS["price"]}))
    if r.get("upper") is not None:
        for level, name in ((r["upper"], "upper"), (r["lower"], "lower")):
            fig.add_trace(go.Scatter(x=[r["t0"], r["vertical_time"]], y=[level, level], mode="lines",
                                     name=name, line={"dash": "dash", "color": COLORS["up" if name == "upper"
                                                                                       else "down"]}))
        fig.add_vline(x=r["vertical_time"], line_dash="dot", line_color="#888")
    fig.add_trace(go.Scatter(x=[r["t0"]], y=[r["price_t0"]], mode="markers", name="entry",
                             marker={"size": 11, "color": "#000"}))
    if r["t1"] is not None and r.get("exit_price") is not None:
        fig.add_trace(go.Scatter(x=[r["t1"]], y=[r["exit_price"]], mode="markers", name=f"exit ({r['outcome']})",
                                 marker={"size": 11, "color": COLORS.get(r["outcome"], "#888"), "symbol": "x"}))
    return _layout(fig, f"{event_id} · side {r['side']:+d} · {r.get('outcome', r['status'])}")


def uniqueness_hist(weights: pl.DataFrame, *, bins: int = 30) -> go.Figure:
    u = weights["uniqueness"].drop_nulls()
    fig = go.Figure(go.Histogram(x=u, nbinsx=bins, marker_color=COLORS["test"]))
    fig.update_layout(xaxis_title="uniqueness", yaxis_title="labels")
    return _layout(fig, f"uniqueness · mean {u.mean():.3f} · ≈{u.sum():,.0f} independent of {u.len():,}", 300)


def folds_timeline(evaluation: Evaluation) -> go.Figure:
    """ For each fold: training span, purged rows, test span (by t0). """
    f = evaluation.dataset.frame
    fig = go.Figure()
    for fold in evaluation.folds:
        for part, rows in (("train", fold.train), ("test", fold.test)):
            t = f[rows]["t0"]
            if t.len():
                fig.add_trace(go.Scatter(x=[t.min(), t.max()], y=[fold.label, fold.label], mode="lines",
                                         line={"width": 14, "color": COLORS[part]}, name=part,
                                         legendgroup=part, showlegend=fold.index == 0,
                                         hovertext=f"{part}: {len(rows):,} rows"))
    fig.update_yaxes(autorange="reversed", title="test block")
    return _layout(fig, "walk-forward folds", 60 + 34 * len(evaluation.folds))


def _as_dict(evals) -> dict[str, Evaluation]:
    if isinstance(evals, Mapping):
        return dict(evals)
    evals = list(evals) if isinstance(evals, Iterable) else [evals]
    return {e.name: e for e in evals}


def cumulative_pnl(evals, *, unit: str = "bp") -> go.Figure:
    """ Cumulative net P&L of each evaluation's trades, by exit time. """
    fig = go.Figure()
    for i, (name, ev) in enumerate(_as_dict(evals).items()):
        t = ev.predictions.filter(pl.col("size") > 0).sort("t1")
        fig.add_trace(go.Scatter(x=t["t1"], y=t["net"].cum_sum() * 1e4, mode="lines", name=name,
                                 line={"color": _SEQ[i % len(_SEQ)]}))
    fig.update_layout(yaxis_title=f"cumulative net ({unit}, unit size)")
    return _layout(fig, "cumulative net P&L")


def fold_bars(evals, metric: str = "net_bp") -> go.Figure:
    """ One metric per fold for each evaluation, side by side. """
    fig = go.Figure()
    for i, (name, ev) in enumerate(_as_dict(evals).items()):
        m = ev.metrics.filter((pl.col("name") == metric) & pl.col("fold").is_not_null()).sort("fold")
        fig.add_trace(go.Bar(x=m["label"], y=m["value"], name=name, marker_color=_SEQ[i % len(_SEQ)]))
    fig.update_layout(barmode="group", yaxis_title=metric)
    return _layout(fig, f"{metric} by fold", 320)
