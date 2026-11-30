---
project: manual/p01_sr_zones
status: started
data: runs/manual/p01_sr_zones/
---

# manual/p01_sr_zones

**Question:** when price returns to a support/resistance zone built from earlier swing pivots,
does it turn back more often than it does at a random level of the same width?

**Method:**

1. Swing pivots with `manual.common.pivots.zigzag` (percent or ATR threshold). Each pivot carries
   the bar where it became known; zones at bar `i` use only pivots confirmed by `i`.
2. `sr.zones_at`: sort pivot prices, merge while within `width` (e.g. 0.5 x ATR) of the cluster
   mean, keep clusters with at least 2 touches, score by recency-weighted touch count.
3. `sr.zone_tests`: from the next bar on, the first entry into each zone. `held` if price then closes
   `react` x ATR beyond the side it came from, `broke` if it closes `react` x ATR through.
4. Same test on `sr.random_zones` (same count and widths, random prices in the recent range).

**Hypothesis / expected result:** zones hold more often than random levels, and higher-score zones
more than low-score ones. If held rates match the random control, chart S/R is not adding anything
at this threshold and horizon.

**Watch out for:** a pivot drawn at its peak is not known until price reversed by the threshold;
using it earlier inflates every result. Fix the zigzag threshold, `width` and `react` before
looking at the years you report.

## Run

```bash
pixi run -e notebook marimo edit src/fxtapps/research/manual/p01_sr_zones/notebooks/n01_sr_zones.marimo.py
```

## Next

- Walk `as_of` forward (every N bars) and pool the tests across years and pairs.
- Zones from several thresholds at once (multi-degree levels); round-number levels as a second control.
- If zones beat the control: a sampler that fires on zone tests, labelled with triple barrier in `fxt.research`.

## Log

- 2026-11-30: created.
