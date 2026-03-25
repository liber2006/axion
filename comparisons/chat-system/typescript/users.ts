/**
 * User management: registration, authentication, profiles, and online status.
 */

import crypto from "crypto";
import { User, PresenceStatus } from "./types";
import { getStore } from "./store";

export class UserError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "UserError";
  }
}

function hashPassword(password: string): string {
  return crypto.createHash("sha256").update(password).digest("hex");
}

export function register(
  username: string,
  password: string,
  displayName?: string
): User {
  const store = getStore();
  if (!username || !password) throw new UserError("Username and password are required");
  if (username.length < 3 || username.length > 32)
    throw new UserError("Username must be 3-32 characters");
  if (password.length < 6)
    throw new UserError("Password must be at least 6 characters");

  const normalized = username.toLowerCase();
  if (store.usersByUsername.has(normalized))
    throw new UserError(`Username '${username}' is already taken`);

  const user: User = {
    id: store.genId(),
    username: normalized,
    passwordHash: hashPassword(password),
    displayName: displayName || username,
    avatarUrl: "",
    bio: "",
    createdAt: new Date(),
    lastSeen: new Date(),
    presence: PresenceStatus.Offline,
    isActive: true,
  };

  store.users.set(user.id, user);
  store.usersByUsername.set(normalized, user.id);
  return user;
}

export function login(username: string, password: string): { user: User; token: string } {
  const store = getStore();
  const normalized = username.toLowerCase();
  const userId = store.usersByUsername.get(normalized);
  if (!userId) throw new UserError("Invalid username or password");

  const user = store.users.get(userId)!;
  if (user.passwordHash !== hashPassword(password))
    throw new UserError("Invalid username or password");
  if (!user.isActive) throw new UserError("Account is deactivated");

  const token = crypto.randomBytes(32).toString("hex");
  store.sessions.set(token, userId);
  user.presence = PresenceStatus.Online;
  user.lastSeen = new Date();
  return { user, token };
}

export function logout(token: string): void {
  const store = getStore();
  const userId = store.sessions.get(token);
  store.sessions.delete(token);
  if (userId) {
    const user = store.users.get(userId);
    if (user) {
      user.presence = PresenceStatus.Offline;
      user.lastSeen = new Date();
    }
  }
}

export function authenticate(token: string): User {
  const store = getStore();
  const userId = store.sessions.get(token);
  if (!userId) throw new UserError("Invalid or expired session");
  const user = store.users.get(userId);
  if (!user || !user.isActive) throw new UserError("Invalid or expired session");
  return user;
}

export function getUser(userId: string): User | undefined {
  return getStore().users.get(userId);
}

export function getUserByUsername(username: string): User | undefined {
  const store = getStore();
  const uid = store.usersByUsername.get(username.toLowerCase());
  return uid ? store.users.get(uid) : undefined;
}

export function updateProfile(
  userId: string,
  updates: { displayName?: string; avatarUrl?: string; bio?: string }
): User {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new UserError("User not found");
  if (updates.displayName !== undefined) user.displayName = updates.displayName;
  if (updates.avatarUrl !== undefined) user.avatarUrl = updates.avatarUrl;
  if (updates.bio !== undefined) user.bio = updates.bio;
  return user;
}

export function setPresence(userId: string, status: PresenceStatus): void {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new UserError("User not found");
  user.presence = status;
  user.lastSeen = new Date();
}

export function listOnlineUsers(): User[] {
  const store = getStore();
  return Array.from(store.users.values()).filter(
    (u) => u.presence === PresenceStatus.Online || u.presence === PresenceStatus.Away
  );
}

export function changePassword(
  userId: string,
  oldPassword: string,
  newPassword: string
): void {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new UserError("User not found");
  if (user.passwordHash !== hashPassword(oldPassword))
    throw new UserError("Current password is incorrect");
  if (newPassword.length < 6)
    throw new UserError("New password must be at least 6 characters");
  user.passwordHash = hashPassword(newPassword);
}

export function deactivate(userId: string): void {
  const store = getStore();
  const user = store.users.get(userId);
  if (!user) throw new UserError("User not found");
  user.isActive = false;
  user.presence = PresenceStatus.Offline;
  for (const [token, uid] of store.sessions) {
    if (uid === userId) store.sessions.delete(token);
  }
}
