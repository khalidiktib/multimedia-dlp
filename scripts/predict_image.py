import argparse
import json
import time
import torch
from src.classification.model import classify_image, load_classifier
from src.classification.screen_detector import detect_screen_photo


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image')
    args = parser.parse_args()
    torch.set_num_threads(4)
    model, classes = load_classifier()
    start = time.perf_counter()
    result = {'classification': classify_image(args.image, model, classes),
              'screen_detection': detect_screen_photo(args.image)}
    result['processing_seconds'] = round(time.perf_counter() - start, 4)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
