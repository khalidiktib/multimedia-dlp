
import argparse
import json
import time

from src.ocr.extractor import extract_text
from src.detection.entities import (
    detect_entities,
    summarize_entities
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument(
        "--show-text",
        action="store_true"
    )
    args = parser.parse_args()

    start = time.perf_counter()

    text = extract_text(args.image)
    entities = detect_entities(text)

    elapsed = time.perf_counter() - start

    # Only for synthetic demonstration documents
    if args.show_text:
        print("=== EXTRACTED TEXT ===")
        print(text)

    print("\n=== SENSITIVE ENTITIES ===")
    print(json.dumps(
        summarize_entities(entities),
        indent=4
    ))

    print(f"\nProcessing time: {elapsed:.3f} s")


if __name__ == "__main__":
    main()
