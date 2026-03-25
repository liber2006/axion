/**
 * Product reviews: CRUD, rating aggregation.
 */

import { randomUUID } from "crypto";
import { Store } from "./store";
import { Review, RatingSummary } from "./types";

export class ReviewService {
  constructor(private store: Store) {}

  createReview(
    productId: string, userId: string, rating: number, title: string, body: string,
  ): Review {
    if (rating < 1 || rating > 5) throw new Error("Rating must be between 1 and 5");
    if (!this.store.products.has(productId)) throw new Error(`Product not found: ${productId}`);
    if (!this.store.users.has(userId)) throw new Error(`User not found: ${userId}`);
    for (const r of this.store.reviews.values()) {
      if (r.productId === productId && r.userId === userId) {
        throw new Error("User has already reviewed this product");
      }
    }
    const isVerified = [...this.store.orders.values()].some(
      (o) => o.userId === userId && o.items.some((i) => i.productId === productId),
    );
    const review: Review = {
      id: randomUUID(), productId, userId, rating, title, body,
      isVerifiedPurchase: isVerified,
      createdAt: new Date(), updatedAt: new Date(),
    };
    this.store.reviews.set(review.id, review);
    this.updateProductRating(productId);
    return review;
  }

  getReview(reviewId: string): Review {
    const r = this.store.reviews.get(reviewId);
    if (!r) throw new Error(`Review not found: ${reviewId}`);
    return r;
  }

  updateReview(reviewId: string, userId: string, updates: {
    rating?: number; title?: string; body?: string;
  }): Review {
    const review = this.getReview(reviewId);
    if (review.userId !== userId) throw new Error("Only the author can update this review");
    if (updates.rating !== undefined) {
      if (updates.rating < 1 || updates.rating > 5) throw new Error("Rating must be between 1 and 5");
      review.rating = updates.rating;
    }
    if (updates.title !== undefined) review.title = updates.title;
    if (updates.body !== undefined) review.body = updates.body;
    review.updatedAt = new Date();
    this.updateProductRating(review.productId);
    return review;
  }

  deleteReview(reviewId: string, userId: string): void {
    const review = this.getReview(reviewId);
    if (review.userId !== userId) throw new Error("Only the author can delete this review");
    const productId = review.productId;
    this.store.reviews.delete(reviewId);
    this.updateProductRating(productId);
  }

  getProductReviews(productId: string, opts: {
    sortBy?: string; sortDesc?: boolean; offset?: number; limit?: number;
  } = {}): Review[] {
    const { sortBy = "createdAt", sortDesc = true, offset = 0, limit = 20 } = opts;
    let reviews = [...this.store.reviews.values()].filter((r) => r.productId === productId);
    reviews.sort((a, b) => {
      const aVal = (a as any)[sortBy], bVal = (b as any)[sortBy];
      const cmp = aVal < bVal ? -1 : aVal > bVal ? 1 : 0;
      return sortDesc ? -cmp : cmp;
    });
    return reviews.slice(offset, offset + limit);
  }

  getUserReviews(userId: string): Review[] {
    return [...this.store.reviews.values()].filter((r) => r.userId === userId);
  }

  getRatingSummary(productId: string): RatingSummary {
    const reviews = [...this.store.reviews.values()].filter((r) => r.productId === productId);
    const distribution: Record<number, number> = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 };
    if (reviews.length === 0) return { average: 0, count: 0, distribution };
    for (const r of reviews) distribution[r.rating]++;
    const avg = reviews.reduce((sum, r) => sum + r.rating, 0) / reviews.length;
    return { average: Math.round(avg * 100) / 100, count: reviews.length, distribution };
  }

  private updateProductRating(productId: string): void {
    const product = this.store.products.get(productId);
    if (!product) return;
    const reviews = [...this.store.reviews.values()].filter((r) => r.productId === productId);
    if (reviews.length > 0) {
      product.averageRating = Math.round(
        (reviews.reduce((sum, r) => sum + r.rating, 0) / reviews.length) * 100
      ) / 100;
      product.reviewCount = reviews.length;
    } else {
      product.averageRating = 0;
      product.reviewCount = 0;
    }
  }
}
