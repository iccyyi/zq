#!/usr/bin/env python3
"""
Manage cross-session project memory files.

This script stores the structured source of truth in `.session-memory/state.json`
and syncs managed blocks in AGENTS.md, HANDOFF.md, and TODO.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable

STATE_DIRNAME = ".session-memory"
STATE_FILENAME = "state.json"
SCHEMA_VERSION = 1

AGENTS_START = "<!-- session-memory:agents:start -->"
AGENTS_END = "<!-- session-memory:agents:end -->"
HANDOFF_START = "<!-- session-memory:handoff:start -->"
HANDOFF_END = "<!-- session-memory:handoff:end -->"
TODO_START = "<!-- session-memory:todo:start -->"
TODO_END = "<!-- session-memory:todo:end -->"

AGENTS_HEADER = "# Agent Instructions\n\nUse this file for stable project instructions that should apply every time work resumes in this directory."
HANDOFF_HEADER = "# Handoff\n\nUse this file for the latest durable snapshot of project state."
TODO_HEADER = "# TODO\n\nUse this file for the next actions that should survive across terminal sessions."

LIST_FIELDS = {
    "preferences": "preference",
    "completed": "completed",
    "next_steps": "next_step",
    "blockers": "blocker",
    "references": "reference",
    "todo_now": "todo_now",
    "todo_later": "todo_later",
    "done_recently": "done_recently",
}

TEXT_FIELDS = {
    "project_name": "project_name",
    "overview": "overview",
    "focus": "focus",
    "notes": "notes",
}

CLEARABLE_FIELDS = set(TEXT_FIELDS) | set(LIST_FIELDS)


class SessionMemoryError(Exception):
    """Raised when the workspace memory state is invalid."""


def now_timestamp() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def clean_text(value: str | None) -> str:
    if value is None:
        return ""
    return value.strip()


def clean_list(values: Iterable[str] | None) -> list[str]:
    if not values:
        return []
    cleaned = []
    for value in values:
        item = clean_text(value)
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def state_path(root: Path) -> Path:
    return root / STATE_DIRNAME / STATE_FILENAME


def default_state(root: Path) -> dict[str, object]:
    project_name = root.resolve().name or str(root.resolve())
    return {
        "schema_version": SCHEMA_VERSION,
        "updated_at": now_timestamp(),
        "project_name": project_name,
        "overview": "",
        "focus": "",
        "notes": "",
        "preferences": [],
        "completed": [],
        "next_steps": [],
        "blockers": [],
        "references": [],
        "todo_now": [],
        "todo_later": [],
        "done_recently": [],
    }


def ensure_root_exists(root: Path) -> None:
    if not root.exists():
        raise SessionMemoryError(f"Project root does not exist: {root}")
    if not root.is_dir():
        raise SessionMemoryError(f"Project root is not a directory: {root}")


def load_state(root: Path) -> dict[str, object]:
    state_file = state_path(root)
    state = default_state(root)
    if not state_file.exists():
        return state

    try:
        raw = json.loads(state_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SessionMemoryError(f"Invalid JSON in {state_file}: {exc}") from exc

    if not isinstance(raw, dict):
        raise SessionMemoryError(f"Expected a JSON object in {state_file}")

    for key in TEXT_FIELDS:
        value = raw.get(key, state[key])
        state[key] = clean_text(value if isinstance(value, str) else "")

    for key in LIST_FIELDS:
        value = raw.get(key, state[key])
        state[key] = clean_list(value if isinstance(value, list) else [])

    updated_at = raw.get("updated_at")
    state["updated_at"] = clean_text(updated_at if isinstance(updated_at, str) else "") or now_timestamp()
    state["schema_version"] = SCHEMA_VERSION
    return state


def save_state(root: Path, state: dict[str, object]) -> None:
    state_file = state_path(root)
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(
        json.dumps(state, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def format_list_section(items: list[str], empty_text: str) -> list[str]:
    if not items:
        return [f"- {empty_text}"]
    return [f"- {item}" for item in items]


def build_agents_block(state: dict[str, object]) -> str:
    preferences = state["preferences"]
    lines = [
        AGENTS_START,
        "## Session Memory Preferences",
        "",
        "Stable instructions captured for future sessions.",
        "",
        *format_list_section(preferences, "No stored preferences yet."),
        "",
        f"_Last updated: {state['updated_at']}_",
        AGENTS_END,
    ]
    return "\n".join(lines)


def build_handoff_block(state: dict[str, object]) -> str:
    overview = state["overview"] or "No project overview recorded."
    focus = state["focus"] or "No active focus recorded."
    notes = state["notes"] or "No additional notes."
    lines = [
        HANDOFF_START,
        "## Session Snapshot",
        "",
        f"- Updated: {state['updated_at']}",
        f"- Project: {state['project_name']}",
        f"- Focus: {focus}",
        "",
        "### Overview",
        overview,
        "",
        "### Completed",
        *format_list_section(state["completed"], "No completed items recorded."),
        "",
        "### Next Steps",
        *format_list_section(state["next_steps"], "No next steps recorded."),
        "",
        "### Blockers",
        *format_list_section(state["blockers"], "No blockers recorded."),
        "",
        "### References",
        *format_list_section(state["references"], "No relevant references recorded."),
        "",
        "### Notes",
        notes,
        HANDOFF_END,
    ]
    return "\n".join(lines)


def build_todo_block(state: dict[str, object]) -> str:
    lines = [
        TODO_START,
        "## Managed Task Lists",
        "",
        f"- Updated: {state['updated_at']}",
        "",
        "### Now",
        *format_list_section(state["todo_now"], "No immediate tasks recorded."),
        "",
        "### Later",
        *format_list_section(state["todo_later"], "No later tasks recorded."),
        "",
        "### Done Recently",
        *format_list_section(state["done_recently"], "No recent completions recorded."),
        TODO_END,
    ]
    return "\n".join(lines)


def replace_or_append_block(content: str, start_marker: str, end_marker: str, block: str) -> str:
    start_index = content.find(start_marker)
    end_index = content.find(end_marker)

    if start_index == -1 and end_index == -1:
        base = content.rstrip()
        if not base:
            return block + "\n"
        return base + "\n\n" + block + "\n"

    if start_index == -1 or end_index == -1 or end_index < start_index:
        raise SessionMemoryError("Found an incomplete session-memory block; repair the file before continuing.")

    end_index += len(end_marker)
    return content[:start_index] + block + content[end_index:]


def sync_file(path: Path, header: str, start_marker: str, end_marker: str, block: str) -> None:
    if path.exists():
        content = path.read_text(encoding="utf-8")
    else:
        content = header + "\n"
    updated = replace_or_append_block(content, start_marker, end_marker, block)
    path.write_text(updated.rstrip() + "\n", encoding="utf-8")


def render_files(root: Path, state: dict[str, object]) -> None:
    sync_file(root / "AGENTS.md", AGENTS_HEADER, AGENTS_START, AGENTS_END, build_agents_block(state))
    sync_file(root / "HANDOFF.md", HANDOFF_HEADER, HANDOFF_START, HANDOFF_END, build_handoff_block(state))
    sync_file(root / "TODO.md", TODO_HEADER, TODO_START, TODO_END, build_todo_block(state))


def apply_clears(state: dict[str, object], fields: list[str] | None) -> None:
    for field in fields or []:
        if field in TEXT_FIELDS:
            state[field] = ""
        elif field in LIST_FIELDS:
            state[field] = []


def apply_text_updates(state: dict[str, object], args: argparse.Namespace) -> None:
    for state_key, arg_name in TEXT_FIELDS.items():
        value = getattr(args, arg_name, None)
        if value is not None:
            state[state_key] = clean_text(value)


def apply_list_updates(state: dict[str, object], args: argparse.Namespace) -> None:
    for state_key, arg_name in LIST_FIELDS.items():
        values = getattr(args, arg_name, None)
        if values is not None:
            state[state_key] = clean_list(values)


def ensure_initialized(root: Path) -> dict[str, object]:
    ensure_root_exists(root)
    state = load_state(root)
    if not clean_text(state["project_name"]):
        state["project_name"] = root.resolve().name or str(root.resolve())
    save_state(root, state)
    render_files(root, state)
    return state


def render_restore_markdown(root: Path, state: dict[str, object]) -> str:
    lines = [
        f"Session memory for {root}",
        f"Project: {state['project_name']}",
        f"Updated: {state['updated_at']}",
        "",
        f"Overview: {state['overview'] or 'No project overview recorded.'}",
        "",
        "Preferences:",
        *format_list_section(state["preferences"], "No stored preferences yet."),
        "",
        f"Focus: {state['focus'] or 'No active focus recorded.'}",
        "",
        "Next steps:",
        *format_list_section(state["next_steps"], "No next steps recorded."),
        "",
        "TODO now:",
        *format_list_section(state["todo_now"], "No immediate tasks recorded."),
        "",
        "Blockers:",
        *format_list_section(state["blockers"], "No blockers recorded."),
        "",
        "References:",
        *format_list_section(state["references"], "No relevant references recorded."),
    ]
    return "\n".join(lines)


def extract_block(content: str, start_marker: str, end_marker: str) -> str:
    start_index = content.find(start_marker)
    end_index = content.find(end_marker)
    if start_index == -1 or end_index == -1 or end_index < start_index:
        raise SessionMemoryError("Missing or malformed session-memory managed block.")
    end_index += len(end_marker)
    return content[start_index:end_index]


def validate_workspace(root: Path) -> None:
    ensure_root_exists(root)
    state_file = state_path(root)
    if not state_file.exists():
        raise SessionMemoryError(f"Missing state file: {state_file}")

    state = load_state(root)
    expected = {
        root / "AGENTS.md": (AGENTS_START, AGENTS_END, build_agents_block(state)),
        root / "HANDOFF.md": (HANDOFF_START, HANDOFF_END, build_handoff_block(state)),
        root / "TODO.md": (TODO_START, TODO_END, build_todo_block(state)),
    }

    for path, (start_marker, end_marker, block) in expected.items():
        if not path.exists():
            raise SessionMemoryError(f"Missing managed file: {path}")
        content = path.read_text(encoding="utf-8")
        actual_block = extract_block(content, start_marker, end_marker)
        if actual_block != block:
            raise SessionMemoryError(f"Managed block out of sync in {path}")


def add_common_root_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--root",
        type=Path,
        default=Path.cwd(),
        help="Project root containing AGENTS.md, HANDOFF.md, and TODO.md",
    )


def add_capture_fields(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-name")
    parser.add_argument("--overview")
    parser.add_argument("--focus")
    parser.add_argument("--notes")
    parser.add_argument("--preference", action="append")
    parser.add_argument("--completed", action="append")
    parser.add_argument("--next-step", action="append", dest="next_step")
    parser.add_argument("--blocker", action="append")
    parser.add_argument("--reference", action="append")
    parser.add_argument("--todo-now", action="append", dest="todo_now")
    parser.add_argument("--todo-later", action="append", dest="todo_later")
    parser.add_argument("--done-recently", action="append", dest="done_recently")
    parser.add_argument(
        "--clear",
        action="append",
        choices=sorted(CLEARABLE_FIELDS),
        help="Clear a stored field before applying new values",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage session-memory project files.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create or repair the session-memory scaffold.")
    add_common_root_argument(init_parser)
    init_parser.add_argument("--project-name")
    init_parser.add_argument("--overview")
    init_parser.add_argument("--preference", action="append")

    capture_parser = subparsers.add_parser("capture", help="Save durable session state.")
    add_common_root_argument(capture_parser)
    add_capture_fields(capture_parser)

    restore_parser = subparsers.add_parser("restore", help="Print the current session-memory state.")
    add_common_root_argument(restore_parser)
    restore_parser.add_argument("--format", choices=["markdown", "json"], default="markdown")

    validate_parser = subparsers.add_parser("validate", help="Verify that the managed files match the stored state.")
    add_common_root_argument(validate_parser)

    return parser


def handle_init(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    state = ensure_initialized(root)
    if args.project_name is not None:
        state["project_name"] = clean_text(args.project_name) or state["project_name"]
    if args.overview is not None:
        state["overview"] = clean_text(args.overview)
    if args.preference is not None:
        state["preferences"] = clean_list(args.preference)
    state["updated_at"] = now_timestamp()
    save_state(root, state)
    render_files(root, state)
    print(f"Initialized session memory in {root}")
    return 0


def handle_capture(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    ensure_root_exists(root)
    state = load_state(root)
    apply_clears(state, args.clear)
    apply_text_updates(state, args)
    apply_list_updates(state, args)
    state["updated_at"] = now_timestamp()
    save_state(root, state)
    render_files(root, state)
    print(f"Updated session memory in {root}")
    return 0


def handle_restore(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    ensure_root_exists(root)
    state_file = state_path(root)
    if not state_file.exists():
        raise SessionMemoryError(f"No session memory found in {root}. Run 'init' first.")
    state = load_state(root)
    if args.format == "json":
        print(json.dumps(state, indent=2, ensure_ascii=False))
    else:
        print(render_restore_markdown(root, state))
    return 0


def handle_validate(args: argparse.Namespace) -> int:
    root = args.root.resolve()
    validate_workspace(root)
    print(f"Session memory is valid in {root}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "init":
            return handle_init(args)
        if args.command == "capture":
            return handle_capture(args)
        if args.command == "restore":
            return handle_restore(args)
        if args.command == "validate":
            return handle_validate(args)
    except SessionMemoryError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
