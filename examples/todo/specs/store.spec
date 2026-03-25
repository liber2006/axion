@module store

@load
fn load_tasks(path: str) -> list
desc: "Load tasks from JSON file. Returns empty list if file missing."
pre: path != ""

@save
fn save_tasks(tasks: list, path: str) -> void
desc: "Save tasks list to JSON file."
pre: path != ""

@add_task
fn add_task(tasks: list, text: str) -> list
desc: "Append a new task with given text."
pre: text != ""

@mark_done
fn complete_task(tasks: list, index: int) -> list
desc: "Mark task at 1-based index as done."
pre: index >= 1

@remove
fn remove_task(tasks: list, index: int) -> list
desc: "Remove task at 1-based index."
pre: index >= 1
