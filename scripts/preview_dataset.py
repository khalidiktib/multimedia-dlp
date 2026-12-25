
from pathlib import Path
import random

import matplotlib.pyplot as plt
from PIL import Image

random.seed(42)

root = Path("data/synthetic/train")

classes = [
    "sensitive_document",
    "screenshot",
    "screen_photo",
    "neutral",
]

fig, axes = plt.subplots(4, 3, figsize=(15, 12))

for i, label in enumerate(classes):
    images = sorted((root / label).glob("*.png"))
    samples = random.sample(images, 3)

    for j, path in enumerate(samples):
        axes[i, j].imshow(Image.open(path))
        axes[i, j].set_title(label)
        axes[i, j].axis("off")

plt.suptitle("Multimedia DLP - Synthetic Dataset", fontsize=18)
plt.tight_layout()

output = Path("results/screenshots/dataset_preview.png")
output.parent.mkdir(parents=True, exist_ok=True)

plt.savefig(output, dpi=150, bbox_inches="tight")
plt.close()

print(f"Preview saved: {output}")
