
import csv
import random
from pathlib import Path

import cv2
import numpy as np
from faker import Faker
from PIL import Image, ImageDraw, ImageFont

SEED = 42
random.seed(SEED)
np.random.seed(SEED)
Faker.seed(SEED)

fake = Faker("fr_FR")

ROOT = Path("data/synthetic")
W, H = 1000, 700

CLASSES = [
    "sensitive_document",
    "screenshot",
    "screen_photo",
    "neutral",
]

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(size, bold=False):
    return ImageFont.truetype(
        BOLD_PATH if bold else FONT_PATH, size
    )


# 1. Generate synthetic sensitive information

def generate_iban(index):
    bban = f"0000000000{index:011d}00"
    check = 98 - int(bban + "152700") % 97
    return f"FR{check:02d}{bban}"


def generate_record(index):
    return {
        "Nom": fake.name(),
        "CIN": f"ZZ{900000 + index}",
        "Email": f"demo{index}@example.invalid",
        "Telephone": f"+1 202 555 {100 + index:04d}",
        "IBAN": generate_iban(index),
        "Reference": f"DEMO-{index:05d}",
    }


# 2. Generate sensitive documents

def generate_document(record):
    image = Image.new("RGB", (W, H), "#f9fafb")
    draw = ImageDraw.Draw(image)

    title = random.choice([
        "FACTURE",
        "CONTRAT",
        "FORMULAIRE CLIENT",
        "RELEVE BANCAIRE",
    ])

    accent = random.choice([
        "#163d65", "#22543d", "#333333"
    ])

    draw.rectangle((0, 0, W, 110), fill=accent)

    draw.text(
        (45, 30), title,
        font=font(34, True), fill="white"
    )

    y = 155

    for key, value in record.items():
        draw.text(
            (55, y), f"{key} : {value}",
            font=font(23), fill="#202020"
        )
        draw.line(
            (55, y + 36, 945, y + 36),
            fill="#dddddd", width=1
        )
        y += 60

    draw.text(
        (55, 640),
        "Document fictif - Donnees de test",
        font=font(17), fill="#555555"
    )

    return image


# 3. Generate internal application screenshots

def generate_screenshot(record):
    image = Image.new("RGB", (W, H), "#e9eef5")
    draw = ImageDraw.Draw(image)

    # Navigation bar
    draw.rectangle((0, 0, W, 65), fill="#172554")

    draw.text(
        (25, 17), "Enterprise Portal",
        font=font(25, True), fill="white"
    )

    # Sidebar
    draw.rectangle((0, 65, 210, H), fill="#263449")

    for i, label in enumerate([
        "Dashboard", "Clients", "Documents", "Settings"
    ]):
        draw.text(
            (22, 110 + i * 65), label,
            font=font(20), fill="white"
        )

    # Main content
    draw.rounded_rectangle(
        (235, 95, 970, 650),
        radius=12, fill="white"
    )

    draw.text(
        (260, 125), "Customer information",
        font=font(27, True), fill="#172554"
    )

    y = 195

    for key, value in record.items():
        draw.text(
            (260, y), key,
            font=font(18, True), fill="#555555"
        )

        draw.text(
            (410, y), value,
            font=font(18), fill="#111111"
        )

        y += 65

    return image


# 4. Simulate smartphone photos of screens

def generate_screen_photo(screenshot):
    source = np.array(screenshot)

    src = np.float32([
        [0, 0], [W - 1, 0],
        [W - 1, H - 1], [0, H - 1]
    ])

    dst = np.float32([
        [random.randint(40, 110), 45],
        [W - 60, random.randint(40, 110)],
        [W - 100, H - 50],
        [55, H - 90]
    ])

    matrix = cv2.getPerspectiveTransform(src, dst)

    photo = cv2.warpPerspective(
        source, matrix, (W, H),
        borderValue=(30, 30, 30)
    )

    photo = photo.astype(np.float32)

    yy, xx = np.indices((H, W))

    # Simulated moire
    frequency = random.uniform(0.4, 1.2)
    moire = 8 * np.sin(xx * frequency + yy * 0.15)

    # Simulated reflection
    cx = random.randint(100, W - 100)
    cy = random.randint(100, H - 100)

    glare = 35 * np.exp(
        -((xx - cx)**2 + (yy - cy)**2) / (2 * 100**2)
    )

    photo += moire[:, :, None]
    photo += glare[:, :, None]

    # Sensor noise
    photo += np.random.normal(0, 3, photo.shape)

    photo = np.clip(photo, 0, 255).astype(np.uint8)

    photo = cv2.GaussianBlur(photo, (3, 3), 0)

    return Image.fromarray(photo)


# 5. Generate neutral images

def generate_neutral():
    background = tuple(
        random.randint(30, 230) for _ in range(3)
    )

    image = Image.new("RGB", (W, H), background)
    draw = ImageDraw.Draw(image)

    for _ in range(random.randint(5, 20)):
        x = random.randint(0, W - 200)
        y = random.randint(0, H - 200)
        size = random.randint(30, 200)

        color = tuple(
            random.randint(0, 255) for _ in range(3)
        )

        shape = random.choice([
            draw.rectangle, draw.ellipse
        ])

        shape(
            (x, y, x + size, y + size),
            fill=color
        )

    return image


# 6. Generate and split the dataset

def main():
    source_ids = list(range(100))
    random.shuffle(source_ids)

    rows = []

    for position, index in enumerate(source_ids):

        if position < 70:
            split = "train"
        elif position < 85:
            split = "val"
        else:
            split = "test"

        record = generate_record(index)

        document = generate_document(record)
        screenshot = generate_screenshot(record)

        images = {
            "sensitive_document": document,
            "screenshot": screenshot,
            "screen_photo": generate_screen_photo(screenshot),
            "neutral": generate_neutral(),
        }

        for label, image in images.items():
            folder = ROOT / split / label
            folder.mkdir(parents=True, exist_ok=True)

            path = folder / f"{index:04d}.png"
            image.save(path)

            rows.append({
                "path": str(path),
                "label": label,
                "split": split,
                "source_id": index,
            })

    with open(ROOT / "manifest.csv", "w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["path", "label", "split", "source_id"]
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Dataset generated: {len(rows)} images")

    for split in ["train", "val", "test"]:
        count = sum(r["split"] == split for r in rows)
        print(f"{split}: {count} images")


if __name__ == "__main__":
    main()
