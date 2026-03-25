"""
User management: registration, authentication, profiles, and addresses.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from store import Store


@dataclass
class Address:
    id: str
    label: str  # e.g. "home", "work"
    street: str
    city: str
    state: str
    zip_code: str
    country: str
    is_default: bool = False


@dataclass
class User:
    id: str
    email: str
    username: str
    password_hash: str
    salt: str
    first_name: str
    last_name: str
    addresses: list[Address] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((password + salt).encode()).hexdigest()


class UserService:
    """Manages user registration, authentication, and profile operations."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def register(
        self,
        email: str,
        username: str,
        password: str,
        first_name: str = "",
        last_name: str = "",
    ) -> User:
        """Register a new user. Raises ValueError on duplicate email/username."""
        with self.store.lock():
            for u in self.store.users.values():
                if u.email == email:
                    raise ValueError(f"Email already registered: {email}")
                if u.username == username:
                    raise ValueError(f"Username already taken: {username}")

            salt = secrets.token_hex(16)
            user = User(
                id=str(uuid.uuid4()),
                email=email,
                username=username,
                password_hash=_hash_password(password, salt),
                salt=salt,
                first_name=first_name,
                last_name=last_name,
            )
            self.store.users[user.id] = user
            return user

    def login(self, email: str, password: str) -> str:
        """Authenticate user and return a session token. Raises ValueError on failure."""
        with self.store.lock():
            user = self._find_by_email(email)
            if user is None:
                raise ValueError("Invalid email or password")
            if _hash_password(password, user.salt) != user.password_hash:
                raise ValueError("Invalid email or password")
            token = secrets.token_hex(32)
            self.store.sessions[token] = user.id
            return token

    def logout(self, token: str) -> None:
        """Invalidate a session token."""
        with self.store.lock():
            self.store.sessions.pop(token, None)

    def get_current_user(self, token: str) -> Optional[User]:
        """Resolve a session token to a user."""
        with self.store.lock():
            user_id = self.store.sessions.get(token)
            if user_id is None:
                return None
            return self.store.users.get(user_id)

    def get_user(self, user_id: str) -> User:
        """Fetch a user by ID. Raises KeyError if not found."""
        with self.store.lock():
            if user_id not in self.store.users:
                raise KeyError(f"User not found: {user_id}")
            return self.store.users[user_id]

    def update_profile(
        self,
        user_id: str,
        *,
        first_name: Optional[str] = None,
        last_name: Optional[str] = None,
        email: Optional[str] = None,
    ) -> User:
        """Update user profile fields. Returns updated user."""
        with self.store.lock():
            user = self.get_user(user_id)
            if email is not None and email != user.email:
                for u in self.store.users.values():
                    if u.email == email:
                        raise ValueError(f"Email already registered: {email}")
                user.email = email
            if first_name is not None:
                user.first_name = first_name
            if last_name is not None:
                user.last_name = last_name
            user.updated_at = datetime.utcnow()
            return user

    def change_password(self, user_id: str, old_password: str, new_password: str) -> None:
        """Change user password. Raises ValueError if old password is wrong."""
        with self.store.lock():
            user = self.get_user(user_id)
            if _hash_password(old_password, user.salt) != user.password_hash:
                raise ValueError("Incorrect current password")
            user.salt = secrets.token_hex(16)
            user.password_hash = _hash_password(new_password, user.salt)
            user.updated_at = datetime.utcnow()

    def add_address(self, user_id: str, address: Address) -> Address:
        """Add a shipping address to the user's profile."""
        with self.store.lock():
            user = self.get_user(user_id)
            if address.is_default:
                for a in user.addresses:
                    a.is_default = False
            if not user.addresses:
                address.is_default = True
            user.addresses.append(address)
            user.updated_at = datetime.utcnow()
            return address

    def remove_address(self, user_id: str, address_id: str) -> None:
        """Remove an address from the user's profile."""
        with self.store.lock():
            user = self.get_user(user_id)
            user.addresses = [a for a in user.addresses if a.id != address_id]
            if user.addresses and not any(a.is_default for a in user.addresses):
                user.addresses[0].is_default = True
            user.updated_at = datetime.utcnow()

    def set_default_address(self, user_id: str, address_id: str) -> None:
        """Set an address as the default."""
        with self.store.lock():
            user = self.get_user(user_id)
            found = False
            for a in user.addresses:
                if a.id == address_id:
                    a.is_default = True
                    found = True
                else:
                    a.is_default = False
            if not found:
                raise KeyError(f"Address not found: {address_id}")
            user.updated_at = datetime.utcnow()

    def _find_by_email(self, email: str) -> Optional[User]:
        for u in self.store.users.values():
            if u.email == email:
                return u
        return None
