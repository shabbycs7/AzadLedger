"""Field- and file-level encryption at rest (Fernet: AES-128-CBC + HMAC-SHA256)."""
import json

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


LOCKED = "gAAAAA"  # every Fernet token starts like this


def open_text(value: str) -> str:
    """Rows written before a column was encrypted are still plain. app.upgrade locks them; until then they can be read."""
    return decrypt_bytes(value.encode("ascii")).decode("utf-8") if value.startswith(LOCKED) else value


class EncryptedText(TypeDecorator):
    """Transparent encryption for sensitive columns (names, phones, statements, OCR text)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt_bytes(value.encode("utf-8")).decode("ascii")

    def process_result_value(self, value, dialect):
        return None if value is None else open_text(value)


class EncryptedJSON(TypeDecorator):
    """The same for lists and answers: PostgreSQL sees only locked text, never the fields."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else encrypt_bytes(json.dumps(value, ensure_ascii=False, default=str).encode("utf-8")).decode("ascii")

    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(open_text(value))
