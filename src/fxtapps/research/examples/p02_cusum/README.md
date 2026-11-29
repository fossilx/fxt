---
project: examples/p02_cusum
status: example
data: runs/examples/p02_cusum/
---

# examples/p02_cusum

**Question:** how does the CUSUM sampler decide when an event happens?

**What it shows:** lake bars (via `get_lake()`, same pickers as p01) → `CUSUMSampler(h=…).sample(bars)`
→ `Events`. The notebook plots price with the events, the running sums S⁺/S⁻ crossing ±h, and each
bar's z, then sweeps `h` to show the trade-off between event count and move size.

## Run

```bash
pixi run -e notebook marimo edit src/fxtapps/research/examples/p02_cusum/notebooks/n01_cusum.marimo.py
```

No CLI: everything happens in the notebook.

## Code

- `notebooks/n01_cusum.marimo.py`
- library: `fxt.research_v1.samplers` (`CUSUMSampler.sample()` for events, `.trace()` for the per-bar sums)
- shared with the other examples: `examples/common/lake.py`

## Next

`p03_triple_barrier`: label these events (`fxt.research_v1.labelers.TripleBarrierLabeler`).

## Log

- 2026-11-28: created.
