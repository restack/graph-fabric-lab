"""Experiment kinds for `rnglab run`. Module rnglab.experiments.<kind> exposes run(config, log) -> dict."""

import numpy as np


def spread(values) -> dict:
    """Mean, min and max over seeds, the form every randomized result is reported in."""
    values = np.asarray(values, dtype=float)
    return {"mean": float(values.mean()), "min": float(values.min()), "max": float(values.max())}
