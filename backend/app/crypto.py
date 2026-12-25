"""Field- and file-level encryption at rest (Fernet: AES-128-CBC + HMAC-SHA256)."""
from cryptography.fernet import Fernet, MultiFernet
from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from .config import get_settings


def _fernet() -> MultiFernet:
    return MultiFernet([Fernet(k.strip().encode()) for k in get_settings().data_encryption_key.split(",")])


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(data: bytes) -> bytes:
    return _fernet().decrypt(data)


class EncryptedText(TypeDecorator):
    """Transparent encryption for sensitive columns (names, phones, statements, OCR text)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt_bytes(value.encode("utf-8")).decode("ascii")

    def process_result_value(self, value, dialect):
        return None if value is None else decrypt_bytes(value.encode("ascii")).decode("utf-8")
