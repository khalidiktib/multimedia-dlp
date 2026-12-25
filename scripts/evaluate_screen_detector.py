import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix

from src.classification.screen_detector import moire_score


def main():
    df = pd.read_csv('data/synthetic/manifest.csv')
    df = df[df['split'].isin(['train', 'val'])].copy()
    df['score'] = [moire_score(p) for p in df.path]
    df['target'] = (df.label == 'screen_photo').astype(int)
    train = df[df.split == 'train']
    val = df[df.split == 'val'].copy()
    scores = np.unique(train.score)
    candidates = np.r_[0., (scores[:-1] + scores[1:]) / 2, np.nextafter(scores[-1], np.inf)]
    threshold = float(max(candidates, key=lambda t: balanced_accuracy_score(train.target, train.score >= t)))
    val['prediction'] = (val.score >= threshold).astype(int)
    report = classification_report(val.target, val.prediction, labels=[0, 1], target_names=['other', 'screen_photo'], zero_division=0, output_dict=True)
    Path('models').mkdir(exist_ok=True)
    Path('results/metrics').mkdir(parents=True, exist_ok=True)
    Path('results/screenshots').mkdir(parents=True, exist_ok=True)
    Path('models/screen_detector.json').write_text(json.dumps({'threshold': threshold, 'method': 'fft_peak_ratio_v1', 'calibration_split': 'train'}, indent=2))
    pd.DataFrame(report).T.to_csv('results/metrics/screen_detection_metrics.csv')
    val[['label', 'source_id', 'score', 'target', 'prediction']].to_csv('results/metrics/screen_detection_scores.csv', index=False)
    print(f'Threshold fitted on train: {threshold:.6f}')
    print('\n=== SCREEN PHOTO DETECTION: VALIDATION ===')
    print(classification_report(val.target, val.prediction, labels=[0, 1], target_names=['other', 'screen_photo'], zero_division=0, digits=3))
    tn, fp, fn, tp = confusion_matrix(val.target, val.prediction, labels=[0, 1]).ravel()
    print(f'TN={tn} FP={fp} FN={fn} TP={tp}')
    fig, ax = plt.subplots(figsize=(9, 5))
    labels = sorted(val.label.unique())
    ax.boxplot([val.loc[val.label == c, 'score'] for c in labels])
    ax.set_xticks(range(1, len(labels) + 1), labels)
    ax.axhline(threshold, color='red', linestyle='--', label='Train threshold')
    ax.set_ylabel('FFT peak / band energy'); ax.set_title('Moiré score - validation set')
    ax.tick_params(axis='x', rotation=15); ax.legend(); fig.tight_layout()
    fig.savefig('results/screenshots/04_screen_detection.png', dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    main()
