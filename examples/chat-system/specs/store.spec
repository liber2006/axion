@module store

@init_store
fn init_store() -> void
  desc: "Initialize the data store, creating data directory and loading existing files."

@load
fn load_data(file_name: str) -> J
  pre: file_name != ""
  post: result != null
  desc: "Load JSON data from a file, returning empty dict if not found."

@save
fn save_data(file_name: str, data: J) -> void
  pre: file_name != ""
  desc: "Save JSON data to a file atomically."

@get
fn get_key(collection: str, key: str) -> any
  pre: collection != "" && key != ""
  desc: "Get a value by key from a collection."

@set
fn set_key(collection: str, key: str, value: any) -> void
  pre: collection != "" && key != ""
  desc: "Set a value by key in a collection."

@del
fn delete_key(collection: str, key: str) -> void
  pre: collection != "" && key != ""
  desc: "Delete a key from a collection."

@keys
fn list_keys(collection: str) -> L
  pre: collection != ""
  post: result is list
  desc: "List all keys in a collection."

@has
fn key_exists(collection: str, key: str) -> bool
  pre: collection != "" && key != ""
  desc: "Check if a key exists in a collection."

@get_list
fn get_list(collection: str, key: str) -> L
  desc: "Get a value as a list, returning empty list if not found."

@push_list
fn push_to_list(collection: str, key: str, value: any) -> void
  desc: "Append an item to a list stored at key."

@rm_list
fn remove_from_list(collection: str, key: str, predicate: fn) -> void
  desc: "Remove items matching predicate from a list stored at key."

@backup
fn backup_data(collection: str) -> void
  pre: collection != ""
  desc: "Create a timestamped backup of a collection."

@restore
fn restore_backup(collection: str) -> void
  pre: collection != ""
  desc: "Restore the most recent backup of a collection."

@flush
fn flush_all() -> void
  desc: "Flush all pending writes to disk."

@data_dir
fn get_data_dir() -> str
  post: result != ""
  desc: "Return the data directory path."
