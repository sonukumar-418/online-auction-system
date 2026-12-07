import base64
import hashlib
import re
from markupsafe import escape
from cryptography.fernet import Fernet
from flask import current_app
from itsdangerous import URLSafeTimedSerializer


def sha256_text(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _fernet():
    raw = current_app.config["AES_SECRET_KEY"].encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(raw).digest())
    return Fernet(key)


def encrypt_text(value):
    if not value:
        return value
    return _fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_text(value):
    if not value:
        return value
    return _fernet().decrypt(value.encode("utf-8")).decode("utf-8")


def token_serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def make_token(email, salt):
    return token_serializer().dumps(email, salt=salt)


def read_token(token, salt, max_age):
    return token_serializer().loads(token, salt=salt, max_age=max_age)


def clean_user_text(value, max_length=None):
    if value is None:
        return value
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value)).strip()
    if max_length:
        text = text[:max_length]
    return str(escape(text))


def looks_like_xss(value):
    if not value:
        return False
    pattern = re.compile(r"(<\s*script|javascript:|onerror\s*=|onload\s*=|<\s*iframe|<\s*object)", re.I)
    return bool(pattern.search(str(value)))


def valid_image_signature(file_storage):
    head = file_storage.stream.read(16)
    file_storage.stream.seek(0)
    signatures = (
        b"\xff\xd8\xff",
        b"\x89PNG\r\n\x1a\n",
        b"GIF87a",
        b"GIF89a",
        b"RIFF",
    )
    if head.startswith(b"RIFF"):
        return head[8:12] == b"WEBP"
    return any(head.startswith(signature) for signature in signatures)
