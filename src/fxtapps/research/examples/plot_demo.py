"""Synthetic FX-like data -> events -> touches -> plots (smoke test)."""
import math, sys, warnings
from datetime import datetime, timedelta, timezone
import numpy as np
import polars as pl

sys.path.insert(0, "/home/claude")
from fxt.research.samplers import Events
from fxt.research.labelers import Touches, barrier_bands, bands_vs_touches

rng = np.random.default_rng(7)
UTC = timezone.utc

# 1MIN bars on the FX week (Sun 22:00 -> Fri 22:00 UTC), 4 weeks
start = datetime(2024, 3, 3, 22, tzinfo=UTC)  # Sunday
mins = pl.datetime_range(start, start + timedelta(days=28), "1m", eager=True, time_zone="UTC")
wd, hr = mins.dt.weekday(), mins.dt.hour()  # Mon=1..Sun=7
open_mask = ~(((wd == 5) & (hr >= 22)) | (wd == 6) | ((wd == 7) & (hr < 22)))
mins = mins.filter(open_mask)
n = len(mins)
ret = rng.standard_t(4, n) * 0.00012 + 0.0
px = 160 * np.exp(np.cumsum(ret))
m1 = pl.DataFrame({"time": mins, "mid_close": px}).with_columns(
    pl.col("mid_close").shift(1).fill_null(px[0]).alias("mid_open"))
noise = np.abs(rng.normal(0, 0.00005, n)) * 160
m1 = m1.with_columns(
    (pl.max_horizontal("mid_open", "mid_close") + noise).alias("mid_high"),
    (pl.min_horizontal("mid_open", "mid_close") - noise).alias("mid_low"),
).select("time", "mid_open", "mid_high", "mid_low", "mid_close")

h1 = (m1.group_by_dynamic("time", every="1h").agg(
    pl.col("mid_open").first(), pl.col("mid_high").max(), pl.col("mid_low").min(), pl.col("mid_close").last()))

# vol + CUSUM (h=3) on hourly bars, t0 = bar close
K, N = 1.0, 48
bands = barrier_bands(h1, k=K, vertical_bars=N)
hb = h1.with_columns((pl.col("time") + timedelta(hours=1)).alias("t")).join(bands.select("t", "vol"), on="t")
r = np.log(hb["mid_close"].to_numpy()); r = np.diff(r, prepend=r[0])
vol = hb["vol"].to_numpy()
ev, su, sd = [], 0.0, 0.0
for i in range(len(hb)):
    if np.isnan(vol[i]) if vol[i] is not None else True:
        continue
    v_prev = vol[i - 1] if i and vol[i - 1] is not None and not np.isnan(vol[i - 1]) else None
    if v_prev is None:
        continue
    z = r[i] / v_prev
    su, sd = max(0, su + z), min(0, sd + z)
    if su > 3 or sd < -3:
        d = 1 if su > 3 else -1
        ev.append((hb["t"][i], d, hb["mid_close"][i], r[i], z, v_prev)); su = sd = 0.0
events = pl.DataFrame(ev, schema=["t0", "direction", "price_t0", "ret", "z", "vol"], orient="row")
events = events.with_columns(pl.format("ev{}", pl.int_range(pl.len())).alias("event_id")).select(
    "event_id", "t0", "direction", "price_t0", "ret", "z", "vol")
print("events:", events.height)

# touches: scan 1MIN bars to the close of the Nth hourly bar after the event bar
closes = hb["t"]
rows = []
for e in events.iter_rows(named=True):
    i = closes.search_sorted(e["t0"])
    bvol = bands.filter(pl.col("t") == e["t0"])
    if i + N >= len(closes):
        rows.append({**e, "upper": None, "lower": None, "vertical_time": None, "touch": "insufficient_data",
                     "t1": None, "exit_price": None}); continue
    vt = closes[i + N]
    up, lo = bvol["upper"].item(), bvol["lower"].item()
    w = m1.filter((pl.col("time") >= e["t0"]) & (pl.col("time") < vt))
    hit = w.filter((pl.col("mid_high") >= up) | (pl.col("mid_low") <= lo)).head(1)
    if hit.height:
        hrow = hit.row(0, named=True)
        touch = "upper" if hrow["mid_high"] >= up else "lower"
        t1, xp = hrow["time"], up if touch == "upper" else lo
    else:
        touch, t1, xp = "vertical", vt, w["mid_close"][-1]
    rows.append({**e, "upper": up, "lower": lo, "vertical_time": vt, "touch": touch, "t1": t1, "exit_price": xp})
touches = pl.DataFrame(rows).with_columns(
    (pl.col("exit_price") / pl.col("price_t0")).log().alias("ret"),
    ((pl.col("t1") - pl.col("t0")).dt.total_minutes() / 60).alias("hours_to_exit"),
)
print(touches["touch"].value_counts())
print("band check:", bands_vs_touches(bands, touches))

# labels (follow) -> outcome
labels = touches.with_columns(pl.col("direction").alias("side")).with_columns(
    pl.when(pl.col("touch") == "vertical").then(pl.lit("timeout"))
    .when((pl.col("touch") == "upper") == (pl.col("side") == 1)).then(pl.lit("pt"))
    .when(pl.col("touch").is_in(["upper", "lower"])).then(pl.lit("sl"))
    .otherwise(pl.col("touch")).alias("outcome"))

E = Events(events, symbol="SYNTH", label="cusum_h3")
T = Touches(touches, symbol="SYNTH", label="cusum_h3", k=K, vertical_bars=N)
TL = Touches(labels, symbol="SYNTH", label="cusum_h3_follow", k=K, vertical_bars=N)

with warnings.catch_warnings():
    warnings.simplefilter("error")  # bands must match exactly here
    f1 = E.plot(h1)
    f2 = T.plot(h1, start=datetime(2024, 3, 11, tzinfo=UTC), end=datetime(2024, 3, 16, tzinfo=UTC))
    f3 = TL.plot_event(labels.filter(pl.col("touch") == "upper")["event_id"][0], h1, fine_bars=m1)
    f4 = TL.plot(h1)

out = "/home/claude/scratch"
for name, f in (("events", f1), ("touches_week", f2), ("event_zoom", f3), ("touches_all", f4)):
    f.write_html(f"{out}/{name}.html", include_plotlyjs="cdn")
    try:
        f.write_image(f"{out}/{name}.png", width=1300, height=600, scale=1)
    except Exception as ex:
        print("png failed:", type(ex).__name__, str(ex)[:200]); break
print("done")