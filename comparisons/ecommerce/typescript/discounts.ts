/**
 * Discount system: percentage, fixed-amount, BOGO, min purchase, expiry.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { Discount, DiscountType, DiscountResult } from "./types";

function isDiscountValid(d: Discount): boolean {
  if (!d.isActive) return false;
  const now = new Date();
  if (d.expiresAt && now > d.expiresAt) return false;
  if (now < d.startsAt) return false;
  if (d.maxUses !== null && d.timesUsed >= d.maxUses) return false;
  return true;
}

export class DiscountService {
  constructor(private store: Store) {}

  createDiscount(opts: {
    code: string; discountType: DiscountType; value: number;
    minPurchase?: number; maxUses?: number | null;
    applicableProductIds?: string[]; applicableCategoryIds?: string[];
    startsAt?: Date; expiresAt?: Date | null;
  }): Discount {
    if (opts.value <= 0) throw new Error("Discount value must be positive");
    if (opts.discountType === DiscountType.Percentage && opts.value > 100) {
      throw new Error("Percentage discount cannot exceed 100%");
    }
    const code = opts.code.toUpperCase();
    for (const d of this.store.discounts.values()) {
      if (d.code === code) throw new Error(`Discount code already exists: ${code}`);
    }
    const discount: Discount = {
      id: randomUUID(),
      code,
      discountType: opts.discountType,
      value: opts.value,
      minPurchase: opts.minPurchase ?? 0,
      maxUses: opts.maxUses ?? null,
      timesUsed: 0,
      applicableProductIds: opts.applicableProductIds ?? [],
      applicableCategoryIds: opts.applicableCategoryIds ?? [],
      startsAt: opts.startsAt ?? new Date(),
      expiresAt: opts.expiresAt ?? null,
      isActive: true,
      createdAt: new Date(),
    };
    this.store.discounts.set(discount.id, discount);
    return discount;
  }

  getDiscount(discountId: string): Discount {
    const d = this.store.discounts.get(discountId);
    if (!d) throw new Error(`Discount not found: ${discountId}`);
    return d;
  }

  findByCode(code: string): Discount {
    const upper = code.toUpperCase();
    for (const d of this.store.discounts.values()) {
      if (d.code === upper) return d;
    }
    throw new Error(`Discount code not found: ${code}`);
  }

  deactivate(discountId: string): Discount {
    const d = this.getDiscount(discountId);
    d.isActive = false;
    return d;
  }

  validateDiscount(code: string, subtotal: number, productIds: string[]): Discount {
    const discount = this.findByCode(code);
    if (!isDiscountValid(discount)) throw new Error(`Discount code '${code}' is not currently valid`);
    if (subtotal < discount.minPurchase) {
      throw new Error(`Minimum purchase of $${discount.minPurchase.toFixed(2)} required`);
    }
    if (discount.applicableProductIds.length > 0) {
      if (!productIds.some((pid) => discount.applicableProductIds.includes(pid))) {
        throw new Error("Discount not applicable to any products in cart");
      }
    }
    if (discount.applicableCategoryIds.length > 0) {
      const applicable = productIds.some((pid) => {
        const product = this.store.products.get(pid);
        return product && discount.applicableCategoryIds.includes(product.categoryId);
      });
      if (!applicable) throw new Error("Discount not applicable to any product categories in cart");
    }
    return discount;
  }

  applyDiscount(code: string, cartItems: Array<[string, number, number]>): DiscountResult {
    const subtotal = cartItems.reduce((sum, [, qty, price]) => sum + qty * price, 0);
    const productIds = cartItems.map(([pid]) => pid);
    const discount = this.validateDiscount(code, subtotal, productIds);

    const perItem = new Map<string, number>();
    let totalDiscount = 0;

    if (discount.discountType === DiscountType.Percentage) {
      for (const [pid, qty, price] of cartItems) {
        if (this.isApplicable(discount, pid)) {
          const d = Math.round(price * qty * (discount.value / 100) * 100) / 100;
          perItem.set(pid, d);
          totalDiscount += d;
        }
      }
    } else if (discount.discountType === DiscountType.FixedAmount) {
      const applicableSubtotal = cartItems
        .filter(([pid]) => this.isApplicable(discount, pid))
        .reduce((sum, [, qty, price]) => sum + qty * price, 0);
      if (applicableSubtotal > 0) {
        const fixed = Math.min(discount.value, applicableSubtotal);
        for (const [pid, qty, price] of cartItems) {
          if (this.isApplicable(discount, pid)) {
            const proportion = (qty * price) / applicableSubtotal;
            const d = Math.round(fixed * proportion * 100) / 100;
            perItem.set(pid, d);
            totalDiscount += d;
          }
        }
      }
    } else if (discount.discountType === DiscountType.BuyOneGetOne) {
      for (const [pid, qty, price] of cartItems) {
        if (this.isApplicable(discount, pid) && qty >= 2) {
          const freeItems = Math.floor(qty / 2);
          const d = Math.round(price * freeItems * 100) / 100;
          perItem.set(pid, d);
          totalDiscount += d;
        }
      }
    }

    totalDiscount = Math.round(totalDiscount * 100) / 100;
    discount.timesUsed++;

    return {
      discountId: discount.id,
      code: discount.code,
      discountType: discount.discountType,
      totalDiscount,
      perItemDiscounts: perItem,
    };
  }

  private isApplicable(discount: Discount, productId: string): boolean {
    if (discount.applicableProductIds.length === 0 && discount.applicableCategoryIds.length === 0) return true;
    if (discount.applicableProductIds.includes(productId)) return true;
    const product = this.store.products.get(productId);
    if (product && discount.applicableCategoryIds.includes(product.categoryId)) return true;
    return false;
  }
}
