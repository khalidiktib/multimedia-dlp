import argparse
import json
from src.policy.pipeline import DLPPipeline


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image')
    parser.add_argument('--destination', choices=['internal', 'external'], required=True)
    parser.add_argument('--role', choices=['employee', 'contractor'], default='employee')
    args = parser.parse_args()
    print(json.dumps(DLPPipeline().inspect(args.image, {
        'destination': args.destination, 'role': args.role}), indent=2))


if __name__ == '__main__':
    main()
