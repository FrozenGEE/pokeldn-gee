"""The WebDAV password, encrypted at rest (AES-256-GCM), kept in settings.json as
`webdav_secret` = ``v1:<salt>:<nonce>:<cipher>`` (base64), so a settings file or backup copied away
does not carry the plaintext.

The AES key comes from 32 random bytes in the data folder's ``webdav.key``: on Windows that file is
wrapped with DPAPI, so only the same user account can unwrap it; on the other platforms it relies on
the app's own private storage (the Android app's sandbox, the user's home folder). The salt and a
fresh nonce per save mean the same password never encrypts to the same ciphertext twice.
"""
import base64
import hashlib
import os
import secrets
import sys
from pathlib import Path

from pokeldn.app.paths import DATA

KEY_FILE = DATA / "webdav.key"
VERSION = "v1"
ITERATIONS = 200_000
DPAPI = b"DPAPI1"
RAW = b"RAW1"


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Windows DPAPI on `data`; OSError when the call fails (then the key is stored raw)."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    target = Blob()
    call = ctypes.windll.crypt32.CryptUnprotectData if protect is False else ctypes.windll.crypt32.CryptProtectData
    if not call(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(target)):
        raise OSError("DPAPI refused")
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(target.pbData)


def _master() -> bytes:
    """The 32-byte key: unwrapped from webdav.key, or made now (DPAPI-wrapped on Windows)."""
    try:
        stored = KEY_FILE.read_bytes()
    except OSError:
        stored = b""
    if stored[:len(DPAPI)] == DPAPI:
        try:
            return _dpapi(stored[len(DPAPI):], protect=False)
        except OSError:
            # Another user account or machine: a throwaway key, and the old secret reads as empty. The
            # file is left as it was, so the original account can still open it.
            return secrets.token_bytes(32)
    if stored[:len(RAW)] == RAW and len(stored) == len(RAW) + 32:
        return stored[len(RAW):]
    key = secrets.token_bytes(32)
    blob = key
    if sys.platform == "win32":
        try:
            blob = DPAPI + _dpapi(key, protect=True)
        except OSError:
            blob = RAW + key
    else:
        blob = RAW + key
    try:
        KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
        KEY_FILE.write_bytes(blob)
        if os.name != "nt":
            os.chmod(KEY_FILE, 0o600)
    except OSError:
        pass
    return key


def encrypt(password: str) -> str:
    """`password` as the stored form; "" stays empty (nothing saved)."""
    if not password:
        return ""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce = secrets.token_bytes(16), secrets.token_bytes(12)
    key = hashlib.pbkdf2_hmac("sha256", _master(), salt, ITERATIONS)
    cipher = AESGCM(key).encrypt(nonce, password.encode("utf-8"), None)
    encode = lambda data: base64.b64encode(data).decode("ascii")
    return ":".join((VERSION, encode(salt), encode(nonce), encode(cipher)))


def decrypt(blob: str) -> str:
    """The password `blob` holds, or "" when it is empty, another version, or this user/machine cannot
    decrypt it (a restored settings file, a copied data folder)."""
    parts = (blob or "").split(":")
    if len(parts) != 4 or parts[0] != VERSION:
        return ""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        salt, nonce, cipher = (base64.b64decode(part) for part in parts[1:])
        key = hashlib.pbkdf2_hmac("sha256", _master(), salt, ITERATIONS)
        return AESGCM(key).decrypt(nonce, cipher, None).decode("utf-8")
    except Exception:   # a wrong key, a damaged value: the field starts empty
        return ""
