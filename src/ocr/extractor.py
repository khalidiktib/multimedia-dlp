
from pathlib import Path

import cv2
import pytesseract


def preprocess_image(image_path):
    image = cv2.imread(str(image_path))

    if image is None:
        raise ValueError("Invalid image")

    # Convert to grayscale
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

    # Improve text readability
    if gray.shape[1] < 1500:
        scale = 1500 / gray.shape[1]

        gray = cv2.resize(
            gray, None,
            fx=scale,
            fy=scale,
            interpolation=cv2.INTER_CUBIC
        )

    return gray


def extract_text(image_path):
    processed = preprocess_image(image_path)

    text = pytesseract.image_to_string(
        processed,
        lang="fra+eng",
        config="--oem 3 --psm 6",
        timeout=15
    )

    return text.strip()
