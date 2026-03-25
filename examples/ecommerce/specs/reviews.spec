@module reviews

@create
fn create_review(data: dict) -> dict
  pre: has_key(data, "product_id") && has_key(data, "user_id") && has_key(data, "rating")
  post: has_key(result, "id")
  desc: "Create a product review with rating 1-5 and optional text"

@get
fn get_reviews(product_id: str) -> list
  desc: "Get all reviews for a product"

@avg
fn average_rating(product_id: str) -> f64
  post: result >= 0 && result <= 5
  desc: "Calculate average rating for a product"

@sort_date
fn sort_by_date(reviews: list) -> list
  desc: "Sort reviews by date, newest first"

@sort_rating
fn sort_by_rating(reviews: list) -> list
  desc: "Sort reviews by rating, highest first"

@helpful
fn mark_helpful(review_id: str) -> dict
  desc: "Increment helpful vote count on a review"

@user_reviews
fn user_reviews(user_id: str) -> list
  desc: "Get all reviews written by a user"

@can_review
fn can_user_review(user_id: str, product_id: str) -> bool
  desc: "Check if user purchased product and hasn't reviewed yet"

@summary
fn review_summary(product_id: str) -> dict
  desc: "Get review summary: avg rating, count, rating distribution"

@delete
fn delete_review(review_id: str) -> void
  desc: "Delete a review by id"

@top
fn top_reviews(product_id: str, limit: int) -> list
  pre: limit > 0
  desc: "Get top most helpful reviews for a product"

@recent
fn recent_reviews(limit: int) -> list
  pre: limit > 0
  desc: "Get most recent reviews across all products"
