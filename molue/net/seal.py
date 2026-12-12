"""Sealing exams, so nobody can read them before the exam starts.

An exam's key is made from two halves, and both are needed to open it:

1. The **arrival half**, a random 32-byte value. For every school that needs the exam, Oshodi
   locks a copy with that school's public key (X25519) and puts the locked copies in the exam's
   signed manifest. Only the school's own private key unlocks its copy.
2. The **release code**, 10 random bytes written as 16 letters and digits (for example
   K7QD-3MXA-PL2W-9RTB). Oshodi sends it to each school on exam morning, by SMS in a real
   rollout. It is useless without the arrival half.

Every piece is scrambled with the exam key (ChaCha20-Poly1305). Receivers and the bus carry the
scrambled pieces and the locked copies, but hold neither half. A school holds the arrival half
from the day the exam arrives, but cannot open it until the code comes. Someone who reads the
SMS cannot open it either, without the school's private key.

Pieces are scrambled the same way every time (the nonce comes from the exam key and the piece's
number), so a piece shared by two versions of an exam is still sent only once.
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


def exam_key(arrival_half: bytes, code: bytes) -> bytes:
    """The key that opens the exam's pieces, from both halves."""
    return HKDF(hashes.SHA256(), 32, salt=b"molue exam", info=b"exam key").derive(arrival_half + code)


def public_hex(private: X25519PrivateKey) -> str:
    return private.public_key().public_bytes(**RAW).hex()


def _wrap_key(shared: bytes, eph: bytes, school: bytes) -> bytes:
    return HKDF(hashes.SHA256(), 32, salt=eph + school, info=b"molue exam key").derive(shared)


def lock(file_key: bytes, school_public_hex: str) -> str:
    """Lock a key (here, the arrival half) so only the holder of this school's private key can unlock it."""
    school = bytes.fromhex(school_public_hex)
    eph = X25519PrivateKey.generate()
    eph_pub = eph.public_key().public_bytes(**RAW)
    wrap = _wrap_key(eph.exchange(X25519PublicKey.from_public_bytes(school)), eph_pub, school)
    nonce = os.urandom(12)
    return (eph_pub + nonce + ChaCha20Poly1305(wrap).encrypt(nonce, file_key, None)).hex()


def unlock(locked_hex: str, private: X25519PrivateKey) -> bytes:
    """Raises cryptography.exceptions.InvalidTag if this is not the school's copy."""
    data = bytes.fromhex(locked_hex)
    eph_pub, nonce, body = data[:32], data[32:44], data[44:]
    school = private.public_key().public_bytes(**RAW)
    wrap = _wrap_key(private.exchange(X25519PublicKey.from_public_bytes(eph_pub)), eph_pub, school)
    return ChaCha20Poly1305(wrap).decrypt(nonce, body, None)


def seal_piece(file_key: bytes, number: int, plain: bytes) -> bytes:
    nonce = hmac.new(file_key, number.to_bytes(8, "big"), hashlib.sha256).digest()[:12]
    return nonce + ChaCha20Poly1305(file_key).encrypt(nonce, plain, None)


def open_piece(file_key: bytes, sealed: bytes) -> bytes:
    return ChaCha20Poly1305(file_key).decrypt(sealed[:12], sealed[12:], None)
