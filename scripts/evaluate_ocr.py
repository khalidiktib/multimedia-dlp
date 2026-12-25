
import time
from collections import defaultdict

import pandas as pd

from scripts.generate_dataset import generate_iban
from src.ocr.extractor import extract_text
from src.detection.entities import detect_entities


ENTITY_TYPES = ["CIN", "EMAIL", "PHONE", "IBAN"]


def expected_entities(source_id, label):
    if label == "neutral":
        return {key: set() for key in ENTITY_TYPES}

    return {
        "CIN": {f"ZZ{900000 + source_id}"},
        "EMAIL": {f"demo{source_id}@example.invalid"},
        "PHONE": {f"+1202555{100 + source_id:04d}"},
        "IBAN": {generate_iban(source_id)},
    }


def main():
    df = pd.read_csv("data/synthetic/manifest.csv")
    df = df[df["split"] == "val"]

    stats = defaultdict(
        lambda: {"TP": 0, "FP": 0, "FN": 0}
    )

    timings = []
    errors = 0

    for position, row in enumerate(
        df.itertuples(), start=1
    ):
        start = time.perf_counter()

        expected = expected_entities(
            row.source_id, row.label
        )

        try:
            text = extract_text(row.path)
            detected = detect_entities(text)

        except (RuntimeError, ValueError):
            errors += 1
            detected = {}

        timings.append(time.perf_counter() - start)

        for entity_type in ENTITY_TYPES:
            actual = set(
                detected.get(entity_type, [])
            )
            target = expected[entity_type]

            stats[entity_type]["TP"] += len(actual & target)
            stats[entity_type]["FP"] += len(actual - target)
            stats[entity_type]["FN"] += len(target - actual)

        print(
            f"[{position}/{len(df)}] "
            f"{row.label} - processed",
            flush=True
        )

    results = []

    for entity_type, counts in stats.items():
        tp = counts["TP"]
        fp = counts["FP"]
        fn = counts["FN"]

        precision = tp / (tp + fp) if tp + fp else 0
        recall = tp / (tp + fn) if tp + fn else 0

        f1 = (
            2 * precision * recall / (precision + recall)
            if precision + recall else 0
        )

        results.append({
            "entity": entity_type,
            "TP": tp,
            "FP": fp,
            "FN": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        })

    metrics = pd.DataFrame(results)

    metrics.to_csv(
        "results/metrics/ocr_metrics.csv",
        index=False
    )

    print("\n=== OCR EVALUATION ===")
    print(metrics.round(3).to_string(index=False))

    print(f"\nImages evaluated: {len(df)}")
    print(f"OCR errors: {errors}")
    print(
        f"Average processing time: "
        f"{sum(timings) / len(timings):.3f} s"
    )


if __name__ == "__main__":
    main()
