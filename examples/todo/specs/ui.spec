@module ui

@show_tasks
fn show_tasks(tasks: list) -> void
desc: "Display all tasks with checkboxes."

@fmt_task
fn format_task(task: dict, number: int) -> str
desc: "Format a single task for display."
pre: number >= 1
