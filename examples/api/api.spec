@module api

@get_user
fn get_user(id: i64) -> J
  pre: id > 0
  post: "id" in result
  desc: "Fetch user by ID"

@create_user
fn create_user(name: str, email: str) -> J
  pre: len(name) > 0 and "@" in email
  post: "id" in result
  desc: "Create a new user"

@list_users
fn list_users(limit: i64, offset: i64) -> L
  pre: limit > 0 and offset >= 0
  desc: "List users with pagination"
