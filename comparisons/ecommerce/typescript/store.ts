/**
 * In-memory data store for the e-commerce application.
 */

import {
  Product, Category, Cart, InventoryItem, Discount, Order, User,
  Review, Wishlist, PriceHistoryEntry, Reservation,
} from "./types";

export class Store {
  products = new Map<string, Product>();
  categories = new Map<string, Category>();
  carts = new Map<string, Cart>();
  inventory = new Map<string, InventoryItem>();
  discounts = new Map<string, Discount>();
  orders = new Map<string, Order>();
  users = new Map<string, User>();
  reviews = new Map<string, Review>();
  wishlists = new Map<string, Wishlist>();
  priceHistory = new Map<string, PriceHistoryEntry[]>();
  reservations = new Map<string, Reservation>();
  sessions = new Map<string, string>();
}
