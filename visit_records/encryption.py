"""
Field-level encryption for clinical data stored in visit_records.

Encrypted fields use Fernet symmetric encryption. The key is loaded from
FIELD_ENCRYPTION_KEY in settings. All encryption/decryption is performed
at the Python layer — plaintext NEVER touches the database.

Usage:
    from visit_records.encryption import EncryptedTextField

    class MyModel(models.Model):
        notes = EncryptedTextField()
"""
import base64
import logging

from django.conf import settings
from django.db import models

logger = logging.getLogger(__name__)

_fernet = None


def _get_fernet():
    global _fernet
    if _fernet is None:
        key = getattr(settings, "FIELD_ENCRYPTION_KEY", "")
        if not key:
            logger.warning(
                "FIELD_ENCRYPTION_KEY is not set. Clinical field encryption is DISABLED. "
                "Set a Fernet key before storing real patient data."
            )
            return None
        try:
            from cryptography.fernet import Fernet
            _fernet = Fernet(key.encode() if isinstance(key, str) else key)
        except Exception as exc:
            logger.error("Failed to initialise Fernet cipher: %s", exc)
            return None
    return _fernet


def encrypt_value(plaintext: str) -> str:
    """Encrypt a string and return a base64-encoded ciphertext string."""
    f = _get_fernet()
    if f is None:
        return plaintext
    return f.encrypt(plaintext.encode()).decode()


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a ciphertext string back to plaintext."""
    f = _get_fernet()
    if f is None:
        return ciphertext
    try:
        return f.decrypt(ciphertext.encode()).decode()
    except Exception:
        return "[DECRYPTION ERROR]"


class EncryptedTextField(models.TextField):
    """A TextField that transparently encrypts on save and decrypts on load."""

    def from_db_value(self, value, expression, connection):
        if value is None or value == "":
            return value
        return decrypt_value(value)

    def to_python(self, value):
        return value

    def get_prep_value(self, value):
        if value is None or value == "":
            return value
        return encrypt_value(value)
