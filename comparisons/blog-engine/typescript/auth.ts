/**
 * Token-based authentication module.
 * Handles user registration, login, and token validation.
 */

import { createHash, randomBytes } from "crypto";
import { Store } from "./store";
import { User, UserInfo, AuthToken } from "./types";

export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "AuthError";
  }
}

function hashPassword(password: string, salt: string): string {
  return createHash("sha256").update(password + salt).digest("hex");
}

function generateId(): string {
  return randomBytes(8).toString("hex");
}

function generateToken(): string {
  return randomBytes(32).toString("base64url");
}

export class AuthService {
  private static readonly TOKEN_TTL = 86400 * 1000; // 24 hours in ms
  private tokens = new Map<string, AuthToken>();

  constructor(private store: Store) {}

  register(username: string, password: string, displayName: string): UserInfo {
    const existing = this.store.query<User>("users", (u) => u.username === username);
    if (existing.length > 0) {
      throw new AuthError(`Username '${username}' is already taken`);
    }

    const salt = randomBytes(16).toString("hex");
    const userId = generateId();
    const user: User = {
      id: userId,
      username,
      passwordHash: hashPassword(password, salt),
      salt,
      displayName,
      createdAt: new Date().toISOString(),
    };

    this.store.put("users", userId, user);
    return { id: userId, username, displayName };
  }

  login(username: string, password: string): string {
    const users = this.store.query<User>("users", (u) => u.username === username);
    if (users.length === 0) {
      throw new AuthError("Invalid username or password");
    }

    const user = users[0];
    if (hashPassword(password, user.salt) !== user.passwordHash) {
      throw new AuthError("Invalid username or password");
    }

    const token = generateToken();
    this.tokens.set(token, {
      token,
      userId: user.id,
      expiresAt: Date.now() + AuthService.TOKEN_TTL,
    });
    return token;
  }

  validateToken(token: string): UserInfo {
    const authToken = this.tokens.get(token);
    if (!authToken) {
      throw new AuthError("Invalid token");
    }
    if (Date.now() > authToken.expiresAt) {
      this.tokens.delete(token);
      throw new AuthError("Token expired");
    }

    const user = this.store.get<User>("users", authToken.userId);
    if (!user) {
      throw new AuthError("User not found");
    }

    return { id: user.id, username: user.username, displayName: user.displayName };
  }

  logout(token: string): boolean {
    return this.tokens.delete(token);
  }
}
