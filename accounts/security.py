import base64
import hashlib
import os

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _get_fernet() -> Fernet:
    """Derive a stable Fernet key from DRIVEGO_FIELD_KEY or Django SECRET_KEY."""
    secret = os.environ.get('DRIVEGO_FIELD_KEY') or settings.SECRET_KEY
    digest = hashlib.sha256(secret.encode('utf-8')).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_value(plaintext: str) -> str:
    """Encrypt sensitive text (e.g., driving licence number) before storing in DB."""
    if not plaintext:
        return ''
    token = _get_fernet().encrypt(plaintext.strip().upper().encode('utf-8'))
    return token.decode('utf-8')


def decrypt_value(token: str) -> str:
    """Decrypt a previously encrypted value; return empty string if invalid."""
    if not token:
        return ''
    try:
        return _get_fernet().decrypt(token.encode('utf-8')).decode('utf-8')
    except (InvalidToken, ValueError, TypeError):
        return ''


def mask_licence(plaintext: str) -> str:
    """Return a privacy-safe masked representation like KA01••••1234."""
    cleaned = (plaintext or '').strip().upper().replace(' ', '').replace('-', '')
    if not cleaned:
        return ''
    if len(cleaned) <= 4:
        return '•' * len(cleaned)
    if len(cleaned) <= 8:
        return f"{cleaned[:2]}{'•' * (len(cleaned) - 4)}{cleaned[-2:]}"
    return f"{cleaned[:4]}{'•' * (len(cleaned) - 8)}{cleaned[-4:]}"


def mask_from_last4(last4: str) -> str:
    """Return a masked display string when only the last 4 characters are shown."""
    if not last4:
        return ''
    return f"•••• •••• {last4}"
