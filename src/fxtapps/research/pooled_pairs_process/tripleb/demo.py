"""bars -> sampler -> events -> labeler -> labels -> plots (on synthetic data)."""
# import sys
# from datetime import datetime, timezone

# sys.path.insert(0, "/home/claude")
# sys.path.insert(0, "/home/claude/scratch")
# from ..common.synthetic import fx_bars

# from fxt.research.samplers import CUSUMSampler
# from fxt.research.labelers import TripleBarrierLabeler




# UTC = timezone.utc
# m1, h1 = fx_bars(weeks=4)                      # 1MIN and 1HOUR bars

# # 1. when is something worth looking at?
# sampler = CUSUMSampler(h=3)
# events = sampler.sample(h1)

# # 2. what happened afterwards?
# labeler = TripleBarrierLabeler(k=1.0, vertical_bars=48)
# labels = labeler.label(events, h1, fine_bars=m1).with_side("follow")

# # 3. look at it
# figs = {
#     "events": events.plot(h1),
#     "labels_week": labels.plot(h1, start=datetime(2024, 3, 11, tzinfo=UTC), end=datetime(2024, 3, 16, tzinfo=UTC)),
#     "event_zoom": labels.plot_event(labels.frame.filter(labels.frame["outcome"] == "pt")["event_id"][0], h1, fine_bars=m1),
# }

# from pathlib import Path
# target_dir = Path(__file__).parent / "scratch"
# print(len(events), "events")
# print(labels.frame.group_by("outcome").len().sort("outcome"))
# for name, fig in figs.items():
#     print(f"saving: {name}")
#     fig.write_html(target_dir / f"{name}.html", include_plotlyjs="cdn")
#     fig.write_image(target_dir / f"{name}.png", width=1300, height=600)