import hashlib


def sha256_hex(*parts: object) -> str:
    """Joins all `parts` with `|` and returns the SHA256 hex digest.
    Avoids duplicating the SAME logic across
    `fine_engine`/`law_articles`/`evidence_service` (DRY, §21)."""
    payload = "|".join(str(p) for p in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha256_file_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
