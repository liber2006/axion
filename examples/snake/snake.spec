@module snake

@init_game
fn init_game(width: i64, height: i64) -> void
  pre: width >= 10 and height >= 10
  desc: "Initialize game state: snake at center, random food, score 0"

@game_loop
fn game_loop() -> void
  desc: "Main game loop: read input, update state, render, repeat until game over"

@move_snake
fn move_snake(direction: i64) -> i64
  desc: "Move snake one step in direction (0=up,1=right,2=down,3=left). Returns 1 if alive, 0 if dead"

@place_food
fn place_food() -> void
  desc: "Place food at random position not occupied by snake"

@check_collision
fn check_collision(x: i64, y: i64) -> i64
  desc: "Check if position collides with walls or snake body. Returns 1 if collision"

@render
fn render() -> void
  desc: "Draw the game board with snake, food, score, and borders"

@handle_input
fn handle_input() -> i64
  desc: "Read keyboard input non-blocking. Returns direction or -1 for no input, -2 for quit"

@grow_snake
fn grow_snake() -> void
  desc: "Add a segment to the snake tail"

@get_score
fn get_score() -> i64
  desc: "Return current score"

@cleanup
fn cleanup() -> void
  desc: "Restore terminal settings and show cursor"
