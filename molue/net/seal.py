"""Sealing exams, so nobody can read them before the exam starts.

Each exam has one random **exam key**, which scrambles every piece (ChaCha20-Poly1305). For every
school that needs the exam, Oshodi locks a copy of the exam key that needs **two things** to open:

1. **the school's private key** (X25519), which never leaves the school's device, and
2. **the school's own release code**, 10 random bytes written as 16 letters and digits (for
   example K7QD-3MXA-PL2W-9RTB), sent to that school alone on exam morning, by SMS in a real
   rollout. Every school gets a different code.

The locked copies travel in the exam's signed manifest. Receivers and the bus carry the scrambled
pieces and the locked copies, but can open neither. A school cannot open its copy before its code
comes. Someone who reads an SMS cannot open anything without that school's private key. A stolen
school device has the private key, but Oshodi never sends that school another code, and another
school's code does not fit its lock.

Pieces are scrambled the same way every time: the nonce is made from the exam key and the piece's
own content. So a piece two versions share is still sent only once, and two different pieces never
share a nonce (which would let someone holding both learn how they differ).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RAW = dict(encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw)


def new_file_key() -> bytes:
    return os.urandom(32)


def new_code() -> bytes:
    return os.urandom(10)


def format_code(raw: bytes) -> str:
    """16 characters in groups of four: short enough to send, and to type, by SMS."""
    text = base64.b32encode(raw).decode()
    return "-".join(text[i:i + 4] for i in range(0, len(text), 4))


def parse_code(text: str) -> bytes:
    return base64.b32decode(text.replace("-", "").replace(" ", "").upper())


def public_hex(private: X25519PrivateKey) -> str:
    return private.public_key().public_bytes(**RAW).hex()


def _wrap_key(shared: bytes, code: bytes, eph: bytes, school: bytes) -> bytes:
    return HKDF(hashes.SHA256(), 32, salt=eph + school, info=b"molue exam key v2").derive(shared + code)


def lock(file_key: bytes, school_public_hex: str, code: bytes) -> str:
    """Lock the exam key so it opens only with this school's private key and this school's code."""
    school = bytes.fromhex(school_public_hex)
    eph = X25519PrivateKey.generate()
    eph_pub = eph.public_key().public_bytes(**RAW)
    wrap = _wrap_key(eph.exchange(X25519PublicKey.from_public_bytes(school)), code, eph_pub, school)
    nonce = os.urandom(12)
    return (eph_pub + nonce + ChaCha20Poly1305(wrap).encrypt(nonce, file_key, None)).hex()


def unlock(locked_hex: str, private: X25519PrivateKey, code: bytes) -> bytes:
    """Raises cryptography.exceptions.InvalidTag if this is not the school's copy, or not its code."""
    data = bytes.fromhex(locked_hex)
    eph_pub, nonce, body = data[:32], data[32:44], data[44:]
    school = private.public_key().public_bytes(**RAW)
    wrap = _wrap_key(private.exchange(X25519PublicKey.from_public_bytes(eph_pub)), code, eph_pub, school)
    return ChaCha20Poly1305(wrap).decrypt(nonce, body, None)


def seal_piece(file_key: bytes, plain: bytes) -> bytes:
    """The nonce comes from the content, so equal pieces seal alike and different pieces never share one."""
    nonce = hmac.new(file_key, b"molue piece nonce" + plain, hashlib.sha256).digest()[:12]
    return nonce + ChaCha20Poly1305(file_key).encrypt(nonce, plain, None)


def open_piece(file_key: bytes, sealed: bytes) -> bytes:
    return ChaCha20Poly1305(file_key).decrypt(sealed[:12], sealed[12:], None)
