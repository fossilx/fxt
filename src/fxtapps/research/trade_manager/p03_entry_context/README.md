---
project: trade_manager/p03_entry_context
status: started
results: runs/trade_manager/p03_entry_context/results/<config-hash>/   (committable; outside data/)
input: a saved p01_rule_baselines result that includes the frozen policy
---

# trade_manager/p03_entry_context

**Question:** with management frozen at breakeven-then-trail, can classic chart context at entry
separate the proposals that work from the ones that don't?

p01 and p02 showed the management choice moves results by ~0.02 R per trade and that entry features
don't pick it; the entries (and costs) matter more. This project adds a small set of long-used chart
readings to the entry and measures them two ways.

**Context features** (`fxt.manager.features.context_features`, built on `fxt.manager.indicators`;
all side-aligned, all known at the proposal time):

| feature | meaning |
|---|---|
| `trend_1h`, `trend_4h`, `trend_1d` | +1 trend with the trade, −1 against, 0 neither: close vs SMA 50, SMA 20 vs 50, SMA 50 slope |
| `ma_dist_1h/4h/1d` | distance from the 50-bar average in ATRs, + = on the trade's side |
| `room_atr`, `room_strength` | nearest support/resistance zone *ahead* (resistance over a long): distance in 4h ATRs, swing count |
| `back_atr`, `back_strength` | nearest zone *behind* (support under a long; after a breakout, usually the level just broken) |

Zones: 4-hour swing highs and lows (3 bars either side; known only once those 3 bars have closed) from
the last 30 trading days, merged into zones at most 0.5 ATR wide. Daily and 4-hour bars are resampled
from hourly with the FX day starting at 22:00 UTC.

**Evidence:**

1. **Hypotheses H1–H5** (`config.HYPOTHESES`, fixed before any p03 result): with-trend vs counter-trend
   on daily, 4-hour and hourly bars; top vs bottom third of room to the zone ahead; strong vs weak zone
   behind. Mean net R in each group, difference, week-clustered t.
2. **Walk-forward filter:** a model (LightGBM, fixed parameters; or ridge) predicts net R and declines
   proposals predicted below 0. Judged by the accepted-vs-declined gap. Run with the old entry features
   alone and with the context features added: the difference is the value of the new features.

Both on real proposals and on random ones. An effect on random proposals too means it comes from the
market state (still usable as a filter, but not specific to breakouts).

## Code

```python
from fxt.services import get_lake
from fxtapps.research.trade_manager.common import results_dir
from fxtapps.research.trade_manager.p02_policy_bandit.study import load_baseline
from fxtapps.research.trade_manager.p03_entry_context import PROJECT
from fxtapps.research.trade_manager.p03_entry_context.config import EntryContextConfig
from fxtapps.research.trade_manager.p03_entry_context.study import build_dataset, run_context

base = load_baseline("7ae4f1c9538f")                 # the six-pair p01 run
cfg  = EntryContextConfig(baseline="7ae4f1c9538f")
res  = run_context(build_dataset(base, get_lake(), cfg), cfg)
res.hypotheses; res.filter_summary(); res.buckets
res.save(results_dir(PROJECT))
```

```bash
pixi run research trade_manager p03_entry_context run --from 7ae4f1c9538f
pixi run research trade_manager p03_entry_context show
```

Notebook: `notebooks/n01_entry_context.ju.py` (jupytext percent; **Open With → Jupytext Notebook**).

## Development, then confirmation

**Development pairs** (already looked at in p01/p02): EURJPY, EURUSD, GBPUSD, AUDUSD, USDJPY, EURGBP.
Run p03 on the six-pair result (`7ae4f1c9538f`) freely: change nothing in `config.py` because of what
it shows, or the confirmation run below stops meaning anything.

Also on the development pairs: the 4-hour Donchian (`p01 run --interval 4HOUR`) and the trend filter
(`--trend-filter with|against --trend-tf 1DAY`), to see whether wider R and fewer, with-trend entries
change the picture. These are exploration, not confirmation.

### Pre-registration (written 2026-12-08, before any p03 result)

- **Pairs:** the 23 pairs not used in p01/p02: AUDCAD AUDCHF AUDJPY AUDNZD CADCHF CADJPY CHFJPY EURAUD
  EURCAD EURCHF EURNZD GBPAUD GBPCAD GBPCHF GBPJPY GBPNZD NZDCAD NZDCHF NZDJPY NZDUSD USDCAD USDCHF
  USDSEK. (Four JPY crosses were used in the v3 CUSUM test, never for Donchian or the manager.) Any pair
  dropped (missing data) is noted with the reason.
- **Runs:** exactly one pooled p01 run and one p03 run, development years only (2013–2023; 2024 stays
  locked):
  ```bash
  pixi run research trade_manager p01_rule_baselines run -p breakeven_trail -s AUDCAD -s AUDCHF ... -s USDSEK
  pixi run research trade_manager p03_entry_context run --from <that hash>
  ```
  with the default configs as they are in this patch (Donchian 20 on hourly bars, both sides, 3 random
  seeds; `EntryContextConfig` defaults).
- **Read-out, real proposals:** H1–H5 count as confirmed when the difference is in the stated direction
  (A better than B) with t ≥ 2.6 (about p < 0.01: a Bonferroni correction for five tests). The filter
  counts as adding value when the entry+context gap has t ≥ 2 and is larger than the entry-only gap.
  Random-proposal rows are reported alongside, to say whether a confirmed effect is entry-specific.
- Accepted whatever it says, and recorded in this README and the spec.

## Watch out for

- **Warmup:** the daily SMA 50 + slope needs ~55 trading days, so the first two to three months of each
  pair's data have no context features and drop out.
- **Monday daily bars** hold one Sunday hour in summer (New York closes at 21:00 UTC then; the day
  boundary is fixed at 22:00).
- **Overlapping groups:** H1–H3 aren't independent (trends on different timeframes agree often).
- **Zones are one definition among many** (fractal swings, fixed width). A null result says this
  definition doesn't help, not that support and resistance don't exist.

## Log

- 2026-12-08: created; context features (trend 1h/4h/1d, S/R zones), hypotheses H1–H5, buckets,
  walk-forward filter (entry vs entry+context), pre-registration for the 23 unseen pairs.
