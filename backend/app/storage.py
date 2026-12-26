"""Encrypted evidence storage. Files live outside the web root under random names."""
import hashlib
import io
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image
from sqlalchemy import text

from .config import get_settings
from .crypto import decrypt_bytes, encrypt_bytes
from .db import engine

IMAGE = {"image/jpeg", "image/png", "image/webp"}
AUDIO = {"audio/webm", "audio/ogg", "audio/wav", "audio/mpeg", "audio/mp4"}
DOCS = {"application/pdf"}
FORMATS = ("JPEG", "PNG", "WEBP")  # no other image decoder is ever used on an upload


def sniff(data: bytes) -> str | None:
    """Decide the type from the file's own bytes. The name and claimed type are not trusted."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:4] == b"\x1aE\xdf\xa3":
        return "audio/webm"
    if data[:4] == b"OggS":
        return "audio/ogg"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if data[4:8] == b"ftyp":
        return "audio/mp4"
    return None


def read_upload(upload: UploadFile, allowed: set[str]) -> tuple[bytes, str]:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"This file is too large. The limit is {get_settings().max_upload_mb} MB.")
    if not data:
        raise HTTPException(400, "This file is empty.")
    mime = sniff(data)
    if mime not in allowed:
        raise HTTPException(415, "This type of file is not accepted. Use a photo (JPG, PNG, WEBP), PDF or audio recording.")
    if mime in IMAGE:
        try:
            with Image.open(io.BytesIO(data), formats=FORMATS) as img:
                if img.width * img.height > 60_000_000:
                    raise HTTPException(413, "This photo is too large. Take it again at a smaller size.")
                img.verify()
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
            raise HTTPException(415, "This photo is damaged and cannot be opened. Please take it again.") from exc
    return data, mime


def _path(key: str) -> Path:
    if not key.replace("-", "").isalnum():
        raise ValueError("bad storage key")
    return get_settings().storage_dir / key[:2] / f"{key}.enc"


def save(data: bytes) -> tuple[str, str]:
    key = uuid.uuid4().hex
    if get_settings().files_in_db:
        with engine.begin() as c:
            c.execute(text("INSERT INTO file_store (key, content) VALUES (:k, :c)"), {"k": key, "c": encrypt_bytes(data)})
        return key, hashlib.sha256(data).hexdigest()
    path = _path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encrypt_bytes(data))
    return key, hashlib.sha256(data).hexdigest()


def load(key: str, expected_sha256: str | None = None) -> bytes:
    if get_settings().files_in_db:
        with engine.connect() as c:
            raw = c.execute(text("SELECT content FROM file_store WHERE key = :k"), {"k": key}).scalar()
        if raw is None:
            raise HTTPException(404, "This file was not found.")
    else:
        raw = _path(key).read_bytes()
    data = decrypt_bytes(bytes(raw))
    if expected_sha256 and hashlib.sha256(data).hexdigest() != expected_sha256:
        raise HTTPException(500, "Integrity check failed: the stored file no longer matches its original fingerprint.")
    return data


def remove(key: str) -> None:
    """Only used when a worker takes back a file before sending the complaint."""
    if get_settings().files_in_db:
        with engine.begin() as c:
            c.execute(text("DELETE FROM file_store WHERE key = :k"), {"k": key})
        return
    _path(key).unlink(missing_ok=True)
