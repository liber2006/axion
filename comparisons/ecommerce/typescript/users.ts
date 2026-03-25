/**
 * User management: registration, authentication, profiles, addresses.
 */

import { randomUUID, createHash, randomBytes } from "crypto";
import { Store } from "./store";
import { User, Address } from "./types";

function hashPassword(password: string, salt: string): string {
  return createHash("sha256").update(password + salt).digest("hex");
}

export class UserService {
  constructor(private store: Store) {}

  register(
    email: string,
    username: string,
    password: string,
    firstName = "",
    lastName = "",
  ): User {
    for (const u of this.store.users.values()) {
      if (u.email === email) throw new Error(`Email already registered: ${email}`);
      if (u.username === username) throw new Error(`Username already taken: ${username}`);
    }
    const salt = randomBytes(16).toString("hex");
    const user: User = {
      id: randomUUID(),
      email,
      username,
      passwordHash: hashPassword(password, salt),
      salt,
      firstName,
      lastName,
      addresses: [],
      createdAt: new Date(),
      updatedAt: new Date(),
    };
    this.store.users.set(user.id, user);
    return user;
  }

  login(email: string, password: string): string {
    const user = this.findByEmail(email);
    if (!user || hashPassword(password, user.salt) !== user.passwordHash) {
      throw new Error("Invalid email or password");
    }
    const token = randomBytes(32).toString("hex");
    this.store.sessions.set(token, user.id);
    return token;
  }

  logout(token: string): void {
    this.store.sessions.delete(token);
  }

  getCurrentUser(token: string): User | null {
    const userId = this.store.sessions.get(token);
    if (!userId) return null;
    return this.store.users.get(userId) ?? null;
  }

  getUser(userId: string): User {
    const user = this.store.users.get(userId);
    if (!user) throw new Error(`User not found: ${userId}`);
    return user;
  }

  updateProfile(
    userId: string,
    updates: { firstName?: string; lastName?: string; email?: string },
  ): User {
    const user = this.getUser(userId);
    if (updates.email !== undefined && updates.email !== user.email) {
      for (const u of this.store.users.values()) {
        if (u.email === updates.email) throw new Error(`Email already registered: ${updates.email}`);
      }
      user.email = updates.email;
    }
    if (updates.firstName !== undefined) user.firstName = updates.firstName;
    if (updates.lastName !== undefined) user.lastName = updates.lastName;
    user.updatedAt = new Date();
    return user;
  }

  changePassword(userId: string, oldPassword: string, newPassword: string): void {
    const user = this.getUser(userId);
    if (hashPassword(oldPassword, user.salt) !== user.passwordHash) {
      throw new Error("Incorrect current password");
    }
    user.salt = randomBytes(16).toString("hex");
    user.passwordHash = hashPassword(newPassword, user.salt);
    user.updatedAt = new Date();
  }

  addAddress(userId: string, address: Address): Address {
    const user = this.getUser(userId);
    if (address.isDefault) {
      user.addresses.forEach((a) => (a.isDefault = false));
    }
    if (user.addresses.length === 0) address.isDefault = true;
    user.addresses.push(address);
    user.updatedAt = new Date();
    return address;
  }

  removeAddress(userId: string, addressId: string): void {
    const user = this.getUser(userId);
    user.addresses = user.addresses.filter((a) => a.id !== addressId);
    if (user.addresses.length > 0 && !user.addresses.some((a) => a.isDefault)) {
      user.addresses[0].isDefault = true;
    }
    user.updatedAt = new Date();
  }

  setDefaultAddress(userId: string, addressId: string): void {
    const user = this.getUser(userId);
    let found = false;
    user.addresses.forEach((a) => {
      if (a.id === addressId) { a.isDefault = true; found = true; }
      else a.isDefault = false;
    });
    if (!found) throw new Error(`Address not found: ${addressId}`);
    user.updatedAt = new Date();
  }

  private findByEmail(email: string): User | null {
    for (const u of this.store.users.values()) {
      if (u.email === email) return u;
    }
    return null;
  }
}
