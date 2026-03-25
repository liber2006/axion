/**
 * Order management: creation, status tracking, history.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { Order, OrderItem, OrderStatus, StatusHistoryEntry } from "./types";

const TRANSITIONS: Record<OrderStatus, OrderStatus[]> = {
  [OrderStatus.Pending]: [OrderStatus.Confirmed, OrderStatus.Cancelled],
  [OrderStatus.Confirmed]: [OrderStatus.Processing, OrderStatus.Cancelled],
  [OrderStatus.Processing]: [OrderStatus.Shipped, OrderStatus.Cancelled],
  [OrderStatus.Shipped]: [OrderStatus.Delivered],
  [OrderStatus.Delivered]: [OrderStatus.Refunded],
  [OrderStatus.Cancelled]: [],
  [OrderStatus.Refunded]: [],
};

export class OrderService {
  constructor(private store: Store) {}

  createOrder(opts: {
    userId: string; items: OrderItem[];
    subtotal: number; discountAmount: number;
    taxAmount: number; shippingAmount: number; total: number;
    shippingAddress?: string; discountCode?: string | null;
  }): string {
    const order: Order = {
      id: randomUUID(),
      userId: opts.userId,
      items: opts.items,
      subtotal: opts.subtotal,
      discountAmount: opts.discountAmount,
      taxAmount: opts.taxAmount,
      shippingAmount: opts.shippingAmount,
      total: opts.total,
      status: OrderStatus.Pending,
      shippingAddress: opts.shippingAddress ?? "",
      discountCode: opts.discountCode ?? null,
      statusHistory: [{ status: OrderStatus.Pending, timestamp: new Date(), note: "" }],
      createdAt: new Date(),
      updatedAt: new Date(),
    };
    this.store.orders.set(order.id, order);
    return order.id;
  }

  getOrder(orderId: string): Order {
    const order = this.store.orders.get(orderId);
    if (!order) throw new Error(`Order not found: ${orderId}`);
    return order;
  }

  updateStatus(orderId: string, newStatus: OrderStatus, note = ""): Order {
    const order = this.getOrder(orderId);
    const allowed = TRANSITIONS[order.status] ?? [];
    if (!allowed.includes(newStatus)) {
      throw new Error(`Cannot transition from ${order.status} to ${newStatus}`);
    }
    order.status = newStatus;
    order.statusHistory.push({ status: newStatus, timestamp: new Date(), note });
    order.updatedAt = new Date();
    return order;
  }

  cancelOrder(orderId: string, reason = ""): Order {
    return this.updateStatus(orderId, OrderStatus.Cancelled, reason);
  }

  getUserOrders(userId: string, opts: {
    status?: OrderStatus; offset?: number; limit?: number;
  } = {}): Order[] {
    const { status, offset = 0, limit = 20 } = opts;
    let orders = [...this.store.orders.values()].filter((o) => o.userId === userId);
    if (status !== undefined) orders = orders.filter((o) => o.status === status);
    orders.sort((a, b) => b.createdAt.getTime() - a.createdAt.getTime());
    return orders.slice(offset, offset + limit);
  }

  getOrderStatusHistory(orderId: string): StatusHistoryEntry[] {
    return [...this.getOrder(orderId).statusHistory];
  }
}
