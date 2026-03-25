"""URL shortening logic: code generation, validation, and URL management."""

import hashlib
import random
import re
import string
import time
from urllib.parse import urlparse

CHARSET = string.ascii_letters + string.digits
CODE_LENGTH = 6
RESERVED_CODES = {"api", "admin", "health", "stats", "bulk"}

# Precompiled URL regex for validation
_URL_REGEX = re.compile(
    r"^https?://"
    r"(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,}"
    r"(?::\d{1,5})?"
    r"(?:/[^\s]*)?$"
)


def generate_code(length: int = CODE_LENGTH) -> str:
    """Generate a random short code of the given length."""
    return "".join(random.choices(CHARSET, k=length))


def generate_code_from_url(url: str) -> str:
    """Generate a deterministic short code from a URL using a hash.

    Falls back to random if there's a collision (handled by caller).
    """
    digest = hashlib.sha256(url.encode()).hexdigest()
    code = ""
    for i in range(CODE_LENGTH):
        idx = int(digest[i * 2 : i * 2 + 2], 16) % len(CHARSET)
        code += CHARSET[idx]
    return code


def validate_url(url: str) -> tuple[bool, str]:
    """Validate a URL. Returns (is_valid, error_message)."""
    if not url:
        return False, "URL is empty"

    if len(url) > 2048:
        return False, "URL exceeds maximum length of 2048 characters"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return False, f"Invalid scheme '{parsed.scheme}': only http and https are allowed"

    if not parsed.netloc:
        return False, "URL has no host"

    if not _URL_REGEX.match(url):
        return False, "URL format is invalid"

    return True, ""


def validate_custom_code(code: str) -> tuple[bool, str]:
    """Validate a custom short code. Returns (is_valid, error_message)."""
    if not code:
        return False, "Code is empty"

    if len(code) < 3 or len(code) > 32:
        return False, "Code must be between 3 and 32 characters"

    if not re.match(r"^[a-zA-Z0-9_-]+$", code):
        return False, "Code may only contain letters, digits, hyphens, and underscores"

    if code.lower() in RESERVED_CODES:
        return False, f"Code '{code}' is reserved"

    return True, ""


def is_expired(created_at: float, ttl_seconds: int | None) -> bool:
    """Check whether a URL entry has expired."""
    if ttl_seconds is None:
        return False
    return time.time() > created_at + ttl_seconds
