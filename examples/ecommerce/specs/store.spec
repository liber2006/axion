@module store

@load
fn load_collection(name: str) -> list
  desc: "Load a JSON collection from disk by name"

@save
fn save_collection(name: str, data: list) -> void
  desc: "Persist a collection to disk as JSON"

@find_one
fn find_by_id(collection: str, id: str) -> dict
  pre: len(id) > 0
  desc: "Find a single record by its id field"

@find_many
fn find_by_query(collection: str, query: dict) -> list
  desc: "Find records matching all key-value pairs in query"

@insert
fn insert_record(collection: str, record: dict) -> dict
  post: has_key(result, "id")
  desc: "Insert a new record with auto-generated id"

@update
fn update_record(collection: str, id: str, changes: dict) -> dict
  pre: len(id) > 0
  desc: "Merge changes into existing record by id"

@delete
fn delete_record(collection: str, id: str) -> void
  pre: len(id) > 0
  desc: "Remove a record by id from a collection"

@count
fn count_records(collection: str, query: dict) -> int
  post: result >= 0
  desc: "Count records matching query"

@exists
fn record_exists(collection: str, id: str) -> bool
  desc: "Check if a record with given id exists"

@backup
fn backup_store(collection: str) -> void
  desc: "Create a timestamped backup of a collection"
