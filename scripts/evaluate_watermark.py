from io import BytesIO
from pathlib import Path

import cv2
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image
from skimage.metrics import peak_signal_noise_ratio, structural_similarity

from src.watermark.codec import (
    embed, extract_bits, decode_bits, payload_bits, load_key, read_image,
)

USER = 1001
TIMESTAMP = 1798190000  # fixed synthetic timestamp for reproducible experiments


def jpeg(rgb, quality):
    buf = BytesIO()
    Image.fromarray(rgb).save(buf, format='JPEG', quality=quality)
    buf.seek(0)
    with Image.open(buf) as img:
        return np.array(img.convert('RGB'))


def simulated_photo(rgb):
    h, w = rgb.shape[:2]
    src = np.float32([[0, 0], [w-1, 0], [w-1, h-1], [0, h-1]])
    dst = np.float32([[45, 25], [w-35, 50], [w-80, h-30], [25, h-65]])
    transformed = cv2.warpPerspective(rgb, cv2.getPerspectiveTransform(src, dst), (w, h))
    yy, xx = np.indices((h, w))
    moire = 8*np.sin(xx*0.65 + yy*0.15)
    return cv2.GaussianBlur(np.clip(transformed.astype(float)+moire[..., None], 0, 255).astype(np.uint8), (3,3), 0)


def variants(rgb):
    h, w = rgb.shape[:2]
    return {
        'PNG': rgb,
        'JPEG 90': jpeg(rgb, 90),
        'JPEG 70': jpeg(rgb, 70),
        'JPEG 50': jpeg(rgb, 50),
        'Resize 75%': cv2.resize(rgb, (int(w*.75), int(h*.75)), interpolation=cv2.INTER_AREA),
        'Center crop 90%': rgb[h//20:h-h//20, w//20:w-w//20],
        'Simulated photo': simulated_photo(rgb),
    }


def main():
    key = load_key()
    root = Path('data/synthetic/val')
    paths = [p for label in ('sensitive_document', 'screenshot') for p in sorted((root/label).glob('*.png'))[:5]]
    if len(paths) != 10:
        raise RuntimeError('Expected five validation images per class')
    expected = payload_bits(USER, TIMESTAMP, key)
    rows, quality = [], []
    negative_auth = 0
    metrics = Path('results/metrics'); metrics.mkdir(parents=True, exist_ok=True)
    figures = Path('results/screenshots'); figures.mkdir(parents=True, exist_ok=True)
    for i, path in enumerate(paths):
        original = read_image(path)
        marked = embed(original, USER, TIMESTAMP, key)
        psnr = float(peak_signal_noise_ratio(original, marked, data_range=255))
        ssim = float(structural_similarity(original, marked, channel_axis=-1, data_range=255))
        quality.append({'label':path.parent.name, 'source':path.stem, 'PSNR_dB':psnr, 'SSIM':ssim})
        negative_auth += int(decode_bits(extract_bits(original, key), key)['authenticated'])
        for name, image in variants(marked).items():
            bits = extract_bits(image, key)
            decoded = decode_bits(bits, key)
            recovered = decoded['authenticated'] and decoded['user_id'] == USER and decoded['timestamp'] == TIMESTAMP
            rows.append({'label':path.parent.name,'source':path.stem,'transformation':name,'BER':float(np.mean(bits != expected)),'recovered':int(recovered)})
        if i == 0:
            diff = np.clip(np.abs(marked.astype(float)-original.astype(float))*12, 0, 255).astype(np.uint8)
            fig, axes = plt.subplots(1,3,figsize=(15,4))
            for ax, img, label in zip(axes,[original,marked,diff],['Original','Watermarked','Absolute difference ×12']):
                ax.imshow(img); ax.set_title(label); ax.axis('off')
            fig.tight_layout(); fig.savefig(figures/'06_watermark_comparison.png',dpi=150); plt.close(fig)
        print(f'[{i+1}/{len(paths)}] {path.parent.name} - PSNR={psnr:.2f} dB SSIM={ssim:.4f}',flush=True)
    df = pd.DataFrame(rows); q = pd.DataFrame(quality)
    summary = df.groupby('transformation', sort=False).agg(images=('BER','size'), mean_BER=('BER','mean'), recovered=('recovered','sum')).reset_index()
    summary['recovery_rate'] = summary['recovered']/summary['images']
    df.to_csv(metrics/'watermark_trials.csv',index=False)
    q.to_csv(metrics/'watermark_quality.csv',index=False)
    summary.to_csv(metrics/'watermark_robustness.csv',index=False)
    pd.DataFrame([{'images':len(paths),'mean_PSNR_dB':q.PSNR_dB.mean(),'min_PSNR_dB':q.PSNR_dB.min(),'mean_SSIM':q.SSIM.mean(),'negative_authenticated':negative_auth}]).to_csv(metrics/'watermark_summary.csv',index=False)
    print('\n=== VISUAL QUALITY ===')
    print(f'Mean PSNR: {q.PSNR_dB.mean():.2f} dB | Minimum PSNR: {q.PSNR_dB.min():.2f} dB | Mean SSIM: {q.SSIM.mean():.4f}')
    print(f'Unmarked images authenticated: {negative_auth}/{len(paths)}')
    print('\n=== ROBUSTNESS ==='); print(summary.round(4).to_string(index=False))
    fig, axes = plt.subplots(1,2,figsize=(12,5))
    axes[0].barh(summary.transformation, summary.mean_BER); axes[0].set_xlim(0,1); axes[0].set_title('Mean bit error rate (lower is better)')
    axes[1].barh(summary.transformation, summary.recovery_rate); axes[1].set_xlim(0,1); axes[1].set_title('Authenticated recovery rate')
    for ax in axes: ax.invert_yaxis(); ax.grid(axis='x',alpha=.2)
    fig.tight_layout(); fig.savefig(figures/'06_watermark_robustness.png',dpi=150); plt.close(fig)


if __name__ == '__main__':
    main()
