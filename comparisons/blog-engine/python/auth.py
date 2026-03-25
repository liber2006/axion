"""
Token-based authentication module.
Handles user registration, login, and token validation.
"""

import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Optional

from store import Store


@dataclass
class User:
    id: str
    username: str
    password_hash: str
    salt: str
    display_name: str
    created_at: str


@dataclass
class AuthToken:
    token: str
    user_id: str
    expires_at: float


class AuthError(Exception):
    pass


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((password + salt).encode()).hexdigest()


class AuthService:
    """Manages user accounts and authentication tokens."""

    TOKEN_TTL = 86400  # 24 hours

    def __init__(self, store: Store):
        self._store = store
        self._tokens: dict[str, AuthToken] = {}

    def register(self, username: str, password: str, display_name: str) -> dict:
        """Register a new user. Raises AuthError if username is taken."""
        existing = self._store.query(
            "users", lambda u: u["username"] == username
        )
        if existing:
            raise AuthError(f"Username '{username}' is already taken")

        salt = secrets.token_hex(16)
        user_id = secrets.token_hex(8)
        user = {
            "id": user_id,
            "username": username,
            "password_hash": _hash_password(password, salt),
            "salt": salt,
            "display_name": display_name,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        self._store.put("users", user_id, user)
        return {"id": user_id, "username": username, "display_name": display_name}

    def login(self, username: str, password: str) -> str:
        """Authenticate and return a token. Raises AuthError on failure."""
        users = self._store.query("users", lambda u: u["username"] == username)
        if not users:
            raise AuthError("Invalid username or password")

        user = users[0]
        if _hash_password(password, user["salt"]) != user["password_hash"]:
            raise AuthError("Invalid username or password")

        token = secrets.token_urlsafe(32)
        self._tokens[token] = AuthToken(
            token=token,
            user_id=user["id"],
            expires_at=time.time() + self.TOKEN_TTL,
        )
        return token

    def validate_token(self, token: str) -> dict:
        """Validate a token and return the associated user. Raises AuthError if invalid."""
        auth_token = self._tokens.get(token)
        if not auth_token:
            raise AuthError("Invalid token")
        if time.time() > auth_token.expires_at:
            del self._tokens[token]
            raise AuthError("Token expired")

        user = self._store.get("users", auth_token.user_id)
        if not user:
            raise AuthError("User not found")

        return {
            "id": user["id"],
            "username": user["username"],
            "display_name": user["display_name"],
        }

    def logout(self, token: str) -> bool:
        """Invalidate a token. Returns True if the token existed."""
        if token in self._tokens:
            del self._tokens[token]
            return True
        return False
