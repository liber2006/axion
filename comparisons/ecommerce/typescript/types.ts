/**
 * Core type definitions for the e-commerce system.
 */

// ── Users ──────────────────────────────────────────────────────────

export interface Address {
  id: string;
  label: string;
  street: string;
  city: string;
  state: string;
  zipCode: string;
  country: string;
  isDefault: boolean;
}

export interface User {
  id: string;
  email: string;
  username: string;
  passwordHash: string;
  salt: string;
  firstName: string;
  lastName: string;
  addresses: Address[];
  createdAt: Date;
  updatedAt: Date;
}

// ── Products ───────────────────────────────────────────────────────

export interface Category {
  id: string;
  name: string;
  description: string;
  parentId: string | null;
}

export interface Product {
  id: string;
  name: string;
  description: string;
  price: number;
  categoryId: string;
  sku: string;
  imageUrl: string;
  tags: string[];
  averageRating: number;
  reviewCount: number;
  isActive: boolean;
  createdAt: Date;
  updatedAt: Date;
}

export interface PriceHistoryEntry {
  price: number;
  timestamp: Date;
}

export enum SortField {
  Name = "name",
  Price = "price",
  CreatedAt = "createdAt",
  Rating = "averageRating",
}

export enum SortOrder {
  Asc = "asc",
  Desc = "desc",
}

// ── Cart ───────────────────────────────────────────────────────────

export interface CartItem {
  productId: string;
  quantity: number;
  addedAt: Date;
}

export interface Cart {
  id: string;
  userId: string;
  items: CartItem[];
  createdAt: Date;
  updatedAt: Date;
}

export interface CartTotals {
  subtotal: number;
  itemCount: number;
  uniqueItems: number;
}

export interface WishlistItem {
  productId: string;
  addedAt: Date;
}

export interface Wishlist {
  id: string;
  userId: string;
  items: WishlistItem[];
}

// ── Inventory ──────────────────────────────────────────────────────

export interface InventoryItem {
  productId: string;
  quantity: number;
  reserved: number;
  lowStockThreshold: number;
  updatedAt: Date;
}

export interface Reservation {
  id: string;
  productId: string;
  quantity: number;
  userId: string;
  expiresAt: Date;
  createdAt: Date;
  isActive: boolean;
}

// ── Discounts ──────────────────────────────────────────────────────

export enum DiscountType {
  Percentage = "percentage",
  FixedAmount = "fixed_amount",
  BuyOneGetOne = "buy_one_get_one",
}

export interface Discount {
  id: string;
  code: string;
  discountType: DiscountType;
  value: number;
  minPurchase: number;
  maxUses: number | null;
  timesUsed: number;
  applicableProductIds: string[];
  applicableCategoryIds: string[];
  startsAt: Date;
  expiresAt: Date | null;
  isActive: boolean;
  createdAt: Date;
}

export interface DiscountResult {
  discountId: string;
  code: string;
  discountType: DiscountType;
  totalDiscount: number;
  perItemDiscounts: Map<string, number>;
}

// ── Orders ─────────────────────────────────────────────────────────

export enum OrderStatus {
  Pending = "pending",
  Confirmed = "confirmed",
  Processing = "processing",
  Shipped = "shipped",
  Delivered = "delivered",
  Cancelled = "cancelled",
  Refunded = "refunded",
}

export interface OrderItem {
  productId: string;
  productName: string;
  quantity: number;
  unitPrice: number;
  total: number;
}

export interface StatusHistoryEntry {
  status: OrderStatus;
  timestamp: Date;
  note: string;
}

export interface Order {
  id: string;
  userId: string;
  items: OrderItem[];
  subtotal: number;
  discountAmount: number;
  taxAmount: number;
  shippingAmount: number;
  total: number;
  status: OrderStatus;
  shippingAddress: string;
  discountCode: string | null;
  statusHistory: StatusHistoryEntry[];
  createdAt: Date;
  updatedAt: Date;
}

// ── Reviews ────────────────────────────────────────────────────────

export interface Review {
  id: string;
  productId: string;
  userId: string;
  rating: number;
  title: string;
  body: string;
  isVerifiedPurchase: boolean;
  createdAt: Date;
  updatedAt: Date;
}

export interface RatingSummary {
  average: number;
  count: number;
  distribution: Record<number, number>;
}

// ── Checkout ───────────────────────────────────────────────────────

export interface ShippingOption {
  id: string;
  name: string;
  price: number;
  estimatedDays: number;
}

export interface CheckoutSummary {
  subtotal: number;
  discountAmount: number;
  taxAmount: number;
  shippingAmount: number;
  total: number;
  discountDetail: DiscountResult | null;
  shippingOption: ShippingOption | null;
  items: OrderItem[];
}
