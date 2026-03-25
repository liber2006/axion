/**
 * Inventory management: stock levels, reservations, low-stock alerts.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { InventoryItem, Reservation } from "./types";

const DEFAULT_RESERVATION_TTL_MS = 15 * 60 * 1000; // 15 minutes

function available(item: InventoryItem): number {
  return Math.max(0, item.quantity - item.reserved);
}

function isLowStock(item: InventoryItem): boolean {
  return available(item) <= item.lowStockThreshold;
}

export class InventoryService {
  constructor(private store: Store) {}

  setStock(productId: string, quantity: number, lowStockThreshold = 10): InventoryItem {
    if (quantity < 0) throw new Error("Quantity must be non-negative");
    if (!this.store.products.has(productId)) throw new Error(`Product not found: ${productId}`);
    let item = this.store.inventory.get(productId);
    if (!item) {
      item = { productId, quantity, reserved: 0, lowStockThreshold, updatedAt: new Date() };
      this.store.inventory.set(productId, item);
    } else {
      item.quantity = quantity;
      item.lowStockThreshold = lowStockThreshold;
      item.updatedAt = new Date();
    }
    return item;
  }

  getStock(productId: string): InventoryItem {
    const item = this.store.inventory.get(productId);
    if (!item) throw new Error(`No inventory record for product: ${productId}`);
    return item;
  }

  adjustStock(productId: string, delta: number): InventoryItem {
    const item = this.getStock(productId);
    const newQty = item.quantity + delta;
    if (newQty < 0) throw new Error(`Insufficient stock: have ${item.quantity}, tried to remove ${Math.abs(delta)}`);
    item.quantity = newQty;
    item.updatedAt = new Date();
    return item;
  }

  reserveStock(productId: string, quantity: number, userId: string, ttlMs = DEFAULT_RESERVATION_TTL_MS): Reservation {
    if (quantity <= 0) throw new Error("Reservation quantity must be positive");
    this.expireReservations(productId);
    const item = this.getStock(productId);
    const avail = available(item);
    if (avail < quantity) throw new Error(`Insufficient available stock: ${avail} available, ${quantity} requested`);
    const reservation: Reservation = {
      id: randomUUID(),
      productId,
      quantity,
      userId,
      expiresAt: new Date(Date.now() + ttlMs),
      createdAt: new Date(),
      isActive: true,
    };
    item.reserved += quantity;
    item.updatedAt = new Date();
    this.store.reservations.set(reservation.id, reservation);
    return reservation;
  }

  releaseReservation(reservationId: string): void {
    const res = this.store.reservations.get(reservationId);
    if (!res || !res.isActive) throw new Error(`Active reservation not found: ${reservationId}`);
    res.isActive = false;
    const item = this.store.inventory.get(res.productId);
    if (item) {
      item.reserved = Math.max(0, item.reserved - res.quantity);
      item.updatedAt = new Date();
    }
  }

  confirmReservation(reservationId: string): void {
    const res = this.store.reservations.get(reservationId);
    if (!res || !res.isActive) throw new Error(`Active reservation not found: ${reservationId}`);
    res.isActive = false;
    const item = this.store.inventory.get(res.productId);
    if (item) {
      item.quantity -= res.quantity;
      item.reserved = Math.max(0, item.reserved - res.quantity);
      item.updatedAt = new Date();
    }
  }

  getLowStockAlerts(): InventoryItem[] {
    return [...this.store.inventory.values()].filter(isLowStock);
  }

  bulkSetStock(updates: Map<string, number>): Map<string, InventoryItem> {
    const results = new Map<string, InventoryItem>();
    for (const [pid, qty] of updates) {
      results.set(pid, this.setStock(pid, qty));
    }
    return results;
  }

  private expireReservations(productId: string): void {
    const now = Date.now();
    for (const res of this.store.reservations.values()) {
      if (res.productId === productId && res.isActive && res.expiresAt.getTime() <= now) {
        res.isActive = false;
        const item = this.store.inventory.get(productId);
        if (item) item.reserved = Math.max(0, item.reserved - res.quantity);
      }
    }
  }
}
