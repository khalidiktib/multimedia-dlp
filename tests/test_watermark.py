from io import BytesIO

import numpy as np
from PIL import Image, ImageDraw
import pytest
from skimage.metrics import peak_signal_noise_ratio

from src.watermark.codec import embed, extract, payload_bits, decode_bits

KEY = bytes(range(32))  # test fixture only; never a deployment key
USER, TS = 1001, 1798190000


@pytest.fixture(scope='module')
def images():
    im = Image.new('RGB',(1000,700),'#f9fafb')
    draw = ImageDraw.Draw(im)
    draw.rectangle((0,0,1000,110),fill='#163d65')
    draw.text((55,155),'SYNTHETIC TEST DOCUMENT',fill='#202020')
    original = np.array(im)
    return original, embed(original,USER,TS,KEY)


def test_roundtrip(images):
    assert extract(images[1],KEY) == {'authenticated':True,'user_id':USER,'timestamp':TS}


def test_wrong_key(images):
    assert not extract(images[1],b'Z'*32)['authenticated']


def test_unmarked(images):
    assert not extract(images[0],KEY)['authenticated']


def test_tampered_payload():
    bits = payload_bits(USER,TS,KEY); bits[0] ^= 1
    assert not decode_bits(bits,KEY)['authenticated']


def test_quality(images):
    assert peak_signal_noise_ratio(*images,data_range=255) > 38


def test_jpeg_70(images):
    buf = BytesIO(); Image.fromarray(images[1]).save(buf,format='JPEG',quality=70); buf.seek(0)
    with Image.open(buf) as img:
        assert extract(np.array(img.convert('RGB')),KEY)['authenticated']


def test_wrong_dimensions():
    with pytest.raises(ValueError):
        embed(np.zeros((20,20,3),dtype=np.uint8),USER,TS,KEY)
