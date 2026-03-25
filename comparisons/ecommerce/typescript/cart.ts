/**
 * Shopping cart and wishlist management.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { Cart, CartItem, CartTotals, Wishlist, WishlistItem } from "./types";

export class CartService {
  constructor(private store: Store) {}

  // ── Cart ──────────────────────────────────────────────────────────

  getOrCreateCart(userId: string): Cart {
    for (const cart of this.store.carts.values()) {
      if (cart.userId === userId) return cart;
    }
    const cart: Cart = {
      id: randomUUID(), userId, items: [],
      createdAt: new Date(), updatedAt: new Date(),
    };
    this.store.carts.set(cart.id, cart);
    return cart;
  }

  addItem(userId: string, productId: string, quantity = 1): Cart {
    if (quantity <= 0) throw new Error("Quantity must be positive");
    const product = this.store.products.get(productId);
    if (!product) throw new Error(`Product not found: ${productId}`);
    if (!product.isActive) throw new Error("Product is not available");
    const cart = this.getOrCreateCart(userId);
    const existing = cart.items.find((i) => i.productId === productId);
    if (existing) {
      existing.quantity += quantity;
    } else {
      cart.items.push({ productId, quantity, addedAt: new Date() });
    }
    cart.updatedAt = new Date();
    return cart;
  }

  removeItem(userId: string, productId: string): Cart {
    const cart = this.getOrCreateCart(userId);
    const len = cart.items.length;
    cart.items = cart.items.filter((i) => i.productId !== productId);
    if (cart.items.length === len) throw new Error(`Product not in cart: ${productId}`);
    cart.updatedAt = new Date();
    return cart;
  }

  updateQuantity(userId: string, productId: string, quantity: number): Cart {
    if (quantity <= 0) return this.removeItem(userId, productId);
    const cart = this.getOrCreateCart(userId);
    const item = cart.items.find((i) => i.productId === productId);
    if (!item) throw new Error(`Product not in cart: ${productId}`);
    item.quantity = quantity;
    cart.updatedAt = new Date();
    return cart;
  }

  clearCart(userId: string): Cart {
    const cart = this.getOrCreateCart(userId);
    cart.items = [];
    cart.updatedAt = new Date();
    return cart;
  }

  getTotals(userId: string): CartTotals {
    const cart = this.getOrCreateCart(userId);
    let subtotal = 0;
    let itemCount = 0;
    for (const item of cart.items) {
      const product = this.store.products.get(item.productId);
      if (product) {
        subtotal += product.price * item.quantity;
        itemCount += item.quantity;
      }
    }
    return {
      subtotal: Math.round(subtotal * 100) / 100,
      itemCount,
      uniqueItems: cart.items.length,
    };
  }

  // ── Wishlist ──────────────────────────────────────────────────────

  getOrCreateWishlist(userId: string): Wishlist {
    for (const wl of this.store.wishlists.values()) {
      if (wl.userId === userId) return wl;
    }
    const wl: Wishlist = { id: randomUUID(), userId, items: [] };
    this.store.wishlists.set(wl.id, wl);
    return wl;
  }

  addToWishlist(userId: string, productId: string): Wishlist {
    if (!this.store.products.has(productId)) throw new Error(`Product not found: ${productId}`);
    const wl = this.getOrCreateWishlist(userId);
    if (wl.items.some((i) => i.productId === productId)) throw new Error("Product already in wishlist");
    wl.items.push({ productId, addedAt: new Date() });
    return wl;
  }

  removeFromWishlist(userId: string, productId: string): Wishlist {
    const wl = this.getOrCreateWishlist(userId);
    const len = wl.items.length;
    wl.items = wl.items.filter((i) => i.productId !== productId);
    if (wl.items.length === len) throw new Error(`Product not in wishlist: ${productId}`);
    return wl;
  }

  moveWishlistToCart(userId: string, productId: string): Cart {
    this.removeFromWishlist(userId, productId);
    return this.addItem(userId, productId, 1);
  }
}
