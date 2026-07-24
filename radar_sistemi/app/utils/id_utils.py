import secrets
import uuid


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex}"


def new_session_id() -> str:
    return f"sess_{uuid.uuid4().hex}"


def new_opaque_token(nbytes: int = 32) -> str:
    """Cryptographically random, URL-safe text for session/refresh tokens."""
    return secrets.token_urlsafe(nbytes)
