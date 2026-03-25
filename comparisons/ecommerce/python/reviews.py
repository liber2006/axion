"""
Product reviews: CRUD, rating aggregation.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from store import Store


@dataclass
class Review:
    id: str
    product_id: str
    user_id: str
    rating: int  # 1-5
    title: str
    body: str
    is_verified_purchase: bool = False
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


class ReviewService:
    """Manages product reviews and rating aggregation."""

    def __init__(self, store: Store) -> None:
        self.store = store

    def create_review(
        self,
        product_id: str,
        user_id: str,
        rating: int,
        title: str,
        body: str,
    ) -> Review:
        """Create a new review. One review per user per product."""
        if not 1 <= rating <= 5:
            raise ValueError("Rating must be between 1 and 5")
        with self.store.lock():
            if product_id not in self.store.products:
                raise KeyError(f"Product not found: {product_id}")
            if user_id not in self.store.users:
                raise KeyError(f"User not found: {user_id}")
            for r in self.store.reviews.values():
                if r.product_id == product_id and r.user_id == user_id:
                    raise ValueError("User has already reviewed this product")

            # Check if user has purchased the product
            is_verified = any(
                order.user_id == user_id
                and any(item["product_id"] == product_id for item in order.items)
                for order in self.store.orders.values()
            )

            review = Review(
                id=str(uuid.uuid4()),
                product_id=product_id,
                user_id=user_id,
                rating=rating,
                title=title,
                body=body,
                is_verified_purchase=is_verified,
            )
            self.store.reviews[review.id] = review
            self._update_product_rating(product_id)
            return review

    def get_review(self, review_id: str) -> Review:
        with self.store.lock():
            if review_id not in self.store.reviews:
                raise KeyError(f"Review not found: {review_id}")
            return self.store.reviews[review_id]

    def update_review(
        self,
        review_id: str,
        user_id: str,
        *,
        rating: Optional[int] = None,
        title: Optional[str] = None,
        body: Optional[str] = None,
    ) -> Review:
        """Update a review. Only the original author can update."""
        with self.store.lock():
            review = self.get_review(review_id)
            if review.user_id != user_id:
                raise PermissionError("Only the author can update this review")
            if rating is not None:
                if not 1 <= rating <= 5:
                    raise ValueError("Rating must be between 1 and 5")
                review.rating = rating
            if title is not None:
                review.title = title
            if body is not None:
                review.body = body
            review.updated_at = datetime.utcnow()
            self._update_product_rating(review.product_id)
            return review

    def delete_review(self, review_id: str, user_id: str) -> None:
        """Delete a review. Only the original author can delete."""
        with self.store.lock():
            review = self.get_review(review_id)
            if review.user_id != user_id:
                raise PermissionError("Only the author can delete this review")
            product_id = review.product_id
            del self.store.reviews[review_id]
            self._update_product_rating(product_id)

    def get_product_reviews(
        self,
        product_id: str,
        *,
        sort_by: str = "created_at",
        sort_desc: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> list[Review]:
        """Get all reviews for a product."""
        with self.store.lock():
            reviews = [r for r in self.store.reviews.values() if r.product_id == product_id]
            reviews.sort(key=lambda r: getattr(r, sort_by), reverse=sort_desc)
            return reviews[offset : offset + limit]

    def get_user_reviews(self, user_id: str) -> list[Review]:
        """Get all reviews by a user."""
        with self.store.lock():
            return [r for r in self.store.reviews.values() if r.user_id == user_id]

    def get_rating_summary(self, product_id: str) -> dict[str, float | int]:
        """Get rating summary: average, count, distribution."""
        with self.store.lock():
            reviews = [r for r in self.store.reviews.values() if r.product_id == product_id]
            if not reviews:
                return {"average": 0.0, "count": 0, "distribution": {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}}
            distribution = {i: 0 for i in range(1, 6)}
            for r in reviews:
                distribution[r.rating] += 1
            avg = sum(r.rating for r in reviews) / len(reviews)
            return {
                "average": round(avg, 2),
                "count": len(reviews),
                "distribution": distribution,
            }

    def _update_product_rating(self, product_id: str) -> None:
        """Recalculate and update a product's average rating (must hold lock)."""
        product = self.store.products.get(product_id)
        if not product:
            return
        reviews = [r for r in self.store.reviews.values() if r.product_id == product_id]
        if reviews:
            product.average_rating = round(sum(r.rating for r in reviews) / len(reviews), 2)
            product.review_count = len(reviews)
        else:
            product.average_rating = 0.0
            product.review_count = 0
