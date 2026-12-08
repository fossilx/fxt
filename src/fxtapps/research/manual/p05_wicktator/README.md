---
project: manual/p05_wicktator
status: started (pre-registered, not yet run on the lake)
results: runs/manual/p05_wicktator/results/<config-hash>/   (committable; counts and statistics only)
input: the channel export (tg-archive zip), parsed into runs/manual/p05_wicktator/data/export/ (private, git-ignored)
---

# manual/p05_wicktator

**Question:** do the calls of the "wicktator" Telegram channel carry an edge? If they do, the
method is worth learning (a trainer is the next step). If they don't, the channel's track
record is the only thing that made it look good.

## The channel (export of Jul 2021 – Feb 2022)

5,055 messages, one author. The method, from three course PDFs and the posts:

- **Index first.** Every Sunday, a bias per currency index: TradingView's `XXXWCU` baskets at
  first, CME futures (`6E1!`, `6J1!`, ...) and DXY later. Trade the strong currency against the weak one.
- **Levels:** horizontal "structure" zones, trendlines on wicks, daily 50 EMA, 4h 50 EMA, SMMA,
  Fibonacci, ABC corrections.
- **Entries:** risk (rejection of structure), safe (rejection + break of the correction
  trendline), riskiest (trendline break without a retest). Lower-timeframe "trendline hack"
  from a 50 EMA.
- **Stops and targets:** stop beyond the structure / correction; first target the next
  structure or the previous impulse's length. Stated risk 15–70 pips against 100–400 pips targets.
- **Management:** stop to breakeven at about +40 pips; partials up to each member; avoid Fridays;
  big moves held over the weekend.
- **Track record:** not kept. One explicit stop-out in seven months, a handful of "TP hit"
  messages, and pip tallies of winners. Nothing in the export can be used as evidence.

Extracted (`calls.py`, one row per TradingView idea code, timed at its first post):
**266 pair setups** (113 long, 153 short, 28 pairs) and **156 index calls**
(67 bullish, 75 bearish, 13 neutral; neutral calls aren't tested).

## Tests (pre-registered 2026-12-08, before any run on real data)

The calls fall in 2021–2022, years no other project has tested on, and far from the
2024 lockbox. One run with the defaults decides; everything else is secondary.

**Test 1, direction.** For every call, the log move of the instrument from the first hourly close
after the post to the first close at least 24h / 120h later, signed by the call. Pair setups use
the pair's mid closes; index calls use our own currency indices (`manual.common.strength`:
least squares on the 28 pairs, each currency against the other seven). Pooled as
`z` = signed move / (trailing 20-day hourly vol × √bars). Control: the same calls with sides
shuffled within each pair / currency (2,000 permutations), so each instrument keeps its long/short mix.

**Test 2, trades.** Each setup becomes at most one proposal:

- trigger: within 72h of the post, the first hourly close beyond the extreme of the previous 5
  hourly bars in the call's direction (a mechanical stand-in for "break of the correction");
  never triggered = no trade;
- initial stop: the swing low (long) / high (short) of the last 24 hourly bars (his "beyond the
  structure"), with the broker's floors (0.25 ATR, 10 bp);
- management, frozen: breakeven-then-trail (`breakeven_trail[1R,mid]`, primary) and a fixed 3R target;
  positions held over weekends, up to 600 hourly decisions;
- control: the same setups and trigger with a random side, 49 seeds.

**Primary criteria** (each needs estimate > 0 and p < 0.05):

| id | claim | estimate | p |
|---|---|---|---|
| D1 | pair setups move the called way over 120h | mean z | shuffled sides |
| I1 | index calls move the called way over 120h | mean z | shuffled sides |
| T1 | setups traded under breakeven-then-trail beat random sides | real − random net R per trade | seeds at or above real |

Reported but not primary: the 24h horizon, the 3R policy, longs vs shorts, the `post` trigger.

**Power.** About 266 trades: an edge under roughly 0.15 R per trade can't show (the brief prints
the exact figure). "Not supported" is weak evidence of no edge. "Supported" on one channel over
seven months is a reason to look further, not a system.

**Known gaps:** the trigger and stop only approximate his entries (no trendlines are drawn);
setups posted as conditional ("wait for rejection") are all treated as live; message times are
assumed UTC (tg-archive prints Telegram's UTC dates; `--tz-offset` if a check says otherwise);
the indices are not TradingView's WCU baskets (those include other currencies), but the CME
futures he switched to are USD pairs, which the pair test covers.

## Run

```bash
pixi run research manual p05_wicktator import ~/Downloads/wickvip-site.zip   # once
pixi run research manual p05_wicktator calls                                 # what was extracted
pixi run research manual p05_wicktator run                                   # the pre-registered run
pixi run research manual p05_wicktator run --trigger post                    # secondary
pixi run research manual p05_wicktator brief HASH
```

```python
from fxt.services import get_lake
from fxtapps.research.manual.p05_wicktator import PROJECT, results_dir
from fxtapps.research.manual.p05_wicktator.calls import index_calls, pair_setups
from fxtapps.research.manual.p05_wicktator.config import WickConfig
from fxtapps.research.manual.p05_wicktator.export import export_hash, load_export
from fxtapps.research.manual.p05_wicktator.study import run_study

msgs = load_export(PROJECT.paths().data.dir("export"))
cfg  = WickConfig(export_hash=export_hash(msgs))
res  = run_study(get_lake(), cfg, pair_setups(msgs), index_calls(msgs))
res.direction(); res.vs_random(); res.by_side(); res.conclusions()
res.save(results_dir())
```

Notebook: `notebooks/n01_wicktator_calls.ju.py` (JupyterLab, jupytext percent).

## Next

- The trainer (marimo app): week by week, our indices and pairs up to Sunday, your bias per
  currency, then his calls and charts for the week and what price did.
- If T1 or D1 holds: his setups as a proposal source in `fxt.manager`, entry refinements.

## Log

- 2026-12-08: created; export parser, call extraction, tests 1 and 2, pre-registration.
