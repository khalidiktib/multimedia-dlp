import json
from pathlib import Path

import cv2
import numpy as np


def moire_score(image_path):
    gray = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
    if gray is None:
        raise ValueError('Invalid image')
    h, w = gray.shape
    # A central crop limits strong frame edges without resampling frequencies.
    crop = gray[h//5:h-h//5, w//5:w-w//5].astype(np.float32)
    if min(crop.shape) < 32:
        raise ValueError('Image too small for frequency analysis')
    crop = crop - cv2.GaussianBlur(crop, (0, 0), 3)
    window = np.outer(np.hanning(crop.shape[0]), np.hanning(crop.shape[1]))
    power = np.abs(np.fft.rfft2(crop * window)) ** 2
    fy = np.fft.fftfreq(crop.shape[0])[:, None]
    fx = np.fft.rfftfreq(crop.shape[1])[None, :]
    radius = np.sqrt(fx**2 + fy**2)
    band = (radius >= 0.045) & (radius <= 0.25) & (fx >= 0.025)
    values = power[band]
    if values.size == 0 or values.sum() <= 1e-12:
        return 0.0
    # A periodic pattern concentrates power in a few spectral peaks.
    return float(values.max() / values.sum())


def detect_screen_photo(image_path, config_path='models/screen_detector.json'):
    config = json.loads(Path(config_path).read_text())
    score = moire_score(image_path)
    return {'moire_score': score, 'threshold': config['threshold'],
            'is_screen_photo': score >= config['threshold']}
