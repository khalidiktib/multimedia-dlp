import argparse
import random
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import classification_report, ConfusionMatrixDisplay, f1_score, accuracy_score
from torch import nn
from torch.utils.data import DataLoader
from torchvision.datasets import ImageFolder

from src.classification.model import build_model, image_transform, load_classifier

ROOT = Path('data/synthetic')
METRICS = Path('results/metrics')
PLOTS = Path('results/screenshots')
CHECKPOINT = Path('models/mobilenet_dlp.pt')


def run_epoch(model, loader, criterion, optimizer=None):
    training = optimizer is not None
    model.train(training)
    # Keep frozen BatchNorm statistics fixed during transfer learning.
    model.features.eval()
    total_loss, targets, predictions = 0.0, [], []
    with torch.set_grad_enabled(training):
        for x, y in loader:
            if training:
                optimizer.zero_grad()
            logits = model(x)
            loss = criterion(logits, y)
            if training:
                loss.backward()
                optimizer.step()
            total_loss += float(loss.detach()) * len(y)
            targets.extend(y.tolist())
            predictions.extend(logits.argmax(1).tolist())
    return total_loss / len(loader.dataset), targets, predictions


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--epochs', type=int, default=8)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error('--epochs must be positive')
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    torch.set_num_threads(4)
    for folder in [METRICS, PLOTS, CHECKPOINT.parent]:
        folder.mkdir(parents=True, exist_ok=True)
    train = ImageFolder(ROOT / 'train', transform=image_transform())
    val = ImageFolder(ROOT / 'val', transform=image_transform())
    assert train.classes == val.classes
    classes = train.classes
    labels = list(range(len(classes)))
    train_loader = DataLoader(train, batch_size=16, shuffle=True, num_workers=0)
    val_loader = DataLoader(val, batch_size=16, shuffle=False, num_workers=0)
    print(f'Classes: {classes}\nTrain: {len(train)} | Val: {len(val)} | Device: CPU', flush=True)
    model = build_model(len(classes), pretrained=True)
    criterion = nn.CrossEntropyLoss()
    optimizer = torch.optim.Adam(model.classifier.parameters(), lr=0.001)
    best = -1.0
    history = []
    for epoch in range(1, args.epochs + 1):
        train_loss, ty, tp = run_epoch(model, train_loader, criterion, optimizer)
        val_loss, vy, vp = run_epoch(model, val_loader, criterion)
        val_f1 = f1_score(vy, vp, labels=labels, average='macro', zero_division=0)
        row = {'epoch': epoch, 'train_loss': train_loss, 'val_loss': val_loss,
               'train_accuracy': accuracy_score(ty, tp), 'val_accuracy': accuracy_score(vy, vp),
               'val_macro_f1': val_f1}
        history.append(row)
        print(f'Epoch {epoch:02d}/{args.epochs} | train loss={train_loss:.4f} | val loss={val_loss:.4f} | val accuracy={row["val_accuracy"]:.3f} | val F1={val_f1:.3f}', flush=True)
        if val_f1 > best:
            best = val_f1
            torch.save({'state_dict': model.state_dict(), 'classes': classes, 'epoch': epoch}, CHECKPOINT)
    history = pd.DataFrame(history)
    history.to_csv(METRICS / 'classification_history.csv', index=False)
    model, _ = load_classifier(CHECKPOINT)
    _, y, pred = run_epoch(model, val_loader, criterion)
    report = classification_report(y, pred, labels=labels, target_names=classes, zero_division=0, output_dict=True)
    pd.DataFrame(report).T.to_csv(METRICS / 'classification_metrics.csv')
    print('\n=== BEST MODEL: VALIDATION ===')
    print(classification_report(y, pred, labels=labels, target_names=classes, zero_division=0, digits=3))
    sensitive_fp = sum(a != classes.index('sensitive_document') and b == classes.index('sensitive_document') for a,b in zip(y,pred))
    negatives = sum(a != classes.index('sensitive_document') for a in y)
    print(f'Sensitive-document one-vs-rest FPR: {sensitive_fp / negatives:.3f}')
    fig, ax = plt.subplots(figsize=(9, 7))
    ConfusionMatrixDisplay.from_predictions(y, pred, labels=labels, display_labels=classes, cmap='Blues', xticks_rotation=25, ax=ax, colorbar=False)
    ax.set_title('MobileNetV3 - validation confusion matrix')
    fig.tight_layout()
    fig.savefig(PLOTS / '04_confusion_matrix.png', dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4))
    for key in ['train_loss', 'val_loss']:
        axes[0].plot(history.epoch, history[key], marker='o', label=key)
    for key in ['train_accuracy', 'val_accuracy', 'val_macro_f1']:
        axes[1].plot(history.epoch, history[key], marker='o', label=key)
    for ax in axes:
        ax.set_xlabel('Epoch'); ax.legend(); ax.grid(alpha=.25)
    axes[0].set_ylabel('Loss'); axes[1].set_ylabel('Score'); axes[1].set_ylim(0, 1.05)
    fig.tight_layout()
    fig.savefig(PLOTS / '04_training_curves.png', dpi=150)
    plt.close(fig)
    print(f'Model saved: {CHECKPOINT}')


if __name__ == '__main__':
    main()
