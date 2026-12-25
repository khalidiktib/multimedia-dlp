import os
import hashlib
import hmac
import secrets
import time
import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600_000)
    return salt.hex() + ':' + digest.hex()


def check_password(password, encoded):
    salt, digest = encoded.split(':')
    actual = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 600_000)
    return hmac.compare_digest(actual.hex(), digest)


def issue_token(user_id, key):
    now = int(time.time())
    return jwt.encode({'sub': str(user_id), 'iat': now, 'exp': now + 1800,
                       'iss': 'multimedia-dlp', 'aud': 'dlp-api'}, key, algorithm='HS256')


def read_token(token, key):
    return int(jwt.decode(token, key, algorithms=['HS256'], issuer='multimedia-dlp',
                          audience='dlp-api', options={'require': ['sub', 'iat', 'exp']})['sub'])


def seal(data, key, aad):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad.encode())


def unseal(blob, key, aad):
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad.encode())
