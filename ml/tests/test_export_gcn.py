import numpy as np
import pytest

from ml.models.export_gcn import band_starts


def test_bands_start_where_precision_reaches_the_target():
    # Scores 1.0 .. 0.0; the top 50 are all positives, then 1 in 2.
    p = np.linspace(1, 0, 100)
    y = np.r_[np.ones(50), np.tile([1, 0], 25)]
    starts = band_starts(p, y)
    assert starts["low"] == 0.5
    assert starts["high"] >= starts["medium"] > 0


def test_weak_model_gets_a_clear_error():
    p = np.linspace(1, 0, 10)
    y = np.tile([0, 1], 5)  # the best-scored pair is wrong: precision never reaches 0.95
    with pytest.raises(ValueError, match="never reaches"):
        band_starts(p, y)
