"""Prototype blind Haar DWT / block DCT watermark, for authorized test images."""
import hashlib
import hmac
import os
import struct
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

WIDTH, HEIGHT = 1000, 700
STEP = 32.0
PAYLOAD_BITS = 128
COEFF = (2, 1)


def load_key():
    value = os.environ.get('DLP_WATERMARK_KEY', '')
    try:
        key = bytes.fromhex(value)
    except ValueError as exc:
        raise ValueError('DLP_WATERMARK_KEY must be hexadecimal') from exc
    if len(key) != 32:
        raise ValueError('Set DLP_WATERMARK_KEY to a 32-byte hexadecimal key')
    return key


def subkey(key, purpose):
    if len(key) != 32:
        raise ValueError('Expected a 32-byte key')
    return hmac.digest(key, b'dlp-watermark-v1/' + purpose, 'sha256')


def payload_bits(user_id, timestamp, key):
    body = struct.pack('>II', user_id, timestamp)
    tag = hmac.digest(subkey(key, b'auth'), body, 'sha256')[:8]
    return np.unpackbits(np.frombuffer(body + tag, dtype=np.uint8))


def decode_bits(bits, key):
    raw = np.packbits(bits).tobytes()
    body, tag = raw[:8], raw[8:]
    expected = hmac.digest(subkey(key, b'auth'), body, 'sha256')[:8]
    if not hmac.compare_digest(tag, expected):
        return {'authenticated': False, 'user_id': None, 'timestamp': None}
    user_id, timestamp = struct.unpack('>II', body)
    return {'authenticated': True, 'user_id': user_id, 'timestamp': timestamp}


def read_image(path):
    with Image.open(Path(path)) as img:
        return np.array(img.convert('RGB'))


def _ll(rgb):
    y = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    # Orthonormal Haar LL (the other subbands stay unchanged).
    return (y[0::2, 0::2] + y[0::2, 1::2] + y[1::2, 0::2] + y[1::2, 1::2]) / 2


def _positions(ll, key):
    rows, cols = ll.shape[0] // 8, ll.shape[1] // 8
    seed = int.from_bytes(subkey(key, b'positions')[:16], 'big')
    order = np.random.default_rng(seed).permutation(rows * cols)
    usable = (len(order) // PAYLOAD_BITS) * PAYLOAD_BITS
    if usable < PAYLOAD_BITS:
        raise ValueError('Image too small for watermark')
    return [(int(i // cols)*8, int(i % cols)*8) for i in order[:usable]]


def embed(rgb, user_id, timestamp, key, step=STEP):
    if rgb.shape != (HEIGHT, WIDTH, 3) or rgb.dtype != np.uint8:
        raise ValueError(f'Embedding requires an RGB uint8 image {WIDTH}x{HEIGHT}')
    if not np.isfinite(step) or step <= 0:
        raise ValueError('Invalid QIM step')
    ll = _ll(rgb)
    changed = ll.copy()
    bits = payload_bits(user_id, timestamp, key)
    for i, (r, c) in enumerate(_positions(ll, key)):
        block = cv2.dct(ll[r:r+8, c:c+8].copy())
        old = float(block[COEFF])
        bit = int(bits[i % PAYLOAD_BITS])
        # Nearest point of the lattice for the desired parity.
        q = 2 * round((old / step - bit) / 2) + bit
        block[COEFF] = q * step
        changed[r:r+8, c:c+8] = cv2.idct(block)
    # Inverse Haar for the LL delta; detail bands are unchanged.
    delta = np.repeat(np.repeat((changed - ll) / 2, 2, axis=0), 2, axis=1)
    return np.clip(np.rint(rgb.astype(np.float32) + delta[..., None]), 0, 255).astype(np.uint8)


def extract_bits(rgb, key, step=STEP):
    if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
        raise ValueError('Expected RGB uint8 image')
    if not np.isfinite(step) or step <= 0:
        raise ValueError('Invalid QIM step')
    # Recover the known export dimensions; not geometric registration.
    if rgb.shape[:2] != (HEIGHT, WIDTH):
        rgb = cv2.resize(rgb, (WIDTH, HEIGHT), interpolation=cv2.INTER_CUBIC)
    ll = _ll(rgb)
    votes = np.zeros(PAYLOAD_BITS, dtype=np.int32)
    for i, (r, c) in enumerate(_positions(ll, key)):
        block = cv2.dct(ll[r:r+8, c:c+8].copy())
        bit = int(round(float(block[COEFF]) / step)) % 2
        votes[i % PAYLOAD_BITS] += 1 if bit else -1
    return (votes > 0).astype(np.uint8)


def extract(rgb, key, step=STEP):
    return decode_bits(extract_bits(rgb, key, step), key)
