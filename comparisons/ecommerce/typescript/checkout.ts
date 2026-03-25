/**
 * Checkout: validate cart, apply discounts, calculate tax and shipping, create order.
 */

import { Store } from "./store";
import { CartService } from "./cart";
import { InventoryService } from "./inventory";
import { DiscountService } from "./discounts";
import { OrderService } from "./orders";
import { ShippingOption, CheckoutSummary, OrderItem, Cart } from "./types";

const SHIPPING_OPTIONS: ShippingOption[] = [
  { id: "standard", name: "Standard Shipping", price: 5.99, estimatedDays: 7 },
  { id: "express", name: "Express Shipping", price: 14.99, estimatedDays: 3 },
  { id: "overnight", name: "Overnight Shipping", price: 29.99, estimatedDays: 1 },
  { id: "free", name: "Free Shipping (orders over $50)", price: 0.0, estimatedDays: 10 },
];

const DEFAULT_TAX_RATE = 0.08;

export class CheckoutService {
  constructor(
    private store: Store,
    private cartService: CartService,
    private inventoryService: InventoryService,
    private discountService: DiscountService,
    private orderService: OrderService,
  ) {}

  getShippingOptions(subtotal: number): ShippingOption[] {
    return SHIPPING_OPTIONS.filter((o) => o.id !== "free" || subtotal >= 50);
  }

  preview(userId: string, opts: {
    discountCode?: string; shippingOptionId?: string; taxRate?: number;
  } = {}): CheckoutSummary {
    const { discountCode, shippingOptionId = "standard", taxRate = DEFAULT_TAX_RATE } = opts;
    const cart = this.cartService.getOrCreateCart(userId);
    if (cart.items.length === 0) throw new Error("Cart is empty");

    const items = this.buildItemList(cart);
    const subtotal = items.reduce((s, i) => s + i.total, 0);

    let discountDetail = null;
    let discountAmount = 0;
    if (discountCode) {
      const tuples: Array<[string, number, number]> = items.map((i) => [i.productId, i.quantity, i.unitPrice]);
      discountDetail = this.discountService.applyDiscount(discountCode, tuples);
      discountAmount = discountDetail.totalDiscount;
    }

    const taxable = subtotal - discountAmount;
    const taxAmount = Math.round(Math.max(0, taxable) * taxRate * 100) / 100;
    const shippingOption = this.findShipping(shippingOptionId, subtotal);
    const total = Math.round(Math.max(0, subtotal - discountAmount + taxAmount + shippingOption.price) * 100) / 100;

    return {
      subtotal: Math.round(subtotal * 100) / 100,
      discountAmount: Math.round(discountAmount * 100) / 100,
      taxAmount, shippingAmount: shippingOption.price, total,
      discountDetail, shippingOption, items,
    };
  }

  completeCheckout(userId: string, opts: {
    shippingAddressId?: string; discountCode?: string;
    shippingOptionId?: string; taxRate?: number;
  } = {}): string {
    const { shippingAddressId, discountCode, shippingOptionId = "standard", taxRate = DEFAULT_TAX_RATE } = opts;
    const cart = this.cartService.getOrCreateCart(userId);
    if (cart.items.length === 0) throw new Error("Cart is empty");

    const user = this.store.users.get(userId);
    if (!user) throw new Error(`User not found: ${userId}`);

    let shippingAddress = "";
    if (shippingAddressId) {
      const addr = user.addresses.find((a) => a.id === shippingAddressId);
      if (!addr) throw new Error(`Address not found: ${shippingAddressId}`);
      shippingAddress = `${addr.street}, ${addr.city}`;
    } else if (user.addresses.length > 0) {
      const addr = user.addresses.find((a) => a.isDefault) ?? user.addresses[0];
      shippingAddress = `${addr.street}, ${addr.city}`;
    }

    const items = this.buildItemList(cart);
    const reservationIds: string[] = [];
    try {
      for (const item of items) {
        const res = this.inventoryService.reserveStock(item.productId, item.quantity, userId);
        reservationIds.push(res.id);
      }
    } catch (e) {
      for (const rid of reservationIds) {
        try { this.inventoryService.releaseReservation(rid); } catch {}
      }
      throw e;
    }

    const subtotal = items.reduce((s, i) => s + i.total, 0);
    let discountAmount = 0;
    if (discountCode) {
      const tuples: Array<[string, number, number]> = items.map((i) => [i.productId, i.quantity, i.unitPrice]);
      const result = this.discountService.applyDiscount(discountCode, tuples);
      discountAmount = result.totalDiscount;
    }

    const taxable = subtotal - discountAmount;
    const taxAmount = Math.round(Math.max(0, taxable) * taxRate * 100) / 100;
    const shippingOption = this.findShipping(shippingOptionId, subtotal);
    const total = Math.round(Math.max(0, subtotal - discountAmount + taxAmount + shippingOption.price) * 100) / 100;

    const orderId = this.orderService.createOrder({
      userId, items,
      subtotal: Math.round(subtotal * 100) / 100,
      discountAmount: Math.round(discountAmount * 100) / 100,
      taxAmount, shippingAmount: shippingOption.price, total,
      shippingAddress, discountCode,
    });

    for (const rid of reservationIds) {
      this.inventoryService.confirmReservation(rid);
    }

    this.cartService.clearCart(userId);
    return orderId;
  }

  private buildItemList(cart: Cart): OrderItem[] {
    return cart.items.map((ci) => {
      const product = this.store.products.get(ci.productId);
      if (!product) throw new Error(`Product not found: ${ci.productId}`);
      if (!product.isActive) throw new Error(`Product is not available: ${product.name}`);
      return {
        productId: product.id,
        productName: product.name,
        quantity: ci.quantity,
        unitPrice: product.price,
        total: Math.round(product.price * ci.quantity * 100) / 100,
      };
    });
  }

  private findShipping(optionId: string, subtotal: number): ShippingOption {
    const opt = SHIPPING_OPTIONS.find((o) => o.id === optionId);
    if (!opt) throw new Error(`Shipping option not found: ${optionId}`);
    if (opt.id === "free" && subtotal < 50) throw new Error("Free shipping requires a minimum order of $50");
    return opt;
  }
}
