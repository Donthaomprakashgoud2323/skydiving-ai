import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from app.config.settings import get_settings

settings = get_settings()


def _get_fernet() -> Fernet:
    """Derive a deterministic Fernet key from SECRET_KEY (keys stay encrypted at rest)."""
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    fernet_key = base64.urlsafe_b64encode(digest)
    return Fernet(fernet_key)


def encrypt_api_key(raw_key: str) -> str:
    return _get_fernet().encrypt(raw_key.strip().encode("utf-8")).decode("utf-8")


def decrypt_api_key(encrypted_key: str) -> str:
    try:
        return _get_fernet().decrypt(encrypted_key.encode("utf-8")).decode("utf-8")
    except (InvalidToken, Exception):
        raise ValueError("Unable to decrypt stored API key. Ensure SECRET_KEY has not changed.")


def mask_api_key(raw_key: str) -> str:
    clean = raw_key.strip()
    if len(clean) <= 8:
        return "••••" + clean[-2:] if len(clean) >= 2 else "••••"
    prefix = clean[:4]
    suffix = clean[-4:]
    return f"{prefix}••••{suffix}"
