import cv2
import numpy as np
import pytest
from src.classification.screen_detector import moire_score


def test_periodic_pattern(tmp_path):
    yy, xx = np.indices((256, 256))
    periodic = (128 + 30 * np.sin(2 * np.pi * (0.1 * xx + 0.04 * yy))).astype(np.uint8)
    noise = np.random.default_rng(42).integers(0, 256, (256, 256), dtype=np.uint8)
    a, b = tmp_path / 'periodic.png', tmp_path / 'noise.png'
    cv2.imwrite(str(a), periodic)
    cv2.imwrite(str(b), noise)
    assert moire_score(a) > moire_score(b)


def test_constant_image(tmp_path):
    path = tmp_path / 'constant.png'
    cv2.imwrite(str(path), np.full((128, 128), 128, dtype=np.uint8))
    assert moire_score(path) == 0.0


def test_invalid_image(tmp_path):
    with pytest.raises(ValueError):
        moire_score(tmp_path / 'missing.png')
