/**
 * Product catalog: CRUD, categories, search, sort, price history, bulk operations.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { Product, Category, PriceHistoryEntry, SortField, SortOrder } from "./types";

export class ProductService {
  constructor(private store: Store) {}

  // ── Categories ────────────────────────────────────────────────────

  createCategory(name: string, description = "", parentId: string | null = null): Category {
    if (parentId && !this.store.categories.has(parentId)) {
      throw new Error(`Parent category not found: ${parentId}`);
    }
    const cat: Category = { id: randomUUID(), name, description, parentId };
    this.store.categories.set(cat.id, cat);
    return cat;
  }

  getCategory(categoryId: string): Category {
    const cat = this.store.categories.get(categoryId);
    if (!cat) throw new Error(`Category not found: ${categoryId}`);
    return cat;
  }

  listCategories(parentId?: string | null): Category[] {
    const cats = [...this.store.categories.values()];
    if (parentId !== undefined) return cats.filter((c) => c.parentId === parentId);
    return cats;
  }

  deleteCategory(categoryId: string): void {
    if (!this.store.categories.has(categoryId)) throw new Error(`Category not found: ${categoryId}`);
    for (const p of this.store.products.values()) {
      if (p.categoryId === categoryId) throw new Error("Cannot delete category with associated products");
    }
    this.store.categories.delete(categoryId);
  }

  // ── Products ──────────────────────────────────────────────────────

  createProduct(opts: {
    name: string; description: string; price: number; categoryId: string;
    sku: string; imageUrl?: string; tags?: string[];
  }): Product {
    if (opts.price < 0) throw new Error("Price must be non-negative");
    if (!this.store.categories.has(opts.categoryId)) throw new Error(`Category not found: ${opts.categoryId}`);
    for (const p of this.store.products.values()) {
      if (p.sku === opts.sku) throw new Error(`SKU already exists: ${opts.sku}`);
    }
    const product: Product = {
      id: randomUUID(),
      name: opts.name,
      description: opts.description,
      price: opts.price,
      categoryId: opts.categoryId,
      sku: opts.sku,
      imageUrl: opts.imageUrl ?? "",
      tags: opts.tags ?? [],
      averageRating: 0,
      reviewCount: 0,
      isActive: true,
      createdAt: new Date(),
      updatedAt: new Date(),
    };
    this.store.products.set(product.id, product);
    this.store.priceHistory.set(product.id, [{ price: opts.price, timestamp: new Date() }]);
    return product;
  }

  getProduct(productId: string): Product {
    const p = this.store.products.get(productId);
    if (!p) throw new Error(`Product not found: ${productId}`);
    return p;
  }

  updateProduct(productId: string, updates: Partial<Pick<Product,
    "name" | "description" | "price" | "categoryId" | "imageUrl" | "tags" | "isActive"
  >>): Product {
    const product = this.getProduct(productId);
    if (updates.name !== undefined) product.name = updates.name;
    if (updates.description !== undefined) product.description = updates.description;
    if (updates.price !== undefined) {
      if (updates.price < 0) throw new Error("Price must be non-negative");
      if (updates.price !== product.price) {
        const hist = this.store.priceHistory.get(productId) ?? [];
        hist.push({ price: updates.price, timestamp: new Date() });
        this.store.priceHistory.set(productId, hist);
      }
      product.price = updates.price;
    }
    if (updates.categoryId !== undefined) {
      if (!this.store.categories.has(updates.categoryId)) throw new Error(`Category not found: ${updates.categoryId}`);
      product.categoryId = updates.categoryId;
    }
    if (updates.imageUrl !== undefined) product.imageUrl = updates.imageUrl;
    if (updates.tags !== undefined) product.tags = updates.tags;
    if (updates.isActive !== undefined) product.isActive = updates.isActive;
    product.updatedAt = new Date();
    return product;
  }

  deleteProduct(productId: string): void {
    if (!this.store.products.has(productId)) throw new Error(`Product not found: ${productId}`);
    this.store.products.delete(productId);
  }

  listProducts(opts: {
    categoryId?: string; activeOnly?: boolean;
    sortBy?: SortField; sortOrder?: SortOrder;
    offset?: number; limit?: number;
  } = {}): Product[] {
    const { categoryId, activeOnly = true, sortBy = SortField.Name,
            sortOrder = SortOrder.Asc, offset = 0, limit = 50 } = opts;
    let products = [...this.store.products.values()];
    if (activeOnly) products = products.filter((p) => p.isActive);
    if (categoryId) products = products.filter((p) => p.categoryId === categoryId);
    products.sort((a, b) => {
      const aVal = a[sortBy] as any, bVal = b[sortBy] as any;
      const cmp = aVal < bVal ? -1 : aVal > bVal ? 1 : 0;
      return sortOrder === SortOrder.Desc ? -cmp : cmp;
    });
    return products.slice(offset, offset + limit);
  }

  searchProducts(query: string, opts: {
    categoryId?: string; minPrice?: number; maxPrice?: number;
    tags?: string[]; sortBy?: SortField; sortOrder?: SortOrder;
  } = {}): Product[] {
    const q = query.toLowerCase();
    let results = [...this.store.products.values()].filter((p) => {
      if (!p.isActive) return false;
      const matchesText = p.name.toLowerCase().includes(q)
        || p.description.toLowerCase().includes(q)
        || p.tags.some((t) => t.toLowerCase().includes(q));
      if (!matchesText) return false;
      if (opts.categoryId && p.categoryId !== opts.categoryId) return false;
      if (opts.minPrice !== undefined && p.price < opts.minPrice) return false;
      if (opts.maxPrice !== undefined && p.price > opts.maxPrice) return false;
      if (opts.tags && !opts.tags.every((t) => p.tags.includes(t))) return false;
      return true;
    });
    const sortBy = opts.sortBy ?? SortField.Name;
    const sortOrder = opts.sortOrder ?? SortOrder.Asc;
    results.sort((a, b) => {
      const aVal = a[sortBy] as any, bVal = b[sortBy] as any;
      const cmp = aVal < bVal ? -1 : aVal > bVal ? 1 : 0;
      return sortOrder === SortOrder.Desc ? -cmp : cmp;
    });
    return results;
  }

  getPriceHistory(productId: string): PriceHistoryEntry[] {
    if (!this.store.products.has(productId)) throw new Error(`Product not found: ${productId}`);
    return [...(this.store.priceHistory.get(productId) ?? [])];
  }

  // ── Bulk Operations ───────────────────────────────────────────────

  bulkUpdatePrices(updates: Map<string, number>): Map<string, Product> {
    // Validate all
    for (const [pid, price] of updates) {
      if (!this.store.products.has(pid)) throw new Error(`Product not found: ${pid}`);
      if (price < 0) throw new Error(`Price must be non-negative for product ${pid}`);
    }
    const results = new Map<string, Product>();
    for (const [pid, price] of updates) {
      const product = this.store.products.get(pid)!;
      if (price !== product.price) {
        const hist = this.store.priceHistory.get(pid) ?? [];
        hist.push({ price, timestamp: new Date() });
        this.store.priceHistory.set(pid, hist);
      }
      product.price = price;
      product.updatedAt = new Date();
      results.set(pid, product);
    }
    return results;
  }

  bulkActivate(productIds: string[], active: boolean): number {
    let count = 0;
    for (const pid of productIds) {
      const p = this.store.products.get(pid);
      if (p) { p.isActive = active; p.updatedAt = new Date(); count++; }
    }
    return count;
  }

  bulkDelete(productIds: string[]): number {
    let count = 0;
    for (const pid of productIds) {
      if (this.store.products.delete(pid)) count++;
    }
    return count;
  }
}
