import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

from src.watermark.codec import embed, extract, load_key, read_image


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    ins = sub.add_parser('embed')
    ins.add_argument('image')
    ins.add_argument('output')
    ins.add_argument('--user-id', type=int, required=True)
    ext = sub.add_parser('extract')
    ext.add_argument('image')
    args = p.parse_args()
    key = load_key()
    image = read_image(args.image)
    if args.command == 'embed':
        output = Path(args.output)
        if output.suffix.lower() != '.png':
            p.error('Save the original watermarked export as PNG')
        marked = embed(image, args.user_id, int(datetime.now(timezone.utc).timestamp()), key)
        output.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(marked).save(output)
        result = extract(marked, key)
        result['output'] = str(output)
        result['PSNR_dB'] = float(peak_signal_noise_ratio(image, marked, data_range=255))
        result['SSIM'] = float(structural_similarity(image, marked, channel_axis=-1, data_range=255))
    else:
        result = extract(image, key)
    if result['authenticated']:
        result['timestamp_utc'] = datetime.fromtimestamp(result['timestamp'], timezone.utc).isoformat()
    print(json.dumps(result, indent=2))
    if not result['authenticated']:
        raise SystemExit(2)


if __name__ == '__main__':
    main()
