@module store

@init_store
fn initialize_store() -> void
  desc: "Creates data directory and initializes empty JSON files for all collections"

@load_col
fn load_collection(collection: str) -> list
  pre: collection != ""
  desc: "Loads and parses a JSON collection file, returns empty list if missing"

@save_col
fn save_collection(collection: str, data: list) -> void
  pre: collection != ""
  desc: "Serializes list to JSON and writes to collection file"

@find_one
fn find_one(collection: str, field: str, value: str) -> dict
  desc: "Returns first record where field equals value, or false if not found"

@find_all
fn find_all(collection: str, field: str, value: str) -> list
  desc: "Returns all records where field equals value"

@find_by_fn
fn find_by_predicate(collection: str, predicate: fn) -> list
  desc: "Returns all records matching a custom predicate function"

@insert_rec
fn insert_record(collection: str, record: dict) -> dict
  pre: record != {}
  post: result == record
  desc: "Appends record to collection and persists to disk"

@update_rec
fn update_record(collection: str, id: str, updates: dict) -> dict
  pre: id != ""
  desc: "Merges updates into record with matching id, persists, returns updated record"

@delete_rec
fn delete_record(collection: str, id: str) -> void
  pre: id != ""
  desc: "Removes record with matching id from collection"

@count_col
fn count_collection(collection: str) -> int
  post: result >= 0
  desc: "Returns total number of records in a collection"

@count_where
fn count_where(collection: str, field: str, value: str) -> int
  post: result >= 0
  desc: "Counts records where field equals value"

@paginate
fn paginate(items: list, page: int, page_size: int) -> dict
  pre: page >= 0
  pre: page_size > 0
  desc: "Returns paginated slice with metadata: items, total, page, page_size, pages"

@sort_by_field
fn sort_by_field(items: list, field: str, ascending: bool) -> list
  desc: "Sorts list of dicts by a given field"

@backup_col
fn backup_collection(collection: str) -> void
  desc: "Creates a .bak copy of the collection file"
