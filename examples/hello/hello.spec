@module hello

@greet
fn greet(name: str) -> str
  pre: len(name) > 0
  post: result.startswith("Hello")
  desc: "Generate a personalized greeting message"

@add
fn add(a: i64, b: i64) -> i64
  post: result == a + b
  desc: "Add two integers"

@factorial
fn factorial(n: i64) -> i64
  pre: n >= 0
  post: result >= 1
  desc: "Compute factorial recursively"

@main
fn main() -> void
  desc: "Entry point - demonstrate all functions"
