import io
import warnings
import zipfile
from pathlib import Path
from PIL import Image, ImageOps

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 12_000_000
MAX_PAGES = 5


def pages_from_bytes(raw):
    if not raw or len(raw) > MAX_BYTES:
        raise ValueError('Empty or oversized file')
    if raw.startswith(b'%PDF-'):
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(raw)
        try:
            if not 1 <= len(doc) <= MAX_PAGES:
                raise ValueError('PDF page limit exceeded')
            pages = []
            for i in range(len(doc)):
                page = doc[i]
                try:
                    w, h = page.get_size()
                    if not (0 < w <= 14400 and 0 < h <= 14400):
                        raise ValueError('Invalid page dimensions')
                    scale = min(2, 1800 / max(w, h))
                    bitmap = page.render(scale=scale)
                    try: pages.append(bitmap.to_pil().convert('RGB').copy())
                    finally: bitmap.close()
                finally: page.close()
            return 'pdf', pages
        finally: doc.close()
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG', 'JPEG') or im.width * im.height > MAX_PIXELS:
                raise ValueError('Unsupported image format or dimensions')
            if getattr(im, 'n_frames', 1) != 1:
                raise ValueError('Animated images unsupported')
            return 'image', [ImageOps.exif_transpose(im).convert('RGB')]


def make_export(pages, user_id, timestamp, key):
    import numpy as np
    from src.watermark.codec import embed, extract, WIDTH, HEIGHT
    output = []
    for page in pages:
        canvas = Image.new('RGB', (WIDTH, HEIGHT), 'white')
        resized = ImageOps.contain(page, (WIDTH, HEIGHT), Image.Resampling.LANCZOS)
        canvas.paste(resized, ((WIDTH-resized.width)//2, (HEIGHT-resized.height)//2))
        marked = embed(np.array(canvas), user_id, timestamp, key)
        result = extract(marked, key)
        if not result['authenticated'] or result['user_id'] != user_id or result['timestamp'] != timestamp:
            raise ValueError('Watermark verification failed')
        buf = io.BytesIO(); Image.fromarray(marked).save(buf, format='PNG'); output.append(buf.getvalue())
    if len(output) == 1: return output[0], 'image/png', 'export.png'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, data in enumerate(output, 1): z.writestr(f'page_{i:03d}.png', data)
    return buf.getvalue(), 'application/zip', 'export.zip'
